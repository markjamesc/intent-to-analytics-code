# Fictional order dispatch

Run from this directory with R 4.1+ and a PNG-capable graphics device. Install
tidyverse (including dplyr 1.1.1+ and purrr 1.0+), janitor, zoo, scales and openxlsx.

```sh
Rscript scripts/run_report.R
```

The generated fictional CSVs in `example_data/` contain six shops and 540 orders.
Each shop has one order per day from January through March 2026. The report groups
orders by segment and region and counts dispatches within 24 hours, inclusive.
Check the console verification table and the process exit status. Open
`results/dispatch.xlsx` or read `results/tables.rds` in R.

With tidymodels installed the runner also fits the optional next-order model,
saves its workflow and adds held-out predictions to both outputs. See
`results/model.txt` for scores or the skip reason. For the optional dashboard
install shiny and bslib with `page_sidebar()` support, then run
`shiny::runApp("app")` from this directory in R.

See the [architecture guide](../../../docs/r_deliverable_architecture.md) for
window boundaries, verification and prediction timing.
