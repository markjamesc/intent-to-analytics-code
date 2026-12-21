# Fictional shop panel. Resolve paths when sourced from the project root or the app.
project_root <- if (file.exists("config.R")) "." else ".."
output_dir <- file.path(project_root, "results")
cfg <- list(
  orders = file.path(project_root, "example_data", "orders.csv"),
  shops = file.path(project_root, "example_data", "shops.csv"),
  output_dir = output_dir,
  tables = file.path(output_dir, "tables.rds"),
  workbook = file.path(output_dir, "dispatch.xlsx"),
  workflow = file.path(output_dir, "workflow.rds"),
  model_note = file.path(output_dir, "model.txt"),
  report_title = "Order Dispatch Performance",
  dates = as.Date(c("2026-01-01", "2026-03-31")),
  shop_count = 6L,
  window = 7L,
  dispatch_limit = 24,
  groupings = c("segment", "region"),
  labels = c(segment = "Shop segment", region = "Region", on_time_rate = "On-time dispatch",
             predictions = "Next order", risk = "Probability of late dispatch"),
  rate_columns = c("on_time_rate", "risk", "baseline"),
  predictors = c("items", "on_time", "recent_hours"),
  train_share = 0.75
)
