# Example requests

First paste or attach GENERATE.md. Then provide a request and the actual source
context. These are starting points, not a required questionnaire.

## SQL delivery

> Here is my MySQL schema and its data dictionary. Query these observation and
> lookup tables for the fields needed by this R analysis. Include the source-gate
> checks. This is the physical row key, this is the entity key, and this lookup
> should be one-to-one on entity. Do not calculate the analysis in SQL.

## Grouped Excel workbook

> Read these two files and build the grouped result tables for entity and class.
> Calculate the event total, exposure total, and their ratio. Exclude paired missing
> observations from sums; return NA for an all-missing group or zero denominator.
> Give me an Excel workbook with sheets and suitable graphs. Verify every result.

## Dashboard

> Build a classic Shiny dashboard from this verified result bundle. Let me switch
> grouping dimensions and inspect the corresponding table and chart. Choose the
> graph types and layout. Keep the original checked values.

## File wrangling

> Read these CSV files, clean column names, preserve identifiers as text, and combine
> the files at their existing row grain. Return one tibble and the source checks.
> Their schemas should match; do not silently discard nonmatching columns.

## Machine learning

> I want to predict whether an entity will have an event in the next 30 days.
> These historical records contain the outcome and candidate predictors, with a
> dictionary showing when each predictor was available. Ask me what you need to
> know about missed events versus false alarms. Compare suitable models, choose
> the evaluation metric, and generate readable R code and an Excel comparison.

The AI should ask for missing consequential details, then generate code. If it
cannot execute the models, it should provide the comparison code without claiming
that a particular model has won.
