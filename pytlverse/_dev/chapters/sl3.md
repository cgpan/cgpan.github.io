---
title: Super learning with sl3
description: Build, fit and inspect super learners with pytlverse.sl3, the Python port of the sl3 R package.
lede: A super learner combines a library of prediction algorithms by cross-validation. pytlverse.sl3 is a port of R's sl3 with the same learner names, and it fits every learner on every fold in parallel.
---

::: objectives Learning objectives
1. Define an `sl3_Task` with covariates, an outcome and cross-validation folds.
2. Build a library of learners and combine them with `Lrnr_sl`.
3. Read the super learner's weights and each learner's cross-validated risk.
4. Fit a super learner for a categorical outcome, as tmle3 does for a propensity score.
:::

## Why a super learner

Every estimator in this guide needs two regressions: the outcome given treatment and covariates, and the treatment
given covariates. We rarely know which algorithm suits a data set best, and guessing wrong biases the causal
estimate. A super learner removes the guess. It fits every candidate algorithm on nine of the ten folds, predicts the
tenth, and repeats this for each fold. A metalearner then finds the weighted combination of candidates whose
held-out predictions have the smallest loss. In large samples, the result performs as well as the best weighted
combination of the library (van der Laan, Polley and Hubbard, 2007).

## Set up the task

A task bundles the data with the roles of the columns: covariates, outcome and folds. Here the outcome is grade-9
math GPA, and the covariates are the four background variables plus the grade-9 course, which is the outcome
regression tmle3 fits in chapter 4.

```python {run}
import pandas as pd
from pytlverse import origami
from pytlverse.rcompat.io import read_csv_r
from pytlverse.sl3 import sl3_Task

df = read_csv_r("examples/data/synthetic_odtr_n10000.csv")
df["course_g9"] = pd.Categorical(df["course_g9"].astype(str), categories=["1", "2", "3", "4"])
W = ["pre_hs_math", "student_ses", "student_male", "math_identity_g9"]
folds = origami.make_folds(len(df), V=10, seed=20260105, rng="R")

task = sl3_Task(df, covariates=W + ["course_g9"], outcome="math_gpa_g9", folds=folds)
print(task)
```

## Build a library

The library mixes simple and flexible learners: the sample mean, a main-terms linear model, the lasso, and gradient
boosting with 50, 100 and 500 rounds. Non-negative least squares (NNLS) combines them.

```python {run}
from pytlverse.sl3 import Lrnr_glm_fast, Lrnr_glmnet, Lrnr_mean, Lrnr_nnls, Lrnr_sl, Lrnr_xgboost

xgb = [Lrnr_xgboost(nrounds=k) for k in (50, 100, 500)]
library = xgb + [Lrnr_mean(), Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)]
sl = Lrnr_sl(learners=library, metalearner=Lrnr_nnls())
```

The same code in R differs only in syntax:

```r
xgb <- lapply(c(50, 100, 500), function(k) Lrnr_xgboost$new(nrounds = k))
library <- c(xgb, list(Lrnr_mean$new(), Lrnr_glm_fast$new(), Lrnr_glmnet$new(alpha = 1)))
sl <- Lrnr_sl$new(learners = library, metalearner = Lrnr_nnls$new())
```

## Fit and inspect

`train` returns a fitted copy and leaves the learner itself untouched, so one learner object can be trained on many
tasks.

```python {run}
sl_fit = sl.train(task)
print(sl_fit.coefficients.round(4))
```

These are the metalearner's weights, and NNLS sets four of the six to zero. The prediction is about 62% the
50-round booster and 38% the linear model.

`cv_risk` shows why. It reports how well each learner predicted the folds it did not see, next to its weight:

```python {run}
from pytlverse.sl3.losses import loss_squared_error

risk = sl_fit.cv_risk(loss_squared_error)
print(risk.round(4).to_string(index=False))
```

`MSE` is the cross-validated mean squared error and `se` its standard error; the `fold_` columns show how much the
error varies from fold to fold. The sample mean sets the baseline at 0.52, the variance of the outcome. The 50-round
booster has the smallest error, and more rounds make it worse: at 500 rounds the booster fits noise. The linear model
and the lasso are practically tied, so once the linear model is in, the lasso adds nothing. With
`get_sl_revere_risk=True`, `cv_risk` adds a row for the super learner itself.

Predictions come from `predict`, here for the first five students:

```python {run}
pred = sl_fit.predict(task)
print("predicted:", pred[:5].round(3))
print("observed: ", df["math_gpa_g9"].to_numpy()[:5].round(3))
```

## A categorical outcome

A propensity score is a regression with the treatment as the outcome. With four courses, the super learner predicts
a probability for each course, and its metalearner has to combine probability vectors. The tlverse uses `Lrnr_solnp`
with a multinomial log-likelihood loss for that, and so does pytlverse:

```python {run}
from pytlverse.sl3 import Lrnr_ranger, Lrnr_solnp, unpack_predictions
from pytlverse.sl3.losses import loss_loglik_multinomial
from pytlverse.sl3.metalearners import metalearner_linear_multinomial

task_g = sl3_Task(df, covariates=W, outcome="course_g9", folds=folds)
g_sl = Lrnr_sl(
    learners=xgb + [Lrnr_glmnet(), Lrnr_ranger(mtry=2, min_node_size=5, num_trees=100, classification=True)],
    metalearner=Lrnr_solnp(eval_function=loss_loglik_multinomial,
                           learner_function=metalearner_linear_multinomial),
)
g_fit = g_sl.train(task_g)
probs = unpack_predictions(g_fit.predict(task_g))
print(probs.head().round(3))
```

Each row sums to one: the estimated probability that this student takes each grade-9 course. This is the `g_learner`
of chapters 4 and 5.

## What runs in parallel

The library above has six learners. With ten folds, sl3 fits each learner on each of the ten training sets and once
more on the full data: 66 fits before the metalearner. R hands these fits to `future` workers, while the main R
process builds the task graph, collects the predictions and fits the metalearner.

pytlverse does less work. The three boosting learners differ only in their number of rounds, and the first 50 trees
of a 500-round booster are exactly the 50-round model, so pytlverse trains one 500-round booster per training set
and reads all three members from it. The remaining 44 fits go to the worker pool as one list, longest first, so no
worker sits idle while a long fit runs at the end. In the `parity` profile the workers are threads of one process,
and they all read the same copy of the data. The time next to each output above is the wall time of that code on
our workstation; [chapter 8](internals.html) explains the design in more detail.

## Exercises

1. Add `Lrnr_ranger(num_trees=200)` to the outcome library. Does it get any weight? Does the cross-validated risk of
   the super learner change?
2. Refit `sl` inside `with options_context(profile="fast"):` and compare the weights and the run time.
3. Replace `Lrnr_nnls()` with `Lrnr_solnp()` (the default metalearner for continuous outcomes in sl3) and compare.
