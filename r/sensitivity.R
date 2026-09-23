# Sensitivity analyses S1-S11 (plan section 11, plus S11 from deviation 8).
#
# Each one changes exactly one thing about the primary M1 grid and re-fits it, so the comparison
# is like for like. The output stacks them with the primary estimates in one file, keyed by
# `sensitivity`, which is what makes "the finding holds / doesn't hold" checkable rather than
# asserted.
#
#   Rscript r/sensitivity.R
# writes data/results/sensitivity.csv and sensitivity_summary.csv

source("r/common.R")

set.seed(20260921)
IMPUTATIONS <- 20

df <- read_analytic()
runs <- list()
record <- function(id, description, result) {
  result$sensitivity <- id
  result$description <- description
  runs[[length(runs) + 1]] <<- result
  cat(sprintf("%-4s %-52s %d estimates\n", id, description, nrow(result)))
}

record("S0", "primary (pre-registered)", fit_grid(df))

record("S1", "drop BMI", fit_grid(df, covariates = setdiff(COVARIATES, "splines::ns(BMXBMI, 3)")))

# S2: below-LOD exposure values are imputed from a left-censored log-normal instead of the
# NHANES LOD/sqrt(2) fill. NHANES stores that fill, so the LOD itself is value * sqrt(2).
impute_below_lod <- function(df, exposures) {
  for (v in exposures) {
    below <- which(!is.na(df[[v]]) & df[[paste0(v, "_detected")]] %in% FALSE)
    if (!length(below)) next
    lod <- stats::median(df[[v]][below], na.rm = TRUE) * sqrt(2)
    detected <- df[[v]][which(df[[paste0(v, "_detected")]] %in% TRUE)]
    if (length(detected) < 30) next
    logs <- log(detected)
    # Truncated draw below the LOD from the log-normal fitted to the detected values.
    upper <- stats::pnorm(log(lod), mean(logs), stats::sd(logs))
    draws <- stats::qnorm(stats::runif(length(below), 1e-6, max(upper, 1e-5)),
                          mean(logs), stats::sd(logs))
    df[[v]][below] <- exp(draws)
  }
  df
}
exposures_all <- c(exposures_for("urinary_2013_16")$variable,
                   exposures_for("serum_2015_16")$variable)
imputed <- lapply(seq_len(IMPUTATIONS), function(i) fit_grid(impute_below_lod(df, exposures_all)))
key <- function(x) paste(x$outcome, x$variable, x$stratum, sep = "|")
s2 <- imputed[[1]]
for (i in seq_len(nrow(s2))) {
  betas <- vapply(imputed, function(r) r$beta[i], numeric(1))
  ses <- vapply(imputed, function(r) r$se[i], numeric(1))
  # Rubin's rules, written out: total variance is the within-imputation variance plus the
  # between-imputation variance with the finite-m correction.
  m <- length(betas)
  within <- mean(ses^2)
  between <- stats::var(betas)
  beta <- mean(betas)
  se <- sqrt(within + (1 + 1 / m) * between)
  crit <- stats::qt(0.975, s2$design_df[i])
  s2$beta[i] <- beta
  s2$se[i] <- se
  s2$pct_difference[i] <- (exp(beta) - 1) * 100
  s2$ci_low[i] <- (exp(beta - crit * se) - 1) * 100
  s2$ci_high[i] <- (exp(beta + crit * se) - 1) * 100
  s2$p_value[i] <- 2 * stats::pt(-abs(beta / se), s2$design_df[i])
}
s2$q_value <- ave(s2$p_value, interaction(s2$outcome, s2$stratum),
                  FUN = function(p) p.adjust(p, method = "BH"))
record("S2", sprintf("below-LOD multiple imputation (%d draws)", IMPUTATIONS), s2)

record("S3", "creatinine-standardised exposures",
       fit_grid(apply_dilution(df, "creatinine_standardised"),
                transform = "creatinine_standardised"))
record("S4", "covariate-adjusted creatinine standardisation",
       fit_grid(apply_dilution(df, "covariate_adjusted"), transform = "covariate_adjusted"))
record("S5", "exclude creatinine < 10 or > 370 mg/dL",
       fit_grid(df, filter = function(d) is.na(d$URXUCR) | (d$URXUCR >= 10 & d$URXUCR <= 370)))

# S6: women whose menopausal status can't be told are held out of the primary models; put them
# into each stratum in turn and see whether anything moves.
for (target in c("premenopausal", "postmenopausal")) {
  record(paste0("S6_", substr(target, 1, 3)),
         sprintf("unknown-status women counted as %s", target),
         fit_grid(df, strata_map = function(d) {
           ifelse(d$stratum == "women_unknown_status", target, d$stratum)
         }))
}

record("S9", "unweighted", fit_grid(df, weighted = FALSE))
# The session term is constant once only morning participants are kept, so it comes out.
record("S10", "morning exam session only (testosterone)",
       fit_grid(df, covariates = setdiff(COVARIATES, "PHDSESN"),
                filter = function(d) d$PHDSESN == "0", outcomes = "ln_TT"))

# S11 (deviation 8): a leaner covariate set, which keeps the residual degrees of freedom positive.
LEAN <- c("RIDAGEYR", "I(RIDAGEYR^2)", "RIDRETH3", "pir", "pir_missing", "DMDEDUC2", "BMXBMI",
          "I(BMXBMI^2)", "ln_cotinine", "PHDSESN", "RIDEXMON")
record("S11", "lean covariates (positive residual df)", fit_grid(df, covariates = LEAN))

# S8: the 2013-14 PFOA and PFOS from the surplus-serum file, which the plan keeps out of the
# primary mixture because they carry their own subsample and weight (decision 5).
s8_rows <- list()
s8_design <- svydesign(ids = ~SDMVPSU, strata = ~SDMVSTRA, weights = ~WTSSBH2Y, nest = TRUE,
                       data = subset(df, cycle == "H" & !is.na(WTSSBH2Y) & WTSSBH2Y > 0))
for (variable in c("PFOA_ss", "PFOS_ss")) {
  for (outcome_name in PRIMARY_OUTCOMES) {
    for (stratum_name in STRATA) {
      sub <- subset(s8_design, in_analytic_sample & stratum == stratum_name)
      formula <- reformulate(c(sprintf("log2(%s)", variable), COVARIATES),
                             response = sprintf("log(%s)", OUTCOMES[[outcome_name]]$column))
      fit <- tryCatch(svyglm(formula, design = sub), error = function(e) e)
      if (inherits(fit, "error")) next
      estimate <- percent_difference(fit, sprintf("log2(%s)", variable))
      if (is.null(estimate)) next
      s8_rows[[length(s8_rows) + 1]] <- cbind(
        data.frame(outcome = outcome_name, variable = variable,
                   analyte = ifelse(variable == "PFOA_ss", "PFOA (2013-14 surplus serum)",
                                    "PFOS (2013-14 surplus serum)"),
                   tier = "continuous", matrix = "serum", stratum = stratum_name),
        estimate
      )
    }
  }
}
s8 <- do.call(rbind, s8_rows)
s8$q_value <- ave(s8$p_value, interaction(s8$outcome, s8$stratum),
                  FUN = function(p) p.adjust(p, method = "BH"))
record("S8", "2013-14 PFOA/PFOS from surplus serum", s8)

sensitivity <- do.call(rbind, runs)
write.csv(sensitivity, file.path(RESULTS, "sensitivity.csv"), row.names = FALSE)

# How much does each variant move the primary estimates? Report the spread, not one example.
primary <- sensitivity[sensitivity$sensitivity == "S0", ]
primary_key <- key(primary)
summary_rows <- list()
for (id in setdiff(unique(sensitivity$sensitivity), "S0")) {
  variant <- sensitivity[sensitivity$sensitivity == id, ]
  matched <- match(key(variant), primary_key)
  ok <- !is.na(matched)
  # S8 adds exposures the primary grid does not contain, so there is nothing to difference
  # against: it is reported on its own terms, not as a shift.
  change <- if (any(ok)) variant$pct_difference[ok] - primary$pct_difference[matched[ok]] else NA_real_
  summary_rows[[length(summary_rows) + 1]] <- data.frame(
    sensitivity = id, description = variant$description[1], n_estimates = nrow(variant),
    comparable = any(ok),
    median_abs_change_pct = if (any(ok)) stats::median(abs(change)) else NA_real_,
    max_abs_change_pct = if (any(ok)) max(abs(change)) else NA_real_,
    sign_flips = if (any(ok)) {
      sum(sign(variant$pct_difference[ok]) != sign(primary$pct_difference[matched[ok]]))
    } else NA_integer_,
    q_under_05 = sum(variant$q_value < 0.05, na.rm = TRUE),
    primary_q_under_05 = if (any(ok)) sum(primary$q_value[matched[ok]] < 0.05, na.rm = TRUE)
      else NA_integer_
  )
}
sensitivity_summary <- do.call(rbind, summary_rows)
write.csv(sensitivity_summary, file.path(RESULTS, "sensitivity_summary.csv"), row.names = FALSE)
cat("\n")
print(sensitivity_summary, row.names = FALSE, digits = 3)
