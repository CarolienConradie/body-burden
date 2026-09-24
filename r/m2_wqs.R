# M2: weighted quantile sum regression (plan section 9).
#
# Quartiles, 40/60 train/validation, 100 bootstraps, 10 repeated holdouts (deviation 9), positive
# and negative directions fitted separately (WQS constrains the index to one direction, so fitting only one
# would manufacture a finding). Sampling weights are used; like qgcomp, gWQS cannot take the
# clustering and stratification, so its intervals are not design-based. M1 carries the
# design-based inference.
#
# Each fit takes hours, so the script checkpoints: every finished fit is appended to
# m2_wqs_partial.csv and a re-run skips what is already there. That is what makes a job this long
# survivable - killing it costs one fit, not the run.
#
#   Rscript r/m2_wqs.R
# writes data/results/m2_wqs.csv and m2_wqs_weights.csv

source("r/common.R")
suppressPackageStartupMessages(library(gWQS))

SEED <- 20260921
BOOTSTRAPS <- 100
REPEATED_HOLDOUTS <- 10 # deviation 9 and its amendment: 100 holdouts cost ~43 h, 20 cost ~14 h
VALIDATION <- 0.6 # 40% train / 60% validation, as pre-registered
CORES <- max(1, min(6, parallel::detectCores() - 4)) # leave the machine usable

df <- read_analytic()
mixtures <- list(
  urinary = list(block = "urinary_2013_16", matrix = "urine", pooled = TRUE),
  serum = list(block = "serum_2015_16", matrix = "serum", pooled = FALSE)
)

PARTIAL <- file.path(RESULTS, "m2_wqs_partial.csv")
PARTIAL_WEIGHTS <- file.path(RESULTS, "m2_wqs_partial_weights.csv")

done <- if (file.exists(PARTIAL)) read.csv(PARTIAL) else NULL
fit_key <- function(mixture, outcome, stratum, direction) {
  paste(mixture, outcome, stratum, direction, sep = "|")
}
already_done <- if (is.null(done)) character(0) else {
  fit_key(done$mixture, done$outcome, done$stratum, done$direction)
}
if (length(already_done)) {
  cat(sprintf("resuming: %d fits already in %s\n", length(already_done), basename(PARTIAL)))
}

append_csv <- function(path, row) {
  write.table(row, path, sep = ",", row.names = FALSE, append = file.exists(path),
              col.names = !file.exists(path), qmethod = "double")
}

results <- list()
weights_out <- list()

for (mixture_name in names(mixtures)) {
  spec <- mixtures[[mixture_name]]
  exposures <- exposures_for(spec$block, tiers = "continuous")$variable
  covariates <- c(COVARIATES, if (spec$matrix == "urine") "ln_creatinine",
                  if (spec$pooled) "cycle")
  weight_column <- if (spec$matrix == "urine") "wt_pooled" else "wt_cycle"

  for (outcome_name in PRIMARY_OUTCOMES) {
    outcome <- OUTCOMES[[outcome_name]]
    for (stratum_name in STRATA) {
      rows <- df$in_analytic_sample & df$stratum == stratum_name
      if (!spec$pooled) rows <- rows & df$cycle == "I"
      data <- df[which(rows), ]
      keep <- c(outcome$column, exposures, "RIDAGEYR", "RIDRETH3", "pir", "pir_missing",
                "DMDEDUC2", "BMXBMI", "ln_cotinine", "PHDSESN", "RIDEXMON", weight_column,
                if (spec$matrix == "urine") "ln_creatinine", if (spec$pooled) "cycle")
      data <- data[stats::complete.cases(data[, keep]), ]
      data$outcome <- log(data[[outcome$column]])
      # Normalised to mean 1: gWQS optimises a weighted likelihood, and raw NHANES weights
      # (tens of thousands) drive its objective non-finite.
      data$sampling_weight <- data[[weight_column]] / mean(data[[weight_column]])
      data$DMDEDUC2 <- droplevels(data$DMDEDUC2)
      data$RIDRETH3 <- droplevels(data$RIDRETH3)
      formula <- reformulate(c("wqs", covariates), response = "outcome")

      for (positive in c(TRUE, FALSE)) {
        direction <- ifelse(positive, "positive", "negative")
        if (fit_key(mixture_name, outcome_name, stratum_name, direction) %in% already_done) {
          cat(sprintf("skip (done): %s %s %s %s\n", mixture_name, outcome_name, stratum_name,
                      direction))
          next
        }
        fit <- tryCatch(
          gwqs(formula, mix_name = exposures, data = data, q = 4, validation = VALIDATION,
                 b = BOOTSTRAPS, rh = REPEATED_HOLDOUTS, b1_pos = positive, family = "gaussian",
                 seed = SEED, wghts = "sampling_weight", n_cores = CORES, plan_strategy =
                   "multisession"),
          error = function(e) e
        )
        if (inherits(fit, "error")) {
          warning(sprintf("%s / %s / %s / %s: %s", mixture_name, outcome_name, stratum_name,
                          direction, conditionMessage(fit)))
          next
        }
        # For a repeated-holdout fit, gWQS reports Estimate, Std. Error and the 2.5/97.5
        # percentiles across holdouts - and NO p-value. Reading column 4 as one silently returns
        # the upper bound instead, which is where the negative "p-values" in the first run came
        # from. The p-value here is derived from the across-holdout distribution and named as
        # such, so nobody mistakes it for a design-based test.
        estimate <- summary(fit)$coefficients["wqs", ]
        beta <- estimate[["Estimate"]]
        se <- estimate[["Std. Error"]]
        interval <- c(estimate[["2.5 %"]], estimate[["97.5 %"]])
        p_holdout <- 2 * stats::pnorm(-abs(beta / se))
        row <- data.frame(
          mixture = mixture_name, outcome = outcome_name, stratum = stratum_name,
          direction = direction, n = nrow(data), n_exposures = length(exposures),
          beta = beta, se = se, p_value_holdout = p_holdout,
          pct_difference = (exp(beta) - 1) * 100,
          ci_low = (exp(interval[[1]]) - 1) * 100, ci_high = (exp(interval[[2]]) - 1) * 100,
          holdout_sd = stats::sd(fit$coefmat[, "wqs"]), holdouts = REPEATED_HOLDOUTS
        )
        results[[length(results) + 1]] <- row
        append_csv(PARTIAL, row)
        mean_weights <- fit$final_weights
        weight_rows <- data.frame(
          mixture = mixture_name, outcome = outcome_name, stratum = stratum_name,
          direction = direction, variable = as.character(mean_weights[[1]]),
          weight = mean_weights[[2]]
        )
        weights_out[[length(weights_out) + 1]] <- weight_rows
        append_csv(PARTIAL_WEIGHTS, weight_rows)
        cat(sprintf("%-8s %-8s %-15s %-8s beta=%+.4f p=%.3f n=%d\n", mixture_name, outcome_name,
                    stratum_name, direction, beta, p_holdout, nrow(data)))
      }
    }
  }
}

# The finished file is whatever the checkpoint holds, including fits from earlier runs.
m2 <- if (file.exists(PARTIAL)) read.csv(PARTIAL) else do.call(rbind, results)
m2$q_value <- ave(m2$p_value_holdout, interaction(m2$outcome, m2$stratum, m2$direction),
                  FUN = function(p) p.adjust(p, method = "BH"))
write.csv(m2, file.path(RESULTS, "m2_wqs.csv"), row.names = FALSE)
weights_all <- if (file.exists(PARTIAL_WEIGHTS)) read.csv(PARTIAL_WEIGHTS) else {
  do.call(rbind, weights_out)
}
write.csv(weights_all, file.path(RESULTS, "m2_wqs_weights.csv"), row.names = FALSE)
cat(sprintf("\nwrote data/results/m2_wqs.csv (%d fits)\n", nrow(m2)))
