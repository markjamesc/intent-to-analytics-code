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
