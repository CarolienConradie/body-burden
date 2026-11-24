# Is the inference calibrated? Refit the whole pre-registered grid with the exposure-outcome
# link broken, and measure what chance alone produces.
#
# The Phase 5 report says 10 of 180 estimates are nominally significant "against 9 expected by
# chance". That 9 is 180 x 0.05: it assumes 180 independent tests, each with an exactly calibrated
# p-value. Neither holds here. The exposures are correlated with one another, the same people
# appear under every outcome, and deviation 8 already warns that using the design degrees of
# freedom is anti-conservative. So "9 expected" is arithmetic, not a measurement.
#
# This measures it. Each permutation moves every participant's whole exposure profile to another
# participant in the same primary sampling unit (permute_exposures in common.R), then refits all
# 180 estimates exactly as m1_single.R does, Benjamini-Hochberg included. Under that null every
# p-value should be uniform, so the nominal hit rate per cell should be 5%. Where it is not, the
# gap is what deviation 8 costs, per arm, in numbers.
#
# Two schemes, because the obvious one is not quite right:
#
#   freedman-lane  (default) shuffles the part of the outcome the covariates do not explain and
#                  leaves the exposure alone, so every exposure-covariate relationship survives.
#   exposure       shuffles whole exposure profiles between people. Simpler, and it breaks the
#                  exposure-covariate link as well as the one being tested, which makes a
#                  shuffled exposure a cleaner predictor than a real one.
#
# Both are run and reported. If they disagree, the difference is what the simpler scheme costs.
#
#   Rscript r/permute.R [permutations] [scheme]   (default 200 freedman-lane; append-safe)
# writes data/results/permutation_<scheme>.csv (one row per estimate per permutation)
#    and data/results/permutation_summary.csv (calibration per arm and stratum, both schemes)

source("r/common.R")

args <- commandArgs(trailingOnly = TRUE)
PERMUTATIONS <- if (length(args) >= 1) as.integer(args[[1]]) else 200L
SCHEME <- if (length(args) >= 2) args[[2]] else "freedman-lane"
stopifnot(SCHEME %in% c("freedman-lane", "exposure"))
SEED_BASE <- 20260921L
WITHIN <- "psu"
OUT <- file.path(RESULTS, sprintf("permutation_%s.csv", SCHEME))
SUMMARY <- file.path(RESULTS, "permutation_summary.csv")
KEEP <- c("outcome", "stratum", "matrix", "analyte", "tier", "design_df", "beta", "se",
          "p_value", "q_value", "pct_difference")

df <- read_analytic()
blocks <- list(
  urinary_2013_16 = exposure_block("urinary_2013_16", "urine"),
  serum_2015_16 = exposure_block("serum_2015_16", "serum")
)

# Shuffle whole exposure profiles between people in the same PSU, then refit the grid.
one_exposure <- function(index) {
  permuted <- df
  for (block in names(blocks)) {
    # A separate stream per block and per permutation: the urinary and serum shuffles are
    # independent of one another, and the whole run is reproducible from SEED_BASE.
    permuted <- permute_exposures(permuted, blocks[[block]], within = WITHIN,
                                  seed = SEED_BASE + index * 1000L + match(block, names(blocks)))
  }
  fit_grid(permuted)
}

# Rebuild each outcome from its covariate fit plus a shuffled residual, leaving every exposure
# exactly where it is. The reduced fit is per (block, outcome, stratum), because that is the
# design each set of models is actually fitted on.
one_freedman_lane <- function(index) {
  specs <- list(urinary_2013_16 = list(matrix = "urine", pooled = TRUE),
                serum_2015_16 = list(matrix = "serum", pooled = FALSE))
  grids <- list()
  for (block in names(specs)) {
    spec <- specs[[block]]
    synthetic <- df
    design <- design_for(df, spec$matrix)
    covariates <- c(COVARIATES, if (spec$matrix == "urine") "ln_creatinine",
                    if (spec$pooled) "cycle")
    for (outcome_name in PRIMARY_OUTCOMES) {
      column <- OUTCOMES[[outcome_name]]$column
      for (stratum_name in STRATA) {
        sub <- subset(design, in_analytic_sample & stratum == stratum_name)
        replaced <- freedman_lane_outcome(
          sub, column, covariates,
          seed = SEED_BASE + index * 1000L + match(outcome_name, PRIMARY_OUTCOMES) * 10L +
            match(stratum_name, STRATA) + match(block, names(specs)) * 100L
        )
        if (is.null(replaced)) next
        rows <- match(replaced$SEQN, synthetic$SEQN)
        synthetic[[column]][rows] <- replaced$synthetic
      }
      # Secondary outcomes are derived from the primary ones and are not modelled here.
    }
    grid <- tryCatch(fit_grid(synthetic, blocks = block), error = function(e) e)
    if (inherits(grid, "error")) return(grid)
    grids[[block]] <- grid
  }
  combined <- do.call(rbind, grids)
  # fit_grid corrects within whatever it was given; the real M1 corrects across both blocks
  # within each (outcome, stratum), so redo it on the combined grid.
  combined$q_value <- ave(combined$p_value, interaction(combined$outcome, combined$stratum),
                          FUN = function(p) p.adjust(p, method = "BH"))
  combined
}

one <- function(index) {
  grid <- tryCatch(
    if (SCHEME == "exposure") one_exposure(index) else one_freedman_lane(index),
    error = function(e) e
  )
  if (inherits(grid, "error")) {
    warning(sprintf("permutation %d failed: %s", index, conditionMessage(grid)))
    return(NULL)
  }
  cbind(permutation = index, grid[KEEP])
}

done <- if (file.exists(OUT)) unique(read.csv(OUT)$permutation) else integer(0)
cat(sprintf("permutation calibration (%s): %d requested, %d already done, within %s\n",
            SCHEME, PERMUTATIONS, length(done), WITHIN))

started <- Sys.time()
todo <- setdiff(seq_len(PERMUTATIONS), done)
for (index in todo) {
  rows <- one(index)
  if (is.null(rows)) next
  write.table(rows, OUT, sep = ",", row.names = FALSE, append = file.exists(OUT),
              col.names = !file.exists(OUT))
  if (index %% 25 == 0) {
    per <- as.numeric(difftime(Sys.time(), started, units = "secs")) / which(todo == index)
    cat(sprintf("  %d/%d  (%.1fs each, ~%.0f min left)\n", index, PERMUTATIONS, per,
                per * (length(todo) - which(todo == index)) / 60))
  }
}

# --- what the run says -----------------------------------------------------------------------
all_rows <- read.csv(OUT)
n_perms <- length(unique(all_rows$permutation))

calibration <- function(rows, label) {
  data.frame(
    group = label,
    estimates = nrow(rows),
    design_df_min = min(rows$design_df),
    design_df_max = max(rows$design_df),
    # Under a correct null every one of these should be 5%, 1% and 0.1%.
    hit_rate_05 = mean(rows$p_value < 0.05),
    hit_rate_01 = mean(rows$p_value < 0.01),
    hit_rate_001 = mean(rows$p_value < 0.001),
    median_p = median(rows$p_value),
    # How much too narrow the intervals are. Under a calibrated null t = beta/se has SD
    # sqrt(df/(df-2)); the ratio of the observed SD to that is the factor by which every
    # standard error in the group is understated.
    t_sd = sd(rows$beta / rows$se),
    t_sd_expected = sqrt(mean(rows$design_df) / (mean(rows$design_df) - 2)),
    stringsAsFactors = FALSE
  )
}

groups <- list(all = all_rows)
for (m in unique(all_rows$matrix)) groups[[m]] <- all_rows[all_rows$matrix == m, ]
for (m in unique(all_rows$matrix)) {
  for (s in unique(all_rows$stratum)) {
    rows <- all_rows[all_rows$matrix == m & all_rows$stratum == s, ]
    if (nrow(rows)) groups[[paste(m, s)]] <- rows
  }
}
summary_table <- do.call(rbind, lapply(names(groups), function(g) calibration(groups[[g]], g)))
summary_table$inflation <- summary_table$hit_rate_05 / 0.05
summary_table$se_understated_by <- summary_table$t_sd / summary_table$t_sd_expected
summary_table$scheme <- SCHEME
summary_table$permutations <- n_perms
# Keep whatever the other scheme wrote, so the two can be read side by side.
if (file.exists(SUMMARY)) {
  previous <- read.csv(SUMMARY, stringsAsFactors = FALSE)
  previous <- previous[previous$scheme != SCHEME, , drop = FALSE]
  if (nrow(previous)) summary_table <- rbind(previous, summary_table)
}
write.csv(summary_table, SUMMARY, row.names = FALSE)
summary_table <- summary_table[summary_table$scheme == SCHEME, ]

cat(sprintf("\n%d permutations x %d estimates = %d fits under the null\n\n", n_perms,
            round(nrow(all_rows) / n_perms), nrow(all_rows)))
cat("Nominal hit rate under the null (should be 5.0% everywhere):\n")
for (i in seq_len(nrow(summary_table))) {
  r <- summary_table[i, ]
  cat(sprintf("  %-28s %5.1f%%   (%.1fx)   median p %.3f   design df %d-%d\n", r$group,
              100 * r$hit_rate_05, r$inflation, r$median_p, r$design_df_min, r$design_df_max))
}

per_perm <- aggregate(cbind(nominal = p_value < 0.05) ~ permutation, all_rows, sum)
survivors <- aggregate(cbind(survivors = q_value < 0.05) ~ permutation, all_rows, sum)
cat(sprintf("\nPer permutation, across the whole %d-estimate grid:\n",
            round(nrow(all_rows) / n_perms)))
cat(sprintf("  nominally significant: median %.0f, 90%% interval %.0f-%.0f (report assumes 9)\n",
            median(per_perm$nominal), quantile(per_perm$nominal, 0.05),
            quantile(per_perm$nominal, 0.95)))
cat(sprintf("  surviving BH:          median %.0f, permutations with any: %d of %d (%.0f%%)\n",
            median(survivors$survivors), sum(survivors$survivors > 0), n_perms,
            100 * mean(survivors$survivors > 0)))
cat(sprintf("\nwrote %s and %s\n", file.path("data", "results", basename(OUT)),
            file.path("data", "results", "permutation_summary.csv")))
