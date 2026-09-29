# Design and implementation

## Product boundary

A single AI interprets a request and generates SQL/R code. The owner supplies data
context and consequential business definitions. The AI handles technical choices,
chart selection and implementation. The deliverable is readable code the owner can
use locally. The chat's ability to execute code is optional and reported honestly.

Version 0.1.0 uses the owner's existing AI chat. It intentionally does not select
an API vendor/model, require credentials, or build a new web service. This keeps
the first version immediately usable. A future service can use the same contract
after its interface, data access and execution environment are chosen.

## Architecture

| Component | Responsibility | Implemented in |
|---|---|---|
| Single AI conversation | Read request/context; resolve meaning; generate and revise code | GENERATE.md |
| Compact analytical specification | Applicable source, grain, grouping, formulas, timing, outputs and check coverage | Internal notes defined in GENERATE.md §2 |
| SQL output | Source query and executable source checks | Generated per request; illustrative MySQL example |
| R output | Applicable modular functions, analytical reference checks and requested outputs | Generated per request; working grouped report example |
| Comparison mechanism | Compare all contracted tables, keys and fields; block failures | R/verify_results.R |
| User handoff | Complete code, assumptions, run order and actual test status | GENERATE.md §8 |

The specification is expressed in ordinary concise text. R does not need to parse
it: the AI translates it into code. No JSON interpreter or schema registry is
needed. The result comparator does have a small R-list contract listing the
expected tables, keys, fields and tolerances; this belongs inside generated code,
not in a form the owner must fill out.

## Workflow

1. Inspect the request and available data context.
2. Resolve applicable specification items. Ask only about material unknowns.
3. Generate the requested SQL/R modules, checks and outputs.
4. When execution is requested and available, run, inspect failures, repair and
   rerun. Otherwise label the delivery generated and not executed.
5. Deliver code, brief assumptions and run instructions. Subsequent corrections
   update both the implementation and its checks.

A clear request goes straight to code. Source documents and sample records can
answer questions without asking the owner. A task does not need a business-decision
framework, formal hypothesis or fixed nine-stage template.

## Inputs and outputs

Inputs: natural language; CSV/Excel files; table schemas/dictionaries and samples;
SQL dialect; identifiers/join relationships; known definitions; requested outputs.
Database credentials stay in the local environment. Actual schemas are used in
generated code; public repository examples remain generic and fictional.

Outputs are task-dependent: SQL extraction/check scripts, modular R scripts, optional
app.R, or code that returns grouped tibbles and named collections. Execution may
produce Excel, verified RDS bundles, Shiny views and model comparison tables. The
generator does not silently include every possible output.

## R function and collection choices

Keep preparation, Shape, Measure, validation, modeling and publication distinct
where they apply. A file-preparation task can omit Measure, ML and publication.
An analytical task always includes verification of every Shape/Measure result.

Use thin CONFIG, familiar pipes and visible workbook calls. Lists hold explicit
collections; map performs repeated work; nesting retains tabular group identity.
Multiple grouping dimensions and metric families can use measured[[group]][[metric]].
Do not import the upstream engine's entire fixed metric pack into an unrelated job.

## Verification

### Source

Check physical identity, extract coverage, joins and critical values as applicable.
Source checks can run in SQL and a runner can enforce the result. A SQL file that
only returns PASS/FAIL is evidence-producing code, not automatic execution control.
File handoffs also require checks of what R actually received.

### Shape and Measure

Every calculated result requires a separately expressed reference computation from
prepared inputs. Group memberships must be derived independently too. The checker
compares complete table and field coverage, key sets, missingness, and all values.
Production and reference paths cannot share their analytical calculation function.
They can share preparation and comparison infrastructure.

Exact equality applies to IDs, membership, counts, classes and threshold decisions.
Tolerances are opt-in for named continuous fields. Missing or undeclared fields,
missing reference tables, duplicate keys and unauthorized empty outputs fail.
Contract fields must have exact supported names; duplicate or unknown settings
fail. The supplied comparator rejects numeric Inf/NaN even if both paths match,
because agreement alone does not validate an overflowed or undefined calculation.
Declared missing results use NA.

For overlapping groupings, compare membership pairs and per-group results; do not
assume the sum across overlapping groups equals the ungrouped population total.
The simple included example has single-valued groups; the acceptance matrix also
covers requests with overlapping memberships.

The comparison utility cannot infer whether the reference is correct, whether all
requested metrics made it into the contract, or whether a copied formula carries
the same mistake. The AI must check intent coverage and generate known-answer
fixtures. User review remains valuable. No independent multi-AI claim is made.

### ML

Clarify outcome, timing and error costs before selecting metrics. Candidate models
share evaluation splits and population. Avoid leakage from future information,
entities appearing across inappropriate splits, or preprocessing fit outside folds.
Tune models and thresholds on training/validation data; keep the test set untouched
until final evaluation. Do not declare a winner without actual execution.

Deterministic feature/summary results retain complete reference verification.
Different trained models need not agree. Check all reported evaluation metrics
from saved held-out predictions and check alignment, leakage, reproducibility,
positive-class mapping and probability validity. ML uses appropriate resampling
and statistical evaluation in addition to computation checks.

### Publish

Excel and Shiny consume the same checked results. Display filtering/sorting is
allowed; new aggregates must be computed and checked before display. A failure
blocks new final publication. Do not relabel an older result as current. After
writing Excel, check sheet names, dimensions and values; verify plots visually
where rendering is available.

## User experience

The owner gives the job and source context. The AI chooses charts and mechanics.
Material ambiguities produce focused questions; small technical assumptions are
visible. ML questions concern the goal and errors, not algorithm names. The final
response foregrounds the files and how to run them, with an execution status.

## Implementation plan and current scope

| Milestone | Deliverable | Status in 0.1.0 |
|---|---|---|
| Requirements | Decisions and explicit adaptations from upstream | Implemented |
| Daily use | One self-contained generation prompt | Implemented |
| Enforceable result check | R comparator and failure-injection tests | Implemented |
| Worked path | Fictional file → grouped R results → verification → Excel/RDS/Shiny | Implemented; execution evidence in VALIDATION.md |
| SQL illustration | MySQL query and source-gate checklist/query results | Implemented example; environment limitations documented |
| Acceptance evaluation | Clear/ambiguous requests, joins, groups, ML, publication | Manual evaluation rubric included; live AI benchmark not claimed |
| Automated AI/API application | Model endpoint, uploads, execution service, UI | Future work; not required for this version |

The prompt is the generator specification. The bundled R code is a demonstrator and
comparison utility, not a trained natural-language model or a universal SQL compiler.
