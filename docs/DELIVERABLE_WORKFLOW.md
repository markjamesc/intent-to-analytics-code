# Grounded Deliverable Workflow

[GENERATE.md](../GENERATE.md) remains the everyday entry point. Use this track
when the stakeholder knows the metrics and format.

## 1. Metric & Format Lock — Owner Lock 1

Start with a [fictional example](../examples/deliverable). Confirm the grain,
units, tolerance, tables, qualified columns, join keys, filters, aggregation,
deduplication and date window against a schema snapshot. Lock the Excel layout,
Shiny bindings or ML contract with the owner. Record who and when. Re-lock changes.

Use simple SQL fragments for filters and aggregation. The gate checks identifiers
against declared tables and a small SQL vocabulary. Keep prose in the definition.
For SQLite rc24.1, cast date parts before comparing with numbers, as in
`CAST(strftime('%m', orders.day) AS INTEGER) = 3`.

## 2. Dual-Track Verified Compute + Artifact Build

Track A computes metrics and builds the artifact. Write Track B separately to
recompute from raw inputs. Both tracks can share mistakes. Agreement cannot
prove independence or business meaning.

Use wide UTF-8 CSVs with unique, nonblank text keys and one column per metric ID.
Match by key. Numeric differences must be at most `max(abs, rel * max(|A|, |B|))`.
Cap `rel` at 0.01. An `abs` above 1e-6 requires a nonblank
`canonical.tolerance_reason`. Compare other text exactly. Only literal `NA`
matches missing `NA`. Reject blanks, NaN, infinity and `NA` keys.

## 3. Deliverable Parity Gate & Handoff — Owner Lock 2

Use Python 3.11+ and jsonschema. Resolve spec paths from the spec directory.
Pass the app or pipeline directory as the artifact for bundles.

```sh
python3 -m deliverable_gates.check --spec metric_spec.json \
  --track-a a.csv --track-b b.csv --artifact report.xlsx --receipt receipt.json
python3 -m unittest discover -s tests -p 'test_deliverable_gates.py' -v
```

- Excel uses openpyxl to clear caches on a copy before LibreOffice recalculation.
  Without LibreOffice, `--allow-cached` accepts potentially stale caches.
  Check sheets, errors, numeric cells, KPIs and ordered series by one-based chart
  index. Supply one `category_labels` string per key in order or use the sole
  non-grain key field. Declare `"categories": "none"` for absent references.
- Excel requires nonempty `charts` or `embedded_plots` (both are allowed).
  With embedded plots, `kpis` may be omitted and literal-only books need no
  recalculation. For each [openxlsx report](r_deliverable_architecture.md)
  sheet, add an entry like this to `deliverable.embedded_plots`.

  ```json
  {
    "sheet": "segment", "freeze_panes": "B2", "min_plots": 1,
    "table": {
      "header_row": 1, "start_col": 1,
      "key_columns": {"category": "category"},
      "metric_columns": {"orders": "orders", "on_time_orders": "on_time_orders",
                         "on_time_rate": "on_time_rate"},
      "percent_columns": ["on_time_rate"]
    }
  }
  ```

  Header positions are one-based. `start_col` defaults to 1. Map all metrics
  and every key outside the scope to unique headers. By default, filter Track B
  by `grain` equal to the sheet name if that key exists, otherwise use all rows.
  An explicit `"scope": {"grain": "segment"}` replaces that filter with exact
  key matches. Supply one row per scoped key through the last worksheet row.
  Optional `freeze_panes` and `percent_columns` check the original layout.
  Frozen boundaries follow the split counts even after scrolling. Quoted or
  escaped percent signs do not apply percentage scaling. Date keys use ISO dates.
  Each declared sheet must be visible. Drawing parts cannot be shared across
  worksheets. The receipt counts distinct PNG/JPEG media paths per sheet
  (minimum one), excluding hidden pictures and anchors without positive area.
  Grouped pictures count too.
  Image checks cover file structure and dimensions, with additional decoding
  when Pillow is installed. Receipts record its version or flag structural-only
  checks. These checks cannot establish what the pixels represent.
- Shiny uses Rscript on PATH or `DELIVERABLE_RSCRIPT`. Static checks require
  literal IDs inside `ui`, render bindings inside `server`, a manifest and
  snapshot CSV parity. Each output must name its metric and contain the snapshot
  basename as a string, directly or through named top-level helpers or variables.
  Name tracing ignores scope and control flow. It cannot prove rendered values
  without running the app.
- ML checks split boundaries (`row_id,split` plus `entity` or ISO `time`), seed
  and optional rerun parity. The `predictions` CSV needs `row_id,model,actual,prediction`
  with finite numbers for actual and prediction, once per test ID per model
  including baseline and candidate. Compare MAE, MSE, RMSE, R² for nonconstant targets and exact numeric
  label accuracy with evaluation and Track B. Other metrics get parity only.
  These checks cannot rule out feature leakage.

Exit zero means declared checks passed. Review receipt limitations and hashes.
Hand off the artifact, code, transform log and receipt for owner review.
Do not push or publish without approval.
