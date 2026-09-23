# Q4, the thyroid arm: 2011-12, the only cycle with both thyroid function and these exposures
# (plan section 4, clarification C12).
#
# Same single-chemical design as M1: survey-weighted linear models, one per exposure x outcome x
# sex, ln outcomes, design degrees of freedom (deviation 8), Benjamini-Hochberg within each
# (outcome, sex). Thyroid medication users and antibody-positive participants are already
# excluded in the analytic table; sensitivity S7 puts the antibody-positive ones back.
#
#   Rscript r/thyroid.R
# writes data/results/thyroid.csv

source("r/common.R")

# C18: the plan writes "ln TSH" and then names the other four without a transform. All five are
# positive and right-skewed, so all five are modelled on the ln scale, which also keeps every
# estimate on one scale (% difference per doubling).
THYROID <- list(
  ln_TSH = list(column = "LBXTSH1", label = "TSH (mIU/L)"),
  ln_FT4 = list(column = "LBXT4F", label = "free T4 (ng/dL)"),
  ln_TT4 = list(column = "LBXTT4", label = "total T4 (ug/dL)"),
  ln_FT3 = list(column = "LBXT3F", label = "free T3 (pg/mL)"),
  ln_TT3 = list(column = "LBXTT3", label = "total T3 (ng/dL)")
)
SEXES <- c("men", "women")

df <- read_analytic("nhanes_thyroid")
design <- svydesign(ids = ~SDMVPSU, strata = ~SDMVSTRA, weights = ~wt_cycle, nest = TRUE,
                    data = subset(df, !is.na(WTSA2YR) & WTSA2YR > 0))
cat(sprintf("thyroid arm: %d in the analytic sample, design df %d\n",
            sum(df$in_analytic_sample), degf(design)))

tiers <- detection()$thyroid_arm_2011_12
exposures <- rbind(
  transform(tiers$urinary[tiers$urinary$tier %in% c("continuous", "binary"), ], matrix = "urine"),
  transform(tiers$serum[tiers$serum$tier %in% c("continuous", "binary"), ], matrix = "serum")
)

# S7 re-runs the whole grid with thyroid-antibody-positive participants kept in.
GRIDS <- list(S0 = "primary (antibody-positive excluded)",
              S7 = "antibody-positive participants kept")

results <- list()
for (grid in names(GRIDS)) {
for (i in seq_len(nrow(exposures))) {
  exposure <- exposures[i, ]
  for (outcome_name in names(THYROID)) {
    outcome <- THYROID[[outcome_name]]
    for (sex in SEXES) {
      sub <- if (grid == "S0") {
        subset(design, in_analytic_sample & stratum == sex)
      } else {
        subset(design, (in_analytic_sample | (antibody_positive & !excl_pregnant &
               !uses_thyroid_drug & RIDAGEYR >= 20 & has_thyroid)) & stratum == sex)
      }
      # One cycle, so no cycle term; creatinine only for the urinary exposures.
      formula <- model_formula(outcome$column, exposure$variable, exposure$tier,
                               exposure$matrix, pooled = FALSE)
      fit <- tryCatch(svyglm(formula, design = sub), error = function(e) e)
      if (inherits(fit, "error")) {
        warning(sprintf("%s / %s / %s: %s", outcome_name, exposure$variable, sex,
                        conditionMessage(fit)))
        next
      }
      row <- percent_difference(fit, exposure_term(exposure$variable, exposure$tier))
      if (is.null(row)) next
      results[[length(results) + 1]] <- cbind(
        data.frame(sensitivity = grid, sensitivity_label = GRIDS[[grid]], outcome = outcome_name, outcome_label = outcome$label,
                   variable = exposure$variable, analyte = exposure$analyte,
                   tier = exposure$tier, matrix = exposure$matrix, stratum = sex,
                   scale = ifelse(exposure$tier == "continuous", "per doubling",
                                  "detected vs not")),
        row
      )
    }
  }
}
}

thyroid <- do.call(rbind, results)
thyroid$q_value <- ave(thyroid$p_value,
                       interaction(thyroid$sensitivity, thyroid$outcome, thyroid$stratum),
                       FUN = function(p) p.adjust(p, method = "BH"))
thyroid <- thyroid[order(thyroid$outcome, thyroid$stratum, thyroid$p_value), ]
write.csv(thyroid, file.path(RESULTS, "thyroid.csv"), row.names = FALSE)
cat(sprintf("wrote data/results/thyroid.csv (%d estimates)\n", nrow(thyroid)))

hits <- thyroid[which(thyroid$q_value < 0.05), ]
cat(sprintf("%d of %d estimates have q < 0.05\n", nrow(hits), nrow(thyroid)))
print(table(thyroid$sensitivity, thyroid$q_value < 0.05))
if (nrow(hits)) {
  print(hits[, c("sensitivity", "outcome", "stratum", "analyte", "pct_difference", "ci_low", "ci_high",
                 "p_value", "q_value", "n")], row.names = FALSE, digits = 3)
} else {
  print(head(thyroid[, c("outcome", "stratum", "analyte", "pct_difference", "ci_low", "ci_high",
                         "p_value", "q_value", "n")], 8), row.names = FALSE, digits = 3)
}
