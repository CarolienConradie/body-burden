# EXPLORATORY, and outside the pre-registered plan on purpose.
#
# The plan excludes anyone taking a sex-hormone medication from every model. This script looks at
# exactly those people, for one reason: a reader has no way to judge "no association with
# environmental chemicals" without knowing what a real hormonal difference looks like. A hormonal
# contraceptive is one - deliberate, well understood, measured in the same survey and assay.
#
# It is descriptive. Nobody is randomised to contraception, NHANES does not record why a drug was
# prescribed, and the comparison is confounded by everything that makes someone take one. None of
# that matters for the purpose here, which is scale, not causation.
#
#   Rscript r/contraception.R
# writes data/results/contraception.csv

source("r/common.R")

OUTCOMES_HERE <- list(
  ln_TT = list(column = "LBXTST", label = "total testosterone (ng/dL)"),
  ln_E2 = list(column = "LBXEST", label = "estradiol (pg/mL)"),
  ln_SHBG = list(column = "LBXSHBG", label = "SHBG (nmol/L)")
)

df <- read_analytic()
flags <- read.csv(file.path(DERIVED, "contraception", "contraception_flags.csv"),
                  stringsAsFactors = FALSE)
df <- merge(df, flags[, c("cycle", "SEQN", "takes_sex_steroid")],
            by = c("cycle", "SEQN"), all.x = TRUE)
df$on_sex_steroid <- !is.na(df$takes_sex_steroid) &
  df$takes_sex_steroid %in% c(TRUE, "True", "true")

# Women 20-49 with a subsample-B weight, not pregnant and not breastfeeding. Menopausal status is
# deliberately not used: it is derived partly from periods, which a contraceptive changes.
df$in_comparison <- df$RIAGENDR == 2 & df$RIDAGEYR >= 20 & df$RIDAGEYR <= 49 &
  !is.na(df$WTSB2YR) & df$WTSB2YR > 0 & !df$excl_pregnant & !df$excl_breastfeeding

design <- svydesign(ids = ~SDMVPSU, strata = ~SDMVSTRA, weights = ~wt_pooled, nest = TRUE,
                    data = subset(df, !is.na(WTSB2YR) & WTSB2YR > 0))
sub <- subset(design, in_comparison)
cat(sprintf("women 20-49 in the comparison: %d, of whom %d on an oestrogen or progestogen\n",
            sum(df$in_comparison), sum(df$in_comparison & df$on_sex_steroid)))

rows <- list()
for (name in names(OUTCOMES_HERE)) {
  outcome <- OUTCOMES_HERE[[name]]
  form <- as.formula(sprintf("~log(%s)", outcome$column))
  means <- svyby(form, ~on_sex_steroid, sub, svymean, na.rm = TRUE)
  # The ratio of geometric means is the difference of the two log means, exponentiated. Taking
  # that difference with svycontrast() only gets the diagonal of the covariance matrix, so the
  # two groups would be treated as independent samples when they are subsets of one design. A
  # regression on the same design gives the contrast with a proper design-based standard error.
  fit <- svyglm(as.formula(sprintf("log(%s) ~ on_sex_steroid", outcome$column)), design = sub)
  estimate <- coef(fit)[["on_sex_steroidTRUE"]]
  se <- summary(fit)$coefficients["on_sex_steroidTRUE", "Std. Error"]
  crit <- qt(0.975, degf(sub))
  n_on <- sum(df$in_comparison & df$on_sex_steroid & !is.na(df[[outcome$column]]))
  n_off <- sum(df$in_comparison & !df$on_sex_steroid & !is.na(df[[outcome$column]]))
  rows[[length(rows) + 1]] <- data.frame(
    outcome = name, outcome_label = outcome$label,
    gm_on_medication = exp(means[means$on_sex_steroid == TRUE, 2]),
    gm_not_on_medication = exp(means[means$on_sex_steroid == FALSE, 2]),
    ratio = exp(estimate),
    ratio_ci_low = exp(estimate - crit * se), ratio_ci_high = exp(estimate + crit * se),
    pct_difference = (exp(estimate) - 1) * 100,
    pct_ci_low = (exp(estimate - crit * se) - 1) * 100,
    pct_ci_high = (exp(estimate + crit * se) - 1) * 100,
    n_on_medication = n_on, n_not_on_medication = n_off, design_df = degf(sub)
  )
}
contraception <- do.call(rbind, rows)
write.csv(contraception, file.path(RESULTS, "contraception.csv"), row.names = FALSE)

# The ruler this exists to provide: the largest environmental association anywhere in the
# pre-registered grid, next to these.
m1 <- read.csv(file.path(RESULTS, "m1_single.csv"))
primary <- m1[m1$outcome %in% PRIMARY_OUTCOMES, ]
biggest <- primary[which.max(abs(primary$pct_difference)), ]
cat(sprintf("\nlargest environmental estimate: %s, %s, %s: %+.1f%% per doubling (q = %.2f)\n",
            biggest$analyte, biggest$outcome, biggest$stratum, biggest$pct_difference,
            biggest$q_value))
print(contraception[, c("outcome", "gm_not_on_medication", "gm_on_medication", "pct_difference",
                        "pct_ci_low", "pct_ci_high", "n_on_medication", "n_not_on_medication")],
      row.names = FALSE, digits = 3)
