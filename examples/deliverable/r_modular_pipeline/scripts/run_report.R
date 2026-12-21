library(tidyverse)
library(openxlsx)

source("config.R")
source("R/load.R")
source("R/derive.R")
source("R/group.R")
source("R/model.R")
source("R/plots.R")
source("R/excel.R")

dir.create(cfg$output_dir, showWarnings = FALSE, recursive = TRUE)
orders <- load_orders(cfg)
derived <- derive_orders(orders, cfg)
tables <- group_orders(orders, derived, cfg)
if (requireNamespace("tidymodels", quietly = TRUE)) {
  tables$predictions <- model_orders(derived, cfg)
} else {
  writeLines("Skipped optional model because tidymodels is unavailable.", cfg$model_note)
}

# Count each order once, using just the segment partition. Check the headline
# against individual source rows before handing any values to the publisher.
segment <- tables$segment
total <- sum(segment$orders)
on_time <- sum(segment$on_time_orders)
overall <- on_time / total
stopifnot(total == nrow(orders), on_time == sum(orders$dispatch_hours <= cfg$dispatch_limit),
          abs(overall - (1 - mean(orders$dispatch_hours > cfg$dispatch_limit))) <= 1e-12)
summary_values <- list(total = total, on_time = on_time, overall = overall,
                       shops = n_distinct(orders$shop_id))
write_report(tables, summary_values, cfg)
saveRDS(tables, cfg$tables)
