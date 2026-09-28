source("examples/grouped_report.R")

config <- CONFIG
config$output_dir <- tempfile("report-test-")
df <- prepare(config)
stopifnot(identical(df$entity, c("001", "002", "003", "004", "001", "005")))
measured <- verified_results(df, config$groups)
alpha <- measured$class$summary %>% filter(group_value == "alpha")
beta <- measured$class$summary %>% filter(group_value == "beta")
gamma <- measured$class$summary %>% filter(group_value == "gamma")
stopifnot(alpha$n_obs == 3L, alpha$events == 3, alpha$exposure == 20,
          abs(alpha$rate - 0.15) < 1e-12,
          beta$n_obs == 2L, beta$events == 1, beta$exposure == 0, is.na(beta$rate),
          gamma$n_obs == 1L, is.na(gamma$events), is.na(gamma$exposure), is.na(gamma$rate))

# All primary fields and memberships are verified; deliberate corruption must fail.
pieces <- shape(df, config$groups)
actual <- collect_primary(pieces, measured)
reference <- reference_results(df, config$groups)
contracts <- result_contracts(config$groups)
for (field in c("n_obs", "events", "exposure", "rate")) {
  corrupted <- actual
  corrupted$class__summary[[field]][1] <- 99
  stopifnot(nrow(compare_results(corrupted, reference, contracts)) > 0)
}
corrupted <- actual
corrupted$membership$group_value[1] <- "wrong-group"
stopifnot(nrow(compare_results(corrupted, reference, contracts)) > 0)

publish(measured, config)
workbook <- file.path(config$output_dir, "grouped_report.xlsx")
stopifnot(file.exists(workbook))
stopifnot(setequal(getSheetNames(workbook), c("entity__summary", "class__summary")))
saved <- readRDS(file.path(config$output_dir, "verified_results.rds"))
stopifnot(identical(saved$measured, measured))
for (group in config$groups) {
  written <- read.xlsx(workbook, sheet = paste0(group, "__summary"))
  expected <- as.data.frame(measured[[group]]$summary)
  # Excel stores numbers without R's integer/double distinction.
  stopifnot(identical(names(written), names(expected)), nrow(written) == nrow(expected))
  for (field in names(expected)) {
    stopifnot(isTRUE(all.equal(written[[field]], expected[[field]], check.attributes = FALSE)))
  }
}
entries <- unzip(workbook, list = TRUE)$Name
stopifnot(sum(grepl("^xl/media/.*\\.png$", entries)) == length(config$groups))
unlink(config$output_dir, recursive = TRUE)
cat("PASS: known results, all-field corruption checks, membership corruption, Excel/RDS roundtrip and embedded charts.\n")
