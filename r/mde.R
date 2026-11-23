# What could this study have found? A minimum-detectable-effect analysis for every primary
# estimate (plan section 13 reports a null as a finding; this is what makes that null readable).
#
# A null is only informative if the model could have detected the effect it is ruling out. For
# every estimate this computes the smallest effect that model would have rejected 80% of the
# time, at two thresholds:
#
#   nominal   alpha = 0.05, the threshold a single test would face
#   corrected alpha = 0.05 / k, the Benjamini-Hochberg rung an estimate has to clear when it is
#             the only signal in its family of k -- which is the situation in this analysis
#
# It fits nothing. It reads the standard errors and degrees of freedom the models already wrote,
# so it costs seconds and cannot disagree with the estimates it annotates.
#
#   Rscript r/mde.R
# writes data/results/mde.csv

source("r/common.R")

POWER <- 0.80
Q <- 0.05

annotate <- function(table, family_columns) {
  family <- interaction(table[family_columns], drop = TRUE)
  table$family <- as.character(family)
  table$family_size <- as.integer(ave(seq_len(nrow(table)), family, FUN = length))
  table$alpha_nominal <- Q
  table$alpha_corrected <- bh_threshold(Q, table$family_size)
  table$mde_nominal_pct <- mde_percent(table$se, table$design_df, Q, POWER)
  table$mde_corrected_pct <- vapply(seq_len(nrow(table)), function(i) {
    mde_percent(table$se[[i]], table$design_df[[i]], table$alpha_corrected[[i]], POWER)
  }, numeric(1))
  # Two different thresholds, and conflating them is the easy mistake here. The MDE is the
  # effect this model would find 80% of the time. The detection floor is the smallest effect it
  # would call significant at all -- which is a coin flip, not a design anyone would choose. An
  # estimate can sit above the floor and below the MDE: that is a lucky detection, not a
  # powered one.
  table$detection_floor_pct <- (exp(qt(1 - table$alpha_corrected / 2, table$design_df) *
                                      table$se) - 1) * 100
  table$observed_abs_pct <- abs(table$pct_difference)
  # If the true effect were exactly the one observed here, would this model have found it 80% of
  # the time? For a null result this is the question that matters.
  table$powered_for_observed <- table$observed_abs_pct >= table$mde_corrected_pct
  table
}

report <- function(label, table) {
  cat(sprintf("\n%s: %d estimates\n", label, nrow(table)))
  for (alpha in c("nominal", "corrected")) {
    values <- table[[paste0("mde_", alpha, "_pct")]]
    values <- values[is.finite(values)]
    cat(sprintf("  MDE at %-9s alpha  median %6.2f%%   IQR %5.2f-%6.2f   max %7.2f%%\n",
                alpha, median(values), quantile(values, 0.25), quantile(values, 0.75),
                max(values)))
  }
  cat(sprintf("  powered (80%%) to detect an effect the size of the one observed: %d of %d\n",
              sum(table$powered_for_observed, na.rm = TRUE), nrow(table)))
  by_cell <- aggregate(mde_corrected_pct ~ matrix + stratum, table, median)
  by_cell <- by_cell[order(by_cell$mde_corrected_pct), ]
  for (i in seq_len(nrow(by_cell))) {
    cat(sprintf("    %-7s %-15s median corrected MDE %6.2f%%\n", by_cell$matrix[[i]],
                by_cell$stratum[[i]], by_cell$mde_corrected_pct[[i]]))
  }
}

m1 <- read.csv(file.path(RESULTS, "m1_single.csv"), stringsAsFactors = FALSE)
m1$arm <- "hormones"
m1$primary <- m1$outcome %in% PRIMARY_OUTCOMES
# The correction was applied within (outcome, stratum) over the primary outcomes only, so the
# family sizes here have to be counted the same way or the threshold would be wrong.
primary <- annotate(m1[m1$primary, ], c("outcome", "stratum"))
secondary <- m1[!m1$primary, ]
secondary$family <- NA_character_
secondary$family_size <- NA_integer_
secondary$alpha_nominal <- Q
secondary$alpha_corrected <- NA_real_
secondary$mde_nominal_pct <- mde_percent(secondary$se, secondary$design_df, Q, POWER)
secondary$mde_corrected_pct <- NA_real_
secondary$detection_floor_pct <- NA_real_
secondary$observed_abs_pct <- abs(secondary$pct_difference)
secondary$powered_for_observed <- NA

thyroid <- read.csv(file.path(RESULTS, "thyroid.csv"), stringsAsFactors = FALSE)
thyroid$arm <- "thyroid"
thyroid$primary <- TRUE
thyroid <- annotate(thyroid, c("sensitivity", "outcome", "stratum"))

shared <- c("arm", "outcome", "analyte", "tier", "matrix", "stratum", "scale", "primary",
            "se", "design_df", "residual_df", "n", "pct_difference", "p_value", "q_value",
            "family", "family_size", "alpha_nominal", "alpha_corrected",
            "mde_nominal_pct", "mde_corrected_pct", "detection_floor_pct",
            "observed_abs_pct", "powered_for_observed")
mde <- rbind(primary[shared], secondary[shared], thyroid[shared])
mde <- mde[order(mde$arm, !mde$primary, mde$outcome, mde$stratum, mde$mde_corrected_pct), ]

write.csv(mde, file.path(RESULTS, "mde.csv"), row.names = FALSE)
cat(sprintf("wrote %s (%d rows)\n", file.path("data", "results", "mde.csv"), nrow(mde)))

report("Hormone arm, pre-registered primary estimates", primary)
report("Thyroid arm", thyroid)

cat("\nThe largest observed effect in the primary grid, against its own thresholds:\n")
largest <- primary[which.max(primary$observed_abs_pct), ]
cat(sprintf("  %s %s %s %s\n    observed %.1f%% | detection floor %.1f%% | 80%%-power MDE %.1f%%\n",
            largest$matrix, largest$stratum, largest$analyte, largest$outcome,
            largest$observed_abs_pct, largest$detection_floor_pct, largest$mde_corrected_pct))
cat(sprintf("    -> this model had %.0f%% power to find an effect of that size\n",
            100 * (function(beta, se, d, alpha) {
              crit <- qt(1 - alpha / 2, d)
              pt(-crit, d, beta / se) + pt(crit, d, beta / se, lower.tail = FALSE)
            })(log1p(largest$observed_abs_pct / 100), largest$se, largest$design_df,
               largest$alpha_corrected)))
