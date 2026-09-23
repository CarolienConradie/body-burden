# Pinned R environment for the NHANES analysis (Phase 5). Run from r/:
#   Rscript install.R      -> installs into the project library and writes renv.lock
options(repos = c(CRAN = "https://cloud.r-project.org"))
renv::init(bare = TRUE, restart = FALSE)
pkgs <- c("survey", "mitools", "gWQS", "qgcomp", "bkmr", "jsonlite", "data.table", "future", "future.apply")
renv::install(pkgs, prompt = FALSE)
renv::snapshot(packages = c(pkgs, "renv"), prompt = FALSE)
for (p in pkgs) cat(p, as.character(packageVersion(p)), "\n")
