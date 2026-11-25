# M4: Bayesian kernel machine regression (plan section 9, deviation 10 and its amendment).
#
# BKMR fits a flexible, possibly non-linear and interacting, exposure-response surface and gives
# each chemical a posterior inclusion probability. It cannot take survey weights: its covariates
# already include the design variables and the package has no weighted likelihood. The plan
# records that as a known limitation, so M4 answers "is there a shape here at all", while M1
# carries design-based inference.
#
# FOUR CHAINS, AND THE PRE-REGISTERED LENGTH. The first run of this model used one chain of
# 10,000 iterations, because deviation 10 had measured the pre-registered 20,000 at 21 hours per
# model. That measurement was taken before the Gaussian predictive process was adopted; with 50
# knots the same model takes 18 minutes at 20,000 iterations, which is what the benchmark in
# docs/evidence/bkmr_convergence.json records. So the pre-registered 20,000 iterations and
# 10,000 burn-in are restored, and four chains are run from different seeds.
#
# One chain cannot tell you it reached the right place, only that it stayed where it went. The
# old diagnostic compared the first half of the single chain with the second, in units of the
# estimate's own posterior SD -- which flatters a model whose SD has blown up. Split R-hat and
# effective sample size, across chains, replace it; common.R holds both and test_helpers.R
# checks them against hand calculations.
#
# NOTHING THAT FAILS ITS DIAGNOSTICS IS REPORTED AS A RESULT. `converged` in common.R is the
# rule (R-hat < 1.05 and ESS >= 400 on every monitored parameter); a model that fails it goes to
# the convergence appendix instead.
#
#   Rscript r/m4_bkmr.R [models]        (default all; a number runs the first N, for a smoke test)
# writes data/results/m4_bkmr.csv (estimate + diagnostics), m4_bkmr_pips.csv,
#        m4_bkmr_overall.csv (the exposure-response curve) and m4_bkmr_diagnostics.csv
#        (R-hat and ESS for every monitored parameter of every model)

source("r/common.R")
suppressPackageStartupMessages({
  library(bkmr)
  library(parallel)
})

SEED <- 20260921          # fixes the knots, which are part of the model, not of the sampling
# BKMR_CHAINS and BKMR_ITER exist so r/test_models.R can run this model against the synthetic
# fixture in seconds. The published numbers come from the defaults and nothing else.
from_env <- function(name, fallback) {
  value <- Sys.getenv(name, unset = "")
  if (nzchar(value)) as.integer(value) else fallback
}
CHAINS <- from_env("BKMR_CHAINS", 4L)
ITERATIONS <- from_env("BKMR_ITER", 20000L)   # 20,000 is pre-registered (plan section 9)
BURN_IN <- ITERATIONS %/% 2L                  # half, as pre-registered (10,000 of 20,000)
KNOTS <- 50
WORKERS <- max(1L, min(6L, detectCores() - 4L))

args <- commandArgs(trailingOnly = TRUE)
df <- read_analytic()
mixtures <- list(
  urinary = list(block = "urinary_2013_16", matrix = "urine", pooled = TRUE),
  serum = list(block = "serum_2015_16", matrix = "serum", pooled = FALSE)
)

jobs <- list()
for (mixture_name in names(mixtures)) {
  for (outcome_name in PRIMARY_OUTCOMES) {
    for (stratum_name in STRATA) {
      jobs[[length(jobs) + 1]] <- list(mixture = mixture_name, outcome = outcome_name,
                                       stratum = stratum_name)
    }
  }
}
if (length(args)) jobs <- jobs[seq_len(min(as.integer(args[[1]]), length(jobs)))]

# SCHEDULING. READ THE SECOND PARAGRAPH BEFORE COPYING THIS. mclapply's default splits the job
# list into one fixed block per worker *before* it knows what anything costs. The urinary models
# carry 16 exposures against the serum models' 4, on up to four times the sample, so the workers
# that drew serum blocks finished early and exited while a single worker ground through the
# urinary models in series: for the last stretch of a nine-hour run one core was busy and five
# were idle. So models are now dispatched one at a time (mc.preschedule = FALSE), expensive
# first, which is longest-processing-time-first and has a makespan within 4/3 of optimal where
# prescheduling has no bound at all. The cost proxy is rows x exposures from the analytic flags;
# it needs to be ordered, not accurate, because it decides dispatch order and nothing else.
#
# IT DID NOT MAKE THE RUN FASTER. It made it slower: 8.02 hours of machine-awake time before,
# 9.66 hours after. What it did fix is the thing it was aimed at -- the last six models now
# finish within eleven minutes of each other, where one used to run alone for hours. What it
# broke is worse: dispatching the expensive models first puts all six workers on a 16-exposure
# model at once, and under that much BLAS oversubscription a single model takes 5.1 to 9.7 hours
# against the 1.2 hours it costs fitted alone. The old static blocks mixed heavy models with
# cheap ones, so fewer heavy models ever competed. A better schedule made things worse because
# the threads underneath it are oversubscribed -- six forks asking for roughly 24 threads on 12
# logical cores -- and capping threads per fork is therefore a prerequisite for this change
# paying off, not the separate nicety the convergence appendix first called it. Both measurements
# are off a machine that was on battery and slept (1.15 h and 1.49 h, removed above), so trust
# the direction and not the magnitude.
#
# It is kept, because the idle tail is real and this fixes it, and because it cannot move a
# number: each chain seeds itself in run_chain and the knots use a fixed SEED, so the output does
# not depend on the order the models are fitted in or on which worker fits them. That is
# measured, not assumed -- the run that introduced this reproduced the previous run's curves and
# PIPs byte for byte and every estimate, interval, R-hat and ESS to the digit. See
# docs/convergence.md.
estimated_cost <- function(job) {
  spec <- mixtures[[job$mixture]]
  rows <- df$in_analytic_sample & df$stratum == job$stratum
  if (!spec$pooled) rows <- rows & df$cycle == "I"
  sum(rows, na.rm = TRUE) * length(exposures_for(spec$block, tiers = "continuous")$variable)
}
# The dispatch order is a scheduling decision, so it must not reach the output files. The
# results are put back into the canonical order below, before anything is written.
dispatch <- order(vapply(jobs, estimated_cost, numeric(1)), decreasing = TRUE)
jobs <- jobs[dispatch]

cat(sprintf("M4: %d models x %d chains of %d iterations, %d at a time\n",
            length(jobs), CHAINS, ITERATIONS, WORKERS))

# The data a model is fitted on. Built once per model and shared by its chains, so the chains
# differ only in their sampling, which is the whole point of running more than one.
model_data <- function(job) {
  spec <- mixtures[[job$mixture]]
  exposures <- exposures_for(spec$block, tiers = "continuous")$variable
  outcome <- OUTCOMES[[job$outcome]]
  rows <- df$in_analytic_sample & df$stratum == job$stratum
  if (!spec$pooled) rows <- rows & df$cycle == "I"
  data <- df[which(rows), ]
  covariates <- c(COVARIATES, if (spec$matrix == "urine") "ln_creatinine",
                  if (spec$pooled) "cycle")
  keep <- c(outcome$column, exposures, "RIDAGEYR", "RIDRETH3", "pir", "pir_missing", "DMDEDUC2",
            "BMXBMI", "ln_cotinine", "PHDSESN", "RIDEXMON",
            if (spec$matrix == "urine") "ln_creatinine", if (spec$pooled) "cycle")
  data <- data[stats::complete.cases(data[, keep]), ]
  data$DMDEDUC2 <- droplevels(data$DMDEDUC2)

  # Everything standardised: BKMR's kernel and its priors assume comparable scales.
  y <- as.numeric(scale(log(data[[outcome$column]])))
  Z <- scale(log2(as.matrix(data[, exposures])))
  X <- stats::model.matrix(stats::reformulate(covariates), data = data)[, -1, drop = FALSE]
  set.seed(SEED)
  list(y = y, Z = Z, X = X, exposures = exposures,
       knots = stats::kmeans(Z, centers = KNOTS, nstart = 5, iter.max = 50)$centers)
}

# One chain. It returns summaries only: h.hat alone is 20,000 x n doubles, which is a quarter of
# a gigabyte on the largest model and must not travel back from a worker.
run_chain <- function(bits, chain) {
  set.seed(SEED + chain * 7919L)
  fit <- bkmr::kmbayes(y = bits$y, Z = bits$Z, X = bits$X, iter = ITERATIONS, verbose = FALSE,
                       varsel = TRUE, knots = bits$knots)
  sel <- (BURN_IN + 1):ITERATIONS

  # Every parameter the sampler actually samples. There is deliberately no entry for the
  # exposure-response surface h: under the Gaussian predictive process (deviation 10) h is
  # integrated out of the likelihood rather than sampled, and kmbayes only reconstructs it when
  # est.h = TRUE, which this call does not set. An earlier version of this script monitored
  # rowMeans(fit$h.hat) as `h_mean`, believing it was watching the surface. It was not: with
  # est.h = FALSE, h.hat is 1 in its first row and 0 in every row after, so inside the
  # post-burn-in window its variance is exactly zero. It was reported as the one constant
  # parameter of every model, which is the only reason it did no harm; docs/convergence.md
  # records it. What constrains the surface here is lambda, the bandwidths and the selection
  # indicators, because they are what determine it.
  monitored <- list(sigsq_eps = fit$sigsq.eps[sel],
                    lambda = as.numeric(fit$lambda[sel, 1]))
  for (j in seq_len(ncol(fit$beta))) {
    monitored[[sprintf("beta_%02d", j)]] <- fit$beta[sel, j]
  }
  for (j in seq_along(bits$exposures)) {
    monitored[[paste0("r_", bits$exposures[j])]] <- fit$r[sel, j]
    monitored[[paste0("delta_", bits$exposures[j])]] <- fit$delta[sel, j]
  }

  pips <- bkmr::ExtractPIPs(fit, sel = sel)
  overall <- bkmr::OverallRiskSummaries(fit, qs = seq(0.25, 0.75, by = 0.05), q.fixed = 0.5,
                                        method = "approx", sel = sel)
  at_75 <- overall[which.min(abs(overall$quantile - 0.75)), ]
  # The superseded diagnostic, kept so the old and the new can be read against each other.
  first <- bkmr::OverallRiskSummaries(fit, qs = 0.75, q.fixed = 0.5, method = "approx",
                                      sel = sel[seq_len(length(sel) %/% 2)])
  second <- bkmr::OverallRiskSummaries(fit, qs = 0.75, q.fixed = 0.5, method = "approx",
                                       sel = sel[-seq_len(length(sel) %/% 2)])
  list(monitored = monitored, pips = pips, overall = overall,
       est = at_75$est, sd = at_75$sd,
       half_gap_sd = abs(first$est - second$est) / at_75$sd)
}

run_model <- function(job) {
  bits <- model_data(job)
  chains <- lapply(seq_len(CHAINS), function(chain) run_chain(bits, chain))

  # Diagnostics, per monitored parameter, across chains.
  names_monitored <- names(chains[[1]]$monitored)
  diagnostics <- do.call(rbind, lapply(names_monitored, function(parameter) {
    draws <- lapply(chains, function(chain) chain$monitored[[parameter]])
    data.frame(mixture = job$mixture, outcome = job$outcome, stratum = job$stratum,
               parameter = parameter, rhat = split_rhat(draws), ess = chain_ess(draws),
               stringsAsFactors = FALSE)
  }))
  # A parameter that never moved has no R-hat. That is not a failure to converge; it is a
  # constant, and it is counted and named rather than quietly failing the model or passing it.
  constant <- is.na(diagnostics$rhat) & is.na(diagnostics$ess)
  usable <- diagnostics[!constant, ]
  rhat_max <- if (nrow(usable)) max(usable$rhat, na.rm = TRUE) else NA_real_
  ess_min <- if (nrow(usable)) min(usable$ess, na.rm = TRUE) else NA_real_
  worst <- if (nrow(usable)) usable$parameter[which.max(usable$rhat)] else NA_character_

  # Pool the chains. The posterior mean is the mean of the chain means; the variance is the
  # mean within-chain variance plus the variance between them (law of total variance), so a
  # model whose chains disagree gets a wider interval rather than a falsely narrow one.
  estimates <- vapply(chains, function(chain) chain$est, numeric(1))
  variances <- vapply(chains, function(chain) chain$sd^2, numeric(1))
  est <- mean(estimates)
  sd <- sqrt(mean(variances) + stats::var(estimates))

  # Averaged across chains, matched by name and by quantile rather than by row position. Every
  # chain is fitted on the same Z and the same quantile grid, so the orders are already
  # identical and this changes no number; it is here so that a later change which breaks that
  # assumption fails loudly instead of silently averaging one chemical's PIP into another's.
  variables <- chains[[1]]$pips$variable
  pips <- Reduce(`+`, lapply(chains, function(chain) {
    stopifnot(setequal(chain$pips$variable, variables))
    chain$pips$PIP[match(variables, chain$pips$variable)]
  })) / CHAINS
  quantiles <- chains[[1]]$overall$quantile
  overall <- chains[[1]]$overall
  aligned <- lapply(chains, function(chain) {
    stopifnot(isTRUE(all.equal(sort(chain$overall$quantile), sort(quantiles))))
    chain$overall[match(quantiles, chain$overall$quantile), ]
  })
  overall$est <- Reduce(`+`, lapply(aligned, function(o) o$est)) / CHAINS
  overall$sd <- sqrt(Reduce(`+`, lapply(aligned, function(o) o$sd^2)) / CHAINS)

  list(
    summary = data.frame(
      mixture = job$mixture, outcome = job$outcome, stratum = job$stratum,
      n = length(bits$y), n_exposures = length(bits$exposures),
      est_75_vs_50 = est, sd_75_vs_50 = sd,
      ci_low = est - 1.96 * sd, ci_high = est + 1.96 * sd,
      max_pip = max(pips), top_chemical = variables[which.max(pips)],
      n_pip_over_50 = sum(pips > 0.5),
      chains = CHAINS, iterations = ITERATIONS, burn_in = BURN_IN, knots = KNOTS,
      rhat_max = rhat_max, ess_min = ess_min, worst_parameter = worst,
      parameters_monitored = nrow(diagnostics), parameters_constant = sum(constant),
      converged = converged(rhat_max, ess_min),
      # How far apart the chains landed on the reported number, in its own pooled SD.
      between_chain_spread_sd = (max(estimates) - min(estimates)) / sd,
      # The single-chain diagnostic this replaces, averaged over the chains.
      converge_gap_sd = mean(vapply(chains, function(chain) chain$half_gap_sd, numeric(1))),
      stringsAsFactors = FALSE
    ),
    diagnostics = diagnostics,
    pips = cbind(data.frame(mixture = job$mixture, outcome = job$outcome,
                            stratum = job$stratum),
                 data.frame(variable = variables, PIP = pips)),
    overall = cbind(data.frame(mixture = job$mixture, outcome = job$outcome,
                               stratum = job$stratum), overall)
  )
}

# A CHECKPOINT, because everything below this point is formatting and the sampling above it
# costs hours. A run that completed all eighteen models once died on the last of the four
# write.csv calls, and because nothing had been persisted the whole run was gone. The sampling
# now lands on disk the moment it finishes, and BKMR_REBUILD=1 turns that file back into the
# four CSVs in a second without refitting anything. The checkpoint lives under data/, which is
# not in the repository: it is a crash guard, not a result, and scripts/reproducibility.py
# deliberately does not hash it.
CHECKPOINT <- file.path(RESULTS, "m4_bkmr_fits.rds")
REBUILD <- nzchar(Sys.getenv("BKMR_REBUILD"))

started <- Sys.time()
if (REBUILD) {
  fits <- readRDS(CHECKPOINT)
  cat(sprintf("rebuilding %d models from %s, without refitting\n", length(fits), CHECKPOINT))
} else {
  fits <- mclapply(jobs, function(job) {
    result <- tryCatch(run_model(job), error = function(e) e)
    if (inherits(result, "error")) {
      message(sprintf("%s / %s / %s failed: %s", job$mixture, job$outcome, job$stratum,
                      conditionMessage(result)))
      return(NULL)
    }
    # The wall-clock stamp is what makes the schedule measurable: the elapsed times bkmr prints
    # are per chain and restart at zero, so without this the log cannot say when a worker fell
    # idle, how long the tail ran, or whether the machine slept in the middle.
    cat(sprintf("done: %s  %-8s %-8s %-15s  R-hat %.3f  ESS %.0f  %s\n",
                format(Sys.time(), "%Y-%m-%d %H:%M:%S"), job$mixture, job$outcome,
                job$stratum, result$summary$rhat_max, result$summary$ess_min,
                ifelse(result$summary$converged, "converged", "DID NOT CONVERGE")))
    result
  }, mc.cores = WORKERS, mc.preschedule = FALSE)
  # Back to the canonical order, so a file's row order records the plan's model grid and not the
  # order six workers happened to finish in. Done before the failures are dropped, because
  # dropping them first would break the alignment this undoes.
  fits <- undo_dispatch(fits, dispatch)
  fits <- Filter(Negate(is.null), fits)
  saveRDS(fits, CHECKPOINT)
}  # end of the sampling branch

summaries <- do.call(rbind, lapply(fits, `[[`, "summary"))
write_results(summaries, file.path(RESULTS, "m4_bkmr.csv"))
write_results(do.call(rbind, lapply(fits, `[[`, "diagnostics")),
              file.path(RESULTS, "m4_bkmr_diagnostics.csv"))
write_results(do.call(rbind, lapply(fits, `[[`, "pips")),
              file.path(RESULTS, "m4_bkmr_pips.csv"))
write_results(do.call(rbind, lapply(fits, `[[`, "overall")),
              file.path(RESULTS, "m4_bkmr_overall.csv"))

if (REBUILD) {
  cat(sprintf("\nrewrote the files for %d models\n", length(fits)))
} else {
  cat(sprintf("\n%d of %d models finished in %.2f h\n", length(fits), length(jobs),
              as.numeric(difftime(Sys.time(), started, units = "hours"))))
}
cat(sprintf("%d converged, %d did not\n", sum(summaries$converged), sum(!summaries$converged)))
print(summaries[, c("mixture", "outcome", "stratum", "est_75_vs_50", "ci_low", "ci_high",
                    "rhat_max", "ess_min", "converged", "converge_gap_sd")],
      row.names = FALSE, digits = 3)
