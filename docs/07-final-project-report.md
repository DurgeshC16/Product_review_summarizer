# 07. Final project report

[Reading order](00-READING-ORDER.md) · [Previous: UI and UX refresh](06-ui-ux-refresh.md)

## Outcome

Review Intelligence now runs as a local review-analysis workspace backed by a source-traceable, versioned corpus. It supports permitted CSV, JSONL and structured imports, Amazon Reviews 2023 preparation, a browser capture path, full-corpus rating summaries, evidence-backed aspects, retrieval and questions, and comparison of separate product variants. The UI provides clear partial-coverage and unassessed states.

| Capability | Delivered and verified | Current boundary |
| --- | --- | --- |
| Review corpus | SQLite and PostgreSQL storage, deterministic variants, source locators, duplicate handling, and 9,997 imported Amazon reviews across 8,103 variants | The Amazon source is a limited historical prefix. Its totals describe the prepared collection. |
| Rating and trust | Full collected rating distribution, historical observations, descriptive review evidence, and bounded rating experiments | Marketplace manipulation remains unassessed without eligible in-domain labels and calibration. |
| Retrieval and Q&A | BM25, optional dense vectors, hybrid fusion, and exact review quotations. Local Ollama selected verified excerpts on the real pilot. | The title-to-review benchmark uses weak known-item judgments. Answer entailment and multilingual transfer require independent evaluation. |
| Aspects | Rule-based serving with review links. A published English benchmark measured extraction and sentiment separately. | Marketplace and multilingual coverage of the trained experimental models remains unvalidated. |
| Browser workspace | Catalog search, responsive tabs, comparison, dialogs, evidence actions, activity view, recent products and export | The Chrome extension capture path has fixture coverage. Live marketplace layout behavior remains open. |
| Operations | Local two-worker Compose with PostgreSQL and Redis, persisted job state, cache fallback, and 22-package Python advisory snapshot | Production deployment requires workload, retention, tenancy and environment-specific qualification. |

## Comparative results

- **Amazon retrieval:** hybrid E5-small + BM25 reached .5877 nDCG@5 and .7467 Recall@5. BM25 reached .4908 and .5900 on the same 75 queries.
- **MAMS:** supervised extraction reached .715 exact-span F1. E5-small polarity reached .592 macro-F1 with gold spans and the combined pipeline reached .442 exact span-plus-polarity F1.
- **Ott:** on 320 held-out hotel reviews, character n-grams reached .8937 macro-F1 and .0828 Brier. Equal fusion reached .9555 AP.
- **Controlled fraud fusion:** .853 macro-F1 and .082 Brier. The same test split gave .785 macro-F1 and .102 Brier for simple averaging. The controlled rating estimator reduced clean-reference MAE from .3923 to .3396 stars.
- **Temporal graph:** temporal SAGE raised AP from .402 to .549 over prior product degree with a fixed-threshold recall of .197 and 63.1% test coverage.
- **Validation:** 20 Python tests, Chromium fixture tests, a real-corpus Chromium run, and the PostgreSQL/Redis contract passed.

[Full synthetic results](03-controlled-experiments.md) · [Full published-data results](04-published-data-benchmarks.md) · [Figures and aggregate JSON](results/)

## Run and reproduce

From the repository root on Windows:

~~~powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-test.txt
.\.venv\Scripts\python -m src.intelligence.migrate
.\.venv\Scripts\python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8080
~~~

Open [the workspace](http://127.0.0.1:8080/). Choose **Import reviews** for a permitted local file. With the verified pilot already prepared, open the [pilot workspace with a selected variant](http://127.0.0.1:8095/?product=amazon:dataset-2023:B0000041CD) while that local server is running. Its 27-review collection was used for the browser verification.

[Prepare the Amazon pilot](DATA.md) · [Reproduce the model benchmarks](RESEARCH.md) · [Run the Compose and browser checks](OPERATIONS.md)

## Repository and evidence

Work starts at baseline `68d0c0a`. The audit and first platform landed in `5d58667` and `4a6256c`, the controlled validation in `e67ca89`, the published-data and runtime work in `4ef6a06`, and the earlier catalog accessibility fix in `55b2a5f`. The renewed workspace and this numbered report series were developed on `feat/review-intelligence`. Use `git diff --name-status prototype-baseline..HEAD` for the exact tracked inventory in the published repository.

Aggregate metrics, reproducible commands and figure sources are tracked in the repository. Downloaded raw reviews, checkpoints, credentials and working databases reside in ignored local storage.
