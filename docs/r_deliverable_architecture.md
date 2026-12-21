# Modular R deliverables

The [fictional dispatch example](../examples/deliverable/r_modular_pipeline/) follows one
order from CSV to workbook and dashboard. Start with `scripts/run_report.R`. Its job is
to source the modules, pass each result to the next function and publish only after the
checks finish. Run it from the example root. The dashboard reads a saved result and can
run in a separate R session.

## 0. Configure the analysis

Keep file paths, the inclusive date range, expected population, rolling window, grouping
names, predictors, thresholds, labels and percentage columns in `config.R`. Use names
consistently. For example, `segment` identifies a source column, a list element and a
worksheet. Its display label can change without changing any of those identifiers.

In this example six fictional shops each receive one order per day for 90 days. All
orders count. Dispatch in exactly 24 hours meets the deadline. The summary reports the
number of orders, the number meeting the deadline and their ratio. Each shop belongs to
one segment and one region. Adding counts across both views would count every order twice.

## 1. Load and check the inputs

In `R/load.R`, declare named readr column types for each source. Keep IDs as text so
leading zeros survive. Reject parse errors, unexpected headers and ambiguous cleaned
names before using janitor to standardize fields. Validate the physical order ID and the
shop lookup key separately.

Build the expected shop-by-day grid and use an anti-join to find missing observations.
The exact row count then rules out extra observations. Check endpoints, missing values
and physical bounds. Use a many-to-one left join, select the analysis fields explicitly
and verify that every order survived with its shop attributes. For a business where
days without orders are normal, define the expected population differently before
adapting this check.

## 2. Derive order features

`R/derive.R` preserves row count and identity. Group by shop and sort by date before
calculating the dispatch flag and a right-aligned seven-order mean. Cap hours at the
deadline before averaging so the feature is available at the decision time even for an
order that has yet to ship. The first six observations per shop lack a full window.
Their rolling values stay missing and the orders still contribute to the summaries.
Keep future labels out of this module.

## 3. Group and verify

In `R/group.R`, name the grouping vector once with `set_names()`. Map `expand_group()`
over it to retain each order ID beside its category and flag. Map `summarize_metrics()`
over those memberships. Each resulting table has a common category column and the same
three measures. Divide component totals within each category. Every observed group has
at least one order.

`assure()` uses the loaded rows to reconstruct memberships, date windows and counts.
It splits dispatch times by the source category and calculates the rate as one minus
the late fraction. Check names, identities, column coverage, category sets, counts and
rate bounds before publication. Allow 1e-12 for floating-point differences in the
rate. The runner saves the named tables together in `results/tables.rds` after checking
the workbook. A failed run can leave files from an earlier run, so check the exit
status before using them.

## 4. Model from the derived orders

The optional `R/model.R` branch scores each shop at the current order's deadline.
It predicts whether the next day's order will miss its deadline. Only this branch
creates the next-order label and removes incomplete windows and unknown outcomes.
The positive class is late. Split unique dates chronologically so shops on the same
day stay together. Exclude training rows whose label day reaches the holdout period.

Fit a logistic workflow using item count, current deadline status and the rolling
mean. Compare held-out rankings with a constant training prevalence. PR-AUC describes
precision and recall for late orders. ROC-AUC summarizes ranking across both classes.
These are illustrative comparisons with no threshold selection or tuning. Keep scored
order IDs, dates, actual outcomes and probabilities together. The runner includes
predictions in the saved tables and records the comparison or skip reason in
`results/model.txt`. A successful fit also produces `results/workflow.rds`.

## 5. Present the same results twice

**Build.** Keep `R/plots.R` free of graphics devices and file writes. Return a ggplot
object from the selected table, grouping name and configuration. Use a zero baseline
for bars and a common percentage axis. A point in the optional prediction view
represents one held-out order.

**Deliver.** In `R/excel.R`, iterate over named tables with `iwalk()`. Write numeric
fractions, apply percentage formatting, freeze the first row and column and place the
plot two blank columns beyond the table. Enable the graphics display list for
headless device copying. Read the workbook back to check table values and sheet names.
For a separate artifact check, declare the sheets in the
[deliverable workflow](DELIVERABLE_WORKFLOW.md) and recompute Track B from the raw CSVs.

In `app/app.R`, a sidebar selects a saved table. The plot card calls the same builder
as Excel. The table card displays the underlying values. Restart the app after a
successful refresh. Keep joins, model fitting and new aggregations out of reactive
display code.
