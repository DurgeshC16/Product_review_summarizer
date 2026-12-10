# Implementation report

The [numbered project record](00-READING-ORDER.md) consolidates the implementation history, measurements, and latest workspace verification. See [the final project report](07-final-project-report.md) for current capability and validation status.

## Continuation

The network-enabled continuation imported a real Amazon Reviews 2023 pilot, measured sparse and multilingual dense retrieval on source-linked title queries, evaluated trained aspect models on MAMS, and trained calibrated text baselines on the hotel-disjoint Ott benchmark. It verified local Ollama selection and ran the authenticated Compose overlay with PostgreSQL, Redis and two workers. The updated workspace supports catalog search, full-corpus aspect findings in Q&A and exact review navigation from citations. Details, scores, plots and reproduction commands are in [current results](RESULTS.md), [progress](PROGRESS.md) and [operations](OPERATIONS.md).

The initial implementation checkpoint follows.

## Baseline and fixes

The original checkout provided FastAPI, a Streamlit demonstration, a broad-injection Chrome extension, a FAISS/BM25/RRF prototype, Louvain graph scoring, weak-label XGBoost and an Ollama pipeline. Existing application startup, tests and legacy benchmark imports failed on missing dependencies. The audit also confirmed synthetic fallback for unsuccessful acquisition, ten-review aggregation, request-time retraining, position-based score misalignment, full trust on failure, inaccurate source metadata and unverified benchmark claims. [Audit](AUDIT.md)

The active API no longer invokes the legacy collector, models or index. It reads versioned snapshots from a transactional corpus, retains actual source references, aggregates all collected ratings, and provides explicit availability and assessment states. The legacy route retains its request shape and returns an honest unavailable state when there are no stored reviews.

## Implemented

- Canonical products and populated provenance for structured inputs, bounded CSV/JSONL files, Amazon Reviews 2023 and user-triggered browser-visible collection.
- Exact-reference deduplication, no manufactured ratings or identities, normalized timestamps, and deterministic corpus and analysis versions.
- Full-corpus stats, a weighted reviewer-product history graph with temporal observations, extractive multilingual aspect rules, contradiction and minority indication, a conservative rating estimator and product-local retrieval.
- Optional persistent NumPy or FAISS embeddings with BM25/RRF, bounded Ollama evidence selection, and retrieval-only degradation. Model-returned evidence IDs are validated and all quotes are supplied by the backend.
- Responsive same-origin dashboard with upload, product comparison, review explorer, graph interaction, activity timeline, jobs, cancellation, history and export. The Chrome extension uses an active-tab permission and explicit user action. The dashboard and API reference do not require a CDN.
- Core/optional dependency separation, configurable authentication, bounded requests, explicit host and origin lists, durable background analysis, Redis caching, and SQLite or PostgreSQL persistence through SQLAlchemy.
- Controlled experiments, local transformer training, temporal neighborhood learning, comparison baselines, TreeSHAP, figures and aggregated reports.

## Training and benchmark outcomes

The XGBoost and fusion test contained 2,892 generated reviews across 72 held-out products. Validation-trained fusion reached .853 macro-F1 and .082 Brier. Simple fusion reached .785 macro-F1 and .102 Brier, with essentially equal AP. Removing the graph feature slightly increased the full fusion AP. The independent temporal graph experiment improved AP from .402 for prior product degree to .549 for temporal SAGE, with identical recall at the operating threshold and 63.1% test coverage.

Bounded trust weighting produced .3396-star mean absolute error against simulated clean averages. The raw average produced .3923 and median .3991. A trained MiniLM head scored .535 AP and predicted no positives at the fixed classification threshold. On 12 authored retrieval queries, BM25, dense-only, and hybrid nDCG@5 were .568, .771 and .738. These comparisons and their limitations are documented alongside machine-readable output. [Results](RESULTS.md)

## Verification

- 18 Python tests passed locally under Python 3.10.11. Checks span ingestion, invalid inputs, missing metadata, persistence, concurrency, product isolation, historical edges, authentic-source metadata handling, job cancellation, model failure and constrained provider output.
- Both Chromium Playwright tests passed. The dashboard test exercised a live local API. The capture test used a controlled DOM fixture. Live marketplace layouts and installed-extension behavior on external sites remain unverified.
- A published Amazon Reviews 2023 excerpt passed the Amazon adapter, SQLite persistence, full-corpus rating and Q&A citation checks. It remained in ignored local data. Large dataset acquisition was blocked by restricted outbound networking. [Publisher sample](https://amazon-reviews-2023.github.io/)
- Python compilation, JavaScript syntax, Compose configuration parsing and Git whitespace checks passed. Docker, PostgreSQL, Redis and Ollama integration require runtime checks in an environment with those services. The local test packages differ from the pinned install. The GitHub Actions workflow has not run remotely.

## Files

| Area | Added or changed |
| --- | --- |
| Serving core | `src/api/main.py`, `src/intelligence/{analysis,aspects,cache,dense,ingestion,jobs,migrate,provider,retrieval,schema,store,trust}.py` and package init |
| Browser | `dashboard/web/{index,docs}.html`, `workspace.css`, `workspace.js`, `apidocs.js` and `extension/{manifest.json,capture.js,popup.html,popup.js,popup.css}` |
| Replaced old entry points | `dashboard/app.py`, `extension/content.js`, `extension/style.css` and `src/preprocessing/amazon_scraper.py` were removed from the active checkout. Their prior state is preserved in Git. |
| Research | `eval/{controlled,prepare_amazon,retrieval_benchmark,temporal_graph,transformer,plot_reports,profile_api}.py` and `docs/results/` |
| Test and deployment | `tests/platform/`, `tests/browser/`, `pytest.ini`, `Dockerfile`, `docker-compose.yml`, `compose.production.yml`, dependency files, `.env.example`, `.dockerignore`, `.gitignore` and CI workflow |
| Documentation | `README.md`, `DEMO.md`, `ROADMAP.md`, `CONTRIBUTING.md` and the audit, plan, progress, API, data, research and operations guides |

For the precise tracked inventory, run `git diff --name-status 68d0c0a..HEAD` on `feat/review-intelligence`. Raw data, downloaded models, private configuration and active SQLite files are excluded.

## Run and continue

~~~powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-test.txt
.\.venv\Scripts\python -m src.intelligence.migrate
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8080
~~~

Open [the local dashboard](http://127.0.0.1:8080/). [Data preparation](DATA.md), [architecture](ARCHITECTURE.md), [research](RESEARCH.md) and [operations](OPERATIONS.md) provide the corresponding commands for corpus imports, Compose, training and browser verification.

The unresolved acceptance gates are permitted bulk data, independently labelled in-domain review evaluation, calibrated inference on eligible products, a multilingual XLM-R or equivalent benchmark, and annotated multilingual aspect extraction and sentiment. Further product work includes independently verified cross-platform identity, reranking and verified abstractive claims, richer feedback and persistence, and live browser validation. Production services need an end-to-end run plus workload, retention and deployment tests.

Current evidence justifies further investigation of missing-modality fusion, time-aware neighborhood ranking, and bounded rating estimation. It does not establish research novelty or real-marketplace efficacy.
