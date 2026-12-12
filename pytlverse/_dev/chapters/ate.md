---
title: Average treatment effects
description: Estimate the effect of taking Algebra 2 instead of Basic Math in grade 9 with tmle3 in Python, and compare the estimate, run time and memory with R tlverse.
lede: How much higher would grade-9 math grades be if every student took Algebra 2 instead of Basic Math? This chapter answers the question with tmle3, then runs the same analysis in R and compares the two.
---

::: objectives Learning objectives
1. Write the node list and the learner list of a TMLE analysis.
2. Estimate an average treatment effect with `tmle3` and read its output.
3. Estimate several counterfactual means and contrasts from one set of super learner fits.
4. Compare the estimate, the run time and the memory use with R tlverse.
:::

## The question

Write Y(a) for a student's grade-9 math GPA had they taken course a. The average treatment effect (ATE) of Algebra 2
(course 4) against Basic Math (course 1) is E[Y(4)] − E[Y(1)]: the mean GPA if every student took Algebra 2, minus
the mean GPA if every student took Basic Math.

The quick answer compares the students who took each course:

```python {run}
import pandas as pd
from pytlverse import origami
from pytlverse.rcompat.io import read_csv_r

df = read_csv_r("examples/data/synthetic_odtr_n10000.csv")
df["course_g9"] = pd.Categorical(df["course_g9"].astype(str), categories=["1", "2", "3", "4"])

means = df.groupby("course_g9", observed=True)["math_gpa_g9"].mean()
print(means.round(3))
print("course 4 minus course 1:", round(means["4"] - means["1"], 3))
```

A gap of 1.6 GPA points is not the effect of the course. [Chapter 2](data.html) showed that students who took
Algebra 2 started high school with much stronger math than students who took Basic Math, and they would have earned
higher grades in either course. To estimate the causal contrast we need two regressions:

- the outcome regression Q(a, W) = E[Y | A = a, W], the expected GPA of a student with background W in course a;
- the propensity score g(a | W) = P(A = a | W), the probability that such a student takes course a.

TMLE fits both with super learners, computes a first estimate from Q, and then corrects it in the direction that
the propensity score points to. The estimate is consistent if either regression is estimated well, and its
confidence interval comes from the efficient influence curve.

## Node list and learner list

tmle3 describes the data with a node list: `W` for the baseline covariates, `A` for the treatment and `Y` for the
outcome. The learner list names a super learner for each part of the likelihood that needs one: `"Y"` fits Q and
`"A"` fits g. We use the two libraries of [chapter 3](sl3.html):

```python {run}
from pytlverse.sl3 import (Lrnr_glm_fast, Lrnr_glmnet, Lrnr_mean, Lrnr_nnls, Lrnr_ranger, Lrnr_sl, Lrnr_solnp,
                           Lrnr_xgboost)
from pytlverse.sl3.losses import loss_loglik_multinomial
from pytlverse.sl3.metalearners import metalearner_linear_multinomial

W = ["pre_hs_math", "student_ses", "student_male", "math_identity_g9"]
node_list = {"W": W, "A": "course_g9", "Y": "math_gpa_g9"}
folds = origami.make_folds(len(df), V=10, seed=20260105, rng="R")

xgb = [Lrnr_xgboost(nrounds=k) for k in (50, 100, 500)]
learner_list = {
    "Y": Lrnr_sl(xgb + [Lrnr_mean(), Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)], metalearner=Lrnr_nnls()),
    "A": Lrnr_sl(xgb + [Lrnr_glmnet(), Lrnr_ranger(mtry=2, min_node_size=5, num_trees=100, classification=True)],
                 metalearner=Lrnr_solnp(eval_function=loss_loglik_multinomial,
                                        learner_function=metalearner_linear_multinomial)),
}
```

## Fit

A spec says which parameter to estimate. `tmle_ATE` takes the treatment level and the control level, and `tmle3`
runs the whole analysis:

```python {run}
from pytlverse.tmle3 import tmle3, tmle_ATE

ate_spec = tmle_ATE(treatment_level="4", control_level="1")
fit = tmle3(ate_spec, df, node_list, learner_list, folds=folds)
fit.print()
```

The summary has one row per parameter:

| column | meaning |
|---|---|
| `init_est` | the plug-in estimate from the initial fit of Q: the mean over students of Q(4, W) − Q(1, W) |
| `tmle_est` | the estimate after the targeting step |
| `se` | the standard error, from the efficient influence curve |
| `lower`, `upper` | the 95% confidence interval |
| `*_transformed` | the same on the scale of a transformed parameter (they differ for ratios such as a relative risk) |

The estimated effect of Algebra 2 against Basic Math is 0.16 GPA points (95% CI 0.12 to 0.20), a tenth of the
naive gap. The targeting step moved the estimate from 0.100 to 0.159, three standard errors. Basic Math is rare
(795 of 10,000 students), and the students who took it differ from everyone else, so Q(1, W) is mostly an
extrapolation for the other 92%. The super learner fits Q to predict well overall; it does not aim at this
contrast. The targeting step uses the propensity score to remove the bias of the plug-in estimate for this
parameter, which is exactly the job TMLE adds on top of the super learner.

`fit.steps`, `fit.estimates` (with each influence curve) and `fit.likelihood` give the parts of the fit. The outcome
super learner inside it is the familiar sl3 object:

```python {run}
q_fit = fit.likelihood.initial_likelihood.factor_list["Y"].learner
print(q_fit.coefficients.round(4))
```

## Several parameters from one fit

`tmle3()` hides five steps: make the task, fit the initial likelihood, set up the updater and the targeted
likelihood, define the parameters, and target them. Calling the steps yourself lets you estimate several
parameters together. The super learner fits do not depend on the parameter, so we reuse the task and the initial
likelihood of the fit above, as the tlverse handbook does.

`tmle_TSM_all` defines the treatment-specific mean E[Y(a)] of every course, and `Param_delta` builds contrasts
from them. Here each course is compared with Basic Math:

```python {run}
from pytlverse.tmle3 import Param_delta, Targeted_Likelihood, define_param, delta_param_ATE, fit_tmle3, tmle_TSM_all

tmle_task = fit.tmle_task
initial_likelihood = fit.likelihood.initial_likelihood
targeted_likelihood = Targeted_Likelihood(initial_likelihood)

tsm_params = tmle_TSM_all().make_params(tmle_task, targeted_likelihood)  # E[Y(1)], ..., E[Y(4)]
ate_params = [define_param(Param_delta, targeted_likelihood, delta_param_ATE, [tsm_params[0], tsm_params[k]])
              for k in (1, 2, 3)]                                         # courses 2, 3, 4 against course 1
fit_all = fit_tmle3(tmle_task, targeted_likelihood, tsm_params + ate_params, targeted_likelihood.updater)
cols = ["param", "init_est", "tmle_est", "se", "lower", "upper"]
print(fit_all.summary[cols].round(4).to_string(index=False))
```

The seven parameters are targeted together. The update fluctuates the outcome predictions along the four means at
once, and every contrast is the difference of two targeted means, so the numbers in the table are consistent with
each other. If every student took Geometry, the mean GPA would be 2.29, the highest of the four courses.

The contrast of Algebra 2 with Basic Math is 0.170 here and 0.159 in the single-parameter fit. Both are valid TMLEs
of the same effect: each solves the efficient influence curve equation of the contrast, with a different
fluctuation model, and with a rare course in the contrast that choice matters more than usual. The two estimates
are 0.6 standard errors apart. R gives the same seven estimates as pytlverse to four decimals, including the 0.170.

## The same analysis in R

The R code differs mostly in syntax. One difference matters for a comparison: R's `tmle3()` cannot pass folds on to
the task, so the R version builds the task with `point_tx_task(..., folds = folds)` and runs the steps one by one.
With the same seed for the folds, R and pytlverse use identical folds.

:::: tabs
```python {tab="Python"}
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
folds = origami.make_folds(len(df), V=10, seed=20260105, rng="R")

xgb = [Lrnr_xgboost(nrounds=k) for k in (50, 100, 500)]
learner_list = {
    "Y": Lrnr_sl(xgb + [Lrnr_mean(), Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)], metalearner=Lrnr_nnls()),
    "A": Lrnr_sl(xgb + [Lrnr_glmnet(), Lrnr_ranger(mtry=2, min_node_size=5, num_trees=100, classification=True)],
                 metalearner=Lrnr_solnp(eval_function=loss_loglik_multinomial,
                                        learner_function=metalearner_linear_multinomial)),
}
node_list = {"W": ["pre_hs_math", "student_ses", "student_male", "math_identity_g9"],
             "A": "course_g9", "Y": "math_gpa_g9"}

fit = tmle3(tmle_ATE(treatment_level="4", control_level="1"), df, node_list, learner_list, folds=folds)
print(fit.summary)
```
```r {tab="R"}
library(data.table); library(origami); library(sl3); library(tmle3); library(future)
plan(multisession, workers = 26)

df <- read.csv("examples/data/synthetic_odtr_n10000.csv")
df$course_g9 <- factor(df$course_g9, levels = as.character(1:4))
set.seed(20260105)
folds <- make_folds(n = nrow(df), fold_fun = folds_vfold, V = 10)

xgb <- lapply(c(50, 100, 500), function(k) Lrnr_xgboost$new(nrounds = k))
Q_learner <- Lrnr_sl$new(learners = c(xgb, list(Lrnr_mean$new(), Lrnr_glm_fast$new(), Lrnr_glmnet$new(alpha = 1))),
                         metalearner = Lrnr_nnls$new())
g_learner <- Lrnr_sl$new(
  learners = c(xgb, list(Lrnr_glmnet$new(),
                         Lrnr_ranger$new(mtry = 2, min.node.size = 5, num.trees = 100, classification = TRUE))),
  metalearner = make_learner(Lrnr_solnp, eval_function = loss_loglik_multinomial,
                             learner_function = metalearner_linear_multinomial))
learner_list <- list(Y = Q_learner, A = g_learner)
node_list <- list(W = c("pre_hs_math", "student_ses", "student_male", "math_identity_g9"),
                  A = "course_g9", Y = "math_gpa_g9")

ate_spec <- tmle_ATE(treatment_level = "4", control_level = "1")
set.seed(1)
tmle_task <- point_tx_task(df, node_list, folds = folds)   # tmle3() would draw its own folds
initial_likelihood <- ate_spec$make_initial_likelihood(tmle_task, learner_list)
updater <- ate_spec$make_updater()
targeted_likelihood <- ate_spec$make_targeted_likelihood(initial_likelihood, updater)
tmle_params <- ate_spec$make_params(tmle_task, targeted_likelihood)
updater$tmle_params <- tmle_params
fit <- fit_tmle3(tmle_task, targeted_likelihood, tmle_params, updater)
print(fit$summary)
```
::::

## Do the two tools agree?

We ran the analysis twice in R (seeds 1 and 2), twice with the `parity` profile (seeds 0 and 1) and once with
`fast`, on the same machine and the same folds:

| run | `init_est` | `tmle_est` | `se` | 95% CI |
|---|---|---|---|---|
| R tlverse, seed 1 | 0.100325 | 0.158549 | 0.019691 | 0.1200 to 0.1971 |
| R tlverse, seed 2 | 0.100325 | 0.158454 | 0.019683 | 0.1199 to 0.1970 |
| pytlverse parity, seed 0 | 0.100325 | 0.158586 | 0.019681 | 0.1200 to 0.1972 |
| pytlverse parity, seed 1 | 0.100325 | 0.158550 | 0.019686 | 0.1200 to 0.1971 |
| pytlverse fast, seed 0 | 0.154583 | 0.164027 | 0.019769 | 0.1253 to 0.2028 |

The initial estimates of R and `parity` agree to 15 significant digits. The outcome super learner has no random
parts, so both tools fit the same models and choose the same weights: 0.6431 for the 50-round booster and 0.3569
for the linear model, as printed above. The propensity-score library includes ranger, whose random streams in R
cannot be reproduced, so the targeted estimates differ in the fifth decimal. pytlverse (seed 0) is 0.002 standard
errors from R (seed 1), while R's own two seeds are 0.005 standard errors apart.

The `fast` profile grows its trees from histograms, which changes the outcome fits and the initial estimate. After
targeting, it lands 0.28 standard errors from `parity`, with an interval that overlaps almost completely.

## Time and memory

Every run used 26 workers on an otherwise idle workstation (Intel i7-14700F, 20 cores and 28 threads, 96 GB of RAM,
Windows 11). The wall time covers the whole script, from loading the packages to the printed estimate, and memory
is the largest total working set of all R or Python processes, sampled every second. We repeated each Python run
three times and show the median; the R runs took 89.0 and 90.0 s at n = 10,000. The 30,000-row file repeats
students of the 10,000-row file, so we use it for time and memory only.

<div class="pt-chart" data-chart="ate"></div>

At 10,000 students pytlverse runs the analysis 5.7 times faster than R, and the `parity` profile peaks at 0.77 GB of
RAM against R's 13.7 GB. The time splits as follows (medians, in seconds):

| step | R tlverse | pytlverse parity | pytlverse fast |
|---|---|---|---|
| fit the super learners for Q and g | 76.0 | 12.5 | 12.8 |
| targeting step (`fit_tmle3`) | 9.67 | 0.32 | 0.50 |
| data to estimate | 86.0 | 13.4 | 13.9 |
| whole script, with start-up | 89.5 | 15.7 | 17.0 |

Almost all of the time goes to the two super learners, mostly to growing boosted trees, and pytlverse fits them
about six times faster. The targeting step is 30 times faster, but it is a small part of the total. The
treatment-rule analysis of [chapter 5](otr.html) adds the blip regressions and a cross-validated TMLE, where R
spends most of its time on overhead, so its speed-up is larger: 10 to 18 times.

At 10,000 rows the two profiles take the same time. The `fast` profile pays off on more data: at 30,000 rows it
takes 25.6 s against 34.0 s for `parity` and 167 s for R. It also starts 26 worker processes, which is why its
memory use is close to R's. [Chapter 7](benchmarks.html) has the full results, and [chapter 8](internals.html)
explains where the time goes.

## Exercises

1. Estimate the effect of Geometry (course 3) against Algebra 1 (course 2). How does the targeting step change the
   estimate this time, and why might it change it less than for Algebra 2 against Basic Math?
2. Replace `tmle_ATE` with `tmle_TSM_all()` in the call to `tmle3` and compare the four means with the observed
   course means at the top of this chapter.
3. Fit the ATE with `set_options(seed=1)` and see how much the estimate moves.
