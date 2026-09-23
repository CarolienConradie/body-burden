# Q3, the sunscreen deep-dive: what urinary benzophenone-3 actually looks like in the US
# population (plan section 10, clarification C10).
#
# Survey-weighted percentiles with 95% CIs, in ng/mL and in ug/g creatinine, for everyone aged 6
# and over with a subsample-B weight - the population the CDC Exposure Report describes. The
# hormone-model exclusions do not apply here: this is a description of exposure, not a model.
#
# No comparison is drawn with the FDA's 0.5 ng/mL threshold. That number is a *plasma*
# concentration from a maximal-use trial; NHANES measures *total* BP-3 in spot urine under
# ordinary use. C13 records the literature search for a urine-to-plasma relationship that would
# let the two be compared: none qualifies, so the comparison is not made.
#
#   Rscript r/sunscreen.R
# writes data/results/sunscreen_bp3.csv

source("r/common.R")

PERCENTILES <- c(0.10, 0.25, 0.50, 0.75, 0.90, 0.95)

df <- read_analytic()
df$age_group <- cut(df$RIDAGEYR, c(5, 11, 19, 39, 59, Inf),
                    labels = c("6-11", "12-19", "20-39", "40-59", "60+"))
df$sex <- factor(df$RIAGENDR, levels = c(1, 2), labels = c("male", "female"))
df$race <- factor(df$RIDRETH3, levels = c(1, 2, 3, 4, 6, 7),
                  labels = c("Mexican American", "Other Hispanic", "Non-Hispanic White",
                             "Non-Hispanic Black", "Non-Hispanic Asian", "Other or multiracial"))
df$season <- factor(df$RIDEXMON, levels = c(1, 2),
                    labels = c("Nov-Apr", "May-Oct")) # the exam period, not the sample date
# ug of BP-3 per g of creatinine: ng/mL / (mg/dL) * 100 (C10).
df$bp3_creatinine <- df$URXBP3 / df$URXUCR * 100

design <- subset(design_for(df, "urine"), RIDAGEYR >= 6 & !is.na(URXBP3) & !is.na(URXUCR))
cat(sprintf("BP-3 measured in %d participants aged 6+ with a subsample-B weight\n",
            nrow(design)))

quantiles_for <- function(design, variable, label, group, group_label) {
  form <- as.formula(paste0("~", variable))
  rows <- list()
  add <- function(sub, group_value) {
    if (nrow(sub) < 30) return(NULL) # too few to quantify honestly
    q <- svyquantile(form, sub, quantiles = PERCENTILES, ci = TRUE, interval.type = "mean",
                     na.rm = TRUE)[[1]]
    n_detected <- sum(sub$variables$URDBP3LC == 0, na.rm = TRUE)
    rows[[length(rows) + 1]] <<- data.frame(
      measure = label, group = group_label, level = group_value,
      percentile = paste0("P", PERCENTILES * 100),
      estimate = q[, 1], ci_low = q[, 2], ci_high = q[, 3],
      n = nrow(sub), n_detected = n_detected
    )
  }
  if (is.null(group)) {
    add(design, "all")
  } else {
    for (level in levels(design$variables[[group]])) {
      add(design[which(design$variables[[group]] == level), ], level)
    }
  }
  do.call(rbind, rows)
}

blocks <- list()
for (measure in list(c("URXBP3", "BP-3 (ng/mL)"), c("bp3_creatinine", "BP-3 (ug/g creatinine)"))) {
  blocks[[length(blocks) + 1]] <- quantiles_for(design, measure[1], measure[2], NULL, "overall")
  for (group in c("sex", "age_group", "race", "season")) {
    blocks[[length(blocks) + 1]] <- quantiles_for(design, measure[1], measure[2], group, group)
  }
}
sunscreen <- do.call(rbind, blocks)
rownames(sunscreen) <- NULL
write.csv(sunscreen, file.path(RESULTS, "sunscreen_bp3.csv"), row.names = FALSE)

cat(sprintf("wrote data/results/sunscreen_bp3.csv (%d rows)\n", nrow(sunscreen)))
overall <- sunscreen[sunscreen$group == "overall" & sunscreen$measure == "BP-3 (ng/mL)", ]
print(overall[, c("percentile", "estimate", "ci_low", "ci_high", "n")], row.names = FALSE,
      digits = 4)
by_sex <- sunscreen[sunscreen$group == "sex" & sunscreen$percentile == "P50", ]
print(by_sex[, c("measure", "level", "estimate", "ci_low", "ci_high", "n")], row.names = FALSE,
      digits = 4)
