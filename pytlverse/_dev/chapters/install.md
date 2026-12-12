---
title: Install and set up
description: Install pytlverse, check that it works, choose between the parity and fast profiles, and translate R tlverse code to Python.
lede: pytlverse is an ordinary Python package. You need Python 3.11 or newer and a handful of scientific libraries. R is not needed.
---

::: objectives Learning objectives
1. Install pytlverse and its dependencies in a virtual environment.
2. Check that the package imports and runs.
3. Choose between the `parity` and `fast` profiles and set the number of workers.
4. Translate R tlverse code into pytlverse code.
:::

## Requirements

pytlverse needs Python 3.11 or newer. We validated it with Python 3.11.7 on Windows 11, and we have also run it on
a MacBook, where it gave bit-identical results (we did not time it there). It depends on numpy, scipy, pandas,
scikit-learn, xgboost (the 2.x series), numba, joblib and threadpoolctl; matplotlib is optional and only draws plots.
The repository's `requirements.txt` pins the exact versions we validated.

## Install from GitHub

Clone the repository and install it into a fresh virtual environment:

:::: tabs
```powershell {tab="Windows"}
git clone https://github.com/cgpan/pytlverse.git
cd pytlverse
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```
```bash {tab="macOS / Linux"}
git clone https://github.com/cgpan/pytlverse.git
cd pytlverse
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```
```bash {tab="conda"}
git clone https://github.com/cgpan/pytlverse.git
cd pytlverse
conda create -n pytlverse python=3.11
conda activate pytlverse
python -m pip install -r requirements.txt
python -m pip install -e .
```
::::

The last command makes `import pytlverse` work from any folder. If you leave it out, put the repository's `src`
folder on the Python path instead (`export PYTHONPATH=src` in bash, `$env:PYTHONPATH = "src"` in PowerShell).

## Check the installation

Start Python in the repository folder (the tutorials read the example data from there) and import the package:

```python {run}
import pytlverse
from pytlverse import get_options

print(pytlverse.__version__)
print(get_options())
```

`get_options()` shows the settings that every fit uses unless you override them. The next sections explain them.

The repository also contains a complete single-stage analysis. The first command below is a smoke test on 2,000 rows
with small learner libraries; the second runs the full analysis of [chapter 5](otr.html):

```bash
python examples/single_stage_odtr.py --n 2000 --quick
python examples/single_stage_odtr.py
```

::: note The first run is slower
The first time pytlverse runs, numba compiles the package's kernels, which takes about 25 seconds. The compiled
code is cached on disk, so later sessions start right away.
:::

## Two profiles: parity and fast

The two profiles fit the same estimators. They differ in how closely they follow R's arithmetic, and in how they
run the work in parallel.

| | `parity` (default) | `fast` |
|---|---|---|
| xgboost trees | `exact`, as in R's xgboost 1.7 | `hist` |
| agreement with R | the deterministic steps match R to round-off | statistical |
| parallel workers | threads in one process | separate processes (loky) |
| peak RAM, chapter 5 analysis, n = 10,000 | 0.94 GB | 9.95 GB |
| use it for | results you report or compare with R | exploration, large data, simulation studies |

Both profiles are deterministic. The same inputs give bit-identical results for any number of workers and either
kind of worker pool. They do not give identical results to each other: on the analysis of chapter 5, switching to
`fast` moved the value estimate of the learned rule by 0.37 standard errors.

Change the profile for the whole session with `set_options`, or for one block of code with `options_context`:

```python {run}
from pytlverse import options_context, set_options

with options_context(profile="fast"):
    o = get_options()
    print("inside the block: ", o.profile, o.backend, o.xgb_tree_method)

o = get_options()
print("outside the block:", o.profile, o.backend, o.xgb_tree_method)
```

`set_options(profile="fast")` makes the change permanent for the session, until you call `set_options` again.

## Workers and seeds

pytlverse turns each step of a fit into a list of independent jobs and runs them on a pool of `n_jobs` workers. The
default is the number of logical cores minus two: 26 on our 28-thread workstation. There is no equivalent of
`future::plan()` to call. The pool starts the first time a fit needs it and stays up for the rest of the session,
so the second fit in a session skips the start-up. To use fewer cores, for example on a shared server, call
`set_options(n_jobs=8)`.

`seed` (default 0) seeds the random draws inside the learners, such as ranger's trees and the inner folds of
`cv.glmnet`. It plays the role of `set.seed()` before an R fit. Cross-validation folds are separate: you make them
yourself and pass them in, and `origami.make_folds(n, V=10, seed=s, rng="R")` reproduces R's
`set.seed(s); make_folds(n, V = 10)` exactly.

## Coming from R

The class and argument names follow the R packages. The translations you will need most often:

| R tlverse | pytlverse |
|---|---|
| `Lrnr_xgboost$new(nrounds = 50)` | `Lrnr_xgboost(nrounds=50)` |
| `Lrnr_ranger$new(min.node.size = 5, num.trees = 100)` | `Lrnr_ranger(min_node_size=5, num_trees=100)` |
| `Lrnr_glmnet$new(lambda = 0.01)` | `Lrnr_glmnet(lambda_=0.01)` (`lambda` is a Python keyword) |
| `fit <- learner$train(task)` | `fit = learner.train(task)` |
| `NULL`, `TRUE`, `FALSE` | `None`, `True`, `False` |
| `list(W = w, A = "a", Y = "y")` | `{"W": w, "A": "a", "Y": "y"}` |
| `factor(x, levels = c("1", "2"))` | `pd.Categorical(x.astype(str), categories=["1", "2"])` |
| `read.csv(path)` | `read_csv_r(path)` (reads the same doubles as R) |
| `set.seed(s); make_folds(n, V = 10)` | `origami.make_folds(n, V=10, seed=s, rng="R")` |
| `plan(multisession, workers = 26)` | nothing; optionally `set_options(n_jobs=26)` |
| `set.seed(s)` before a fit | `set_options(seed=s)` |
| `apply(blip, 1, which.max)` (1 to K) | `which_max_rows(blip)` (0 to K - 1) |

Positions count from 0 in Python: row indices, fold numbers and treatment codes all start at 0. Level labels are data
and keep their values, so the course labelled `"1"` is still `"1"`; it is stored at code 0. The repository's
[`docs/r_to_python.md`](https://github.com/cgpan/pytlverse/blob/main/docs/r_to_python.md) has the complete table
and the single-stage analysis side by side in both languages.
