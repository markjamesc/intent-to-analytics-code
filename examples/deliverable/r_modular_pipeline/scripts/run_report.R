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
write_report(tables, cfg)
saveRDS(tables, cfg$tables)
