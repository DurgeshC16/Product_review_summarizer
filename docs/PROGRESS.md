# Progress

## Shopping release continuation

- Kept publication pending and created a [task-by-task readiness table](NEXT_VERSION_PLAN.md#readiness-against-the-shopping-scope). Added user-triggered, same-variant next-page navigation to the Amazon fixture flow. Regression tests cover mismatched links, tracking parameters, repeated imports and variant switches.
- Tightened reported-use extraction so delivery, warranty and speculative dates do not inflate long-term ownership cohorts. Added regression cases for English, Hindi and Marathi text.
- Ran the [offline bilingual comparison](RESEARCH.md#bilingual-claim-equivalence-pilot). Across 18 test pairs, E5 cosine reached .769 F1 and flagged 2 contradictions. Numeric mismatch abstention cut the false-positive count to 1 and lowered recall to .667. Serving remains unchanged by the experiment.
- Implemented [blinded judgment preparation and agreement checking](RESEARCH.md#blinded-shopping-review-judgments). The real published-data run prepared 48 tasks per rater after excluding two variants with shared text. The generated packets are stored under ignored `data/`. No independent labels have been returned.
- Verified 32 Python tests on Windows and reran the pinned Ubuntu Chromium dashboard, adapter and MV3 flows. The extension test reloaded the panel and restored the product, saved selection and editable priorities before navigating to the next page. The local authenticated HTTPS run also passed. Rebuilt the 11-entry extension ZIP under ignored `data/`.

## Shopping Copilot pilot

- Audited the local prototype tag, the published `f98de85` snapshot and its remotes. The baseline passed 20 Python tests and both browser checks. A 2,000-row fixture profile measured 134.75 ms median analysis. See [the audit](AUDIT.md) and [the next-version plan](NEXT_VERSION_PLAN.md).
- On `feat/shopping-copilot`, added Amazon and Flipkart adapters within the existing explicit browser capture, calendar-day and optional review metadata, canonical source tracing, and repeated-page ingestion. Existing source IDs deduplicate across pages and can gain missing metadata without replacing conflicting records. The branded MV3 side panel supersedes the import popup. It includes variant-specific collection, connection onboarding, local settings and saved products, readable evidence, comparison, and a link to the dashboard.
- Added products and shoppers' intent priorities to the same retrieval boundary. The panel exposes qualitative fit, editable priorities, review filters, dated Amazon India offer snapshots when observed, reported-duration and complaint evidence, corpus statistics, and retrieval-first Q&A. It preserves per-variant evidence and reports uncertainty where trust or fit cannot be assessed.
- Ran 22 Pytest cases, Node syntax and Python compile checks. Dashboard, adapter and actual MV3 end-to-end scripts passed on Windows Chromium and Ubuntu 24.04 with Playwright 1.56.1. A local certificate-pinned HTTPS browser run rejected an incorrect token and completed the same flow with the correct token. The extension reported a refused loopback connection without substituting review content. The two-worker PostgreSQL and Redis Compose contract passed with the new discover endpoint.
- Verified the MV3 catalog against an isolated copy of the published Amazon Reviews 2023 pilot. `python -m eval.shopping --amazon-database data/amazon-pilot.sqlite --e5-path data/models/multilingual-e5-small --e5-revision 614241f622f53c4eeff9890bdc4f31cfecc418b3` compared six rankings and verified 29 exact excerpts over 15 real-data requests. Four authored scenarios gave nDCG@5 of .5639 for BM25, .6871 for priorities with sparse retrieval, and .9346 for priorities with E5. The real data provided no independent relevance labels. See [the release guide](SHOPPING_RELEASE.md) and [aggregate results](results/shopping.json).
- Built a local extension-only ZIP from the MV3 folder. Release and publication remain pending. The browser fixtures simulate marketplace layouts and pregrant only fixture origins within a test manifest. They do not verify live compatibility or marketplace permissions.

Continuation starts with approved marketplace verification using the [live validation procedure](SHOPPING_RELEASE.md#browser-coverage-and-live-validation). Then provision an operator-managed HTTPS instance with a retention policy, collect independent relevance and informativeness judgements, and review release assets. Live HTML acquisition, tenant-managed accounts, learned informativeness, cross-lingual duplicate scoring, calibrated credibility, cross-encoder reranking and real-world usefulness remain open.

## Workspace refresh and project record

- Added keyboard-accessible views for overview, evidence, assistant, comparison and activity. Catalog cards, exact review navigation, dialog-based import and settings, and variant-specific export now support the review workflow. The extension can hand off the selected variant in its workspace link.
- Verified the expanded Chromium fixture and real Amazon pilot. The real-pilot browser exercised a deep link, 27-review analysis, cited Q&A, and 320 px and 390 px layouts. The 20 Python tests passed.
- Created the [numbered project record](00-READING-ORDER.md) for the baseline audit, platform implementation, experiments, deployment, UI refresh and final outcomes.

## Continuation with network and Docker access

- Verified that the remote exposes one branch, `main` at `68d0c0a`. Continued on `feat/review-intelligence`.
- Downloaded a pinned 10,000-row Amazon Reviews 2023 prefix and imported 9,997 valid rows into ignored local SQLite storage. Added a reproducible provenance and retrieval pilot. The corpus contains 8,103 stored variants.
- Ran the supervised MAMS aspect benchmark and tested multilingual E5-small on the real Amazon pilot. Committed aggregate outputs contain no raw review text or model weights. See [measured results](RESULTS.md).
- Added bounded catalog search and ASIN lookup, full-corpus aspect findings in Q&A, and exact review navigation from citations. The desktop and mobile Playwright fixtures exercise the updated workspace.
- Ran the authenticated PostgreSQL and Redis Compose stack with two API workers. The first integrated smoke exposed undefined PostgreSQL insert row counts. Review and job writes now use returned IDs, and the authenticated smoke passed after rebuilding.
- Ran local Ollama against two questions on the real pilot and verified all returned excerpts and metadata against stored sources.
- Verified the live pilot at 390 px in Chromium. ASIN search, the accessible product selector, a 27-review analysis, and cited answers worked with the local E5 index and Ollama service.
- Ran 20 tests with the pinned FastAPI, SQLAlchemy and Pydantic dependencies. Live marketplace collection, production fraud scoring, and multilingual annotated ABSA remain open.
- Finished the Ott v1.4 held-out hotel benchmark. Calibrated character n-grams reached .8937 macro-F1 and .0828 Brier on 320 test reviews. Marketplace manipulation assessment remains separate from this non-commercial research corpus.
- Witnessed Redis cache degradation and verified analysis continuity. Restarted the API and verified persisted jobs and corpus versions. Built and ran the stack again with the updated web dependencies. A scan of the final image's 22 Python application packages found no OSV advisories.

## Initial implementation checkpoint

| Area | State | Evidence or next dependency |
| --- | --- | --- |
| 0. Baseline audit | Complete for available checkout | Eight reachable commits at the initial clean checkout. Shell network prevented independent remote branch enumeration. See [audit](AUDIT.md). |
| 1. Review data | Implemented with a published one-record smoke test | JSON, CSV, JSONL, persistent provenance, variant identity, SQLite restarts and Amazon Reviews 2023 schema. Bulk external download blocked by WinError 10013. Browser collection requires permitted, attributable markup. |
| 2–3. Review risk, graph and explanations | Partial | Persistent weighted graph, observed duplicates and prior activity, trained synthetic modality models and a temporal graph experiment. Production risk abstains pending reviewed in-domain labels and evaluation. |
| 4. Aspects | Partial | Rules for English, Hindi, Marathi and some mixed clauses, with source-span evidence. Annotated multilingual ABSA evaluation and aspect extraction models remain open. |
| 5. Retrieval and summaries | Partial | Full-corpus aggregation, optional local dense retrieval, diversity, exact-span evidence, bounded Ollama selection and degraded behavior. Cross-encoder, generation of verified abstractive claims and production Ollama validation remain open. |
| 6. Rating estimator | Controlled experiment verified | Weighted rating policy, coverage, effective sample size and conditional intervals. Production adjustment awaits an eligible calibrated model. |
| 7–8. Product workspace | Partial | Product comparison, Q&A, interactive graph selection, evidence filters, report export, browser-tab history and MV3 capture. No cross-platform entity matching, accounts, feedback service or watchlists. |
| 9. Operations | Partial | Versioned FastAPI, SQL migration command, PostgreSQL and Redis configurations, durable background analysis, bearer authentication, request bounds and health. Docker daemon was unavailable. |
| 10–11. Research and documentation | Partial | Reproducible controlled XGBoost, graph and retrieval benchmarks and methodology. External data access, real-label validation, multilingual generalization and production model deployment remain pending. |
| 12. QA | Verified for local slice | Core Pytest, Playwright workspace and capture fixtures, compile checks and Compose configuration parsing. Full runtime service and live-site tests remain pending. |

## Commands and measured results

- `python -m pytest -q` passed 18 tests on the local Python 3.10 installation.
- `node tests/browser/smoke.cjs` and `node tests/browser/capture.cjs` both passed against installed Chromium. The first used a running local FastAPI server. The latter used a browser-served DOM fixture.
- `python -m compileall -q src eval tests`, Node syntax checks, and development and production Compose configuration parsing passed. Docker service startup was unavailable.
- `python -m eval.prepare_amazon --category Digital_Music --rows 500 --output data/amazon/digital-music.jsonl` failed at the outbound connection with WinError 10013.
- Loaded one real review excerpt from the dataset publisher's Quick Start through the Amazon row adapter and local API. It returned one recorded rating of 3.0/5, insufficient coverage and a citation that resolved to the publisher's example. The excerpt remains in ignored local data.
- `python -m eval.controlled --seed 2026` trained XGBoost 2.1.1 and validation-only fusion. The test set used 2,892 synthetic reviews across 72 held-out products.
- `python -m eval.temporal_graph --seed 2026` trained a temporal neighborhood aggregator. The eligible held-out subset contained 1,826 of 2,892 records.
- `python -m eval.retrieval_benchmark` with local MiniLM and FAISS produced the metrics in [results](RESULTS.md).
- `python -m eval.transformer --simulate` trained a binary head on frozen MiniLM with 240 rows per split. It predicted zero positives at a threshold of 0.5.
- `python -m eval.plot_reports` rendered controlled, temporal graph and retrieval figures. Recorded artifacts are linked from [results](RESULTS.md).
- `python -m eval.profile_api --reviews 2000 --runs 7` measured 1,737.56 inserted synthetic rows per second and a 205.87 ms median synchronous analysis in the local TestClient process.

## Continuation

1. Run the bounded Amazon preparation command in [DATA.md](DATA.md) with permitted network access. Save its manifest under ignored `data/`. Establish that evidence links resolve to original records in a real import.
2. Acquire a permitted review-level labelled benchmark. Define and review cohorts and provenance before training. Keep marketplace records without labels out of risk evaluation. Run a multilingual XLM-R baseline from [RESEARCH.md](RESEARCH.md) and report calibration by modality and language.
3. Start the production Compose overlay and verify migrations, Redis degradation/recovery, cancelled job fencing under multiple workers and data retention procedures. Check the MV3 extension manually on supported marketplace pages and record observed layouts and coverage.
4. Compare hybrid retrieval with dense-only and reranked variants using an independently reviewed judgement set. The present diagnostic ranked dense-only above hybrid on average nDCG@5.
