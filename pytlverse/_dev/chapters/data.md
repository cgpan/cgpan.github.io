---
title: The example data
description: The synthetic course-taking data that ship with pytlverse and are used in every tutorial of this guide.
lede: Every tutorial in this guide uses one synthetic data set that ships with the package. It follows 10,000 simulated students through four years of high-school math.
---

::: objectives Learning objectives
1. Load the example data exactly as R's `read.csv` would read them.
2. Know the variables: background, the course taken in each grade, and math grades.
3. Declare the courses as categorical treatments.
4. Make the cross-validation folds that the later chapters share with R.
:::

## Where the data come from

Pan et al. (2026) asked which sequence of high-school math courses would give students the best math grades. The R
code that accompanies the paper includes a data generator for that setting, and the file
`examples/data/synthetic_odtr_n10000.csv` in the pytlverse repository holds 10,000 students drawn from it. They are
simulated, so no real student is in the file.

Every student has three background variables measured before high school. Then, for each of grades 9 to 12, the data
record the student's math identity before that year's course, the math course they took, and their math GPA.

| column | what it holds |
|---|---|
| `pre_hs_math` | math achievement before high school |
| `student_ses` | socioeconomic status |
| `student_male` | 1 for male students, 0 for female students |
| `math_identity_g9`, `_g10`, `_g11`, `_g12` | math identity before each grade's course |
| `course_g9`, `_g10`, `_g11`, `_g12` | the math course taken in each grade: the treatment |
| `math_gpa_g9` | math GPA at the end of grade 9 |
| `math_gpa_g10_cum`, `_g11_cum`, `_g12_cum` | cumulative math GPA through grades 10, 11 and 12 |

The courses are coded 1 to 7: 1 Basic Math, 2 Algebra 1, 3 Geometry, 4 Algebra 2, 5 Advanced Math, 6 Precalculus,
7 Calculus. The higher courses only open up in later grades, so grade 9 has four possible courses, grade 10 five,
grade 11 six and grade 12 all seven.

## Load the data

`read_csv_r` reads a CSV file the way R's `read.csv` does. pandas does not always turn a decimal number in a text
file into exactly the same double as R. The difference is in the last bit, but the chapters below compare pytlverse
with R estimate by estimate, so both tools should start from identical numbers.

```python {run}
import pandas as pd
from pytlverse.rcompat.io import read_csv_r

df = read_csv_r("examples/data/synthetic_odtr_n10000.csv")
print(df.shape)
print(df.iloc[:5, :6])
```

The grade-9 variables, which chapters 3 to 5 use:

```python {run}
cols = ["pre_hs_math", "student_ses", "student_male", "math_identity_g9", "math_gpa_g9"]
print(df[cols].describe().round(2))
```

How many students took each course in each grade:

```python {run}
for g in (9, 10, 11, 12):
    counts = df[f"course_g{g}"].value_counts().sort_index()
    print(f"grade {g}:", dict(zip(counts.index.astype(str), counts.tolist())))
```

## Courses are categorical treatments

The course columns are stored as integers. tlverse treats a treatment with several levels as a factor, and pytlverse
expects the pandas equivalent: a `Categorical` with its levels declared. Declare all four grades at once:

```python {run}
levels = {"course_g9": 4, "course_g10": 5, "course_g11": 6, "course_g12": 7}
for col, K in levels.items():
    df[col] = pd.Categorical(df[col].astype(str), categories=[str(k) for k in range(1, K + 1)])
print(df["course_g12"].cat.categories.tolist())
```

## Why a simple comparison misleads

Students who take a harder course in grade 9 also earn higher grades. They also start high school with stronger math:

```python {run}
by_course = df.groupby("course_g9", observed=True)[["pre_hs_math", "math_identity_g9", "math_gpa_g9"]].mean()
print(by_course.round(2))
```

Part of the grade gap between courses is a gap between the students who choose them. The causal questions of the
next chapters, what would happen if every student took a given course, or the course that suits them best, need
estimators that adjust for these differences. That is what targeted learning does.

## Cross-validation folds

The super learners in every chapter use 10-fold cross-validation, and the folds are made once and shared. With
`rng="R"`, `origami.make_folds` draws them with R's random number generator, so they are the same folds that R's
`set.seed(20260105); make_folds(n, fold_fun = folds_vfold, V = 10)` gives:

```python {run}
from pytlverse import origami

folds = origami.make_folds(len(df), V=10, seed=20260105, rng="R")
print(len(folds), "folds; validation sizes:", [len(f.validation_set) for f in folds])
print("first rows of fold 0:", sorted(folds[0].validation_set)[:8])
```

Sharing folds with R is what lets the later chapters compare pytlverse and R estimate by estimate. In your own work
any folds will do, and you can skip the `seed` and `rng` arguments.
