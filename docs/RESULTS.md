# Experimental results and model cards

The recorded runs use synthetic held-out cohorts or authored retrieval diagnostics. Marketplace fraud detection accuracy remains unmeasured. The serving path reads no research risk artifacts.

## Controlled XGBoost and fusion

Seed 2026, XGBoost 2.1.1. Training, validation and test contained 9,180, 2,688 and 2,892 reviews, respectively. Test had 72 products. The classifier threshold was 0.5. AP is average precision. ECE uses ten equal-width probability bins.

| Model | AP | ROC-AUC | Macro-F1 | Precision | Recall | Brier | ECE | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Text-pattern XGBoost | .758 | .823 | .811 | .978 | .541 | .101 | .017 | 100% |
| Behavior XGBoost | .703 | .821 | .722 | .933 | .383 | .121 | .025 | 100% |
| Historical graph feature XGBoost | .393 | .595 | .599 | 1.000 | .189 | .160 | .011 | 66.8% |
| Available-model average | .864 | .911 | .785 | .997 | .482 | .102 | .123 | 100% |
| Validation-trained fusion | .864 | .911 | .853 | .969 | .637 | .082 | .054 | 100% |

The learned model scored slightly lower than simple averaging on AP at full precision (.86398 vs .86431). It had better Brier score and higher macro-F1 at the fixed threshold. The graph component scored the subset with required identities and times, so its metrics use a different denominator.

Refitting fusion without text, behavior or graph produced AP of .7002, .8119 and .8651, respectively. The graph feature component did not add AP within this fusion experiment. TreeSHAP reconstructed the held-out behavioral XGBoost margins to a maximum absolute error of 2.38 × 10⁻⁶. Rating deviation had the largest mean absolute contribution (0.614 margin units), followed by prior review count (0.558) and exact duplicate count (0.549). These contributions explain the simulated model and do not imply real-world causal signals.

Against simulated clean averages, raw mean MAE was **0.3923 stars**, bounded trust weighting **0.3396**, and median **0.3991**. Median performed better than weighting in several individual attack conditions. Some scenario and prevalence combinations have no held-out products under this random cohort split. Confusion matrices and group counts are in [the controlled report](results/controlled.json). [Controlled figures](results/figures/controlled.svg)

## Temporal graph comparison

PyTorch 2.4.1+cpu. Train, validation and test graph-covered rows were 5,729, 1,665 and 1,826. Test coverage was 63.1%. Models use prior-day graph edges and score the same covered subset. Temporal SAGE uses typed reviewer and product neighbor means with separate channels, capped historical neighborhood and held-out calibration.

| Graph model | AP | ROC-AUC | Macro-F1 | Recall | Brier |
| --- | ---: | ---: | ---: | ---: | ---: |
| Louvain density | .256 | .500 | .427 | .000 | .193 |
| Prior product degree | .402 | .599 | .604 | .197 | .164 |
| Temporal SAGE | .549 | .685 | .604 | .197 | .158 |

The temporal encoder improved ranking and recall stayed flat at the fixed threshold. Shallow history and event-time availability restrict graph coverage. [Graph report](results/graph.json), [graph figure](results/figures/temporal-graph.svg)

## Transformer diagnostic

A freshly trained binary head on frozen MiniLM used 240 training, 240 validation and 240 test records selected from the disjoint synthetic splits. At the fixed threshold the classifier predicted zero positives. AP was .535, ROC-AUC .679, macro-F1 .441, recall .000, Brier .155 and ECE .072. MiniLM is an English-oriented pretrained encoder and this diagnostic used a small training subset. XLM-R and multilingual model performance remain unmeasured. [Transformer report](results/transformer.json)

## Retrieval diagnostic

Sixteen authored documents and twelve authored queries. Two queries were Hindi, two Marathi, and eight English. Exact duplicates represent a single relevance identity. The dense retriever used local **all-MiniLM-L6-v2** with FAISS.

| Retrieval | Recall@5 | MRR@5 | nDCG@5 |
| --- | ---: | ---: | ---: |
| BM25 | .500 | .875 | .568 |
| Dense | .750 | .938 | .771 |
| Hybrid with diversity | .708 | .958 | .738 |

Hybrid improved first-hit rank on average and lost relevance coverage against dense-only. The diagnostic uses a tiny collection written for this task. It measures retrieval ranking. Abstractive factuality, provider latency and transfer remain unmeasured. [Retrieval report](results/retrieval.json), [retrieval figure](results/figures/retrieval.svg)

## Runtime and limitations

The local TestClient profile used a temporary SQLite database and 2,000 synthetic records for one product. It measured 1,737.56 ingested rows per second, median analysis 205.87 ms and maximum analysis 276.27 ms across seven calls. The run used one local process without provider inference, model downloads or network transport.

Real review manipulation labels, multilingual annotated aspects, external datasets and live marketplace layouts await independent validation. The rule-based aspect baseline can misread phrasing and context. It preserves its supporting spans so those errors can be reviewed.
