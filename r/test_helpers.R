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

# --- what this study could have detected -----------------------------------------------------
# The round-trip check: feed the computed MDE back into the power function it was solved from.
# If the arithmetic is right, a true effect of exactly that size is rejected with exactly the
# requested probability.
power_at <- function(beta, se, df, alpha = 0.05) {
  crit <- qt(1 - alpha / 2, df)
  ncp <- beta / se
  pt(-crit, df, ncp) + pt(crit, df, ncp, lower.tail = FALSE)
}

for (case in list(list(se = 0.01, df = 30), list(se = 0.05, df = 15), list(se = 0.2, df = 6))) {
  mde <- minimum_detectable_effect(case$se, case$df)
  check(sprintf("an effect of exactly the MDE is found 80%% of the time (se=%g, df=%d)",
                case$se, case$df),
        abs(power_at(mde, case$se, case$df, 0.05) - 0.80) < 1e-6)
}
check("90% power needs a larger effect than 80%",
      minimum_detectable_effect(0.01, 30, power = 0.90) >
        minimum_detectable_effect(0.01, 30, power = 0.80))
check("a stricter alpha needs a larger effect",
      minimum_detectable_effect(0.01, 30, alpha = 0.0025) >
        minimum_detectable_effect(0.01, 30, alpha = 0.05))
check("the detectable effect scales with the standard error",
      abs(minimum_detectable_effect(0.02, 30) - 2 * minimum_detectable_effect(0.01, 30)) < 1e-9)
check("fewer degrees of freedom need a larger effect",
      minimum_detectable_effect(0.01, 6) > minimum_detectable_effect(0.01, 30))

# The usual (t_alpha + t_power) * se approximation should be close, and optimistic (smaller).
approximation <- (qt(0.975, 6) + qt(0.80, 6)) * 0.05
exact <- minimum_detectable_effect(0.05, 6)
check("the exact solve is a little larger than the textbook approximation at low df",
      exact > approximation && (exact - approximation) / exact < 0.10)

check("the helper is vectorised over estimates and their degrees of freedom",
      identical(length(minimum_detectable_effect(c(0.01, 0.02, 0.03), c(30, 30, 15))), 3L))
check("an unusable standard error or degrees of freedom gives NA, not a number",
      all(is.na(minimum_detectable_effect(c(NA, 0.01, 0.01), c(30, NA, 0)))))

check("the percent scale is the same transform the estimates use",
      abs(mde_percent(0.01, 30) - ((exp(minimum_detectable_effect(0.01, 30)) - 1) * 100)) < 1e-12)

# The BH rung an estimate must clear when nothing else in its family is significant.
check("BH at q=0.05 in a family of 20 demands p <= 0.0025",
      abs(bh_threshold(0.05, 20) - 0.0025) < 1e-12)
check("a family of one is just the nominal level",
      abs(bh_threshold(0.05, 1) - 0.05) < 1e-12)

# --- permuting the exposures ------------------------------------------------------------------
# A fake frame with a known structure: two strata, an exposure pair correlated with each other
# and with the outcome, so a permutation that works has to keep the first and break the second.
set.seed(1)
fake <- data.frame(SDMVSTRA = rep(c(1, 2), each = 60), person = seq_len(120))
fake$URXBP3 <- exp(rnorm(120))
fake$URXBPH <- fake$URXBP3 * exp(rnorm(120, sd = 0.3))   # correlated with it
fake$URXUCR <- fake$URXBP3 * 10                          # dilution, travels with the sample
fake$outcome <- log(fake$URXBP3) * 2 + rnorm(120, sd = 0.1)
columns <- c("URXBP3", "URXBPH", "URXUCR")
shuffled <- permute_exposures(fake, columns, seed = 42)

check("permuting leaves the design columns where they were",
      identical(shuffled$SDMVSTRA, fake$SDMVSTRA) && identical(shuffled$person, fake$person))
check("permuting leaves the outcome where it was",
      identical(shuffled$outcome, fake$outcome))
check("nobody keeps their own exposures",
      sum(shuffled$URXBP3 == fake$URXBP3) < nrow(fake) / 2)
check("an exposure profile moves as one block, so creatinine still matches its sample",
      all(abs(shuffled$URXUCR - shuffled$URXBP3 * 10) < 1e-9))
check("the correlation between exposures survives the permutation",
      abs(cor(log(shuffled$URXBP3), log(shuffled$URXBPH)) -
            cor(log(fake$URXBP3), log(fake$URXBPH))) < 1e-9)
check("the association with the outcome does not survive it",
      abs(cor(log(shuffled$URXBP3), shuffled$outcome)) <
        abs(cor(log(fake$URXBP3), fake$outcome)) / 2)
# Each stratum must hold exactly the same set of exposure values afterwards, only on different
# people. Comparing sorted values is exact; comparing sums is not, because floating-point
# addition depends on the order the values arrive in.
check("exposures stay inside their own survey stratum",
      identical(tapply(shuffled$URXBP3, shuffled$SDMVSTRA, function(x) sort(x)),
                tapply(fake$URXBP3, fake$SDMVSTRA, function(x) sort(x))))
check("the same seed gives the same permutation",
      identical(permute_exposures(fake, columns, seed = 42)$URXBP3, shuffled$URXBP3))
check("a different seed gives a different one",
      !identical(permute_exposures(fake, columns, seed = 43)$URXBP3, shuffled$URXBP3))
check("a stratum of one is left alone rather than erroring",
      nrow(permute_exposures(data.frame(SDMVSTRA = 1, URXBP3 = 5), "URXBP3", 1)) == 1L)
check("columns the frame does not have are ignored, not invented",
      !"URXMEP" %in% names(permute_exposures(fake, c(columns, "URXMEP"), 1)))

check("the urinary block carries the exposures, their flags and creatinine",
      all(c("URXBP3", "URXBP3_detected", "URXUCR", "ln_creatinine") %in%
            exposure_block("urinary_2013_16", "urine")))
check("the serum block carries no creatinine, which belongs to a urine sample",
      !any(c("URXUCR", "ln_creatinine") %in% exposure_block("serum_2015_16", "serum")))

# --- convergence diagnostics ------------------------------------------------------------------
set.seed(7)
# Four chains drawn from the same distribution: R-hat should sit just above 1.
agreeing <- lapply(1:4, function(i) rnorm(2000))
check("chains from one distribution give an R-hat near 1",
      abs(split_rhat(agreeing) - 1) < 0.05)
# Not "identical chains give exactly 1": split R-hat cuts each chain in half first, so four
# identical copies of a monotonic ramp are correctly reported as NOT converged -- a ramp is
# non-stationary however many times you copy it. A stationary chain whose halves match gives
# sqrt((n-1)/n), just under 1.
check("four copies of a drifting chain are not called converged",
      split_rhat(rep(list(seq_len(500) / 100), 4)) > 1.05)
check("a stationary chain whose halves match sits just under 1",
      { r <- split_rhat(rep(list(rep(c(1, 2), 500)), 4)); r < 1 && r > 0.99 })

# Four chains sitting in different places: R-hat has to notice.
disagreeing <- lapply(1:4, function(i) rnorm(2000) + i * 3)
check("chains that disagree give a large R-hat", split_rhat(disagreeing) > 1.5)
check("a disagreement is caught at the 1.05 limit the rule uses",
      split_rhat(lapply(1:4, function(i) rnorm(2000) + i * 0.3)) > 1.05)

# The point of SPLIT R-hat: a chain that drifts within itself is caught even when the four
# chains have the same overall mean. The old first-half/second-half check was reaching for this.
drifting <- lapply(1:4, function(i) seq(-3, 3, length.out = 2000) + rnorm(2000, sd = 0.1))
check("a chain that drifts is caught even though all four chains agree on average",
      split_rhat(drifting) > 1.05)
check("...and the unsplit comparison of chain means would have missed it",
      abs(mean(vapply(drifting, mean, numeric(1))) - 0) < 0.2)

# Hand calculation, written out rather than pasted as a constant. Two chains of four split into
# four halves of two: (1,2) (3,4) (5,6) (7,8). Each half has variance 0.5, so W = 0.5. The half
# means are 1.5 3.5 5.5 7.5, whose sample variance is 20/3, so B = n * 20/3 = 40/3.
by_hand <- sqrt((((2 - 1) / 2) * 0.5 + (2 * (20 / 3)) / 2) / 0.5)
check("the arithmetic matches a hand calculation",
      abs(split_rhat(list(c(1, 2, 3, 4), c(5, 6, 7, 8))) - by_hand) < 1e-12)
check("and that hand calculation is the value it should be",
      abs(by_hand - 3.71931893) < 1e-7)

check("a single chain is still split, so it yields a value rather than NA",
      !is.na(split_rhat(list(rnorm(1000)))))
check("a chain too short to split gives NA, not a wrong number",
      is.na(split_rhat(list(c(1, 2)))))
check("a parameter that never moves is reported as unusable, not as converged",
      is.na(split_rhat(rep(list(rep(2.5, 500)), 4))))

# Effective sample size.
check("independent draws give an ESS close to the number of draws",
      { e <- chain_ess(lapply(1:4, function(i) rnorm(1000))); e > 3000 && e <= 4200 })
check("a highly autocorrelated chain gives a much smaller ESS",
      chain_ess(list(as.numeric(stats::filter(rnorm(4000), 0.95, "recursive")))) < 1000)
check("a constant chain contributes no effective samples",
      is.na(chain_ess(list(rep(1, 500)))))

# The rule itself.
check("a model inside both limits is reported", converged(1.01, 1200))
check("a model is not reported on R-hat alone", !converged(1.20, 1200))
check("a model is not reported on ESS alone", !converged(1.01, 50))
check("the limits are the stated ones, not whatever the data happened to give",
      RHAT_LIMIT == 1.05 && ESS_LIMIT == 400)
check("exactly at the ESS limit counts as enough", converged(1.01, 400))
check("exactly at the R-hat limit does not", !converged(1.05, 1200))
check("a diagnostic that could not be computed is never treated as a pass",
      !converged(NA_real_, 1200) && !converged(1.01, NA_real_))

# --- dispatch order ---------------------------------------------------------------------------
# The expensive models are fitted first, so the results come back in a different order from the
# grid. These checks pin the direction of the undo: the wrong one is a silent row scramble.
scrambled <- undo_dispatch(c("B", "C", "A"), c(2L, 3L, 1L))
check("results come back in the order the jobs were built in",
      identical(scrambled, c("A", "B", "C")))
check("applying the permutation instead of inverting it would have been wrong",
      !identical(c("B", "C", "A")[c(2L, 3L, 1L)], c("A", "B", "C")))
check("an unpermuted dispatch leaves the results alone",
      identical(undo_dispatch(c("A", "B", "C"), 1:3), c("A", "B", "C")))
check("a dispatch that is not a permutation of the jobs is refused",
      inherits(tryCatch(undo_dispatch(c("A", "B"), c(1L, 1L)), error = function(e) e), "error"))
check("a dispatch of the wrong length is refused",
      inherits(tryCatch(undo_dispatch(c("A", "B"), 1:3), error = function(e) e), "error"))

# --- writing results files --------------------------------------------------------------------
# The retry is the whole point of write_results, and it exists because of something that
# happened: a run that had finished all eighteen BKMR models died on a write.csv that returned
# EINTR after the machine woke from sleep, and ten hours of sampling went with it. write_results
# resolves write.csv in the global environment, which is where common.R was sourced, so a
# stand-in defined here is the one it calls -- that is the seam the last two checks use. The
# pause is injected so they do not actually sleep.
sandbox <- file.path(tempdir(), "write-results")
dir.create(sandbox, showWarnings = FALSE)
frame <- data.frame(a = 1:2, b = c("x", "y"), stringsAsFactors = FALSE)
immediately <- function(n) invisible(n)

plain <- file.path(sandbox, "plain.csv")
write_results(frame, plain)
check("a results file is written and reads back unchanged",
      identical(read.csv(plain, stringsAsFactors = FALSE), frame))
check("the temporary file it renames from is not left behind",
      !file.exists(paste0(plain, ".partial")))

refusals <- 0L
write.csv <- function(...) {
  refusals <<- refusals + 1L
  if (refusals < 3L) stop("cannot open the connection")
  utils::write.csv(...)
}
retried <- file.path(sandbox, "retried.csv")
write_results(frame, retried, pause = immediately)
check("a write that fails twice is retried until it succeeds",
      refusals == 3L && identical(read.csv(retried, stringsAsFactors = FALSE), frame))

refusals <- 0L
doomed <- file.path(sandbox, "doomed.csv")
gave_up <- tryCatch(write_results(frame, doomed, attempts = 2L, pause = immediately),
                    error = function(e) e)
check("a write that never succeeds gives up, leaving neither a file nor a fragment",
      inherits(gave_up, "error") && refusals == 2L &&
        !file.exists(doomed) && !file.exists(paste0(doomed, ".partial")))
rm(write.csv)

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
