source("examples/grouped_report.R")

checks <- 0L
check <- function(condition, name) {
  if (!isTRUE(condition)) stop(paste("FAILED:", name), call. = FALSE)
  checks <<- checks + 1L
  cat("PASS:", name, "\n")
}
fails <- function(expr) {
  tryCatch({ force(expr); FALSE }, error = function(e) TRUE)
}
with_input <- function(df, fun) {
  path <- tempfile(fileext = ".csv")
  on.exit(unlink(path))
  write_csv(df, path, na = "NA")
  config <- CONFIG
  config$input <- path
  fun(config)
}

base <- prepare(CONFIG)
dirty <- base
names(dirty) <- c("Row ID", "Entity", "Class", "Events", "Exposure")
with_input(dirty, function(config) {
  result <- prepare(config)
  check(identical(result$entity, base$entity), "cleaned headers preserve leading-zero IDs")
  check(isTRUE(all.equal(result$events, base$events)), "cleaned headers still parse measures")
})
bad <- base; bad$events <- NULL
with_input(bad, function(config) check(fails(prepare(config)), "missing required measure rejected during prep"))
bad <- base; bad[["Events"]] <- bad$events
with_input(bad, function(config) check(fails(prepare(config)), "ambiguous cleaned names rejected"))
bad <- base; bad$events <- as.character(bad$events); bad$events[1] <- "not-a-number"
with_input(bad, function(config) check(fails(suppressWarnings(prepare(config))), "malformed numeric input rejected"))
bad <- base; bad$row_id[2] <- bad$row_id[1]
with_input(bad, function(config) check(fails(prepare(config)), "duplicate physical ID rejected"))
bad <- base; bad$row_id[1] <- NA_character_
with_input(bad, function(config) check(fails(prepare(config)), "missing physical ID rejected"))
bad <- base; bad$class[1] <- NA_character_
with_input(bad, function(config) check(fails(prepare(config)), "missing grouping rejected"))
bad <- base; bad$events[1] <- NA_real_
with_input(bad, function(config) check(fails(prepare(config)), "unpaired missing values rejected"))
bad <- base; bad$exposure[1] <- -1
with_input(bad, function(config) check(fails(prepare(config)), "negative exposure rejected"))
bad <- base; bad$events[1] <- Inf
with_input(bad, function(config) check(fails(prepare(config)), "infinite input rejected"))
with_input(base[FALSE, ], function(config) check(fails(prepare(config)), "empty source rejected"))
config <- CONFIG; config$groups <- "absent"
check(fails(prepare(config)), "unknown grouping rejected")
config <- CONFIG; config$groups <- 1
check(fails(prepare(config)), "positional grouping rejected")
config <- CONFIG; config$groups <- c("class", "class")
check(fails(prepare(config)), "duplicate grouping rejected")

# Finite input values can still overflow when aggregated; this must block output.
bad <- base; bad$events[1:2] <- 1e308
with_input(bad, function(config) {
  config$output_dir <- tempfile("must-not-publish-")
  on.exit(unlink(config$output_dir, recursive = TRUE))
  check(fails(run_report(config)) && !dir.exists(config$output_dir),
        "shared aggregate overflow blocks final publication")
})
bad <- base[1, ]; bad$events[1] <- 1e308; bad$exposure[1] <- 1e-308
with_input(bad, function(config) check(fails(verified_results(prepare(config), config$groups)),
                                     "rate overflow rejected"))
with_input(base[1, ], function(config) {
  result <- verified_results(prepare(config), config$groups)
  check(result$entity$summary$n_obs == 1L && result$entity$summary$rate == 0.2,
        "single-row source verified")
})

# Additional test oracle: directly subset original rows by each observed key.
# This test oracle is deliberately outside both implementations in the example.
set.seed(20260928)
for (case in seq_len(20)) {
  n_rows <- sample(5:100, 1)
  df <- tibble(
    row_id = paste0("row", seq_len(n_rows)),
    entity = sample(sprintf("%03d", 1:8), n_rows, replace = TRUE),
    class = sample(c("alpha", "beta", "gamma"), n_rows, replace = TRUE),
    events = as.double(sample(0:8, n_rows, replace = TRUE)),
    exposure = as.double(sample(0:15, n_rows, replace = TRUE))
  )
  missing <- sample(c(TRUE, FALSE), n_rows, replace = TRUE, prob = c(0.2, 0.8))
  df$events[missing] <- NA_real_; df$exposure[missing] <- NA_real_
  result <- verified_results(df, CONFIG$groups)
  valid <- TRUE
  for (group in CONFIG$groups) {
    for (key in unique(df[[group]])) {
      rows <- df[df[[group]] == key, ]
      nonmissing <- !is.na(rows$events)
      events <- if (any(nonmissing)) sum(rows$events[nonmissing]) else NA_real_
      exposure <- if (any(nonmissing)) sum(rows$exposure[nonmissing]) else NA_real_
      rate <- if (is.na(exposure) || exposure == 0) NA_real_ else events / exposure
      observed <- result[[group]]$summary
      observed <- observed[observed$group_value == key, ]
      valid <- valid && nrow(observed) == 1 && observed$n_obs == nrow(rows) &&
        isTRUE(all.equal(observed$events, events)) &&
        isTRUE(all.equal(observed$exposure, exposure)) &&
        isTRUE(all.equal(observed$rate, rate))
    }
  }
  check(valid, paste("random fixture", case, "matches direct oracle for every group and field"))
}
cat(checks, "input/property tests passed.\n")
