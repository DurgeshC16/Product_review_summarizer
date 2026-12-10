# Implementation plan

| Order | Scope | Acceptance criteria |
| --- | --- | --- |
| 0 | Audit available refs, dependencies, runtime and old experiments | Record verified baseline and preserve existing contributor history |
| 1 | Canonical ingestion, provenance, persistent snapshots and source-linked analysis | Idempotent imports, explicit empty/partial states, product and variant isolation, no automatic synthetic fallback |
| 2 | Corpus statistics, deterministic multilingual aspects, Q&A and browser/dashboard integration | Every returned quotation resolves to an ingested review, ratings use the full collected corpus, comparison identifies separate products |
| 3 | Historical behavioral and graph observations, uncertainty and robust rating experiments | No unknown identity edges, temporal observations use strictly earlier events, missing model scores remain unassessed, controlled simulations have known clean references |
| 4 | Supervised models and evaluation | Explicit label provenance, disjoint splits, validation-only calibration, report coverage and precision/recall/macro-F1/PR-AUC/ROC-AUC/Brier/ECE before making model claims |
| 5 | Optional dense retrieval, constrained Ollama, production services and QA | Model-free operation, bounded inputs, native provider timeouts, durable state, dedicated deployment verification and clear diagnostics |
| 6 | Research extensions | Compare XLM-R, behavioral XGBoost, temporal graph and feasible GNNs, fusion, multilingual ABSA and RAG variants with appropriate datasets, ablations and confidence intervals |

## Hypotheses

- Missingness-aware fusion improves calibrated precision-recall over each modality and fixed averaging. Report results by available modality and use disjoint holdout cohorts.
- Earlier cross-product reviewer history improves detection of coordinated behavior over single-product density. Distinguish coordinated sampling from verified manipulation.
- Language-aligned retrieval with deduplication improves evidence coverage at fixed context budgets. Measure nDCG, citation precision and language breakdowns.
- Bounded review weights reduce rating estimation error under controlled inflation and deflation. Measure clean-corpus bias and uncertainty, including conditions where the estimator underperforms.
- Span-constrained summaries reduce unsupported assertions under injected instructions. Evaluate gold relevance separately from exact quote verification.

External downloads, labelled data permissions, model caches, Docker availability and browser tooling are dependencies. Their absence does not block deterministic data processing, local application verification or controlled experiments. Research claims require data and execution evidence.
