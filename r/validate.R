# Known-answer checks on the survey pipeline, before any finding is believed.
#
# If the weights, the design or the LOD fills were wrong, these are what would catch it:
#   1. Associations nobody disputes (age and BMI against testosterone and SHBG in men).
#   2. Weighted distributions of the hormones and of urinary BP-3, which can be read against
#      published NHANES and CDC Exposure Report figures.
# It writes data/results/validation.json and prints a pass/fail line per expectation.
#
#   Rscript r/validate.R

source("r/common.R")

df <- read_analytic()
urine <- design_for(df, "urine")
men <- subset(urine, in_analytic_sample & stratum == "men")
women <- subset(urine, in_analytic_sample & stratum %in% c("premenopausal", "postmenopausal"))

checks <- list()
expect <- function(name, value, holds, expectation) {
  checks[[length(checks) + 1]] <<- list(check = name, value = round(value, 4),
                                        expectation = expectation, passed = isTRUE(holds))
  cat(sprintf("%-42s %10.4f  %s  [%s]\n", name, value, ifelse(isTRUE(holds), "PASS", "FAIL"),
              expectation))
}

# 1. Biology that must appear if the design and weights are right.
age_tt <- svyglm(log(LBXTST) ~ RIDAGEYR, design = men)
expect("men: ln testosterone per year of age", coef(age_tt)[["RIDAGEYR"]],
       coef(age_tt)[["RIDAGEYR"]] < 0, "negative")

bmi_shbg <- svyglm(log(LBXSHBG) ~ BMXBMI, design = men)
expect("men: ln SHBG per BMI unit", coef(bmi_shbg)[["BMXBMI"]],
       coef(bmi_shbg)[["BMXBMI"]] < 0, "negative")

tt_by_sex <- svyby(~LBXTST, ~stratum, subset(urine, in_analytic_sample), svymean, na.rm = TRUE)
male_tt <- tt_by_sex[tt_by_sex$stratum == "men", "LBXTST"]
female_tt <- mean(tt_by_sex[tt_by_sex$stratum != "men", "LBXTST"])
expect("men / women mean testosterone ratio", male_tt / female_tt,
       male_tt / female_tt > 10, "> 10-fold")

# 2. Weighted levels, for reading against published figures.
gm <- function(design, variable) {
  form <- as.formula(sprintf("~log(%s)", variable))
  exp(svymean(form, design, na.rm = TRUE)[[1]])
}
expect("men: mean total testosterone (ng/dL)", male_tt, male_tt > 350 && male_tt < 500,
       "350-500, NHANES adult male range")
expect("men: geometric mean SHBG (nmol/L)", gm(men, "LBXSHBG"),
       gm(men, "LBXSHBG") > 30 && gm(men, "LBXSHBG") < 60, "30-60 nmol/L")
expect("women: geometric mean estradiol (pg/mL)", gm(women, "LBXEST"),
       gm(women, "LBXEST") > 5 && gm(women, "LBXEST") < 100, "5-100 pg/mL")

# BP-3 in everyone aged 6+ with a subsample-B weight, by cycle: this is the population the CDC
# Exposure Report tabulates, so the two are directly comparable.
bp3 <- subset(urine, RIDAGEYR >= 6 & !is.na(URXBP3))
for (cy in c("H", "I")) {
  value <- gm(subset(bp3, cycle == cy), "URXBP3")
  label <- ifelse(cy == "H", "2013-14", "2015-16")
  expect(sprintf("BP-3 geometric mean, %s (ng/mL)", label), value,
         value > 5 & value < 100, "CDC Exposure Report range")
}

result <- list(
  generated_at = format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"),
  note = paste("Known-answer checks on the NHANES survey pipeline. Ranges are wide on purpose:",
               "they are meant to catch a broken weight or a mis-parsed column, not to confirm",
               "a hypothesis."),
  checks = checks
)
writeLines(jsonlite::toJSON(result, auto_unbox = TRUE, pretty = TRUE),
           file.path(RESULTS, "validation.json"))
failed <- sum(!vapply(checks, function(c) c$passed, logical(1)))
cat(sprintf("\n%d checks, %d failed\n", length(checks), failed))
if (failed > 0) quit(status = 1)
