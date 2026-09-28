# Sources and explicit adaptations

Reference repository: https://github.com/markjamesc/ai-augmented-analyst-workflow

Inspected commit: `6ad1e202db986d5c96482f903a7519df747768cd` (2026-09-28).

- [R engine](https://github.com/markjamesc/ai-augmented-analyst-workflow/blob/6ad1e202db986d5c96482f903a7519df747768cd/docs/ENGINE.md)
- [Stage 3](https://github.com/markjamesc/ai-augmented-analyst-workflow/blob/6ad1e202db986d5c96482f903a7519df747768cd/docs/three-ai-measurement-design-framework.md)
- [Stage 4](https://github.com/markjamesc/ai-augmented-analyst-workflow/blob/6ad1e202db986d5c96482f903a7519df747768cd/docs/three-ai-validation-and-analysis-framework.md)

These are design references. This repository is self-contained and does not fetch
upstream rules at runtime. Updates require deliberate review of the adaptations.

The owner's uploaded pre-AI R scripts were inspected as readability examples only.
No copies, paths, business data or operational identifiers from those scripts are
included in this repository.

| Upstream rule | Adaptation authorized by this project discussion |
|---|---|
| Fixed nine engine functions | Use applicable modular functions; omit irrelevant stages |
| No clarifying questions | Ask focused questions when meaning materially changes code; especially ML |
| Generic demonstration inputs when files absent | Request missing context; no silent synthetic replacement |
| Full fixed metric pack | Generate only requested/necessary metrics |
| Three-AI construction/reconciliation | One AI; separately expressed R reference calculation with explicit limitations |
| Full Stage 3 business decision contract | Compact intent/source/measurement/output specification |
| SQL nonjudgmental source delivery | Retained, including checks; no analytical business decisions in SQL |
| Approved coding dialect and collection improvements | Retained |
| Publish from measured values | Retained; new reactive calculations must also be verified |
| Expand limited to historical diagnostic prediction columns | Broader requested ML supported with clarified task/scoring grain; no silent changes to historical rows |
| Generic-only generated identifiers | Public examples remain generic; actual user code uses verified real schema names |
| Thin preparation/Measure checks | Strengthened to cover every Shape/Measure calculated result and membership |

Technical references consulted for modeling guidance:

- https://www.tidymodels.org/start/resampling/
- https://www.tidymodels.org/start/tuning/
- https://www.tidymodels.org/start/case-study/
- https://tidyclust.tidymodels.org/articles/tuning_and_metrics.html
- https://yardstick.tidymodels.org/reference/pr_auc.html

No particular model is promised to outperform all alternatives. Empirical model
selection is conditional on the owner's target, metric, data and validation design.
