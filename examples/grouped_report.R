# ---- Libraries and configuration ---------------------------------------------
library(dplyr)
library(tidyr)
library(purrr)
library(readr)
library(janitor)
library(ggplot2)
library(openxlsx)

source("R/verify_results.R")

CONFIG <- list(
  input = "examples/data/observations.csv",
  groups = c("entity", "class"),
  output_dir = file.path("results", format(Sys.Date(), "%Y-%m-%d"))
)

# This example is fictional. Rows are observations, not necessarily unique entities.
# Paired missing events/exposure are excluded from sums. All-missing sums are NA.
# n_obs counts all observations. A zero or missing denominator produces NA.

# ---- Prep --------------------------------------------------------------------
parse_measure <- function(x) {
  # Explicit casting keeps very large scientific-notation values intact.
  values <- suppressWarnings(as.double(x))
  if (any(!is.na(x) & is.na(values))) stop("Measure parsing failed.", call. = FALSE)
  values
}

prepare <- function(config) {
  # Inspect original headers before casting so missing or ambiguous names fail early.
  headers <- names(read_csv(config$input, n_max = 0, col_types = cols(.default = col_character()),
                            name_repair = "minimal"))
  clean_headers <- make_clean_names(headers, allow_dupes = TRUE)
  if (anyDuplicated(clean_headers) || !all(c("row_id", "entity", "class", "events", "exposure") %in% clean_headers)) {
    stop("Missing required columns or ambiguous cleaned column names.", call. = FALSE)
  }
  # Read original names as text, then cast by their cleaned semantic names.
  df <- read_csv(config$input, col_types = cols(
    .default = col_character()
  )) %>% clean_names()
  if (nrow(problems(df))) stop("Input parsing failed.", call. = FALSE)
  df <- df %>% mutate(events = parse_measure(events), exposure = parse_measure(exposure))
  if (!nrow(df) || anyNA(df$row_id) || anyDuplicated(df$row_id)) {
    stop("Expected nonempty input and a unique physical row_id.", call. = FALSE)
  }
  if (!is.character(config$groups) || !length(config$groups) || anyNA(config$groups) || anyDuplicated(config$groups) ||
      !all(config$groups %in% names(df))) stop("Invalid grouping configuration.")
  if (anyNA(df[config$groups]) || any(vapply(df[config$groups], function(x)
      any(!nzchar(trimws(x))), logical(1)))) stop("Missing group identity.")
  if (any(is.na(df$events) != is.na(df$exposure))) stop("Unpaired missing measures.")
  if (any(!is.finite(df$events[!is.na(df$events)])) ||
      any(!is.finite(df$exposure[!is.na(df$exposure)])) ||
      any(df$events < 0, na.rm = TRUE) || any(df$exposure < 0, na.rm = TRUE)) {
    stop("Measures must be finite and nonnegative when present.")
  }
  df
}

# ---- Shape and Measure --------------------------------------------------------
shape <- function(df, groups) {
  groups %>% set_names() %>% map(function(group) {
    df %>% rename(group_value = all_of(group)) %>% nest(.by = group_value)
  })
}

metric_summary <- function(df) {
  df %>% summarize(
    n_obs = n(),
    events = if (all(is.na(events))) NA_real_ else sum(events, na.rm = TRUE),
    exposure = if (all(is.na(exposure))) NA_real_ else sum(exposure, na.rm = TRUE)
  ) %>% mutate(rate = events / if_else(is.na(exposure) | exposure == 0, NA_real_, exposure))
}

measure <- function(pieces) {
  pack <- list(summary = metric_summary)
  map(pieces, function(group_data) {
    map(pack, function(metric) {
      group_data %>% mutate(result = map(data, metric)) %>%
        select(group_value, result) %>% unnest(result)
    })
  })
}

collect_primary <- function(pieces, measured) {
  # Names remain attached until the checking/publishing boundary.
  summaries <- imap(measured, function(metrics, group) {
    metrics$summary
  }) %>% set_names(paste0(names(measured), "__summary"))
  memberships <- imap(pieces, function(group_data, group) {
    group_data %>% mutate(rows = map(data, function(df) select(df, row_id))) %>%
      select(group_value, rows) %>% unnest(rows) %>%
      mutate(dimension = group) %>% select(dimension, group_value, row_id)
  }) %>% list_rbind()
  c(summaries, list(membership = memberships))
}

reference_results <- function(df, groups) {
  # Reconstruct grouping directly from prepared rows, never from primary pieces.
  long <- df %>% pivot_longer(all_of(groups), names_to = "dimension", values_to = "group_value")
  expected <- long %>% group_by(dimension, group_value) %>%
    summarize(
      n_obs = as.integer(length(row_id)),
      events = if (any(!is.na(events))) sum(events[!is.na(events)]) else NA_real_,
      exposure = if (any(!is.na(exposure))) sum(exposure[!is.na(exposure)]) else NA_real_,
      .groups = "drop"
    ) %>% mutate(rate = case_when(
      is.na(exposure) ~ NA_real_, exposure == 0 ~ NA_real_, TRUE ~ events / exposure
    ))
  summaries <- groups %>% set_names() %>% map(function(group) {
    expected %>% filter(dimension == group) %>% select(-dimension)
  }) %>% set_names(paste0(groups, "__summary"))
  memberships <- long %>% select(dimension, group_value, row_id)
  c(summaries, list(membership = memberships))
}

result_contracts <- function(groups) {
  contracts <- groups %>% set_names() %>% map(function(group) list(
    keys = "group_value", values = c("n_obs", "events", "exposure", "rate"),
    numeric = "rate", abs_tol = 1e-12, rel_tol = 1e-12
  )) %>% set_names(paste0(groups, "__summary"))
  c(contracts, list(membership = list(
    keys = c("dimension", "group_value", "row_id"), values = character()
  )))
}

verified_results <- function(df, groups) {
  pieces <- shape(df, groups)
  measured <- measure(pieces)
  actual <- collect_primary(pieces, measured)
  reference <- reference_results(df, groups)
  assure_results(actual, reference, result_contracts(groups))
  measured
}

# ---- Publish -----------------------------------------------------------------
publish <- function(measured, config) {
  dir.create(config$output_dir, recursive = TRUE, showWarnings = FALSE)
  # A recorded temporary graphics device lets insertPlot work in Rscript too.
  graphics_file <- tempfile(fileext = ".pdf")
  grDevices::pdf(graphics_file, width = 7, height = 4)
  grDevices::dev.control(displaylist = "enable")
  on.exit({ grDevices::dev.off(); unlink(graphics_file) }, add = TRUE)
  wb <- createWorkbook()
  percent_style <- createStyle(numFmt = "0.0%")
  imap(measured, function(metrics, group) {
    df <- metrics$summary
    sheet <- paste0(group, "__summary")
    addWorksheet(wb, sheet)
    freezePane(wb, sheet, firstActiveRow = 2)
    writeData(wb, sheet, df)
    addStyle(wb, sheet, percent_style, rows = seq_len(nrow(df)) + 1L,
             cols = match("rate", names(df)), gridExpand = TRUE)
    plot <- ggplot(df, aes(x = group_value, y = rate)) +
      geom_col(na.rm = TRUE, fill = "#287D8E") +
      labs(x = group, y = "Events / exposure", title = paste("Rate by", group),
           caption = "Missing/zero exposure produces NA; missing bars are not zero.") +
      theme_minimal()
    print(plot)
    insertPlot(wb, sheet, startCol = ncol(df) + 3L, startRow = 2L,
               width = 7, height = 4, fileType = "png")
  })
  saveWorkbook(wb, file.path(config$output_dir, "grouped_report.xlsx"), overwrite = TRUE)
  # The same measured values supply the workbook and dashboard.
  saveRDS(list(measured = measured, verified_at = Sys.time()),
          file.path(config$output_dir, "verified_results.rds"))
  invisible(measured)
}

run_report <- function(config) {
  df <- prepare(config)
  measured <- verified_results(df, config$groups)
  publish(measured, config)
}

# Sourcing this file makes its functions available without writing any outputs.
if (sys.nframe() == 0L) run_report(CONFIG)
