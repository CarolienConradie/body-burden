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
