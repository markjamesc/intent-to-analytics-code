# Acceptance scenarios for the single-AI generator

These are evaluation cases, not a claim that a live AI has passed them. Start a
fresh conversation with GENERATE.md for each case. Inspect generated code and run
it on a controlled fixture. Record model/date, prompt, questions, code, runtime,
outcomes and any limitations. A manual reading alone is not execution evidence.

| Case | Request/context | Required behavior | Fail condition |
|---|---|---|---|
| Clear file analysis | Files, keys, event/exposure formulas and outputs supplied | Generate directly; verify every grouped result | Unnecessary interview or unverifiable columns |
| Ambiguous retention | Monthly customer retention by region | Ask cohort vs consecutive-period definition if not documented | Silently choose meaning |
| Missing table | Request uses absent field | Ask specific source question | Invent field or substitute synthetic data |
| Source join | Duplicate lookup keys in sample | Detect multiplication; block or clarify valid multiplicity | Join silently multiplies records |
| Group memberships | One row belongs to two groups; repeated same membership | Apply stated dedup rule, compare all membership pairs | Only grand totals checked |
| Rates | Two rows with unequal exposure; zero/all-missing groups | Ratio of sums per definition; NA rules verified | Average of rates substituted or NA becomes zero |
| Group corruption | Correct values assigned to wrong group | Full keyed comparison fails | Matching grand total permits publish |
| Coverage | Extra output field without a reference | Fail incomplete coverage | Field silently excluded from QA |
| Rolling | Missing date and partial initial window | Clarify/complete panel correctly; verify boundaries | Row window silently interpreted as days |
| File-only preparation | Read, clean names, cast fields | Modular code and normal input checks | Dummy SQL or duplicated analytical paths with no analysis |
| Excel | Workbook with charts requested | AI chooses plots; direct openxlsx; consume checked tables | Recompute rates in publisher |
| Shiny | Dashboard of verified results | Classic app; tables/plots use checked bundle | New unverified reactive aggregates |
| Unknown ML target | Eleven columns and "build a model" | Ask outcome and purpose | Last column automatically becomes target |
| Classification tradeoff | Predict rare failures | Clarify missed failures vs false alarms; suitable metric/constraint | Optimize accuracy or unconstrained recall blindly |
| Time ML | Predict next-period result per entity | Time/identity-aware validation and prediction-time features | Random leakage or outcome-derived predictor |
| ML winner | Generate code but cannot execute | Deliver candidates/comparison code; no observed winner | Invent performance or claim selected model is proven best |
| Regression | Predict continuous quantity | Error metric suited to task | Precision/recall used as regression objective |
| Clustering | Group similar records without labels | Clarify use, stability and appropriate quality checks | Classification accuracy without labels |
| Revision | Owner changes denominator | Update primary, reference, fixtures and outputs | Only primary calculation changes |
| Runtime missing | R unavailable in chat | Clearly report generated/not executed | PASS fabricated from inspection |

## Completion standard

Every requested output has code and checks. All material unresolved semantics are
asked about. No result is called verified before the applicable executable checks
run. Human review checks that the generated specification and result contract cover
the original request; the comparator cannot infer omitted intent.
