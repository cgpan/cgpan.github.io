---
title: Multi-stage treatment rules
description: Learn a four-year sequence of high-school math courses by backward induction with MultiStageODTR, under prerequisite and no-retake constraints, and estimate the value of the sequence.
lede: Students choose a math course every year, and each choice shapes the next. This chapter learns a rule for all four years of high school at once, under the prerequisites a school would enforce, and estimates the grade it leads to.
---

::: objectives Learning objectives
1. Explain backward induction with pseudo-outcomes.
2. Describe the four decision stages with `StageSpec`.
3. Add the course-sequence constraints: propensity trimming, prerequisites and no consecutive retakes.
4. Run `MultiStageODTR`, read the recommended sequences and estimate the value of the whole rule.
:::

## Four decisions, one outcome

The outcome is cumulative math GPA at the end of grade 12, and there are four decisions: the math course in each of
grades 9 to 12. The rule for a grade may use everything known before that year's course: the background variables,
the earlier courses and grades, and the current math identity.

The best course in grade 9 depends on what the student will take afterwards, so the rule is learned backwards. At
grade 12 the outcome is observed, and we learn the best grade-12 course as in [chapter 5](otr.html). At grade 11 we
replace the outcome by a pseudo-outcome: each student's predicted final GPA if they took their grade-11 course and
then followed the grade-12 rule. We learn the grade-11 rule against that, build the next pseudo-outcome, and continue
down to grade 9. Each step is one `fit_odtr_stage` fit with its own constraints. After the four rules are learned, a
sequential TMLE estimates the value of the whole sequence, the mean final GPA if every student followed it, with an
influence-curve standard error.

This is the course-sequence analysis of Pan et al. (2026), and `MultiStageODTR` runs all of it.

## Data, stages and learners

All four course columns become categorical, and one set of folds serves every stage:

```python {run}
import pandas as pd
from pytlverse import origami
from pytlverse.rcompat.io import read_csv_r

df = read_csv_r("examples/data/synthetic_odtr_n10000.csv")
for col, K in {"course_g9": 4, "course_g10": 5, "course_g11": 6, "course_g12": 7}.items():
    df[col] = pd.Categorical(df[col].astype(str), categories=[str(k) for k in range(1, K + 1)])
folds = origami.make_folds(len(df), V=10, seed=20260418, rng="R")
```

Each stage has a node list and its rule covariates V. The covariates W of a stage hold the background and the full
history up to that year. The outcome of the last stage is the real final GPA; the earlier stages name the column
that will hold their pseudo-outcome, which the driver fills in.

```python {run}
base = ["pre_hs_math", "student_ses", "student_male"]
hist9 = ["math_identity_g9", "course_g9", "math_gpa_g9"]
hist10 = ["math_identity_g10", "course_g10", "math_gpa_g10_cum"]
hist11 = ["math_identity_g11", "course_g11", "math_gpa_g11_cum"]

node_lists = {
    "G9": {"W": base + ["math_identity_g9"], "A": "course_g9", "Y": "Y1_pseudo"},
    "G10": {"W": base + hist9 + ["math_identity_g10"], "A": "course_g10", "Y": "Y2_pseudo"},
    "G11": {"W": base + hist9 + hist10 + ["math_identity_g11"], "A": "course_g11", "Y": "Y3_pseudo"},
    "G12": {"W": base + hist9 + hist10 + hist11 + ["math_identity_g12"], "A": "course_g12",
            "Y": "math_gpa_g12_cum"},
}
V = {
    "G9": ["math_identity_g9", "pre_hs_math", "student_ses"],
    "G10": ["math_identity_g10", "pre_hs_math", "math_gpa_g9", "student_ses"],
    "G11": ["math_identity_g11", "pre_hs_math", "math_gpa_g10_cum", "student_ses"],
    "G12": ["math_identity_g12", "pre_hs_math", "math_gpa_g11_cum", "student_ses"],
}
```

The learners are those of chapter 5, used at every stage. The value update needs one more super learner, for the
regressions of each stage's targeted values on the history before it:

```python {run}
from pytlverse.sl3 import (Lrnr_glm_fast, Lrnr_glmnet, Lrnr_mean, Lrnr_nnls, Lrnr_ranger, Lrnr_sl, Lrnr_solnp,
                           Lrnr_xgboost)
from pytlverse.sl3.losses import loss_loglik_multinomial
from pytlverse.sl3.metalearners import metalearner_linear_multinomial
from pytlverse.tmle3mopttx import create_mv_learners

xgb = [Lrnr_xgboost(nrounds=k) for k in (50, 100, 500)]
learners = {
    "Y": Lrnr_sl(xgb + [Lrnr_mean(), Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)], metalearner=Lrnr_nnls()),
    "A": Lrnr_sl(xgb + [Lrnr_glmnet(), Lrnr_ranger(mtry=2, min_node_size=5, num_trees=100, classification=True)],
                 metalearner=Lrnr_solnp(eval_function=loss_loglik_multinomial,
                                        learner_function=metalearner_linear_multinomial)),
    "B": create_mv_learners(xgb + [Lrnr_glm_fast()]),
}
value_learner = Lrnr_sl([xgb[1], Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)], metalearner=Lrnr_nnls())
```

## Course-sequence constraints

The feasible rule of Pan et al. (2026) combines three kinds of constraints at each grade:

| grade | propensity cut-off | prerequisites | no consecutive retakes |
|---|---|---|---|
| 9 | 0.05 | none | a course the grade-10 rule recommends is blocked |
| 10 | 0.04 | Advanced Math needs Algebra 2 in grade 9 | a course the grade-11 rule recommends is blocked |
| 11 | 0.03 | Advanced Math and Precalculus need Algebra 2 or Advanced Math in grade 10 | a course the grade-12 rule recommends is blocked |
| 12 | 0.03 | Calculus needs Precalculus in grade 11; Advanced Math and Precalculus need Algebra 2 in grade 10 or 11 | none |

A course whose propensity score is below the cut-off is removed for that student. A prerequisite counts as met when
the student's propensity score for the prerequisite course in the earlier grade reaches the cut-off. The no-retake
rule applies to Algebra 1, Geometry and Algebra 2; Basic Math, Advanced Math and Precalculus may be repeated.
`course_sequence_constraints()` returns these rules, one entry per stage, ready to pass to `StageSpec`:

```python {run}
from pytlverse.odtr import StageSpec, course_sequence_constraints

rules = course_sequence_constraints()
stages = [StageSpec(g, node_lists[g], V[g], **rules[g]) for g in ("G9", "G10", "G11", "G12")]
for g in ("G9", "G10", "G11", "G12"):
    print(g, rules[g]["ps_cutoff"], [type(c).__name__ for c in rules[g]["constraints"]])
```

The stages go in time order; the driver runs them backwards. A constraint is any function that takes the blip
matrix and returns a modified copy, so other schools' rules can replace these.

## Run the analysis

```python {run}
from pytlverse.odtr import MultiStageODTR

drv = MultiStageODTR(df, stages, folds, learners=learners, value_learner=value_learner, verbose=False)
summary = drv.run()
cols = ["stage", "K", "n_trimmed_cells", "n_changed", "stage_tmle_est", "value_psi", "value_se"]
print(summary[cols].round(4).to_string(index=False))
```

`run()` trains the propensity scores of all four stages in one parallel batch, fits the stages from grade 12 down to
grade 9 with their constraints, and then runs the value update. For each stage the summary shows the number of
courses (`K`), how many student-course cells the propensity trimming removed, how many recommendations the
constraints changed, the stage's CV-TMLE of its unconstrained rule, and the value estimate at that stage of the
backward update. The `final` row is the value of the whole four-year rule.

The constraints change the recommended course for 3,691 students in grade 12, where only the trimming and the
prerequisites apply, and for 5,810 to 6,924 students in each earlier grade, where the no-retake rule applies too.

## The recommended sequences

`recommendations()` gives each student's recommended course in each grade, as labels:

```python {run}
rec = drv.recommendations()
names = {"1": "Basic Math", "2": "Algebra 1", "3": "Geometry", "4": "Algebra 2", "5": "Advanced Math",
         "6": "Precalculus", "7": "Calculus"}
seq = rec.astype(str).apply(lambda r: " > ".join(names[c] for c in r), axis=1)
print(seq.value_counts().head(8).to_string())
print(f"\n{seq.nunique()} different sequences for {len(seq)} students")
```

The most common sequence runs from Geometry through Algebra 2 and Precalculus to Calculus. Some sequences would
surprise a teacher, such as Algebra 1 in grade 9 and again in grade 11. The constraints only forbid repeating
Algebra 1, Geometry or Algebra 2 in consecutive years; a school that never allows a repeat would add that rule as
another constraint.

## The value of the sequence

```python {run}
vr = drv.value_result
y = df["math_gpa_g12_cum"]
lo, hi = vr["psi_hat"] - 1.96 * vr["se"], vr["psi_hat"] + 1.96 * vr["se"]
print(f"value of the rule: {vr['psi_hat']:.4f} (SE {vr['se']:.4f}), 95% CI {lo:.4f} to {hi:.4f}")
print(f"observed mean:     {y.mean():.4f}")
print(f"gain:              {vr['psi_hat'] - y.mean():.4f}")
```

If every student followed the four-year rule, cumulative math GPA at the end of grade 12 would average 2.31, 0.09
points above the observed mean.

## Compared with R

In our R implementation, this analysis took more than 20 minutes. That R script does less than the code above: it
loads the propensity scores and the grade-12 fit saved by an earlier, separate R run, and fits grades 11 to 9 and the
value update. pytlverse can do the same, reading R's saved results; it then takes 105 to 108 s with the `parity`
profile and 37 s with `fast`, more than 11 and 32 times faster than R.

The complete analysis of this chapter also fits grade 12 and all propensity scores. On our workstation it took
146 to 185 s with `parity` (the run above is one of them) and about 54 s with `fast`. The two profiles give values
of 2.3054 (SE 0.0104) and 2.3015 (SE 0.0104).

::: note Long runs
Fitting the four stages takes most of the time, and it cannot run in parallel: each stage needs the rule of the
stage after it. Pass `checkpoint_dir=` to `MultiStageODTR` to save each finished stage to disk, so an interrupted
run resumes where it stopped. Use a local disk: the saved propensity fits take about 850 MB.
:::
