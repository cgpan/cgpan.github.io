---
title: Why it is fast
description: A plain-language account of why pytlverse runs targeted-learning pipelines about ten times faster than R tlverse with a fraction of the memory.
lede: pytlverse fits the same estimators as R tlverse, and a boosted tree takes about as long to grow in either language. The speed comes from how the pipeline runs around those fits. This chapter explains the four design decisions behind it; the technical report in the appendix has the measurements.
---

## Where R spends its time

A TMLE pipeline is a long sequence of model fits and predictions. sl3 in R runs part of it in parallel: each fit of
one base learner on one fold goes to a `future` worker. Everything else runs in the main R session, one step at a
time: building the task graph, every prediction, the blip pseudo-outcomes, the targeting step and the rules. In the
treatment-rule analysis of [chapter 5](otr.html), the main R session computes for 53-54% of the wall time, about 100
to 160 seconds. Adding workers cannot shorten that part.

Four things make the R pipeline slower than the fits it contains:

- Everything outside the leaf fits waits for the main session.
- Predictions and rules are recomputed every time they are needed. In one fit the rule is evaluated about ten
  times, and each evaluation predicts the blip super learner again.
- Each job sends its learner and the whole task, with every column added so far, to a worker process, and the
  fitted model comes back the same way. In our measurements a job held the pool 4.0 to 4.6 times longer than the
  fit alone.
- The scheduler launches at most one job per step and polls the running jobs, sleeping 10 ms whenever nothing has
  changed.

pytlverse keeps R's interface and estimators and changes each of these.

## 1. Remove the serial work

Every computation with a real cost becomes a job for the worker pool. Before the blip super learner is trained,
pytlverse collects every prediction the pseudo-outcomes will need, Q and g for every course on the full data and on
every fold, and runs them as one batch of 176 jobs. Each rule is computed once per fit and remembered, and every
fitted learner keeps its predictions. What is left for the calling thread is light: planning the jobs, the
metalearners, the targeting step and the rules. It takes 0.6 s of an 18 s pipeline. For the rest of the time the
calling thread waits for the pool.

| serial step in R | R | what pytlverse does | pytlverse |
|---|---|---|---|
| blip pseudo-outcomes, 14 calls in the main session | 58-82 s | one batch of 176 prediction jobs | 0.19 s |
| rule evaluations during `fit_tmle3`, each predicting the blips again | 11.5-19.0 s | one rule per fit, remembered | part of 0.26 s |
| `predict_fold` on a fitted super learner | 0.2-1.8 s per call | cached predictions | 1.5-2.2 ms per call |
| `extract_tmle_components` | 5.3-9.1 s | reads the cached arrays | 0.008 s |

## 2. Compute everything once

Boosting adds one tree per round, so the first 50 trees of a 500-round model are exactly the 50-round model. When a
library holds xgboost with 50, 100 and 500 rounds, pytlverse grows one 500-round booster and reads the three members
from it, with predictions identical to three separate fits. A training job also predicts the rows needed next, so
no separate prediction pass follows the fits.

| work in one treatment-rule fit | R tlverse | pytlverse parity |
|---|---|---|
| jobs for the Q and g super learners | 123 | 77 |
| jobs for the blip super learner | 177 | 88 |
| boosted trees grown | 64,350 | 49,500 (23% fewer) |
| rule evaluations | about 10 | 1 |

The `fast` profile cuts deeper: it grows histogram-based trees, which are 4.5 to 5.3 times cheaper here, and skips
the blip of the reference course, which is zero by definition (R fits it anyway).

## 3. Make every parallel job cheap

In the `parity` profile the workers are threads of one process. They read the same copy of the data, the folds and
the fitted boosters, so a job costs no serialization, no copying and no process start. Under full load a job takes
1.5 times as long as the same fit alone, against 4.0-4.6 times in R.

Threads in Python only help if the heavy loops release the global interpreter lock (GIL). They do in pytlverse:

- xgboost's Python interface returns to Python after every boosting round and must take the GIL back each time.
  Next to one busy Python thread, a 500-round fit slowed from 1.1 s to 12.3 s. pytlverse runs all rounds in one
  compiled call that never takes the GIL, with the same library calls in the same order, so the model is unchanged.
  Next to the busy thread, the fit took 1.2 s.
- glmnet's coordinate descent, the ranger tree builder, the solnp optimizer and R's random number generator are
  compiled with numba, 115 kernels in all, and almost all of them run without the GIL.
- Inside a job, BLAS and OpenMP use one thread, so 26 jobs do not each start a full set of threads.

The `fast` profile uses separate processes instead. Its learners allocate memory blocks of 16 KB and more at a high
rate, and Windows hands out blocks of that size through a single lock per process, so threads queue on it; separate
processes have separate heaps. Each worker receives a large object, such as the data or a fitted booster, once
through shared memory and keeps it for later jobs.

## 4. Schedule for the critical path

Each step of a pipeline becomes one flat list of independent jobs: the Q and g super learners of a stage, with all
their folds, go to the pool as a single batch of 77 jobs. The longest jobs start first, so the batch ends when its
longest job ends, and no worker waits for another job. A job that itself needs parallel work runs it inline instead
of waiting for a free worker.

With this schedule, pytlverse trains the Q and g super learners with 8 workers 3.9 times faster than R does with 26.
With 26 workers the batch takes as long as its longest job, 11.6 s. That job is the full-data fit of the 500-round
boosted propensity score, and R's pipeline has the same longest job.

## Memory follows from the same design

The `parity` profile runs in one process whose 26 threads share one copy of the data, so its peak memory is the data,
the fitted models and one copy of the Python libraries: under 1 GB for the analyses of this guide at n = 10,000. R
runs 28 processes. They start at 2.3 GB together and grow to 15.5 GB, because every job receives its own serialized
copy of the learner and the whole task. The `fast` profile also runs 26 worker processes, each with its own copy of
the Python libraries, which is why it needs about 10 GB.

## Fast and reproducible

Speed did not cost reproducibility. Every random draw inside a learner, such as ranger's trees or the inner folds of
`cv.glmnet`, is seeded from the root seed and the content of the task, never from the order in which jobs finish.
The same inputs give bit-identical results for any number of workers and either kind of pool. The deterministic
parts match R to round-off; the random parts differ from R by about as much as R differs between two of its own
seeds ([chapter 5](otr.html#do-the-two-tools-agree)).

The [technical report](report.html) gives the measurements behind every number in this chapter, the source files
for each design decision, and the validation against R.
