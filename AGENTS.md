# Repository instructions

For natural-language code generation, read and follow GENERATE.md in full.
Use one AI. This project does not require delegation or other AI roles.

For repository maintenance, preserve docs/DECISIONS.md and the adaptations in
docs/SOURCES.md. Keep the everyday entry point self-contained. Do not copy private
source files, credentials, operational records, or the owner's old workplace code
into this public repository. Examples must be explicitly fictional.

Run `Rscript tests/test_verify_results.R` after changing the comparator. If R is
unavailable, record that limitation; do not report execution as passed. Changes to
the example should also run `Rscript tests/test_grouped_report.R` when its packages
are available. No model API calls or production database connections are needed
for repository tests.

For changes to preparation, also run `Rscript tests/test_inputs_and_properties.R`.
For dashboard changes, run `Rscript tests/test_shiny.R` (requires testthat).
SQL checks can be exercised with `python3 tests/test_sql_source.py` using the
disposable MySQL initialization harness described in docs/VALIDATION.md.
