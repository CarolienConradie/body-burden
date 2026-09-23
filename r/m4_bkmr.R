# M4: Bayesian kernel machine regression (plan section 9, deviation 10).
#
# BKMR fits a flexible, possibly non-linear and interacting, exposure-response surface and gives
# each chemical a posterior inclusion probability. It cannot take survey weights: its covariates
# already include the design variables and the package has no weighted likelihood. The plan
# records that as a known limitation, so M4 answers "is there a shape here at all", while M1
# carries design-based inference.
#
# Deviation 10: Gaussian predictive process with 50 knots, 10,000 iterations, 5,000 burn-in.
#
#   Rscript r/m4_bkmr.R
# writes data/results/m4_bkmr.csv (overall effect + convergence), m4_bkmr_pips.csv,
# m4_bkmr_overall.csv (the exposure-response curve)

source("r/common.R")
suppressPackageStartupMessages({
  library(bkmr)
  library(parallel)
})

SEED <- 20260921
ITERATIONS <- 10000
BURN_IN <- 5000
KNOTS <- 50
WORKERS <- max(1, min(4, detectCores() - 8))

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
cat(sprintf("M4: %d models, %d at a time, %d iterations each\n", length(jobs), WORKERS,
            ITERATIONS))

run_one <- function(job) {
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
  knots <- stats::kmeans(Z, centers = KNOTS, nstart = 5, iter.max = 50)$centers
  fit <- bkmr::kmbayes(y = y, Z = Z, X = X, iter = ITERATIONS, verbose = FALSE, varsel = TRUE,
                       knots = knots)
  selected <- (BURN_IN + 1):ITERATIONS

  pips <- bkmr::ExtractPIPs(fit, sel = selected)
  # The mixture moved from its median to each quantile, all chemicals together.
  overall <- bkmr::OverallRiskSummaries(fit, qs = seq(0.25, 0.75, by = 0.05), q.fixed = 0.5,
                                        method = "approx", sel = selected)
  # Convergence: does the second half of the chain say the same as the first?
  first <- bkmr::OverallRiskSummaries(fit, qs = 0.75, q.fixed = 0.5, method = "approx",
                                      sel = selected[seq_len(length(selected) %/% 2)])
  second <- bkmr::OverallRiskSummaries(fit, qs = 0.75, q.fixed = 0.5, method = "approx",
                                       sel = selected[-seq_len(length(selected) %/% 2)])
  at_75 <- overall[which.min(abs(overall$quantile - 0.75)), ]

  list(
    summary = data.frame(
      mixture = job$mixture, outcome = job$outcome, stratum = job$stratum,
      n = nrow(data), n_exposures = length(exposures),
      est_75_vs_50 = at_75$est, sd_75_vs_50 = at_75$sd,
      ci_low = at_75$est - 1.96 * at_75$sd, ci_high = at_75$est + 1.96 * at_75$sd,
      max_pip = max(pips$PIP), top_chemical = pips$variable[which.max(pips$PIP)],
      n_pip_over_50 = sum(pips$PIP > 0.5),
      converge_first_half = first$est, converge_second_half = second$est,
      converge_gap_sd = abs(first$est - second$est) / at_75$sd,
      iterations = ITERATIONS, knots = KNOTS
    ),
    pips = cbind(data.frame(mixture = job$mixture, outcome = job$outcome,
                            stratum = job$stratum), pips),
    overall = cbind(data.frame(mixture = job$mixture, outcome = job$outcome,
                               stratum = job$stratum), overall)
  )
}

started <- Sys.time()
fits <- mclapply(jobs, function(job) {
  result <- tryCatch(run_one(job), error = function(e) e)
  if (inherits(result, "error")) {
    message(sprintf("%s / %s / %s failed: %s", job$mixture, job$outcome, job$stratum,
                    conditionMessage(result)))
    return(NULL)
  }
  cat(sprintf("done: %-8s %-8s %-15s\n", job$mixture, job$outcome, job$stratum))
  result
}, mc.cores = WORKERS)
fits <- Filter(Negate(is.null), fits)

write.csv(do.call(rbind, lapply(fits, `[[`, "summary")), file.path(RESULTS, "m4_bkmr.csv"),
          row.names = FALSE)
write.csv(do.call(rbind, lapply(fits, `[[`, "pips")), file.path(RESULTS, "m4_bkmr_pips.csv"),
          row.names = FALSE)
write.csv(do.call(rbind, lapply(fits, `[[`, "overall")), file.path(RESULTS, "m4_bkmr_overall.csv"),
          row.names = FALSE)
cat(sprintf("\n%d of %d models finished in %.1f h\n", length(fits), length(jobs),
            as.numeric(difftime(Sys.time(), started, units = "hours"))))
print(do.call(rbind, lapply(fits, `[[`, "summary"))[, c("mixture", "outcome", "stratum",
     "est_75_vs_50", "ci_low", "ci_high", "max_pip", "top_chemical", "converge_gap_sd")],
     row.names = FALSE, digits = 3)
