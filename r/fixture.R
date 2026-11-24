# A tiny synthetic NHANES, with one effect planted in it on purpose.
#
# The model scripts produce every conclusion in this project and nothing tests them: `make r-test`
# covers the helpers in common.R, and the known-answer checks in validate.R need the real data,
# which takes the best part of an hour to rebuild. So in CI the code that writes the findings runs
# not at all.
#
# This builds a fixture small enough to run in seconds and faithful enough to be worth running:
# the same column names the real analytic tables have (read from the committed detection file, so
# it cannot drift from what the models fit), two PSUs per stratum, unequal weights, below-LOD
# censoring, a binary-tier exposure, and a covariate set that nearly exhausts the design degrees
# of freedom exactly as the real one does. One exposure-outcome pair carries a known effect; every
# other pair is null by construction.
#
#   Rscript r/fixture.R <directory>     writes <directory>/derived/{nhanes_analytic,nhanes_thyroid}
#
# Used by r/test_models.R, which points BODY_BURDEN_DATA at the result and runs the models.

source("r/common.R")

args <- commandArgs(trailingOnly = TRUE)
if (!length(args)) stop("usage: Rscript r/fixture.R <directory>")
TARGET <- args[[1]]

SEED <- 20260921L
STRATA_COUNT <- 30L   # matches the real pooled design: 30 strata, 2 PSUs each -> design df 30
PER_PSU <- 12L
PLANTED <- list(exposure = "URXBP3", outcome = "LBXTST", stratum = "men", pct_per_doubling = 20)

set.seed(SEED)

# Survey skeleton: the design df a model sees comes from these, not from the row count.
skeleton <- function(n_strata, per_psu, cycles) {
  frame <- expand.grid(SDMVSTRA = seq_len(n_strata), SDMVPSU = 1:2, person = seq_len(per_psu))
  frame <- frame[order(frame$SDMVSTRA, frame$SDMVPSU), ]
  n <- nrow(frame)
  frame$SEQN <- seq_len(n)
  # Stratum codes never span cycles in NHANES, so the fixture splits them the same way.
  frame$cycle <- cycles[1 + (frame$SDMVSTRA > n_strata / 2)]
  frame$person <- NULL
  # Unequal weights, as in a real subsample.
  frame$WTSB2YR <- exp(rnorm(n, mean = log(40000), sd = 0.5))
  frame
}

add_covariates <- function(d) {
  n <- nrow(d)
  d$RIAGENDR <- rep(1:2, length.out = n)
  d$RIDAGEYR <- round(runif(n, 20, 79))
  d$RIDRETH3 <- sample(c(1, 2, 3, 4, 6, 7), n, replace = TRUE)
  d$INDFMPIR <- ifelse(runif(n) < 0.08, NA, round(runif(n, 0, 5), 2))  # PIR is missing for some
  d$DMDEDUC2 <- sample(c(1:5, 7, 9), n, replace = TRUE,                # 7 and 9 are not levels
                       prob = c(rep(0.19, 5), 0.025, 0.025))
  d$RIDEXMON <- sample(1:2, n, replace = TRUE)
  d$PHDSESN <- sample(0:2, n, replace = TRUE)
  d$BMXBMI <- round(rnorm(n, 28, 6), 1)
  d$LBXCOT <- exp(rnorm(n, log(0.05), 2))
  d$LBDCOTLC <- 0L
  d$URXUCR <- round(exp(rnorm(n, log(110), 0.6)))
  d$RIDEXPRG <- NA
  d$URXPREG <- NA
  d$excl_pregnant <- FALSE
  d$excl_breastfeeding <- FALSE
  d$excluded <- FALSE
  d$uses_sex_hormone_drug <- FALSE
  d
}

# Exposure columns come from the committed detection file, so the fixture always holds exactly
# what the models look for.
exposure_columns <- function(blocks) {
  tiers <- detection()
  out <- list()
  for (path in blocks) {
    rows <- if (length(path) == 1) tiers[[path]] else tiers[[path[1]]][[path[2]]]
    out[[length(out) + 1]] <- rows[c("variable", "tier")]
  }
  unique(do.call(rbind, out))
}

add_exposures <- function(d, exposures) {
  n <- nrow(d)
  for (i in seq_len(nrow(exposures))) {
    variable <- exposures$variable[[i]]
    values <- exp(rnorm(n, log(10), 1.4))
    # Below-LOD censoring, filled at LOD/sqrt(2) as the plan keeps it for the primary analysis.
    lod <- quantile(values, if (exposures$tier[[i]] == "binary") 0.45 else 0.12)
    censored <- values < lod
    values[censored] <- lod / sqrt(2)
    d[[variable]] <- values
    d[[paste0(variable, "_detected")]] <- as.integer(!censored)
  }
  d
}

hormone_table <- function() {
  d <- add_covariates(skeleton(STRATA_COUNT, PER_PSU, c("H", "I")))
  d <- add_exposures(d, exposure_columns(list(
    c("hormone_arm", "urinary_2013_16"), c("hormone_arm", "serum_2015_16"),
    c("hormone_arm", "serum_surplus_2013_14")
  )))
  n <- nrow(d)
  # Menopausal strata, assigned so each has enough people to fit.
  d$stratum <- ifelse(d$RIAGENDR == 1, "men",
                      ifelse(d$RIDAGEYR < 50, "premenopausal", "postmenopausal"))
  d$menopausal_status <- ifelse(d$stratum == "men", NA, d$stratum)
  d$hysterectomy_ovaries_kept <- FALSE
  d$RHQ031 <- NA
  d$RHD043 <- NA
  d$RHQ305 <- NA

  # Outcomes. Only the planted pair has any exposure in it; the rest depend on covariates alone,
  # so every other estimate in the grid is null by construction.
  base <- 0.02 * d$RIDAGEYR - 0.01 * d$BMXBMI
  planted <- log1p(PLANTED$pct_per_doubling / 100) *
    log2(d[[PLANTED$exposure]]) * (d$stratum == PLANTED$stratum)
  d$LBXTST <- exp(log(400) - base + planted + rnorm(n, sd = 0.25))
  d$LBXEST <- exp(log(20) + base + rnorm(n, sd = 0.3))
  d$LBXSHBG <- exp(log(40) + base + rnorm(n, sd = 0.3))
  for (flag in c("LBDTSTLC", "LBDESTLC", "LBDSHGLC")) d[[flag]] <- 0L
  # A censored outcome in one stratum, as estradiol is for postmenopausal women (C16).
  censored <- d$stratum == "postmenopausal" & runif(n) < 0.23
  d$LBDESTLC[censored] <- 1L

  d$has_hormone <- TRUE
  d$in_analytic_sample <- TRUE
  d$wt_pooled <- d$WTSB2YR / 2
  d$wt_cycle <- d$WTSB2YR
  d$WTSSBH2Y <- d$WTSB2YR
  d
}

thyroid_table <- function() {
  d <- add_covariates(skeleton(17L, PER_PSU, c("G", "G")))
  d <- add_exposures(d, exposure_columns(list(
    c("thyroid_arm_2011_12", "urinary"), c("thyroid_arm_2011_12", "serum")
  )))
  n <- nrow(d)
  d$stratum <- ifelse(d$RIAGENDR == 1, "men", "women")
  base <- 0.01 * d$RIDAGEYR
  d$LBXTSH1 <- exp(log(1.8) + base + rnorm(n, sd = 0.4))
  d$LBXT4F <- exp(log(0.8) + rnorm(n, sd = 0.15))
  d$LBXTT4 <- exp(log(7.8) + rnorm(n, sd = 0.2))
  d$LBXT3F <- exp(log(3.2) + rnorm(n, sd = 0.2))
  d$LBXTT3 <- exp(log(115) + rnorm(n, sd = 0.2))
  d$antibody_positive <- runif(n) < 0.12
  d$uses_thyroid_drug <- FALSE
  d$has_thyroid <- TRUE
  d$in_analytic_sample <- !d$antibody_positive
  d$WTSA2YR <- d$WTSB2YR
  d$wt_cycle <- d$WTSA2YR
  d
}

write_table <- function(d, name) {
  directory <- file.path(TARGET, "derived", name)
  dir.create(directory, recursive = TRUE, showWarnings = FALSE)
  write.csv(d, file.path(directory, paste0(name, ".csv")), row.names = FALSE)
  cat(sprintf("  %s: %d rows, %d columns\n", name, nrow(d), ncol(d)))
}

dir.create(file.path(TARGET, "results"), recursive = TRUE, showWarnings = FALSE)
cat(sprintf("fixture in %s\n", TARGET))
write_table(hormone_table(), "nhanes_analytic")
write_table(thyroid_table(), "nhanes_thyroid")
cat(sprintf("  planted: %s vs %s in %s, %+g%% per doubling; every other pair is null\n",
            PLANTED$exposure, PLANTED$outcome, PLANTED$stratum, PLANTED$pct_per_doubling))
