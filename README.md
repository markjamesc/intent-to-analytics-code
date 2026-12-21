# Intent to Analytics Code

Turn an ordinary request into readable SQL and modular R code using one AI.

Describe the work, provide files or database context, and ask for the output you need:
data preparation, grouped data frames, analysis, machine learning, Excel workbooks
with charts, or Shiny dashboards.

## Use it now

1. Open **[GENERATE.md](GENERATE.md)** and paste its complete contents into one AI chat
   (or attach it and explicitly ask the AI to read and follow it).
2. Give your request and attach the relevant files or database information.
3. Answer only questions that would materially change the code. Receive complete
   code, run instructions, visible assumptions, and an honest verification status.

For example:

> Use GENERATE.md. Read these CSVs and produce an Excel workbook with one sheet
> per grouping and useful charts. Calculate total events, total exposure, and
> events divided by exposure for each class and entity. A zero denominator gives
> NA. Keep identifiers as text. Check every grouped result before writing the workbook.

Use a capable single AI that can read your attachments. File inspection and code
execution depend on that AI environment. A generated script is usable locally even
when the chat cannot run R or connect to your database.

## What this version is

**Version 0.1.0 is a standalone, prompt-driven code generation kit.** The AI is
supplied by your existing chat or coding assistant. No API key, hosted app, or
multi-agent orchestrator is required by this repository.

- **SQL:** source extraction, mechanical joins, and source-gate checks.
- **R:** wrangling, grouping, calculations, optional modeling, and requested outputs.
- **Shape/Measure:** a separate reference calculation checks every output table,
  group membership, key, and calculated field before publication.
- **Charts:** selected by the AI from the data and the requested purpose.
- **ML:** clarify the target, prediction timing, and error tradeoffs; compare
  suitable models using appropriate validation. Never invent a winning model.

The code keeps a familiar tidyverse dialect while improving modularity, collection
structure, and correctness. Only stages relevant to the job are emitted.

## Included

| File | Purpose |
|---|---|
| [GENERATE.md](GENERATE.md) | Complete instructions for one AI; the everyday entry point |
| [Grounded Deliverable Workflow](docs/DELIVERABLE_WORKFLOW.md) | Verify a requested workbook, Shiny app or ML deliverable against independently computed metrics |
| [docs/DESIGN.md](docs/DESIGN.md) | Architecture, workflow, inputs/outputs, validation, and implementation scope |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Requirements settled during the design discussion |
| [docs/SOURCES.md](docs/SOURCES.md) | Exact upstream source version and adaptations |
| [R/verify_results.R](R/verify_results.R) | Executable comparison gate for named result tables |
| [examples/grouped_report.R](examples/grouped_report.R) | Tidyverse example with separate primary/reference calculations and Excel output |
| [examples/shiny/app.R](examples/shiny/app.R) | Classic Shiny view of the same verified tables |
| [examples/sql/source_and_checks.sql](examples/sql/source_and_checks.sql) | MySQL example of checked source delivery |
| [tests/test_verify_results.R](tests/test_verify_results.R) | Fault-injection tests for the R comparator |
| [tests/test_inputs_and_properties.R](tests/test_inputs_and_properties.R) | Input failures, overflow and 20 randomized analytical fixtures |
| [tests/test_shiny.R](tests/test_shiny.R) | Shiny reactive tables/charts and malformed-bundle checks |
| [tests/test_sql_source.py](tests/test_sql_source.py) | Real MySQL 8 checks in a disposable, offline data directory |
| [tests/acceptance.md](tests/acceptance.md) | Scenarios for evaluating AI-generated code |
| [docs/VALIDATION.md](docs/VALIDATION.md) | What was actually tested and what remains untested |

## Try the R example

From the repository root, with R and the stated packages installed:

```r
install.packages(c("dplyr", "tidyr", "purrr", "readr", "janitor",
                   "ggplot2", "openxlsx", "shiny"))
```

```sh
Rscript tests/test_verify_results.R
Rscript tests/test_grouped_report.R
Rscript tests/test_inputs_and_properties.R
Rscript examples/grouped_report.R
```

The example reads the explicitly fictional CSV in `examples/data/`, checks its
results, and saves a workbook and an RDS bundle under `results/`. It does not
substitute synthetic data when a requested input is missing. The workbook plot
is embedded with `openxlsx::insertPlot`; publishing therefore also needs an R
graphics device capable of rendering PNG images.

Launch the optional dashboard from the repository root:

```r
shiny::runApp("examples/shiny")
```

For the automated Shiny test, install `testthat`, then run
`Rscript tests/test_shiny.R`. SQL test requirements and the full run record are
in [docs/VALIDATION.md](docs/VALIDATION.md).

For your own request, use GENERATE.md. The included example demonstrates one
analysis; it is not a universal engine for arbitrary data or machine learning.

## Reliability boundaries

The primary and reference calculations are written by the same AI. Comparing them
can catch implementation defects, but is not independent multi-AI validation or
a proof that the requested definition is correct. Source checks and analytical
checks must actually run before a result is described as verified. A successful
sample does not certify future generated scripts.

See [COPYRIGHT.md](COPYRIGHT.md) for use rights.
