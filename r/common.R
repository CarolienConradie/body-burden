# Shared setup for the NHANES analysis: data, survey design, exposure lists, covariates.
# Sourced by every model script. It fits nothing itself.

# The pinned library lives under r/renv (renv's project is r/), but the scripts run from the
# project root, so point R at it explicitly rather than relying on renv's auto-loader.
LIBRARY <- Sys.glob(file.path(getwd(), "r", "renv", "library", "*", "*", "*"))
if (length(LIBRARY) != 1 || !dir.exists(LIBRARY)) {
  stop("pinned R library not found: run `Rscript install.R` from r/ first")
}
.libPaths(LIBRARY)

suppressPackageStartupMessages({
  library(survey)
  library(jsonlite)
  library(splines)
})

# Scripts are run from the project root (`Rscript r/m1_single.R`, or `make analysis`).
ROOT <- normalizePath(getwd())
if (!file.exists(file.path(ROOT, "r", "common.R"))) {
  stop("run the R scripts from the project root, not from ", ROOT)
}
# The data check lives in read_analytic(), not here, so the helper checks in test_helpers.R
# can run where no data has been built (CI's quality job).
#
# BODY_BURDEN_DATA relocates the data directory, exactly as it does on the Python side
# (src/body_burden/settings.py). It must be absolute for the same reason: a relative path works
# from one directory and silently points nowhere from another. r/test_models.R uses it to run
# every model against a synthetic fixture.
DATA <- local({
  value <- Sys.getenv("BODY_BURDEN_DATA", unset = "")
  if (!nzchar(value)) return(file.path(ROOT, "data"))
  if (substr(value, 1, 1) != "/") {
    stop("BODY_BURDEN_DATA must be an absolute path, got ", value)
  }
  value
})
DERIVED <- file.path(DATA, "derived")
RESULTS <- file.path(DATA, "results")

options(survey.lonely.psu = "adjust")

# Strata analysed in the primary models (plan section 3). Women whose menopausal status can't be
# told are held out here and moved in sensitivity S6.
STRATA <- c("men", "premenopausal", "postmenopausal")
OUTCOMES <- list(
  ln_TT = list(column = "LBXTST", flag = "LBDTSTLC", label = "total testosterone (ng/dL)"),
  ln_E2 = list(column = "LBXEST", flag = "LBDESTLC", label = "estradiol (pg/mL)"),
  ln_SHBG = list(column = "LBXSHBG", flag = "LBDSHGLC", label = "SHBG (nmol/L)"),
  ln_FAI = list(column = "FAI", flag = NA, label = "free androgen index"),
  ln_TT_E2 = list(column = "TT_E2", flag = NA, label = "testosterone / estradiol")
)
PRIMARY_OUTCOMES <- c("ln_TT", "ln_E2", "ln_SHBG")

read_analytic <- function(name = "nhanes_analytic") {
  if (!dir.exists(DERIVED)) {
    stop("no data/derived under ", ROOT, ": run `make all` (or `make nhanes-analytic`) first")
  }
  dir.create(RESULTS, showWarnings = FALSE, recursive = TRUE)
  df <- read.csv(file.path(DERIVED, name, paste0(name, ".csv")), stringsAsFactors = FALSE)
  # pandas writes booleans as True/False/empty; restore them as logicals.
  boolean <- vapply(df, function(x) is.character(x) && all(x %in% c("True", "False", "", NA)),
                    logical(1))
  df[boolean] <- lapply(df[boolean], function(x) ifelse(x == "", NA, x == "True"))
  # Secondary outcomes (plan section 4), for the hormone arm only. 0.0347 converts ng/dL to
  # nmol/L; the *10 puts testosterone in pg/mL so the ratio is unitless.
  if (all(c("LBXTST", "LBXSHBG", "LBXEST") %in% names(df))) {
    df$FAI <- 100 * (df$LBXTST * 0.0347) / df$LBXSHBG
    df$TT_E2 <- (df$LBXTST * 10) / df$LBXEST
  }
  # DMDEDUC2 codes 7 and 9 are "refused" and "don't know", not education levels (C17).
  df$DMDEDUC2[df$DMDEDUC2 %in% c(7, 9)] <- NA
  df$pir <- ifelse(is.na(df$INDFMPIR), median(df$INDFMPIR, na.rm = TRUE), df$INDFMPIR)
  df$pir_missing <- as.integer(is.na(df$INDFMPIR)) # C14
  for (v in c("RIDRETH3", "DMDEDUC2", "PHDSESN", "RIDEXMON", "cycle")) df[[v]] <- factor(df[[v]])
  df$ln_creatinine <- log(df$URXUCR)
  df$ln_cotinine <- log(df$LBXCOT)
  df
}

# Exposure tiers, fixed before any model ran (docs/evidence/exposure_detection.json).
detection <- function() fromJSON(file.path(ROOT, "docs", "evidence", "exposure_detection.json"),
                                 simplifyDataFrame = TRUE)

exposures_for <- function(block, tiers = c("continuous", "binary")) {
  rows <- detection()$hormone_arm[[block]]
  rows[rows$tier %in% tiers, c("variable", "analyte", "tier", "detected_fraction")]
}

# Model terms. Each exposure enters as log2 (so beta is "per doubling") when continuous, or as
# the detected flag when it sits in the 30-70% band.
exposure_term <- function(variable, tier) {
  if (tier == "continuous") sprintf("log2(%s)", variable) else sprintf("%s_detected", variable)
}

COVARIATES <- c("splines::ns(RIDAGEYR, 3)", "RIDRETH3", "pir", "pir_missing", "DMDEDUC2",
                "splines::ns(BMXBMI, 3)", "ln_cotinine", "PHDSESN", "RIDEXMON")

model_formula <- function(outcome, variable, tier, matrix, pooled = TRUE) {
  terms <- COVARIATES
  if (matrix == "urine") terms <- c(terms, "ln_creatinine")
  if (pooled) terms <- c(terms, "cycle") # one cycle only -> the term would be constant
  reformulate(c(exposure_term(variable, tier), terms), response = sprintf("log(%s)", outcome))
}

# The design is built on everyone with a subsample-B weight, then subset. Subsetting a design is
# what keeps the variance estimate right; filtering the data first would not.
design_for <- function(df, matrix = "urine") {
  d <- if (matrix == "urine") {
    subset(df, !is.na(WTSB2YR) & WTSB2YR > 0)
  } else {
    subset(df, cycle == "I" & !is.na(WTSB2YR) & WTSB2YR > 0)
  }
  weight <- if (matrix == "urine") ~wt_pooled else ~wt_cycle
  svydesign(ids = ~SDMVPSU, strata = ~SDMVSTRA, weights = weight, data = d, nest = TRUE)
}

# % difference per doubling (continuous) or per detection (binary), with a 95% CI.
percent_difference <- function(fit, term) {
  est <- summary(fit)$coefficients
  if (!term %in% rownames(est)) return(NULL)
  beta <- est[term, "Estimate"]
  se <- est[term, "Std. Error"]
  # Deviation 8: tests and intervals both use the DESIGN degrees of freedom. survey's default is
  # the residual df (design df minus parameters), which this covariate set drives to 5-6 in the
  # pooled models and below zero in the single-cycle serum models, where it yields no interval at
  # all. Design df is the NHANES convention and is anti-conservative; both are reported so the
  # cost is visible, and S11 re-fits with a leaner covariate set.
  design_df <- degf(fit$survey.design)
  residual_df <- df.residual(fit)
  crit <- qt(0.975, design_df)
  data.frame(
    beta = beta, se = se, p_value = 2 * pt(-abs(beta / se), design_df),
    pct_difference = (exp(beta) - 1) * 100,
    ci_low = (exp(beta - crit * se) - 1) * 100,
    ci_high = (exp(beta + crit * se) - 1) * 100,
    design_df = design_df, residual_df = residual_df, n = nobs(fit)
  )
}

# One M1-style grid: every exposure x outcome x stratum, fitted the same way. m1_single.R calls
# this with the pre-registered settings; sensitivity.R calls it with one thing changed at a time,
# which is what keeps a sensitivity analysis comparable to the primary one.
#
#   covariates   covariate terms (default: the pre-registered set)
#   transform    "raw", "creatinine_standardised" (S3) or "covariate_adjusted" (S4)
#   weighted     FALSE fits unweighted models (S9)
#   filter       optional function(df) -> logical, applied on top of in_analytic_sample (S5, S10)
#   strata_map   optional function(df) -> character, replaces the stratum column (S6)
#   outcomes     which outcomes to fit
fit_grid <- function(df, covariates = COVARIATES, transform = "raw", weighted = TRUE,
                     filter = NULL, strata_map = NULL, outcomes = PRIMARY_OUTCOMES,
                     strata = STRATA, blocks = c("urinary_2013_16", "serum_2015_16")) {
  df$in_grid <- df$in_analytic_sample
  if (!is.null(filter)) df$in_grid <- df$in_grid & filter(df)
  if (!is.null(strata_map)) df$stratum <- strata_map(df)
  if (!weighted) {
    df$wt_pooled <- 1
    df$wt_cycle <- 1
  }

  specs <- list(urinary_2013_16 = list(matrix = "urine", pooled = TRUE),
                serum_2015_16 = list(matrix = "serum", pooled = FALSE))
  rows <- list()
  for (block in blocks) {
    spec <- specs[[block]]
    design <- design_for(df, spec$matrix)
    exposures <- exposures_for(block)
    for (i in seq_len(nrow(exposures))) {
      exposure <- exposures[i, ]
      variable <- exposure$variable
      # S3 and S4 change what the exposure means, so the creatinine covariate comes out.
      use_creatinine_covariate <- spec$matrix == "urine" && transform == "raw"
      if (spec$matrix == "urine" && transform != "raw") variable <- paste0(variable, "_adj")
      for (outcome_name in outcomes) {
        outcome <- OUTCOMES[[outcome_name]]
        for (stratum_name in strata) {
          sub <- subset(design, in_grid & stratum == stratum_name)
          terms <- c(covariates, if (use_creatinine_covariate) "ln_creatinine",
                     if (spec$pooled) "cycle")
          formula <- reformulate(c(exposure_term(variable, exposure$tier), terms),
                                 response = sprintf("log(%s)", outcome$column))
          fit <- tryCatch(svyglm(formula, design = sub), error = function(e) e)
          if (inherits(fit, "error")) next
          estimate <- percent_difference(fit, exposure_term(variable, exposure$tier))
          if (is.null(estimate)) next
          rows[[length(rows) + 1]] <- cbind(
            data.frame(outcome = outcome_name, variable = exposure$variable,
                       analyte = exposure$analyte, tier = exposure$tier,
                       matrix = spec$matrix, stratum = stratum_name),
            estimate
          )
        }
      }
    }
  }
  if (!length(rows)) stop("fit_grid produced no estimates: check the filter or strata")
  out <- do.call(rbind, rows)
  out$q_value <- ave(out$p_value, interaction(out$outcome, out$stratum),
                     FUN = function(p) p.adjust(p, method = "BH"))
  out
}

# Urinary dilution adjustments (plan section 6). Both write <exposure>_adj columns.
apply_dilution <- function(df, method) {
  exposures <- exposures_for("urinary_2013_16")$variable
  if (method == "creatinine_standardised") { # S3: ug per g creatinine
    for (v in exposures) df[[paste0(v, "_adj")]] <- df[[v]] / df$URXUCR * 100
  } else if (method == "covariate_adjusted") { # S4: O'Brien et al. 2016
    model <- lm(reformulate(c("splines::ns(RIDAGEYR, 3)", "RIDRETH3", "splines::ns(BMXBMI, 3)",
                              "RIAGENDR"), response = "ln_creatinine"),
                data = df[df$in_analytic_sample, ], na.action = na.exclude)
    predicted <- exp(predict(model, newdata = df))
    for (v in exposures) df[[paste0(v, "_adj")]] <- df[[v]] / (df$URXUCR / predicted)
  }
  for (v in exposures) {
    adj <- paste0(v, "_adj")
    df[[paste0(adj, "_detected")]] <- df[[paste0(v, "_detected")]]
  }
  df
}

# --- what this study could have detected -----------------------------------------------------
# A null result is only informative if the study could have found the effect it is ruling out.
# These helpers answer "how large would the effect have had to be for this model to find it",
# which is a property of the standard error and the degrees of freedom -- NOT of the estimate.
#
# This is deliberately not post-hoc ("observed") power. Observed power is a function of the
# observed effect and adds nothing to the p-value. The minimum detectable effect is computed from
# the SE alone, before looking at beta, and answers a different and answerable question.
#
# Both use the DESIGN degrees of freedom, like every p-value and interval in this project
# (deviation 8). That convention is anti-conservative, so these thresholds are if anything
# optimistic: the true detectable effect is a little larger than reported here.

# The two-sided alpha an estimate has to clear to survive Benjamini-Hochberg at level q, when it
# is the ONLY signal in a family of k tests. BH rejects p(i) <= i*q/k, so the smallest rung
# (i = 1) is q/k. That is the relevant rung for a null result: nothing else in the family is
# holding the threshold up.
bh_threshold <- function(q, k) q / k

# The smallest |beta| a two-sided t-test with this SE and df would reject at `alpha` with
# probability `power`. Solved exactly against the noncentral t rather than using the usual
# (t_alpha + t_power) * se approximation, which is a few per cent optimistic at low df -- and df
# is low here by construction.
minimum_detectable_effect <- function(se, df, alpha = 0.05, power = 0.80) {
  vapply(seq_along(se), function(i) {
    s <- se[[i]]
    d <- if (length(df) == 1L) df else df[[i]]
    if (is.na(s) || is.na(d) || s <= 0 || d <= 0) return(NA_real_)
    crit <- qt(1 - alpha / 2, d)
    # Power of a two-sided test when the true standardised effect is ncp.
    achieved <- function(ncp) pt(-crit, d, ncp) + pt(crit, d, ncp, lower.tail = FALSE)
    # The approximation brackets the answer from below; widen until it brackets from above too.
    upper <- (crit + qt(power, d)) / 1  # in SE units
    while (achieved(upper) < power && upper < 1e4) upper <- upper * 2
    if (achieved(upper) < power) return(NA_real_)
    ncp <- uniroot(function(x) achieved(x) - power, c(0, upper), tol = 1e-10)$root
    ncp * s
  }, numeric(1))
}

# The same thing on the reporting scale: % difference per doubling of exposure.
mde_percent <- function(se, df, alpha = 0.05, power = 0.80) {
  (exp(minimum_detectable_effect(se, df, alpha, power)) - 1) * 100
}

# --- permuting the exposures, to see what chance alone produces ------------------------------
# The report says 10 of 180 estimates are nominally significant against "9 expected by chance".
# That 9 is 180 x 0.05, which assumes 180 independent tests. These tests are not independent: the
# exposures are correlated with each other, the same people appear in every outcome, and the
# survey design is clustered. The only honest way to know what chance produces here is to break
# the exposure-outcome link and refit the whole grid.
#
# What is permuted, and why it is a block. Each participant's whole exposure profile moves to
# another participant, rather than each chemical being shuffled on its own. Shuffling chemicals
# independently would destroy the correlation between them, which is one of the things that
# decides how many estimates come up significant. Urinary creatinine travels with the urinary
# block because it is a property of that urine sample, and the dilution covariate has to keep
# meaning what it means.
#
# Permutation happens WITHIN survey strata (SDMVSTRA), so the design, the weights and the cycle
# are untouched: NHANES stratum codes never span cycles, so a within-stratum shuffle is also
# within-cycle. The donor's exposures land on the recipient's design row.
exposure_block <- function(block, matrix) {
  variables <- exposures_for(block)$variable
  c(variables, paste0(variables, "_detected"),
    if (matrix == "urine") c("URXUCR", "ln_creatinine"))
}

# `within` chooses the exchangeable unit. "psu" keeps each donor inside the recipient's primary
# sampling unit as well as their stratum, which preserves the clustering of exposure within a
# PSU -- the thing the design-based variance estimator is built to account for. "stratum" is the
# looser null and is kept so the difference can be measured rather than assumed.
permute_exposures <- function(df, columns, seed, within = c("psu", "stratum")) {
  within <- match.arg(within)
  set.seed(seed)
  key <- if (within == "psu") paste(df$SDMVSTRA, df$SDMVPSU) else as.character(df$SDMVSTRA)
  donor <- seq_len(nrow(df))
  for (unit in unique(key)) {
    rows <- which(key == unit)
    donor[rows] <- if (length(rows) > 1L) sample(rows) else rows
  }
  present <- intersect(columns, names(df))
  df[present] <- df[donor, present, drop = FALSE]
  df
}

# Freedman-Lane: the permutation scheme that keeps the exposure where it is.
#
# Permuting the exposure (permute_exposures) breaks two links at once: exposure-to-outcome, which
# is the null being tested, and exposure-to-covariate, which is not. Urinary exposures are
# strongly related to creatinine, and all of them to age and BMI, so a shuffled exposure is a
# cleaner predictor than a real one and the reference distribution it produces is not quite the
# right one.
#
# Freedman and Lane (1983) avoid that. The outcome is split into the part the covariates explain
# and the part they do not; only the residual part is shuffled, and the exposure is never touched.
# The exposure keeps every relationship it has with the covariates, and only its relationship with
# the outcome is destroyed.
#
#   Y* = fitted(Y ~ covariates) + permuted(residuals(Y ~ covariates))
#
# Residuals are shuffled within primary sampling units, so their clustering survives too.
freedman_lane_outcome <- function(design, outcome_column, covariates, seed) {
  data <- design$variables
  reduced <- tryCatch(
    svyglm(reformulate(covariates, response = sprintf("log(%s)", outcome_column)),
           design = design, na.action = na.exclude),
    error = function(e) e
  )
  if (inherits(reduced, "error")) return(NULL)
  # na.exclude pads fitted values back out to the design's own rows, so these line up with
  # data without any further bookkeeping.
  fitted_values <- as.numeric(stats::fitted(reduced))
  if (length(fitted_values) != nrow(data)) return(NULL)
  residual <- log(data[[outcome_column]]) - fitted_values
  usable <- which(is.finite(fitted_values) & is.finite(residual))
  if (length(usable) < 20L) return(NULL)

  set.seed(seed)
  key <- paste(data$SDMVSTRA, data$SDMVPSU)[usable]
  donor <- usable
  for (unit in unique(key)) {
    rows <- which(key == unit)
    if (length(rows) > 1L) donor[rows] <- usable[sample(rows)]
  }
  data.frame(SEQN = data$SEQN[usable],
             synthetic = exp(fitted_values[usable] + residual[donor]))
}

# --- did the sampler converge? ----------------------------------------------------------------
# M4 ran one chain with one seed, and its only convergence check compared the first half of that
# chain with the second, in units of the estimate's own posterior SD. Two things are wrong with
# that. A single chain cannot tell you it went to the right place, only that it stayed where it
# went; and normalising by the posterior SD means a model whose SD has blown up scores *well* on
# it, which is the opposite of the truth (urinary / testosterone / men: gap 0.02 SD, interval
# -8.2 to 9.0).
#
# These are the standard diagnostics instead, computed across chains started from different
# seeds. Implemented here rather than taken from a package so the arithmetic can be checked
# against a hand calculation in test_helpers.R; coda is used only for effective sample size.

# Split-R-hat (Gelman et al., BDA3; Vehtari et al. 2021). Each chain is cut in half first, so a
# chain that drifts within itself is caught even when the chains agree with one another on
# average -- which is exactly the failure the old first-half/second-half check was reaching for.
split_rhat <- function(chains) {
  halves <- unlist(lapply(chains, function(chain) {
    n <- length(chain)
    if (n < 4L) return(NULL)
    half <- n %/% 2L
    list(chain[seq_len(half)], chain[(n - half + 1L):n])
  }), recursive = FALSE)
  if (length(halves) < 2L) return(NA_real_)
  lengths_ok <- vapply(halves, length, integer(1))
  n <- min(lengths_ok)
  halves <- lapply(halves, function(h) h[seq_len(n)])
  m <- length(halves)
  if (n < 2L) return(NA_real_)

  means <- vapply(halves, mean, numeric(1))
  variances <- vapply(halves, stats::var, numeric(1))
  if (any(!is.finite(means)) || any(!is.finite(variances))) return(NA_real_)
  within <- mean(variances)
  # A parameter that never moves has no between- or within-chain variance to compare. That is
  # not convergence and it is not failure; it is a constant, and it is reported as one.
  if (within <= 0) return(if (stats::var(means) <= 0) NA_real_ else Inf)
  between <- n * stats::var(means)
  estimated <- ((n - 1) / n) * within + between / n
  sqrt(estimated / within)
}

# Effective sample size across chains, summed. coda is pinned in renv.lock.
chain_ess <- function(chains) {
  usable <- Filter(function(chain) length(chain) >= 4L && stats::var(chain) > 0, chains)
  if (!length(usable)) return(NA_real_)
  as.numeric(sum(vapply(usable, function(chain) coda::effectiveSize(coda::mcmc(chain)),
                        numeric(1))))
}

# The rule, in one place so the report and the tests cannot disagree with each other.
# A model that fails it is not a result: it is an entry in the convergence appendix.
RHAT_LIMIT <- 1.05
ESS_LIMIT <- 400
converged <- function(rhat_max, ess_min) {
  !is.na(rhat_max) && !is.na(ess_min) && rhat_max < RHAT_LIMIT && ess_min >= ESS_LIMIT
}

# Undo a dispatch permutation. Expensive models are fitted first so that workers stay busy, but
# a file's row order should record the plan's model grid, not the order the workers happened to
# finish in. Given `results` for jobs[dispatch], this returns them in the order jobs were in.
# The direction is easy to get backwards -- applying `dispatch` a second time instead of
# inverting it scrambles every row silently, with no error and no missing value to notice -- so
# test_helpers.R checks it against a permutation where the two differ.
undo_dispatch <- function(results, dispatch) {
  stopifnot(length(results) == length(dispatch),
            setequal(dispatch, seq_along(dispatch)))
  results[order(dispatch)]
}

# Write a results file, with two guards a bare write.csv does not have. The first M4 run to
# finish all eighteen models died here rather than in the sampler: the machine slept three hours
# in, and on wake the open() behind write.csv returned EINTR, which R reports as "cannot open the
# connection" and does not retry. Ten hours of sampling was lost to a failed file open. So the
# write is retried, because EINTR means "try again" and not "this cannot be written"; and it goes
# to a sibling temporary file which is then renamed, so a reader never sees half a file and a
# failure leaves the previous results in place. The temporary file is a sibling rather than in
# tempdir() because file.rename is only atomic within one filesystem.
write_results <- function(data, path, attempts = 5L, pause = function(n) Sys.sleep(n)) {
  partial <- paste0(path, ".partial")
  for (attempt in seq_len(attempts)) {
    failure <- tryCatch({
      write.csv(data, partial, row.names = FALSE)
      if (!file.rename(partial, path)) stop("could not rename ", partial, " to ", path)
      NULL
    }, error = function(e) e)
    if (is.null(failure)) return(invisible(path))
    unlink(partial)
    message(sprintf("write of %s failed (attempt %d of %d): %s", path, attempt, attempts,
                    conditionMessage(failure)))
    if (attempt < attempts) pause(attempt)
  }
  stop("gave up writing ", path, " after ", attempts, " attempts")
}
