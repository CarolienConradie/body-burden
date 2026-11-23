# Unit checks for the helpers in common.R. Deliberately plain R - no test framework, so nothing
# extra has to be pinned. `make analysis` runs this before any model, so a broken helper stops
# the analysis rather than quietly changing every estimate in it.
#
#   Rscript r/test_helpers.R

source("r/common.R")

failures <- 0
checks <- 0
check <- function(description, expression) {
  ok <- isTRUE(tryCatch(expression, error = function(e) conditionMessage(e)))
  cat(sprintf("%-62s %s\n", description, if (ok) "ok" else "FAIL"))
  checks <<- checks + 1
  if (!ok) failures <<- failures + 1
}

# --- exposure terms and formulas -------------------------------------------------------------
check("continuous exposures enter as log2, so beta is per doubling",
      exposure_term("URXBP3", "continuous") == "log2(URXBP3)")
check("binary exposures enter as the detection flag",
      exposure_term("URXBPF", "binary") == "URXBPF_detected")

pooled <- model_formula("LBXTST", "URXBP3", "continuous", "urine", pooled = TRUE)
single <- model_formula("LBXTST", "PFOA", "continuous", "serum", pooled = FALSE)
check("urinary models carry the creatinine covariate",
      "ln_creatinine" %in% all.vars(pooled))
check("serum models do not carry creatinine",
      !"ln_creatinine" %in% all.vars(single))
check("pooled models carry a cycle term, single-cycle models do not",
      "cycle" %in% all.vars(pooled) && !"cycle" %in% all.vars(single))
check("the outcome is modelled on the log scale",
      identical(deparse(pooled[[2]]), "log(LBXTST)"))
check("every pre-registered covariate reaches the formula",
      all(c("RIDAGEYR", "RIDRETH3", "pir", "pir_missing", "DMDEDUC2", "BMXBMI", "ln_cotinine",
            "PHDSESN", "RIDEXMON") %in% all.vars(pooled)))

# --- percent difference ----------------------------------------------------------------------
# A fake fit whose design has a known degrees of freedom, so the arithmetic can be checked
# against a hand calculation rather than against itself.
fake_fit <- function(beta, se, design_df) {
  coefficients <- matrix(c(beta, se, beta / se, 2 * pt(-abs(beta / se), design_df)), nrow = 1,
                         dimnames = list("log2(URXBP3)",
                                         c("Estimate", "Std. Error", "t value", "Pr(>|t|)")))
  structure(list(coefficients = coefficients, design_df = design_df),
            class = "fake_svyglm")
}
summary.fake_svyglm <- function(object, ...) object
degf.fake_svyglm <- function(x, ...) x$design_df
assign("degf", function(x, ...) UseMethod("degf"), envir = globalenv())
assign("degf.default", survey::degf, envir = globalenv())
assign("degf.fake_svyglm", degf.fake_svyglm, envir = globalenv())
assign("df.residual.fake_svyglm", function(object, ...) object$design_df - 20, envir = globalenv())
assign("nobs.fake_svyglm", function(object, ...) 1500L, envir = globalenv())
fit <- fake_fit(beta = log(1.10), se = 0.02, design_df = 30)
fit$survey.design <- fit
result <- percent_difference(fit, "log2(URXBP3)")

check("a beta of log(1.10) is reported as a 10% difference",
      abs(result$pct_difference - 10) < 1e-8)
check("the interval uses the design degrees of freedom (deviation 8)",
      abs(result$ci_low - ((exp(log(1.10) - qt(0.975, 30) * 0.02) - 1) * 100)) < 1e-8)
check("the interval brackets the point estimate",
      result$ci_low < result$pct_difference && result$pct_difference < result$ci_high)
check("both degrees of freedom are reported, so the cost is visible",
      result$design_df == 30 && result$residual_df == 10)
check("the p-value agrees with the interval it is printed next to",
      (result$p_value < 0.05) == (result$ci_low > 0 || result$ci_high < 0))

# A null result must come back as one.
null_fit <- fake_fit(beta = 0.001, se = 0.02, design_df = 30)
null_fit$survey.design <- null_fit
null_result <- percent_difference(null_fit, "log2(URXBP3)")
check("a beta near zero gives an interval spanning zero and a large p",
      null_result$ci_low < 0 && null_result$ci_high > 0 && null_result$p_value > 0.5)

# --- what this study could have detected -----------------------------------------------------
# The round-trip check: feed the computed MDE back into the power function it was solved from.
# If the arithmetic is right, a true effect of exactly that size is rejected with exactly the
# requested probability.
power_at <- function(beta, se, df, alpha = 0.05) {
  crit <- qt(1 - alpha / 2, df)
  ncp <- beta / se
  pt(-crit, df, ncp) + pt(crit, df, ncp, lower.tail = FALSE)
}

for (case in list(list(se = 0.01, df = 30), list(se = 0.05, df = 15), list(se = 0.2, df = 6))) {
  mde <- minimum_detectable_effect(case$se, case$df)
  check(sprintf("an effect of exactly the MDE is found 80%% of the time (se=%g, df=%d)",
                case$se, case$df),
        abs(power_at(mde, case$se, case$df, 0.05) - 0.80) < 1e-6)
}
check("90% power needs a larger effect than 80%",
      minimum_detectable_effect(0.01, 30, power = 0.90) >
        minimum_detectable_effect(0.01, 30, power = 0.80))
check("a stricter alpha needs a larger effect",
      minimum_detectable_effect(0.01, 30, alpha = 0.0025) >
        minimum_detectable_effect(0.01, 30, alpha = 0.05))
check("the detectable effect scales with the standard error",
      abs(minimum_detectable_effect(0.02, 30) - 2 * minimum_detectable_effect(0.01, 30)) < 1e-9)
check("fewer degrees of freedom need a larger effect",
      minimum_detectable_effect(0.01, 6) > minimum_detectable_effect(0.01, 30))

# The usual (t_alpha + t_power) * se approximation should be close, and optimistic (smaller).
approximation <- (qt(0.975, 6) + qt(0.80, 6)) * 0.05
exact <- minimum_detectable_effect(0.05, 6)
check("the exact solve is a little larger than the textbook approximation at low df",
      exact > approximation && (exact - approximation) / exact < 0.10)

check("the helper is vectorised over estimates and their degrees of freedom",
      identical(length(minimum_detectable_effect(c(0.01, 0.02, 0.03), c(30, 30, 15))), 3L))
check("an unusable standard error or degrees of freedom gives NA, not a number",
      all(is.na(minimum_detectable_effect(c(NA, 0.01, 0.01), c(30, NA, 0)))))

check("the percent scale is the same transform the estimates use",
      abs(mde_percent(0.01, 30) - ((exp(minimum_detectable_effect(0.01, 30)) - 1) * 100)) < 1e-12)

# The BH rung an estimate must clear when nothing else in its family is significant.
check("BH at q=0.05 in a family of 20 demands p <= 0.0025",
      abs(bh_threshold(0.05, 20) - 0.0025) < 1e-12)
check("a family of one is just the nominal level",
      abs(bh_threshold(0.05, 1) - 0.05) < 1e-12)

# --- detection tiers -------------------------------------------------------------------------
urinary <- exposures_for("urinary_2013_16")
check("the exposure list is read from the committed detection file",
      nrow(urinary) > 0 && all(c("variable", "tier") %in% names(urinary)))
check("only continuous and binary exposures are modelled",
      all(urinary$tier %in% c("continuous", "binary")))
check("descriptive-tier exposures are excluded from modelling",
      !"URXBUP" %in% urinary$variable)
check("continuous means at least 70% detected, as the plan defines it",
      all(urinary$detected_fraction[urinary$tier == "continuous"] >= 0.70))
check("binary means between 30% and 70% detected",
      all(urinary$detected_fraction[urinary$tier == "binary"] >= 0.30 &
            urinary$detected_fraction[urinary$tier == "binary"] < 0.70))

cat(sprintf("\n%d checks, %d failed\n", checks, failures))
if (failures > 0) quit(status = 1)
