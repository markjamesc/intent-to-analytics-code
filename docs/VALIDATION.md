# Validation record

Latest run: **2026-09-28 America/Chicago (2026-09-29 UTC)**, on Linux.
The initial 0.1.0 run had 31 comparator checks; the follow-up below expands that
coverage and fixes defects exposed by the new tests.

## Current results

| Area | Actual execution | Result |
|---|---|---|
| R comparator | 37 named tests, including deliberately corrupted results and contracts | PASS |
| Input and analytical properties | 38 named tests, including 20 randomized datasets checked against a separate direct test calculation | PASS |
| Excel/RDS example | Known-answer results, corruption of every calculated field, membership corruption, sheet/value roundtrip, same RDS values, two embedded charts | PASS |
| Shiny | App construction, both group selections, actual reactive table and plot rendering, invalid selection and malformed bundle | PASS |
| SQL source delivery | 14 tests using MySQL 8.0.46, including all 14 source-check rows on a valid fixture and expected failures on corrupted fixtures | PASS |
| Syntax | All seven R files parse; Python SQL test compiles | PASS |

The randomized R fixtures vary group membership, row count, zero exposure and
paired missing values. Every output group and its count, events, exposure and rate
are compared against a direct test calculation. These are seeded, reproducible
fixtures; they are not claims about every possible data distribution.

The SQL run uses MySQL's supported `--initialize-insecure --init-file` mode in a
fresh temporary data directory. It executes the extraction and source-gate SQL,
exports statement results locally for assertions, then exits. This runs the actual
MySQL engine without a listener or access to an existing database. A normal local
server launch was blocked because the execution environment disallows Unix sockets.
The offline harness was used instead. It does not test client authentication,
network transport, multi-client snapshot behavior or production permissions.

## Defects found and fixed

1. **Partial contract name matching:** R's `$` lookup could treat a misspelled
   tolerance name as a valid setting. Unknown, duplicate and misspelled contract
   fields now fail, and lookups use exact names.
2. **Matching overflow:** two calculations could both return Inf and be accepted.
   Numeric Inf/NaN now block verification, including in fields compared exactly.
   Tests cover aggregation overflow and rate overflow from otherwise finite inputs.
3. **CSV header and type validation:** parser declarations using cleaned names could
   miss original headers and allow guessed identifier types. The example now checks
   original/cleaned header mappings, rejects collisions and missing fields, reads
   text explicitly, and checks named numeric casts. Leading-zero IDs are tested.
4. **Malformed dashboard data:** the Shiny example now validates expected result
   tables/columns, grouping identities and numeric values before rendering.

These changes preserve modular R, the list/nesting rules and the SQL/R division.
Every Shape/Measure output still requires its separate reference calculation.

## Tested environment

R 4.3.3; MySQL 8.0.46; dplyr 1.1.4; tidyr 1.3.1; purrr 1.0.2;
readr 2.1.5; janitor 2.2.1.9000 (source checkout); ggplot2 3.4.4;
openxlsx 4.2.5.2; shiny 1.8.0; testthat 3.2.1.

The scripts require tidyr with `nest(.by = ...)` and purrr with `list_rbind()`.
The versions above satisfy that requirement. This is one tested environment, not
an exhaustive R/package/platform compatibility claim.

The example charts omit NA rates and may emit ggplot missing-value warnings.
Those are expected: the underlying tables retain NA and the workbook chart caption
explains that missing bars are not zero. The embedded class chart was visually
inspected during the initial run. The follow-up tests verify embedded chart files
and Shiny plot rendering; full Excel-page and browser visual inspection was not run.

## Reproduce

From the repository root with R and the README dependencies:

```sh
Rscript tests/test_verify_results.R
Rscript tests/test_grouped_report.R
Rscript tests/test_inputs_and_properties.R
Rscript tests/test_shiny.R
```

The Shiny test additionally requires `install.packages("testthat")`.

The SQL test needs Python 3 and a MySQL 8.0 **server executable**, not a database
connection. It creates and removes its own temporary data directory. On Linux:

```sh
MYSQL_TEST_SERVER=/path/to/mysqld python3 tests/test_sql_source.py
```

For a relocated MySQL installation, also set `MYSQL_TEST_BASEDIR` to the install
prefix. `MYSQL_TEST_TMPDIR` optionally selects the parent temporary directory.
MySQL's libraries must be available to the executable. No production database,
password or running server is used by this test.

## Remaining limits

- No ML fit or model comparison has been executed: this repository contains ML
  generation instructions, not a fixed modeling implementation. Generated models
  must be tested on their own data after the target and error tradeoffs are clarified.
- The natural-language acceptance scenarios in `tests/acceptance.md` have not been
  benchmarked across AI models. Prompt adherence is not certified by the R tests.
- A primary/reference agreement still cannot establish that a shared business
  definition is correct. All authored comparisons come from one AI.
- Normal MySQL client connectivity/authentication and full browser interaction were
  not tested. The SQL statements and Shiny reactive outputs were executed as above.
