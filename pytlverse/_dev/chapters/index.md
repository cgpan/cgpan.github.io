---
title: Welcome
page_title: "pytlverse: targeted learning in Python"
description: pytlverse ports the R tlverse (sl3, tmle3, tmle3mopttx and origami) to Python. It fits the same estimators about ten times faster, in a fraction of the memory. Tutorials, R comparisons and benchmarks.
---

<div class="hero">
<h1>pytlverse</h1>
<p class="tagline">Targeted learning in Python. pytlverse ports the R tlverse packages sl3, tmle3, tmle3mopttx and origami. It fits the same estimators and gives the same answers as R, about ten times faster and in a fraction of the memory.</p>
<div class="hero-actions">
<a class="btn btn-primary" href="install.html">Get started</a>
<a class="btn" href="ate.html">Tutorials</a>
<a class="btn" href="benchmarks.html">Benchmarks</a>
<a class="btn" href="https://github.com/cgpan/pytlverse">Code on GitHub</a>
</div>
</div>

<div class="stats">
<div class="stat"><span class="big">18.5×</span><span class="what">faster than R tlverse</span><span class="vs">An optimal treatment rule for 30,000 students: 26.7 s in pytlverse, 495 s in R.</span></div>
<div class="stat"><span class="big">17×</span><span class="what">less memory</span><span class="vs">0.94 GB of RAM for an analysis that takes 15.6 GB in R.</span></div>
<div class="stat"><span class="big">6 s</span><span class="what">per refit in a simulation study</span><span class="vs">R needs 210 s for each fit of the same pipeline.</span></div>
<div class="stat"><span class="big">0.03</span><span class="what">standard errors from R's estimate</span><span class="vs">R itself moves 0.25 standard errors between two seeds.</span></div>
</div>
<p class="stats-note">Single-stage treatment-rule analysis of chapter 5 on one 20-core workstation, 26 workers for each tool. <a href="benchmarks.html">All results and the protocol</a>.</p>

## Same estimators, a different engine

pytlverse keeps the names, arguments and estimators of the R packages. If you have written
`Lrnr_xgboost$new(nrounds = 50)` in R, you write `Lrnr_xgboost(nrounds=50)` in Python. In the default `parity`
profile, every deterministic step uses R's arithmetic and matches R to round-off. The speed comes from how the
pipeline runs around the model fits:

<div class="levers" markdown="1">
<div class="lever" markdown="1">
### Remove the serial work

R's main session computes for more than half of the run, and more workers cannot shorten that part. pytlverse turns
every costly step into parallel jobs; its calling thread works for 0.6 s of an 18 s pipeline.
</div>
<div class="lever" markdown="1">
### Compute everything once

One booster serves the 50-, 100- and 500-round xgboost learners, and each prediction is made once and kept. R
recomputes predictions and rules every time it needs them.
</div>
<div class="lever" markdown="1">
### Make every job cheap

Threads share one copy of the data, and the heavy loops run without Python's global lock. A job costs 1.5 times its
bare fit, against 4.0 to 4.6 times in R.
</div>
<div class="lever" markdown="1">
### Schedule for the longest job

Each step is one flat list of jobs, longest first, so no worker waits. With 8 workers, pytlverse fits the super
learners 3.9 times faster than R does with 26.
</div>
</div>

Memory follows from the same design: the default profile runs in one process, so the data exist once. [Chapter
8](internals.html) explains each decision.

## A first analysis

The effect of taking Algebra 2 instead of Basic Math in grade 9 on math grades, estimated by TMLE with two super
learners on 10,000 students. [Chapter 4](ate.html) walks through it and runs the same analysis in R.

```python {run}
import pandas as pd
from pytlverse import origami
from pytlverse.rcompat.io import read_csv_r
from pytlverse.sl3 import (Lrnr_glm_fast, Lrnr_glmnet, Lrnr_mean, Lrnr_nnls, Lrnr_ranger, Lrnr_sl, Lrnr_solnp,
                           Lrnr_xgboost)
from pytlverse.sl3.losses import loss_loglik_multinomial
from pytlverse.sl3.metalearners import metalearner_linear_multinomial
from pytlverse.tmle3 import tmle3, tmle_ATE

df = read_csv_r("examples/data/synthetic_odtr_n10000.csv")
df["course_g9"] = pd.Categorical(df["course_g9"].astype(str), categories=["1", "2", "3", "4"])
node_list = {"W": ["pre_hs_math", "student_ses", "student_male", "math_identity_g9"],
             "A": "course_g9", "Y": "math_gpa_g9"}

xgb = [Lrnr_xgboost(nrounds=k) for k in (50, 100, 500)]
learner_list = {
    "Y": Lrnr_sl(xgb + [Lrnr_mean(), Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)], metalearner=Lrnr_nnls()),
    "A": Lrnr_sl(xgb + [Lrnr_glmnet(), Lrnr_ranger(mtry=2, min_node_size=5, num_trees=100, classification=True)],
                 metalearner=Lrnr_solnp(eval_function=loss_loglik_multinomial,
                                        learner_function=metalearner_linear_multinomial)),
}
folds = origami.make_folds(len(df), V=10, seed=20260105, rng="R")

fit = tmle3(tmle_ATE(treatment_level="4", control_level="1"), df, node_list, learner_list, folds=folds)
print(fit.summary[["param", "init_est", "tmle_est", "se", "lower", "upper"]])
```

R tlverse needs 89.5 s and 13.7 GB of RAM for the same analysis, with 26 workers.

## In this guide

<ul class="cards">
<li><a href="install.html"><span class="ct">1 Install and set up</span><span class="cd">Install pytlverse, choose a profile and the number of workers, and translate R code.</span></a></li>
<li><a href="data.html"><span class="ct">2 The example data</span><span class="cd">10,000 simulated students and their math courses in grades 9 to 12.</span></a></li>
<li><a href="sl3.html"><span class="ct">3 Super learning with sl3</span><span class="cd">Build, fit and inspect super learners for continuous and categorical outcomes.</span></a></li>
<li><a href="ate.html"><span class="ct">4 Average treatment effects</span><span class="cd">tmle3 in Python, several parameters from one fit, and the comparison with R.</span></a></li>
<li><a href="otr.html"><span class="ct">5 Optimal treatment rules</span><span class="cd">Personalized course rules with tmle3mopttx, feasibility constraints and value estimates.</span></a></li>
<li><a href="multistage.html"><span class="ct">6 Multi-stage treatment rules</span><span class="cd">A four-year course sequence learned by backward induction.</span></a></li>
<li><a href="benchmarks.html"><span class="ct">7 Benchmarks</span><span class="cd">Time and memory against R, per step and at larger samples, and how we measured.</span></a></li>
<li><a href="internals.html"><span class="ct">8 Why it is fast</span><span class="cd">The four design decisions behind the speed, in plain language.</span></a></li>
</ul>

The appendix has the [references](references.html) and the full [technical report](report.html) on the design.

## Citation

If you use pytlverse, please cite:

> Pan, C., Li, Y., Harris, T., & Suk, Y. (2026). *Estimating Optimal Dynamic Treatment Regimes for Personalized
> Education: A Tutorial and Applications with Machine Learning*. arXiv:2610.10843.
> [https://doi.org/10.48550/arXiv.2610.10843](https://doi.org/10.48550/arXiv.2610.10843)

pytlverse is a port of the tlverse R packages, and their authors deserve credit too: the
[references](references.html) list them, with a BibTeX entry for the paper.
