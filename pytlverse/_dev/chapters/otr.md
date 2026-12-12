---
title: Optimal treatment rules
description: Learn a personalized grade-9 course rule with tmle3mopttx in Python, add feasibility constraints, estimate the value of each rule, and compare with R.
lede: Chapter 4 asked what would happen if every student took the same course. A treatment rule can give each student a different course. This chapter learns the rule that maximizes grade-9 math GPA, restricts it to courses a student can realistically take, and estimates how much each rule would raise grades.
---

::: objectives Learning objectives
1. Define a treatment rule, its value and the blip function.
2. Learn the optimal rule with `fit_odtr_stage`, the Python port of tmle3mopttx.
3. Restrict the rule to feasible courses with propensity trimming and knock-outs.
4. Estimate the value of each rule and compare the results with R.
:::

## Rules, values and blips

A treatment rule d maps what we know about a student before grade 9, the covariates V, to a course. The value of the
rule, E[Y(d)], is the mean grade-9 GPA if every student took the course the rule assigns. The optimal rule picks
for each student the course with the highest expected outcome given V, and no rule has a higher value.

tmle3mopttx learns the optimal rule through blips. With `type="blip1"` the first course is
the reference, and the blip of course a is the expected gain of course a over Basic Math for students with
covariates V, E[Y(a) − Y(1) | V]. tmle3mopttx computes a doubly robust pseudo-outcome for each student and course,
regresses it on V with a super learner, cross-fitted over the folds, and recommends the course with the largest
blip. The analysis needs three super learners: Q and g as in [chapter 4](ate.html), and the blip learner `"B"`.

## Fit one stage

We follow the single-stage analysis of Pan et al. (2026), with the four background variables as V:

```python {run}
import numpy as np
import pandas as pd
from pytlverse import origami
from pytlverse.rcompat.io import read_csv_r
from pytlverse.sl3 import (Lrnr_glm_fast, Lrnr_glmnet, Lrnr_mean, Lrnr_nnls, Lrnr_ranger, Lrnr_sl, Lrnr_solnp,
                           Lrnr_xgboost)
from pytlverse.sl3.losses import loss_loglik_multinomial
from pytlverse.sl3.metalearners import metalearner_linear_multinomial
from pytlverse.tmle3mopttx import create_mv_learners

df = read_csv_r("examples/data/synthetic_odtr_n10000.csv")
df["course_g9"] = pd.Categorical(df["course_g9"].astype(str), categories=["1", "2", "3", "4"])
W = ["pre_hs_math", "student_ses", "student_male", "math_identity_g9"]
node_list = {"W": W, "A": "course_g9", "Y": "math_gpa_g9"}
folds = origami.make_folds(len(df), V=10, seed=20260105, rng="R")

xgb = [Lrnr_xgboost(nrounds=k) for k in (50, 100, 500)]
learners = {
    "Y": Lrnr_sl(xgb + [Lrnr_mean(), Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)], metalearner=Lrnr_nnls()),
    "A": Lrnr_sl(xgb + [Lrnr_glmnet(), Lrnr_ranger(mtry=2, min_node_size=5, num_trees=100, classification=True)],
                 metalearner=Lrnr_solnp(eval_function=loss_loglik_multinomial,
                                        learner_function=metalearner_linear_multinomial)),
    "B": create_mv_learners(xgb + [Lrnr_glm_fast()]),
}
```

`create_mv_learners` turns the list into a multivariate learner that fits one blip regression per course. The fit
itself is one call:

```python {run}
from pytlverse.odtr import fit_odtr_stage

stage = fit_odtr_stage(df, node_list, V=W, learners=learners, folds=folds, type="blip1", maximize=True)
print(stage.summary[["tmle_est", "se", "lower", "upper"]].round(4))
print("seconds per step:", {k: round(v, 3) for k, v in stage.timings.items()})
```

`fit_odtr_stage` runs the steps of the R workflow in order: `tmle3_mopttx_blip_revere`, the task, the initial
likelihood, the blip fits, the cross-validated TMLE (`fit_tmle3`) and `extract_tmle_components`, the helper of Pan
et al. (2026) that collects everything the rules need. The summary is the CV-TMLE of the value of the learned rule.
The observed mean GPA is 2.20, so following the rule would raise grade-9 GPA by about 0.14 points.

## The unconstrained rule

`stage.components` holds one row per student. `blip_df` has the cross-fitted blips, one column per course (the
reference course has a blip of 0), and the rule takes the course with the largest one:

```python {run}
from pytlverse.odtr import rule_counts, which_max_rows

comp = stage.components
print(comp["blip_df"].head().round(3))

levels = ["1", "2", "3", "4"]
rule_unc = which_max_rows(comp["blip_df"])  # 0-based codes: code 0 is course "1"
print(rule_counts(rule_unc, level_labels=levels))
```

The rule sends most students to Geometry and about 250 to Basic Math. A school might not accept that: a student
with weak preparation may not be allowed into Algebra 2, and a student with strong preparation would rarely be
placed in Basic Math. A course that almost nobody like the student takes is also a problem for estimation, since
the data say little about it.

## A feasible rule

The feasible rule removes, for each student, the courses that are not realistic, and then picks the best of the
rest. Each helper sets the removed cells of the blip matrix to `-inf` and returns a copy:

| step | helper | R equivalent |
|---|---|---|
| positivity: drop courses with a propensity score below a cut-off | `trim_by_ps(blip, ps, cutoff)` | `blip[ps < cutoff] <- -Inf` |
| drop courses for a group of students | `knockout(blip, rows, levels=[...])` | `blip[rows, c(3L, 4L)] <- -Inf` |
| a student with no course left keeps the unconstrained choice | `fallback_all_infeasible(feas, blip)` | restore the row |
| the rule | `which_max_rows(feas)` | `apply(feas, 1, which.max)`, minus 1 |

```python {run}
from pytlverse.odtr import fallback_all_infeasible, knockout, trim_by_ps

blip = comp["blip_df"]
feas = trim_by_ps(blip, comp["ps_noCV_df"], 0.03)                   # propensity score below 0.03
feas = knockout(feas, df["pre_hs_math"] < -1.5, levels=["3", "4"])  # weak preparation: no Geometry or Algebra 2
feas = knockout(feas, df["pre_hs_math"] > 1.5, levels=["1", "2"])   # strong preparation: no Basic Math or Algebra 1
feas, fell_back = fallback_all_infeasible(feas, blip)
rule_feas = which_max_rows(feas)

print(pd.DataFrame({"unconstrained": rule_counts(rule_unc, level_labels=levels),
                    "feasible": rule_counts(rule_feas, level_labels=levels)}).T)
print(f"fallback: {fell_back.sum()} students; recommendation changed: {(rule_unc != rule_feas).sum()} students")
```

The constraints change the recommendation for 1,096 students. Algebra 1 gains about 700 of them, and the other
three courses all lose some. No student lost every course, so the fallback was not needed. Any function
`f(blip, ctx) -> blip` can serve as a constraint, so a school's own rules fit the same pattern.

## The value of each rule

`Optimizer` is the one-step TMLE of the value of a given rule from the code of Pan et al. (2026). It updates the
initial outcome predictions along the rule and returns the estimate `psi_hat`, its standard error `se` and the
influence curve `IC`:

```python {run}
from pytlverse.odtr import Optimizer, as_codes, wald_ci_196

A = as_codes(df["course_g9"])  # the observed course as 0-based codes
y = df["math_gpa_g9"].to_numpy(dtype=float)
rows = np.arange(len(df))


def value_of(rule):
    fit = Optimizer(treat_obs=A, y_obs=y, y_pre=comp["QAW"], y_global_min=y.min(), y_global_max=y.max(),
                    propensity_matrix=comp["ps_df"].to_numpy(), OTR_pre=rule,
                    values_est_init=comp["cf_df"].to_numpy()[rows, rule], verbose=False).update()
    lo, hi = wald_ci_196(fit["psi_hat"], fit["se"])
    return {"psi": fit["psi_hat"], "se": fit["se"], "ci_lower": lo, "ci_upper": hi}


estimates = pd.DataFrame({"unconstrained": value_of(rule_unc), "feasible": value_of(rule_feas)}).T
print(estimates.round(4))
print("observed mean GPA:", round(y.mean(), 4))
```

The unconstrained rule is worth 0.14 GPA points over the observed mean, and the constraints cost about 0.02 points
of that. Its `Optimizer` estimate equals the CV-TMLE that `fit_odtr_stage` printed. In chapter 4 the best single
course for everyone, Geometry, had a mean of 2.29, so personalizing the course adds about 0.05 points on top of the
best one-size-fits-all policy.

## The same analysis in R

The R script of Pan et al. (2026) runs the same steps. `extract_tmle_components()` and `Optimizer` are functions
from that script; pytlverse ships Python versions of both in `pytlverse.odtr`.

:::: tabs
```python {tab="Python"}
stage = fit_odtr_stage(df, node_list, V=W, learners=learners, folds=folds, type="blip1", maximize=True)
comp = stage.components
rule_unc = which_max_rows(comp["blip_df"])

feas = trim_by_ps(comp["blip_df"], comp["ps_noCV_df"], 0.03)
feas = knockout(feas, df["pre_hs_math"] < -1.5, levels=["3", "4"])
feas = knockout(feas, df["pre_hs_math"] > 1.5, levels=["1", "2"])
feas, fell_back = fallback_all_infeasible(feas, comp["blip_df"])
rule_feas = which_max_rows(feas)
```
```r {tab="R"}
learner_list <- list(Y = Q_learner, A = g_learner,
                     B = create_mv_learners(learners = list(lrn_xgboost_50, lrn_xgboost_100, lrn_xgboost_500,
                                                            Lrnr_glm_fast$new())))
tmle_spec <- tmle3_mopttx_blip_revere(V = W, type = "blip1", learners = learner_list, maximize = TRUE,
                                      complex = TRUE, realistic = FALSE, resource = 1, interpret = FALSE)
tmle_task <- tmle_spec$make_tmle_task(data = df, node_list = node_list, folds = folds)
initial_likelihood <- tmle_spec$make_initial_likelihood(tmle_task, learner_list = learner_list)
updater <- tmle_spec$make_updater()
targeted_likelihood <- tmle_spec$make_targeted_likelihood(initial_likelihood, updater)
tmle_params <- tmle_spec$make_params(tmle_task, likelihood = targeted_likelihood)
updater$tmle_params <- tmle_params
fit <- fit_tmle3(tmle_task, targeted_likelihood, tmle_params, updater)
comp <- extract_tmle_components(node_list = node_list, tmle_fit = fit, tmle_spec = tmle_spec,
                                tmle_task = tmle_task, original_data = df)

OTR_uncon <- apply(comp$blip_df, 1, which.max)
blip_feas <- comp$blip_df
blip_feas[comp$ps_noCV_df < 0.03] <- -Inf
blip_feas[df$pre_hs_math < -1.5, c(3L, 4L)] <- -Inf
blip_feas[df$pre_hs_math >  1.5, c(1L, 2L)] <- -Inf
all_inf <- apply(blip_feas, 1, function(x) all(is.infinite(x)))
blip_feas[all_inf, ] <- comp$blip_df[all_inf, ]
OTR_con <- apply(blip_feas, 1, which.max)
```
::::

The R scripts wrap the fit in a loop that retries with the next seed when it fails. R breaks near-ties between
courses at random every time it evaluates the rule, which can stop a fit with "cached likelihood value is out of
sync". pytlverse takes the first maximum and computes the rule once per fit, so it needs no retry loop.

## Do the two tools agree?

Value estimates at n = 10,000, with standard errors in brackets:

| | unconstrained rule | feasible rule |
|---|---|---|
| R tlverse | 2.340669 (0.011487) | 2.319454 (0.010849) |
| pytlverse parity | 2.340352 (0.011523) | 2.319608 (0.010859) |
| pytlverse fast | 2.336066 (0.011653) | 2.319390 (0.011070) |

pytlverse differs from R by −0.03 standard errors for the unconstrained rule and +0.01 for the feasible rule. R
itself, run again with another seed, moves by −0.25 and −0.18 standard errors. The recommended course is the same
as R's for 98.3% of students (unconstrained) and 98.9% (feasible); two R runs with different seeds agree for 97.9%
and 98.7%. The remaining differences come from ranger and the inner folds of `cv.glmnet`, which draw from other
random streams than R. Every deterministic part matches R to round-off: in the package's test suite, the outcome
predictions agree to 1.4e-14, the blips to 8.6e-10 and the CV-TMLE to 5e-12.

How many students each rule sends to each course:

| rule | tool | Basic Math | Algebra 1 | Geometry | Algebra 2 |
|---|---|---|---|---|---|
| unconstrained | R tlverse | 254 | 1,149 | 6,834 | 1,763 |
| unconstrained | pytlverse parity | 249 | 1,152 | 6,832 | 1,767 |
| unconstrained | pytlverse fast | 278 | 1,084 | 6,813 | 1,825 |
| feasible | R tlverse | 47 | 1,864 | 6,673 | 1,416 |
| feasible | pytlverse parity | 50 | 1,859 | 6,669 | 1,422 |
| feasible | pytlverse fast | 49 | 1,833 | 6,674 | 1,444 |

## Time and memory

The benchmark runs exactly the pipeline of this chapter, from reading the data to both value estimates, with 26
workers on the workstation described in [chapter 4](ate.html#time-and-memory).

<div class="pt-chart" data-chart="otr"></div>

At 10,000 students R needs 3.6 minutes and 15.6 GB of RAM; pytlverse needs 21.6 s and 0.94 GB with the `parity`
profile, or 18.2 s with `fast`. At 30,000 rows R needs 495 s and the `fast` profile 26.7 s, 18.5 times less. The
biggest gains are in the steps after the initial fits (medians at n = 10,000, in seconds):

| step | R tlverse | pytlverse parity | pytlverse fast |
|---|---|---|---|
| initial likelihood (Q and g) | 79.18 | 11.71 | 11.48 |
| blip fits (`make_params`) | 103.17 | 5.98 | 2.12 |
| CV-TMLE (`fit_tmle3`) | 20.28 | 0.26 | 0.31 |
| `extract_tmle_components` | 7.00 | 0.008 | 0.008 |
| data to estimates | 210.03 | 18.65 | 14.56 |

R spends 103 s on the blip regressions, where pytlverse needs 6 s for the same fits. Most of the difference is
overhead around the fits: sending tasks to workers, copying data, and work that waits for the main R process.
[Chapter 8](internals.html) shows where that time goes and how pytlverse avoids it.
