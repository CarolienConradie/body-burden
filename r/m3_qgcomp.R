# M3: quantile g-computation (plan section 9).
#
# psi is the change in the ln outcome when every exposure in the mixture moves up one quartile
# together, reported here as a % difference. The mixture is exactly the >= 70%-detected list
# fixed in docs/evidence/exposure_detection.json before any model ran.
#
# Sampling weights are used; qgcomp cannot take the full survey design, so its intervals ignore
# clustering and stratification. That is a limitation of the method, stated in the report, and
# it is why M1 (which is design-based) carries the single-chemical inference.
#
#   Rscript r/m3_qgcomp.R
# writes data/results/m3_qgcomp.csv (overall effect) and m3_qgcomp_weights.csv (per chemical)

source("r/common.R")
suppressPackageStartupMessages(library(qgcomp))

set.seed(20260921) # same seed as the plan gives BKMR, so every stochastic step is reproducible
BOOTSTRAPS <- 500

df <- read_analytic()
mixtures <- list(
  urinary = list(block = "urinary_2013_16", matrix = "urine", pooled = TRUE),
  serum = list(block = "serum_2015_16", matrix = "serum", pooled = FALSE)
)

analytic_subset <- function(spec, stratum_name) {
  rows <- df$in_analytic_sample & df$stratum == stratum_name
  if (!spec$pooled) rows <- rows & df$cycle == "I"
  df[which(rows), ]
}

covariate_terms <- function(spec) {
  terms <- COVARIATES
  if (spec$matrix == "urine") terms <- c(terms, "ln_creatinine")
  if (spec$pooled) terms <- c(terms, "cycle")
  terms
}

results <- list()
weights_out <- list()

for (mixture_name in names(mixtures)) {
  spec <- mixtures[[mixture_name]]
  exposures <- exposures_for(spec$block, tiers = "continuous")$variable
  for (outcome_name in PRIMARY_OUTCOMES) {
    outcome <- OUTCOMES[[outcome_name]]
    for (stratum_name in STRATA) {
      data <- analytic_subset(spec, stratum_name)
      weight_column <- if (spec$matrix == "urine") "wt_pooled" else "wt_cycle"
      keep <- c(outcome$column, exposures, "RIDAGEYR", "RIDRETH3", "pir", "pir_missing",
                "DMDEDUC2", "BMXBMI", "ln_cotinine", "PHDSESN", "RIDEXMON", weight_column,
                if (spec$matrix == "urine") "ln_creatinine", if (spec$pooled) "cycle")
      data <- data[stats::complete.cases(data[, keep]), ]
      data$outcome <- log(data[[outcome$column]])
      data$sampling_weight <- data[[weight_column]]
      formula <- reformulate(c(exposures, covariate_terms(spec)), response = "outcome")

      fit <- tryCatch(
        qgcomp.glm.noboot(formula, expnms = exposures, data = data, q = 4,
                          weights = data$sampling_weight, family = gaussian()),
        error = function(e) e
      )
      if (inherits(fit, "error")) {
        warning(sprintf("%s / %s / %s: %s", mixture_name, outcome_name, stratum_name,
                        conditionMessage(fit)))
        next
      }
      # The bootstrap version also tests whether a linear mixture term is enough.
      boot <- tryCatch(
        qgcomp.glm.boot(formula, expnms = exposures, data = data, q = 4,
                        weights = data$sampling_weight, family = gaussian(), B = BOOTSTRAPS,
                        seed = 20260921),
        error = function(e) e
      )
      boot_ok <- !inherits(boot, "error")

      ci <- fit$ci
      results[[length(results) + 1]] <- data.frame(
        mixture = mixture_name, outcome = outcome_name, stratum = stratum_name,
        n = nrow(data), n_exposures = length(exposures),
        psi = unname(fit$psi), pct_difference = (exp(unname(fit$psi)) - 1) * 100,
        ci_low = (exp(ci[1]) - 1) * 100, ci_high = (exp(ci[2]) - 1) * 100,
        p_value = unname(fit$pval[2]),
        psi_boot = if (boot_ok) unname(boot$psi) else NA_real_,
        pct_difference_boot = if (boot_ok) (exp(unname(boot$psi)) - 1) * 100 else NA_real_,
        ci_low_boot = if (boot_ok) (exp(boot$ci[1]) - 1) * 100 else NA_real_,
        ci_high_boot = if (boot_ok) (exp(boot$ci[2]) - 1) * 100 else NA_real_,
        nonlinearity_p = if (boot_ok && !is.null(boot$pval)) unname(boot$pval[2]) else NA_real_
      )

      weights <- c(fit$pos.weights, fit$neg.weights)
      weights_out[[length(weights_out) + 1]] <- data.frame(
        mixture = mixture_name, outcome = outcome_name, stratum = stratum_name,
        variable = names(weights), weight = unname(weights),
        direction = c(rep("positive", length(fit$pos.weights)),
                      rep("negative", length(fit$neg.weights)))
      )
      cat(sprintf("%-8s %-8s %-15s psi=%+.4f  n=%d\n", mixture_name, outcome_name, stratum_name,
                  unname(fit$psi), nrow(data)))
    }
  }
}

m3 <- do.call(rbind, results)
m3$q_value <- ave(m3$p_value, interaction(m3$outcome, m3$stratum),
                  FUN = function(p) p.adjust(p, method = "BH"))
write.csv(m3, file.path(RESULTS, "m3_qgcomp.csv"), row.names = FALSE)
write.csv(do.call(rbind, weights_out), file.path(RESULTS, "m3_qgcomp_weights.csv"),
          row.names = FALSE)
cat(sprintf("\nwrote data/results/m3_qgcomp.csv (%d mixture models)\n", nrow(m3)))
print(m3[, c("mixture", "outcome", "stratum", "pct_difference", "ci_low", "ci_high", "p_value",
             "n")], row.names = FALSE, digits = 3)
