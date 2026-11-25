# Run every fast model script end to end against the synthetic fixture, and check that the one
# planted effect comes back and nothing else does.
#
# This is the only automated test of the code that produces the findings. It needs no real data,
# so it runs in CI on every push, in seconds, where `make validate` needs the hour-long rebuild.
#
#   Rscript r/test_models.R

ROOT_DIR <- normalizePath(getwd())
if (!file.exists(file.path(ROOT_DIR, "r", "common.R"))) {
  stop("run from the project root")
}

WORK <- file.path(tempdir(), paste0("body-burden-fixture-", Sys.getpid()))
dir.create(WORK, recursive = TRUE, showWarnings = FALSE)
on.exit(unlink(WORK, recursive = TRUE), add = TRUE)

failures <- 0
checks <- 0
check <- function(description, expression) {
  ok <- isTRUE(tryCatch(expression, error = function(e) conditionMessage(e)))
  cat(sprintf("%-66s %s\n", description, if (ok) "ok" else "FAIL"))
  checks <<- checks + 1
  if (!ok) failures <<- failures + 1
}

run <- function(script, ..., env = character()) {
  started <- Sys.time()
  status <- system2("Rscript", c(script, ...),
                    env = c(paste0("BODY_BURDEN_DATA=", shQuote(WORK)), env),
                    stdout = file.path(WORK, "stdout.log"),
                    stderr = file.path(WORK, "stderr.log"))
  seconds <- as.numeric(difftime(Sys.time(), started, units = "secs"))
  if (status != 0) {
    cat(sprintf("\n--- %s failed (exit %d) ---\n", script, status))
    cat(paste(utils::tail(readLines(file.path(WORK, "stderr.log"), warn = FALSE), 20),
              collapse = "\n"), "\n")
  }
  list(status = status, seconds = seconds)
}

results <- function(name) {
  path <- file.path(WORK, "results", name)
  if (!file.exists(path)) return(NULL)
  read.csv(path, stringsAsFactors = FALSE)
}

cat("building the fixture\n")
stopifnot(run("r/fixture.R", shQuote(WORK))$status == 0)

PLANTED_PCT <- 20

cat("\nM1: one model per exposure x outcome x stratum\n")
m1_run <- run("r/m1_single.R")
check("m1_single.R runs to completion against the fixture", m1_run$status == 0)
m1 <- results("m1_single.csv")
check("it writes an estimate for every exposure, outcome and stratum it could fit",
      !is.null(m1) && nrow(m1) > 200)

if (!is.null(m1)) {
  planted <- m1[m1$analyte == "BP-3" & m1$outcome == "ln_TT" & m1$stratum == "men", ]
  check("the planted effect is estimated at all", nrow(planted) == 1)
  check("the planted effect comes back at about the size it was planted",
        nrow(planted) == 1 && abs(planted$pct_difference - PLANTED_PCT) < 5)
  check("its interval excludes zero, so a real effect is called real",
        nrow(planted) == 1 && planted$ci_low > 0)
  check("it survives multiple-testing correction, which is the point of planting it",
        nrow(planted) == 1 && planted$q_value < 0.05)

  # Everything other than the planted pair is null by construction. The fixture's design degrees
  # of freedom are as thin as the real one's, so the hit rate is expected to run above 5%
  # (r/permute.R measures exactly that on the real data); this only has to catch a grid that has
  # stopped discriminating at all.
  others <- m1[!(m1$analyte == "BP-3" & m1$outcome == "ln_TT" & m1$stratum == "men") &
                 m1$outcome %in% c("ln_TT", "ln_E2", "ln_SHBG"), ]
  check("the pairs with nothing planted in them mostly come back null",
        mean(others$q_value < 0.05, na.rm = TRUE) < 0.05)
  check("every reported interval brackets its own point estimate",
        all(m1$ci_low <= m1$pct_difference & m1$pct_difference <= m1$ci_high))
  check("every p-value is a probability",
        all(m1$p_value >= 0 & m1$p_value <= 1, na.rm = TRUE))
  check("the design degrees of freedom are reported and positive",
        all(m1$design_df > 0))
  check("the fixture reproduces thin residual degrees of freedom, as the real design has",
        any(m1$residual_df < 10))
}

cat("\nM3: quantile g-computation on the mixture\n")
m3_run <- run("r/m3_qgcomp.R")
check("m3_qgcomp.R runs to completion against the fixture", m3_run$status == 0)
m3 <- results("m3_qgcomp.csv")
check("it writes one row per mixture, outcome and stratum", !is.null(m3) && nrow(m3) >= 9)
if (!is.null(m3)) {
  check("the mixture carrying the planted chemical points the way it was planted",
        {
          row <- m3[m3$mixture == "urinary" & m3$outcome == "ln_TT" & m3$stratum == "men", ]
          nrow(row) == 1 && row$psi > 0
        })
  check("every qgcomp interval brackets its own estimate",
        all(m3$ci_low <= m3$pct_difference & m3$pct_difference <= m3$ci_high))
}

cat("\nThe thyroid arm\n")
thyroid_run <- run("r/thyroid.R")
check("thyroid.R runs to completion against the fixture", thyroid_run$status == 0)
thyroid <- results("thyroid.csv")
check("it writes both the primary grid and sensitivity S7",
      !is.null(thyroid) && length(unique(thyroid$sensitivity)) == 2)

cat("\nThe detectable-effect analysis\n")
mde_run <- run("r/mde.R")
check("mde.R runs to completion against the fixture", mde_run$status == 0)
mde <- results("mde.csv")
check("every primary estimate gets a threshold",
      !is.null(mde) && all(!is.na(mde$mde_corrected_pct[mde$primary == "TRUE"])))
if (!is.null(mde)) {
  check("the planted effect is one the fixture was powered to find",
        {
          row <- mde[mde$analyte == "BP-3" & mde$outcome == "ln_TT" & mde$stratum == "men" &
                       mde$arm == "hormones", ]
          nrow(row) == 1 && isTRUE(as.logical(row$powered_for_observed))
        })
  check("the corrected threshold is stricter than the nominal one",
        all(mde$mde_corrected_pct >= mde$mde_nominal_pct, na.rm = TRUE))
}

cat("\nThe permutation calibration\n")
permute_run <- run("r/permute.R", "2", "freedman-lane")
check("permute.R runs to completion against the fixture", permute_run$status == 0)
permutation <- results("permutation_freedman-lane.csv")
check("it records every estimate of every permutation",
      !is.null(permutation) && length(unique(permutation$permutation)) == 2)
if (!is.null(permutation)) {
  check("permuting destroys the planted effect, which is what a null has to look like",
        {
          rows <- permutation[permutation$analyte == "BP-3" & permutation$outcome == "ln_TT" &
                                permutation$stratum == "men", ]
          nrow(rows) == 2 && all(abs(rows$pct_difference) < PLANTED_PCT / 2)
        })
}

cat("\nM4: Bayesian kernel machine regression, and its convergence diagnostics\n")
# Deliberately far too short to converge. That is the point: the fixture proves the diagnostics
# notice, which a long run that passes would not.
# Three models, not one: the expensive models are dispatched first, so with a single model the
# reordering that puts the results back into the grid's order is never exercised. 200 iterations
# instead of 400 keeps the whole thing about as quick as one model at 400 was.
# One place for the fixture's run length, because the assertions below check it is recorded
# with the estimate and two copies of the number drift apart the moment one is changed.
M4_FILES <- c("m4_bkmr.csv", "m4_bkmr_diagnostics.csv", "m4_bkmr_pips.csv",
              "m4_bkmr_overall.csv")
M4_MODELS <- 3L
M4_CHAINS <- 4L
M4_ITERATIONS <- 200L
m4_run <- run("r/m4_bkmr.R", as.character(M4_MODELS),
              env = c(sprintf("BKMR_CHAINS=%d", M4_CHAINS),
                      sprintf("BKMR_ITER=%d", M4_ITERATIONS)))
check("m4_bkmr.R runs to completion against the fixture", m4_run$status == 0)
m4 <- results("m4_bkmr.csv")
check("it writes one row per model, with its diagnostics",
      !is.null(m4) && nrow(m4) == M4_MODELS &&
        all(c("rhat_max", "ess_min", "converged") %in% names(m4)))
# The dispatch order is a scheduling decision and must not reach the file. The fixture's three
# models differ in size, so cost-ordered dispatch does not match the grid order, and a file that
# came back in dispatch order would fail this.
check("the rows are in the grid's order, not the order the workers finished in",
      !is.null(m4) && identical(m4$stratum, c("men", "premenopausal", "postmenopausal")))
diagnostics <- results("m4_bkmr_diagnostics.csv")
check("every monitored parameter gets an R-hat and an effective sample size",
      !is.null(diagnostics) && nrow(diagnostics) > 20)
if (!is.null(m4)) {
  check(sprintf("%d iterations is not enough, and the diagnostics say so", M4_ITERATIONS),
        all(!as.logical(m4$converged)))
  check("the chain count and iteration count are recorded with the estimate",
        all(m4$chains == M4_CHAINS) && all(m4$iterations == M4_ITERATIONS))
  # The whole reason for this change: the superseded diagnostic looks fine here while R-hat is
  # enormous. If this check ever fails, the old one was good enough after all.
  check("the diagnostic this replaces is comfortable where R-hat is not",
        max(m4$rhat_max) > 2 && max(m4$converge_gap_sd) < 1)
  check("chains that disagree widen the interval rather than narrowing it",
        all(m4$between_chain_spread_sd >= 0) && all(m4$sd_75_vs_50 > 0))
  # A monitored parameter that cannot vary monitors nothing, and the gate skips constants, so a
  # dead parameter is silent. One was: `h_mean` read fit$h.hat, which kmbayes leaves frozen
  # unless est.h = TRUE. The selection indicators are exempt because a delta legitimately sticks
  # at 0 or 1 for a whole short run; everything else is continuous and must move.
  continuous <- diagnostics[!grepl("^delta_", diagnostics$parameter), ]
  check("every continuously-valued monitored parameter actually varies",
        nrow(continuous) > 0 && all(!is.na(continuous$rhat)) && all(!is.na(continuous$ess)))

  # The crash guard. The sampling is checkpointed the moment it finishes, so a failure in the
  # formatting or the writing below it costs seconds rather than the run -- which is not
  # hypothetical: a run that had fitted all eighteen real models died on the last of the four
  # writes and was lost entirely. These two checks are what say the recovery path works: the
  # rebuild reproduces all four files byte for byte, and it does so without refitting, which is
  # the point of having it.
  before <- lapply(M4_FILES, function(f) tools::md5sum(file.path(WORK, "results", f)))
  rebuild <- run("r/m4_bkmr.R", as.character(M4_MODELS),
                 env = c(sprintf("BKMR_CHAINS=%d", M4_CHAINS),
                         sprintf("BKMR_ITER=%d", M4_ITERATIONS), "BKMR_REBUILD=1"))
  after <- lapply(M4_FILES, function(f) tools::md5sum(file.path(WORK, "results", f)))
  check("the four result files can be rebuilt from the checkpoint, unchanged",
        rebuild$status == 0 && identical(unname(unlist(before)), unname(unlist(after))))
  check("the rebuild does not refit anything",
        rebuild$seconds < m4_run$seconds / 4)
}

cat("\nThe positive and negative controls\n")
controls_run <- run("r/controls.R")
# The fixture plants nothing in cotinine, so the positive control is expected to FAIL here. That
# is the correct outcome: it proves the control is a real test rather than something that passes
# whatever it is given.
check("controls.R reports a failing positive control on data with no smoking effect in it",
      controls_run$status != 0)

cat(sprintf("\n%d checks, %d failed\n", checks, failures))
total <- sum(vapply(list(m1_run, m3_run, thyroid_run, mde_run, permute_run, controls_run),
                    function(r) r$seconds, numeric(1)))
cat(sprintf("%.0f seconds for every model script against the fixture\n", total))
if (failures > 0) quit(status = 1)
