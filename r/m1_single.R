# M1: one survey-weighted linear model per exposure x outcome x stratum (plan section 9).
# Outcomes are ln-transformed, so a coefficient becomes a % difference per doubling of exposure
# (continuous exposures) or per detection (the 30-70% band). Benjamini-Hochberg q-values are
# computed within each (outcome, stratum), as pre-registered.
#
#   Rscript r/m1_single.R
# writes data/results/m1_single.csv

source("r/common.R")

df <- read_analytic()
designs <- list(urine = design_for(df, "urine"), serum = design_for(df, "serum"))
exposures <- rbind(
  transform(exposures_for("urinary_2013_16"), matrix = "urine", pooled = TRUE),
  transform(exposures_for("serum_2015_16"), matrix = "serum", pooled = FALSE)
)
cat(sprintf("M1: %d exposures x %d outcomes x %d strata\n",
            nrow(exposures), length(OUTCOMES), length(STRATA)))

# Share of the outcome below the LOD in a stratum: a ln-scale estimate on a heavily censored
# outcome is fragile, and the report says so wherever it happens (C16).
below_lod_share <- function(outcome, stratum_name) {
  if (is.na(outcome$flag)) return(NA_real_)
  in_stratum <- df$in_analytic_sample & df$stratum == stratum_name
  mean(df[[outcome$flag]][in_stratum] == 1, na.rm = TRUE)
}

fit_one <- function(design, outcome_name, exposure, stratum_name) {
  outcome <- OUTCOMES[[outcome_name]]
  # `stratum` here is the column in the design; `stratum_name` is the value being selected.
  sub <- subset(design, in_analytic_sample & stratum == stratum_name)
  formula <- model_formula(outcome$column, exposure$variable, exposure$tier,
                           exposure$matrix, exposure$pooled)
  fit <- tryCatch(svyglm(formula, design = sub), error = function(e) e)
  if (inherits(fit, "error")) {
    warning(sprintf("%s / %s / %s: %s", outcome_name, exposure$variable, stratum_name,
                    conditionMessage(fit)))
    return(NULL)
  }
  row <- percent_difference(fit, exposure_term(exposure$variable, exposure$tier))
  if (is.null(row)) return(NULL)
  cbind(
    data.frame(outcome = outcome_name, outcome_label = outcome$label,
               variable = exposure$variable, analyte = exposure$analyte,
               tier = exposure$tier, matrix = exposure$matrix, stratum = stratum_name,
               scale = ifelse(exposure$tier == "continuous", "per doubling", "detected vs not"),
               outcome_below_lod = below_lod_share(outcome, stratum_name)),
    row
  )
}

results <- list()
for (i in seq_len(nrow(exposures))) {
  exposure <- exposures[i, ]
  for (outcome_name in names(OUTCOMES)) {
    for (stratum_name in STRATA) {
      results[[length(results) + 1]] <- fit_one(designs[[exposure$matrix]], outcome_name,
                                                exposure, stratum_name)
    }
  }
}
m1 <- do.call(rbind, results)

# Multiplicity: BH within each (outcome, stratum), primary outcomes only. The secondary
# outcomes are descriptive, so they are not part of the correction.
m1$q_value <- NA_real_
primary <- m1$outcome %in% PRIMARY_OUTCOMES
m1$q_value[primary] <- ave(m1$p_value[primary],
                           interaction(m1$outcome[primary], m1$stratum[primary]),
                           FUN = function(p) p.adjust(p, method = "BH"))

m1 <- m1[order(m1$outcome, m1$stratum, m1$p_value), ]
primary <- m1$outcome %in% PRIMARY_OUTCOMES
write.csv(m1, file.path(RESULTS, "m1_single.csv"), row.names = FALSE)
cat(sprintf("wrote %s (%d estimates)\n", file.path("data", "results", "m1_single.csv"), nrow(m1)))

hits <- m1[which(primary & m1$q_value < 0.05), ]
cat(sprintf("%d of %d primary estimates have q < 0.05 (%d could not be estimated)\n",
            nrow(hits), sum(primary), sum(primary & is.na(m1$p_value))))
if (nrow(hits)) {
  print(hits[, c("outcome", "stratum", "analyte", "pct_difference", "ci_low", "ci_high",
                 "p_value", "q_value", "n")], row.names = FALSE)
}
