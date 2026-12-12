#!/usr/bin/env python
"""ATE benchmark of pytlverse: wall time per phase, peak memory and the estimates.

tmle3's average treatment effect of ``course_g9`` level "4" vs level "1" on ``math_gpa_g9``, adjusting for the four
covariates of the single-stage application, on the synthetic data shipped with pytlverse. The Q (outcome) and g
(treatment) super learners are those of ``benchmarks/benchmark_single_stage.py`` in the pytlverse repository, and the
10 folds
are R's ``set.seed(20260105); make_folds(n, fold_fun = folds_vfold, V = 10)``. The steps are those of ``tmle3()``,
run one by one and timed. The R side is ``benchmark_ate.R`` in this folder.

Run it from the root of a pytlverse checkout (https://github.com/cgpan/pytlverse): the package is imported from
``src`` and the memory sampler from ``benchmarks/benchmark_single_stage.py`` there.

Usage (from the root of a pytlverse checkout; BENCH = this folder)::

    python BENCH/benchmark_ate.py                              # parity profile
    python BENCH/benchmark_ate.py --profile fast --n-jobs 26
    python BENCH/benchmark_ate.py --data big.csv --json out.json
"""

from __future__ import annotations

import time

_T_SCRIPT = time.perf_counter()

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any, Sequence  # noqa: E402

PKG = Path.cwd()                             # the root of a pytlverse checkout
sys.path.insert(0, str(PKG / "src"))         # the package
sys.path.insert(1, str(PKG / "benchmarks"))  # TreeMemorySampler and _versions of the single-stage benchmark

from benchmark_single_stage import TreeMemorySampler, _versions  # noqa: E402

DEFAULT_DATA = Path("examples") / "data" / "synthetic_odtr_n10000.csv"
W_COLS = ["pre_hs_math", "student_ses", "student_male", "math_identity_g9"]
A_COL = "course_g9"
Y_COL = "math_gpa_g9"
A_LEVELS = ["1", "2", "3", "4"]
FOLD_SEED = 20260105
V_FOLDS = 10


def build_learners() -> dict[str, Any]:
    """The Q and g libraries of the single-stage benchmark."""
    from pytlverse.sl3 import (Lrnr_glm_fast, Lrnr_glmnet, Lrnr_mean, Lrnr_nnls, Lrnr_ranger, Lrnr_sl, Lrnr_solnp,
                               Lrnr_xgboost)
    from pytlverse.sl3.losses import loss_loglik_multinomial
    from pytlverse.sl3.metalearners import metalearner_linear_multinomial

    xgb = [Lrnr_xgboost(nrounds=k) for k in (50, 100, 500)]
    Q_learner = Lrnr_sl(xgb + [Lrnr_mean(), Lrnr_glm_fast(), Lrnr_glmnet(alpha=1)], metalearner=Lrnr_nnls())
    g_learner = Lrnr_sl(xgb + [Lrnr_glmnet(),
                               Lrnr_ranger(mtry=2, min_node_size=5, num_trees=100, classification=True)],
                        metalearner=Lrnr_solnp(eval_function=loss_loglik_multinomial,
                                               learner_function=metalearner_linear_multinomial))
    return {"Y": Q_learner, "A": g_learner}


def run_pipeline(data: str | os.PathLike = DEFAULT_DATA, n: int | None = None, profile: str = "parity",
                 n_jobs: int | None = None, backend: str | None = None, seed: int | None = None,
                 treatment: str = "4", control: str = "1") -> dict[str, Any]:
    import pandas as pd

    from pytlverse import get_options, options_context, origami
    from pytlverse.rcompat.io import read_csv_r
    from pytlverse.tmle3 import fit_tmle3, point_tx_task, tmle_ATE

    opts: dict[str, Any] = {"profile": profile}
    if n_jobs is not None:
        opts["n_jobs"] = int(n_jobs)
    if backend is not None:
        opts["backend"] = backend
    if seed is not None:
        opts["seed"] = int(seed)
    timings: dict[str, float] = {}
    with options_context(**opts):
        eff = get_options()
        t_pipe = t0 = time.perf_counter()
        df = read_csv_r(data)
        if n is not None:
            df = df.iloc[:n].reset_index(drop=True)
        df[A_COL] = pd.Categorical(df[A_COL].astype(str), categories=A_LEVELS)
        folds = origami.make_folds(len(df), V=V_FOLDS, seed=FOLD_SEED, rng="R")
        timings["data_and_folds"] = time.perf_counter() - t0

        learners = build_learners()
        node_list = {"W": W_COLS, "A": A_COL, "Y": Y_COL}
        spec = tmle_ATE(treatment_level=treatment, control_level=control)

        t0 = time.perf_counter()
        task = point_tx_task(df, node_list, folds=folds)
        timings["make_tmle_task"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        initial_likelihood = spec.make_initial_likelihood(task, learners)
        timings["initial_likelihood_Q_g"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        updater = spec.make_updater()
        targeted_likelihood = spec.make_targeted_likelihood(initial_likelihood, updater)
        tmle_params = spec.make_params(task, targeted_likelihood)
        updater.tmle_params = tmle_params
        timings["make_params"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        fit = fit_tmle3(task, targeted_likelihood, tmle_params, updater)
        timings["fit_tmle3"] = time.perf_counter() - t0
        s = fit.summary
        timings["pipeline"] = time.perf_counter() - t_pipe

    q_fit = initial_likelihood.factor_list["Y"].learner
    try:
        q_weights = {str(k): float(v) for k, v in dict(q_fit.coefficients).items()}
    except Exception:  # noqa: BLE001 - a display extra
        q_weights = None
    return {
        "options": {"profile": eff.profile, "backend": eff.backend, "n_jobs": eff.n_jobs, "seed": eff.seed,
                    "xgb_tree_method": eff.xgb_tree_method},
        "n": int(len(df)), "timings": timings, "steps": int(fit.steps),
        "param": str(s["param"].iloc[0]), "init_est": float(s["init_est"].iloc[0]),
        "tmle_est": float(s["tmle_est"].iloc[0]), "se": float(s["se"].iloc[0]),
        "lower": float(s["lower"].iloc[0]), "upper": float(s["upper"].iloc[0]),
        "summary": s.to_string(), "q_weights": q_weights, "mean_y_obs": float(df[Y_COL].mean()),
    }


def main(argv: Sequence[str] | None = None) -> dict[str, Any]:
    ap = argparse.ArgumentParser(description="pytlverse ATE benchmark (timing, peak memory, estimates).")
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--profile", choices=("parity", "fast"), default="parity")
    ap.add_argument("--n-jobs", type=int, default=None)
    ap.add_argument("--backend", choices=("auto", "threads", "loky", "sequential"), default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--treatment", default="4")
    ap.add_argument("--control", default="1")
    ap.add_argument("--json", default=None)
    ap.add_argument("--mem-interval", type=float, default=0.5)
    a = ap.parse_args(argv)

    sampler = TreeMemorySampler(a.mem_interval).start()
    import pytlverse.sl3  # noqa: F401
    import pytlverse.tmle3  # noqa: F401
    imports = time.perf_counter() - _T_SCRIPT
    res = run_pipeline(a.data, n=a.n, profile=a.profile, n_jobs=a.n_jobs, backend=a.backend, seed=a.seed,
                       treatment=a.treatment, control=a.control)
    res["timings"] = {"imports": imports, **res["timings"]}
    res["timings"]["script"] = imports + res["timings"]["pipeline"]
    from pytlverse.parallel import shutdown_engine

    shutdown_engine()
    sampler.stop()
    res["memory"] = {"peak_rss_gb": sampler.peak_rss_gb, "peak_private_gb": sampler.peak_private_gb,
                     "max_processes": sampler.max_processes, "n_samples": sampler.n_samples}
    res["versions"] = _versions()
    res["machine"] = {"platform": platform.platform(), "processor": platform.processor(),
                      "cpu_count": os.cpu_count()}
    res["data"] = Path(a.data).name

    o = res["options"]
    print(f"\npytlverse {res['versions'].get('pytlverse')} ATE benchmark | profile {o['profile']} | backend "
          f"{o['backend']} | n_jobs {o['n_jobs']} | seed {o['seed']} | n = {res['n']}")
    print("\nphase                                   seconds")
    for k, v in res["timings"].items():
        if k not in ("pipeline", "script"):
            print(f"  {k:<36}{v:>9.2f}")
    print(f"  {'pipeline (data -> estimates)':<36}{res['timings']['pipeline']:>9.2f}")
    print(f"  {'script (imports + pipeline)':<36}{res['timings']['script']:>9.2f}")
    m = res["memory"]
    if m["peak_rss_gb"] is not None:
        pv = m["peak_private_gb"]
        print(f"\npeak memory (max {m['max_processes']} processes): resident {m['peak_rss_gb']:.2f} GB"
              + (f", private {pv:.2f} GB" if pv is not None else ""))
    print(f"\nTMLE steps: {res['steps']}\n")
    print(res["summary"])
    if res["q_weights"]:
        print("\nQ super learner weights:", {k: round(v, 4) for k, v in res["q_weights"].items()})
    print(f"observed mean of {Y_COL}: {res['mean_y_obs']:.6f}", flush=True)
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    main()
