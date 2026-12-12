---
title: Benchmarks
description: Wall time and peak memory of pytlverse and R tlverse on three targeted-learning analyses, with the protocol, the time per step and the behavior at larger samples.
lede: We timed complete analyses in R tlverse and in both pytlverse profiles, on one machine, with the same data, folds, learners and number of workers. This chapter collects the results and says how we measured them.
---

## Results at a glance

| analysis | n | R tlverse | pytlverse parity | pytlverse fast |
|---|---|---|---|---|
| average treatment effect ([chapter 4](ate.html)) | 10,000 | 89.5 s, 13.7 GB | 15.7 s (5.7×), 0.77 GB | 17.0 s (5.3×), 9.2 GB |
| average treatment effect | 30,000 | 167.1 s, 20.0 GB | 34.0 s (4.9×), 1.10 GB | 25.6 s (6.5×), 9.5 GB |
| single-stage treatment rule ([chapter 5](otr.html)) | 10,000 | 213.8 s, 15.6 GB | 21.6 s (9.9×), 0.94 GB | 18.2 s (11.7×), 9.95 GB |
| single-stage treatment rule | 30,000 | 495.0 s, 21.7 GB | 44.7 s (11.1×), 1.54 GB | 26.7 s (18.5×), 11.1 GB |
| four-stage treatment rule ([chapter 6](multistage.html)) | 10,000 | more than 20 min | 105-108 s | 37 s |

Times are wall times of the whole command, with the speed-up over R in brackets; memory is the peak working set
summed over all processes. For the four-stage rule, the pytlverse times are for the same scope as the R script:
grades 11 to 9 and the value update, with the propensity scores and the grade-12 fit read from an earlier run.

<div class="pt-chart" data-chart="otr"></div>

<div class="pt-chart" data-chart="ate"></div>

The estimates agree as well as R agrees with itself. For the treatment rule, pytlverse is 0.03 standard errors from
R where R's own second seed is 0.25 standard errors away; for the average treatment effect the differences are 0.002
and 0.005 standard errors. Chapters [4](ate.html#do-the-two-tools-agree) and [5](otr.html#do-the-two-tools-agree)
show the details.

## How we measured

The machine was a workstation with an Intel Core i7-14700F (20 cores, 28 threads) and 96 GB of RAM, running
Windows 11 Pro.

| | versions |
|---|---|
| R | R 4.4.1; sl3 1.4.5, tmle3 0.2.0, tmle3mopttx 1.0.0, origami 1.0.7, xgboost 1.7.7.1, glmnet 4.1-8, ranger 0.16.0, future 1.69.0, delayed 0.5.0, data.table 1.17.0, Rsolnp 1.16, nnls 1.5, speedglm 0.3-5 |
| Python | Python 3.11.7; pytlverse 0.1.0, numpy 1.26.4, scipy 1.16.3, pandas 2.2.3, scikit-learn 1.6.1, xgboost 2.1.4, numba 0.65.1, joblib 1.5.1, threadpoolctl 3.6.0 |

The protocol:

- Both tools run the same pipeline, step by step, with the same learner libraries and the same ten folds, which
  pytlverse draws with R's random number generator.
- Each tool used 26 workers: `future::plan(multisession, workers = 26)` in R, which is how sl3 runs in parallel,
  and `n_jobs = 26` in pytlverse, with threads for `parity` and worker processes for `fast`.
- One run at a time on an otherwise idle machine, each a fresh command at below-normal priority, after 20 s of
  idle time. There was no warm-up run.
- Wall time runs from starting the command to its exit. It includes loading the packages and starting the
  workers: R's 26 sessions, or the Python worker pool.
- Every second, a sampler summed the memory of all the tool's processes: for R the launcher, the main session and
  its 26 workers; for `fast` the main process, 26 workers and a resource tracker; for `parity` one process. The
  peak is the largest of these sums. We report the working set (resident memory); the private bytes tell the same
  story.
- The 30,000-row file holds 30,000 students drawn with replacement from the 10,000 (9,500 distinct). Copies of a
  student can land in both the training and the validation folds, so this file serves time and memory only.
- Run counts: R twice at n = 10,000 and once at n = 30,000; pytlverse three times per profile at n = 10,000, and
  at n = 30,000 once (treatment rule) or three times (average treatment effect). We report medians.

## Where the time goes

Both pipelines run their steps one after another, and each script timed its own steps:

<div class="pt-chart" data-chart="otr_phases"></div>

Every step of the treatment-rule analysis is faster in pytlverse, by very different factors. The initial
likelihood is mostly boosted trees, which take about as long to grow in either language. The gain there, about 7
times, comes from growing fewer trees (one booster serves the 50-, 100- and 500-round learners) and from running the
jobs with less overhead. The blip step is 17 times faster and the CV-TMLE 78 times. R runs the CV-TMLE and the
extraction entirely in its main session and recomputes predictions and rules on every call; pytlverse computes each
prediction once and keeps it. That is also why `extract_tmle_components` takes 7 s in R and 8 ms in pytlverse: it
only reads predictions that pytlverse already has.

<div class="pt-chart" data-chart="ate_phases"></div>

The average treatment effect is almost all initial likelihood, so its speed-up, about 6 times, is the speed-up of
the super learner fits. [Chapter 8](internals.html) explains each of these gains.

## Repeated fits in one session

A simulation study fits the same pipeline hundreds of times. In one Python session the worker pool is already
running after the first fit, and the `fast` profile no longer pays for starting its worker processes:

| | each further fit of the treatment-rule pipeline, n = 10,000 |
|---|---|
| R tlverse | 210 s (the pipeline alone, by R's own timer, without starting the workers) |
| pytlverse parity | 19.2-20.0 s |
| pytlverse fast | 5.8-6.0 s |

With `fast`, a further fit takes 6 s where R needs 210 s, 35 times less. A study of 500 replications would take
about 50 minutes instead of 29 hours. The estimates of every repeated fit were identical.

## Larger samples

From 10,000 to 30,000 rows, the wall time of the treatment-rule analysis grows 2.3 times in R, 2.1 times with
`parity` and 1.5 times with `fast`. Development measurements of the same pipeline on resampled rows (warm session,
four courses) continue the trend:

| n | parity | fast | peak RAM, parity | peak RAM, fast (all processes) |
|---|---|---|---|---|
| 10,000 | 20.7 s | 6.5 s | 1.2 GB | 11.1 GB |
| 30,000 | 66.7 s | 17.6 s | 1.9 GB | 12.4 GB |
| 100,000 | 194.8 s | 61.0 s | 4.3 GB | 16.6 GB |

At large n each profile waits for its longest single job. For `parity` that is the full-data fit of the 500-round
boosted propensity score, which runs on one thread because its result would otherwise depend on the thread count. R
has the same longest job.

## Memory

`parity` runs everything in one process, so its memory is the data, the fits and one copy of the Python libraries:
0.8-1.5 GB in these analyses. The 26 worker processes of `fast` each load their own copy of numpy, pandas, xgboost
and the compiled kernels, about 0.4 GB apiece, so `fast` needs about 10 GB however small the data. R's 28 processes
start at 2.3 GB together and grow to 15.5 GB during the treatment-rule analysis, because every job receives its own
serialized copy of the learner and the whole task.

On a laptop with 16 GB, use `parity`, or `fast` with fewer workers (`set_options(n_jobs=8)`).

## Reproduce the numbers

The treatment-rule benchmark ships with the package. From the root of a pytlverse checkout:

```bash
python benchmarks/benchmark_single_stage.py --profile parity --n-jobs 26
python benchmarks/benchmark_single_stage.py --profile fast --n-jobs 26
Rscript benchmarks/R/benchmark_single_stage.R --workers=26
```

The scripts of the average-treatment-effect benchmark are in this site's source, in
[`pytlverse/_dev/bench`](https://github.com/cgpan/cgpan.github.io/tree/main/pytlverse/_dev/bench). Run them from the
root of a pytlverse checkout too:

```bash
python path/to/bench/benchmark_ate.py --profile parity --n-jobs 26
Rscript path/to/bench/benchmark_ate.R --workers=26 --seed=1
```

Each script prints its own step timings and the estimates. We measured wall time and memory from outside with the
repository's `benchmarks/measure_peak_memory.ps1`, which samples every R or Python process once per second. The
repository's
[`benchmarks/results/results.md`](https://github.com/cgpan/pytlverse/blob/main/benchmarks/results/results.md) lists
the exact commands and the raw numbers of the treatment-rule benchmark.
