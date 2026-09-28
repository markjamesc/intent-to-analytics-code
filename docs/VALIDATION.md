# Validation record — version 0.1.0

Executed on 2026-09-28 in an isolated Linux workspace with R 4.3.3.

## Passed

- **31 comparator tests** in `tests/test_verify_results.R`: valid results, row
  ordering, count/rate corruption, NA/zero/NaN distinctions, numeric tolerance,
  categorical decisions, wrong group assignment, missing groups, duplicate or
  missing keys, undeclared/missing fields, extra/missing tables, type differences,
  infinity handling, invalid contracts, explicit empty-output rules, unsupported
  nested columns, overlapping memberships, changed membership, and failure blocking
  downstream publication.
- **Grouped report test** in `tests/test_grouped_report.R`: identifier preservation,
  known-answer totals/rates, zero-denominator and all-missing groups, corruption of
  every calculated field, membership corruption, workbook sheet names, values and
  dimensions, verified RDS equality, and two embedded chart images.
- **Actual demo run**: produced the workbook and RDS from the fictional CSV.
- **R parse checks**: all five R files parsed successfully.
- **Shiny construction check**: app.R constructed a `shiny.appobj` and loaded the
  same verified entity/class result bundle. This was not a browser interaction test.
- **Visual inspection**: the embedded class chart was rendered and inspected;
  title, axis labels, category labels and missing-value caption were readable.

The demo emits expected ggplot warnings for missing rates; the tables preserve
those rates as NA and the chart caption explains the omitted bars.

Package versions used: dplyr 1.1.4, tidyr 1.3.1, purrr 1.0.2, readr 2.1.5,
janitor 2.2.1.9000 (source checkout), ggplot2 3.4.4, openxlsx 4.2.5.2, shiny 1.8.0.
This records a tested environment, not a claim of compatibility with every version.
The scripts need a tidyr version supporting `nest(.by = ...)` and purrr supporting
`list_rbind()`; the tested versions satisfy those requirements.

## Not executed / not established

- The illustrative SQL was not executed against MySQL. No live database was
  connected; its assumed schema and enforcement limitations are stated in the file.
- No machine-learning fit or algorithm comparison was run. GENERATE.md defines how
  the AI should generate that work after the target and tradeoffs are established.
- The AI acceptance scenarios have not been benchmarked across models or requests.
  They are a reproducible manual test plan, not a completed pass score.
- The R comparator tests establish its exercised behavior. They do not establish
  that arbitrary generated primary/reference calculations are correct or independent.
- End-to-end browser interaction and full workbook-page layout were not tested.

## Reproduce

From the repository root with R and the README dependencies installed:

```sh
Rscript tests/test_verify_results.R
Rscript tests/test_grouped_report.R
Rscript examples/grouped_report.R
```

Then use `shiny::runApp("examples/shiny")` from R at the repository root to inspect
the dashboard. Generated output stays in the ignored `results/` directory.
