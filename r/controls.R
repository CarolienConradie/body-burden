# Can this analysis find an association that is really there?
#
# r/validate.R already checks the survey pipeline against biology nobody disputes (testosterone
# falls with age, SHBG falls with BMI). Those checks use plain svyglm calls, so they test the
# DATA and the DESIGN. They do not test the estimation path M1 actually runs: model_formula(),
# the pre-registered covariate set, the log2 exposure scale, percent_difference() and the design
# degrees of freedom. A null produced by that path is only believable if the same path can
# produce a non-null.
#
# POSITIVE CONTROL. Serum cotinine is promoted from covariate to exposure and run through the
# identical path. Smoking and total testosterone in men is the right benchmark: it is replicated
# in these very cycles (Scientific Reports 2024, NHANES 2011-2016, n = 7,797: beta 0.05, 95% CI
# 0.02-0.09 for cotinine against total testosterone, adjusted). That is the one pre-stated
# pass/fail criterion here.
#
# SHBG and estradiol are reported alongside it WITHOUT a pass/fail criterion, on purpose: the
# literature on smoking and SHBG is inconsistent (some NHANES analyses find higher SHBG in
# smokers, others no difference), so asserting a direction would be inventing a known answer.
#
# NEGATIVE CONTROL. A sham exposure drawn at random, with the same marginal distribution as a
# real one, through the same path. It must come back null. This is a plumbing check; the
# calibration of the whole 180-estimate grid under the null is measured properly in r/permute.R.
#
#   Rscript r/controls.R
# writes data/results/controls.json

source("r/common.R")

SEED <- 20260921L
df <- read_analytic()
# Cotinine is the exposure here, so it cannot also be a covariate.
COVARIATES_WITHOUT_COTININE <- setdiff(COVARIATES, "ln_cotinine")

fit_control <- function(design, outcome_name, term, stratum_name, covariates) {
  outcome <- OUTCOMES[[outcome_name]]
  sub <- subset(design, in_analytic_sample & stratum == stratum_name)
  formula <- reformulate(c(term, covariates, "ln_creatinine", "cycle"),
                         response = sprintf("log(%s)", outcome$column))
  fit <- tryCatch(svyglm(formula, design = sub), error = function(e) e)
  if (inherits(fit, "error")) return(NULL)
  percent_difference(fit, term)
}

checks <- list()
record <- function(control, name, row, expectation, passed) {
  checks[[length(checks) + 1]] <<- list(
    control = control, check = name,
    pct_difference = round(row$pct_difference, 3),
    ci_low = round(row$ci_low, 3), ci_high = round(row$ci_high, 3),
    p_value = signif(row$p_value, 3), n = row$n,
    expectation = expectation, passed = if (is.na(passed)) NA else isTRUE(passed)
  )
  cat(sprintf("%-46s %+8.2f%% [%+7.2f, %+7.2f] p=%6.4f  %s\n", name, row$pct_difference,
              row$ci_low, row$ci_high, row$p_value,
              if (is.na(passed)) "[reported only]" else if (isTRUE(passed)) "PASS" else "FAIL"))
}

design <- design_for(df, "urine")

# --- positive control -------------------------------------------------------------------------
cat("Positive control: serum cotinine through the M1 estimation path\n")
tt_men <- fit_control(design, "ln_TT", "log2(LBXCOT)", "men", COVARIATES_WITHOUT_COTININE)
if (is.null(tt_men)) stop("the positive control did not fit: the estimation path is broken")
record("positive", "cotinine vs total testosterone, men", tt_men,
       "positive and significant (replicated in NHANES 2011-2016)",
       tt_men$pct_difference > 0 && tt_men$p_value < 0.05)

for (outcome_name in c("ln_SHBG", "ln_E2")) {
  for (stratum_name in STRATA) {
    row <- fit_control(design, outcome_name, "log2(LBXCOT)", stratum_name,
                       COVARIATES_WITHOUT_COTININE)
    if (is.null(row)) next
    record("context", sprintf("cotinine vs %s, %s", OUTCOMES[[outcome_name]]$label, stratum_name),
           row, "no pre-stated direction (literature inconsistent)", NA)
  }
}

# --- negative control -------------------------------------------------------------------------
# Same marginal distribution as benzophenone-3, drawn independently of everything else.
cat("\nNegative control: a sham exposure with no relationship to anything\n")
set.seed(SEED)
df$SHAM <- sample(df$URXBP3)
sham_design <- design_for(df, "urine")
for (outcome_name in PRIMARY_OUTCOMES) {
  row <- fit_control(sham_design, outcome_name, "log2(SHAM)", "men", COVARIATES)
  if (is.null(row)) next
  record("negative", sprintf("sham exposure vs %s, men", OUTCOMES[[outcome_name]]$label), row,
         "interval spans zero", row$ci_low < 0 && row$ci_high > 0)
}

graded <- Filter(function(c) !is.na(c$passed), checks)
failed <- sum(!vapply(graded, function(c) isTRUE(c$passed), logical(1)))
result <- list(
  generated_at = format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"),
  note = paste("Positive and negative controls run through the same estimation path as M1",
               "(model_formula, the pre-registered covariate set, log2 exposure,",
               "percent_difference, design degrees of freedom). The positive control has one",
               "pre-stated criterion: cotinine against total testosterone in men, replicated in",
               "NHANES 2011-2016. SHBG and estradiol are reported without a criterion because",
               "the literature on smoking and those hormones is inconsistent."),
  checks = checks
)
writeLines(jsonlite::toJSON(result, auto_unbox = TRUE, pretty = TRUE, na = "null"),
           file.path(RESULTS, "controls.json"))
cat(sprintf("\n%d checks (%d graded), %d failed\n", length(checks), length(graded), failed))
if (failed > 0) quit(status = 1)
