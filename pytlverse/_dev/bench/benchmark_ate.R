#!/usr/bin/env Rscript
# =====================================================================================================================
# benchmark_ate.R -- the R tlverse side of the ATE benchmark (R tlverse vs pytlverse)
#
# tmle3's average treatment effect of course_g9 level "4" vs level "1" on math_gpa_g9, adjusting for the four
# covariates of the single-stage application, on the synthetic data shipped with pytlverse. The Q (outcome) and g
# (treatment) super learners are those of benchmarks/R/benchmark_single_stage.R in the pytlverse repository, and the
# 10 folds are
# set.seed(20260105); make_folds(n, fold_fun = folds_vfold, V = 10). The steps are those of tmle3::tmle3(), run one by
# one so that the folds can be passed to the task (tmle3() itself takes no folds). The same pipeline, step by step, is
# benchmark_ate.py (pytlverse).
#
# Usage (from the root of a pytlverse checkout, https://github.com/cgpan/pytlverse; BENCH = this folder):
#   Rscript BENCH/benchmark_ate.R                                   # all rows, detectCores() - 2 workers
#   Rscript BENCH/benchmark_ate.R --n=2000 --workers=8
#   Rscript BENCH/benchmark_ate.R --data=big.csv --workers=26 --seed=2 --csv=r_run.csv
#
# Arguments (all optional; "--key=value" or "--key value"):
#   --data       input CSV (default: examples/data/synthetic_odtr_n10000.csv in the working directory)
#   --n          use the first n rows (default: all rows)
#   --workers    number of future::plan(multisession) workers (default: parallel::detectCores() - 2)
#   --seed       set.seed() before the learners are fitted (default 1; the folds always use 20260105)
#   --treatment  treatment level (default "4"); --control: control level (default "1")
#   --csv        also write a one-row CSV with the timings and estimates to this file
# =====================================================================================================================

.t_script <- proc.time()[["elapsed"]]
.elapsed <- function(t0) proc.time()[["elapsed"]] - t0

parse_args <- function(args) {
  out <- list()
  i <- 1L
  while (i <= length(args)) {
    a <- args[[i]]
    if (!startsWith(a, "--")) stop("unexpected argument: ", a, call. = FALSE)
    kv <- sub("^--", "", a)
    if (grepl("=", kv, fixed = TRUE)) {
      key <- sub("=.*$", "", kv)
      val <- sub("^[^=]*=", "", kv)
    } else {
      key <- kv
      i <- i + 1L
      if (i > length(args)) stop("missing value for --", key, call. = FALSE)
      val <- args[[i]]
    }
    out[[key]] <- val
    i <- i + 1L
  }
  bad <- setdiff(names(out), c("data", "n", "workers", "seed", "treatment", "control", "csv"))
  if (length(bad)) stop("unknown argument(s): --", paste(bad, collapse = ", --"), call. = FALSE)
  out
}
args <- parse_args(commandArgs(trailingOnly = TRUE))

data_path <- if (!is.null(args$data)) args$data else
  file.path("examples", "data", "synthetic_odtr_n10000.csv")
n_rows    <- if (!is.null(args$n)) as.integer(args$n) else NA_integer_
n_workers <- if (!is.null(args$workers)) as.integer(args$workers) else max(1L, parallel::detectCores() - 2L)
fit_seed  <- if (!is.null(args$seed)) as.integer(args$seed) else 1L
trt_level <- if (!is.null(args$treatment)) args$treatment else "4"
ctl_level <- if (!is.null(args$control)) args$control else "1"
out_csv   <- args$csv

# ---------------------------------------------------------------------------------------------------------------------
# 1. Packages and the parallel plan
# ---------------------------------------------------------------------------------------------------------------------
.t0 <- proc.time()[["elapsed"]]
suppressPackageStartupMessages({
  library(data.table)
  library(origami)
  library(sl3)
  library(tmle3)
  library(future)
})
options(future.globals.maxSize = 8 * 1024^3)
plan(multisession, workers = n_workers)
setup_s <- .elapsed(.t0)

pkgs <- c("sl3", "tmle3", "origami", "xgboost", "glmnet", "ranger", "future", "delayed", "data.table", "Rsolnp",
          "nnls", "speedglm")
pkg_versions <- vapply(pkgs, function(p) {
  v <- suppressWarnings(utils::packageDescription(p, fields = "Version"))
  if (is.na(v)) "not installed" else v
}, character(1))
cat(R.version.string, "|", paste(pkgs, pkg_versions, collapse = ", "), "\n")

FOLD_SEED <- 20260105
V <- 10
timings <- list()

# ---------------------------------------------------------------------------------------------------------------------
# 2. Data and folds
# ---------------------------------------------------------------------------------------------------------------------
.t_pipe <- .t0 <- proc.time()[["elapsed"]]
df <- read.csv(data_path)
if (!is.na(n_rows)) {
  if (n_rows > nrow(df)) stop("--n ", n_rows, " exceeds the ", nrow(df), " rows of ", data_path, call. = FALSE)
  df <- df[seq_len(n_rows), , drop = FALSE]
}
df$course_g9 <- factor(df$course_g9, levels = as.character(1:4))
set.seed(FOLD_SEED)
folds <- make_folds(n = nrow(df), fold_fun = folds_vfold, V = V)
timings$data_and_folds <- .elapsed(.t0)

# ---------------------------------------------------------------------------------------------------------------------
# 3. Super learner libraries (the Q and g libraries of the single-stage benchmark)
# ---------------------------------------------------------------------------------------------------------------------
lrn_xgboost_50  <- Lrnr_xgboost$new(nrounds = 50)
lrn_xgboost_100 <- Lrnr_xgboost$new(nrounds = 100)
lrn_xgboost_500 <- Lrnr_xgboost$new(nrounds = 500)
Q_learner <- Lrnr_sl$new(
  learners    = list(lrn_xgboost_50, lrn_xgboost_100, lrn_xgboost_500, Lrnr_mean$new(), Lrnr_glm_fast$new(),
                     Lrnr_glmnet$new(alpha = 1)),
  metalearner = Lrnr_nnls$new()
)
g_learner <- Lrnr_sl$new(
  learners    = list(lrn_xgboost_50, lrn_xgboost_100, lrn_xgboost_500, Lrnr_glmnet$new(),
                     Lrnr_ranger$new(mtry = 2, min.node.size = 5, num.trees = 100, classification = TRUE)),
  metalearner = make_learner(Lrnr_solnp, eval_function = loss_loglik_multinomial,
                             learner_function = metalearner_linear_multinomial)
)
learner_list <- list(Y = Q_learner, A = g_learner)

# ---------------------------------------------------------------------------------------------------------------------
# 4. The steps of tmle3(), with the folds passed to the task
# ---------------------------------------------------------------------------------------------------------------------
node_list <- list(W = c("pre_hs_math", "student_ses", "student_male", "math_identity_g9"),
                  A = "course_g9", Y = "math_gpa_g9")
ate_spec <- tmle_ATE(treatment_level = trt_level, control_level = ctl_level)
set.seed(fit_seed)

.t0 <- proc.time()[["elapsed"]]
tmle_task <- point_tx_task(df, node_list, folds = folds)
timings$make_tmle_task <- .elapsed(.t0)

.t0 <- proc.time()[["elapsed"]]
initial_likelihood <- ate_spec$make_initial_likelihood(tmle_task, learner_list)
timings$initial_likelihood_Q_g <- .elapsed(.t0)

.t0 <- proc.time()[["elapsed"]]
updater <- ate_spec$make_updater()
targeted_likelihood <- ate_spec$make_targeted_likelihood(initial_likelihood, updater)
tmle_params <- ate_spec$make_params(tmle_task, targeted_likelihood)
updater$tmle_params <- tmle_params
timings$make_params <- .elapsed(.t0)

.t0 <- proc.time()[["elapsed"]]
fit <- fit_tmle3(tmle_task, targeted_likelihood, tmle_params, updater)
timings$fit_tmle3 <- .elapsed(.t0)
s <- fit$summary
timings$pipeline <- .elapsed(.t_pipe)
timings$script <- .elapsed(.t_script)

# ---------------------------------------------------------------------------------------------------------------------
# 5. Summary
# ---------------------------------------------------------------------------------------------------------------------
cat(sprintf("\nR tlverse ATE benchmark | plan(multisession, workers = %d) | n = %d | seed = %d\n",
            n_workers, nrow(df), fit_seed))
cat("\nphase                                   seconds\n")
cat(sprintf("  %-36s%9.2f\n", "setup (packages + workers)", setup_s))
for (k in setdiff(names(timings), c("pipeline", "script"))) cat(sprintf("  %-36s%9.2f\n", k, timings[[k]]))
cat(sprintf("  %-36s%9.2f\n", "pipeline (data -> estimates)", timings$pipeline))
cat(sprintf("  %-36s%9.2f\n", "script (setup + pipeline)", timings$script))
cat(sprintf("\nTMLE steps: %d\n\n", fit$steps))
print(s)
tryCatch({
  Q_fit <- initial_likelihood$factor_list[["Y"]]$learner
  cat("\nQ super learner weights:\n")
  print(round(Q_fit$coefficients, 4))
}, error = function(e) message("could not print the Q weights: ", conditionMessage(e)))
cat(sprintf("observed mean of math_gpa_g9: %.6f\n", mean(df$math_gpa_g9)))

if (!is.null(out_csv)) {
  f17 <- function(x) sprintf("%.17g", x)
  row <- data.frame(
    tool = "R tlverse", workers = n_workers, n = nrow(df), seed = fit_seed, setup_s = f17(setup_s),
    data_and_folds_s = f17(timings$data_and_folds), make_tmle_task_s = f17(timings$make_tmle_task),
    initial_likelihood_Q_g_s = f17(timings$initial_likelihood_Q_g), make_params_s = f17(timings$make_params),
    fit_tmle3_s = f17(timings$fit_tmle3), pipeline_s = f17(timings$pipeline), script_s = f17(timings$script),
    param = s$param[1], init_est = f17(s$init_est[1]), tmle_est = f17(s$tmle_est[1]), se = f17(s$se[1]),
    lower = f17(s$lower[1]), upper = f17(s$upper[1]), steps = fit$steps,
    stringsAsFactors = FALSE
  )
  write.csv(row, out_csv, row.names = FALSE)
}

plan(sequential)  # stop the multisession workers
