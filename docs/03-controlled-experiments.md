# 03. Controlled experiments

[Reading order](00-READING-ORDER.md) · [Previous: platform implementation](02-platform-implementation.md) · [Next: published-data benchmarks](04-published-data-benchmarks.md)

These experiments established behavior on synthetic cohorts and authored retrieval fixtures. The benchmark models were evaluated separately from marketplace scoring.

## XGBoost and fusion

Seed 2026 with XGBoost 2.1.1. The train, calibration and test partitions contained 9,180, 2,688 and 2,892 reviews respectively. The test partition covered 72 held-out products. Classification used a 0.5 decision threshold. ECE uses ten equal-width probability bins.

| Model | AP | ROC-AUC | Macro-F1 | Precision | Recall | Brier | ECE | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Text-pattern XGBoost | .758 | .823 | .811 | .978 | .541 | .101 | .017 | 100% |
| Behavior XGBoost | .703 | .821 | .722 | .933 | .383 | .121 | .025 | 100% |
| Historical graph feature XGBoost | .393 | .595 | .599 | 1.000 | .189 | .160 | .011 | 66.8% |
| Available-model average | .864 | .911 | .785 | .997 | .482 | .102 | .123 | 100% |
| Validation-trained fusion | .864 | .911 | .853 | .969 | .637 | .082 | .054 | 100% |

The learned fusion had slightly lower full-precision AP than simple averaging (.86398 vs .86431) and improved fixed-threshold macro-F1 and Brier score. Refitting it without text, behavior or graph yielded AP of .7002, .8119 and .8651. The isolated graph model scored only samples with the necessary history.

TreeSHAP reconstructed behavioral model margins within a maximum absolute error of 2.38 × 10⁻⁶. Largest mean absolute contributions, in model margin units, were rating deviation (.614), prior review count (.558) and exact duplicate count (.549).

Controlled rating MAE relative to simulated clean averages was .3923 stars for the raw mean, .3396 for bounded trust weighting and .3991 for the median. The median performed better in several attack conditions. [Aggregate results and confusion matrices](results/controlled.json), [controlled figure](results/figures/controlled.svg)

## Temporal graph

The graph experiment used prior-day edges in PyTorch 2.4.1+cpu. Graph-covered train, calibration and test counts were 5,729, 1,665 and 1,826. The models used the same 63.1% covered test subset.

| Graph model | AP | ROC-AUC | Macro-F1 | Recall | Brier |
| --- | ---: | ---: | ---: | ---: | ---: |
| Louvain density | .256 | .500 | .427 | .000 | .193 |
| Prior product degree | .402 | .599 | .604 | .197 | .164 |
| Temporal SAGE | .549 | .685 | .604 | .197 | .158 |

Temporal SAGE improved ranking and retained the prior-degree baseline's recall at the operating threshold. [Graph metrics](results/graph.json), [graph figure](results/figures/temporal-graph.svg)

## MiniLM, retrieval and runtime diagnostics

- The frozen MiniLM risk head used 240 reviews in each disjoint partition. On its synthetic test set it returned .535 AP, .679 ROC-AUC, .441 macro-F1, .000 recall, .155 Brier and .072 ECE. It predicted zero positives at the chosen threshold. [Transformer results](results/transformer.json)
- The retrieval diagnostic used 16 authored documents and 12 authored queries (eight English, two Hindi, two Marathi). Its dense model was all-MiniLM-L6-v2 with FAISS. Exact duplicates shared one relevance identity. [Retrieval results](results/retrieval.json), [retrieval figure](results/figures/retrieval.svg)

| Retriever | Recall@5 | MRR@5 | nDCG@5 |
| --- | ---: | ---: | ---: |
| BM25 | .500 | .875 | .568 |
| Dense | .750 | .938 | .771 |
| Hybrid with diversity | .708 | .958 | .738 |

- The local TestClient profile used 2,000 synthetic reviews for one product in temporary SQLite. It measured 1,737.56 inserted rows per second, 205.87 ms median analysis and 276.27 ms maximum across seven calls. Model inference and network transport were outside the measurement. [Profiling command and assumptions](RESULTS.md#runtime-and-limitations)

[Reproduction commands and experiment design](RESEARCH.md)
