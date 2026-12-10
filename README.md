# Trust-Aware Multilingual Review Intelligence

Review Intelligence analyzes review collections that you import or collect with permission. It computes ratings from the full stored collection and links aspect findings and Q&A excerpts to source records. A new installation starts with an empty database.

## Run locally

From the repository root with Python 3.10–3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-test.txt
.\.venv\Scripts\python -m src.intelligence.migrate
.\.venv\Scripts\python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8080
```

Open [the dashboard](http://127.0.0.1:8080/) or [the OpenAPI reference](http://127.0.0.1:8080/docs). In **Import reviews**, select a platform and market, enter the product variant identifier and a source name, then upload permitted UTF-8 CSV or JSONL. A `text` field is required. See [data preparation](docs/DATA.md) for optional fields, Amazon Reviews 2023 and provenance.

The API reports how many reviews were collected and rated, their languages and timestamp coverage, and available signals such as duplicate wording or shared reviewer history. An analysis can contain unassessed reviews and an unavailable trust-adjusted rating. The controlled research models are evaluated separately and excluded from marketplace inference.

The published-data evaluation used 9,997 Amazon Reviews 2023 records and independently trained aspect extraction and polarity baselines on MAMS. The [results](docs/RESULTS.md) include test denominators, limitations and reproducible commands for the real-data benchmarks.

## Browser extension

1. Open `chrome://extensions`, enable Developer mode, and select **Load unpacked**.
2. Select the repository's `extension` folder.
3. Open a supported marketplace listing in Chrome. Open the extension and select **Import visible reviews** if collection is permitted.
4. Open the analysis workspace from the extension and select the collected variant.

The Amazon adapter uses visible review elements and skips explicitly mismatched variants. Flipkart capture is restricted to attributed structured review elements and may return no accessible reviews. Marketplace layout coverage has not been verified live. You can import permitted files for both platforms.

## What is available

| Area | Current capability |
| --- | --- |
| Review corpus | Versioned SQLite or PostgreSQL snapshots, CSV and JSONL, Amazon Reviews 2023 normalization, source locators, positional and source identity deduplication |
| Analysis | Full-corpus rating distributions, evidence-linked aspect counts, positive and negative perspectives, timestamp activity, persistent pseudonymous reviewer-product history |
| Retrieval | Product-local BM25 and diversity by default. Optional local E5, BGE or MiniLM embeddings with NumPy or FAISS and reciprocal rank fusion |
| Q&A | Exact review excerpts. Optional Ollama local or cloud evidence ordering with structured output validation |
| Workspace | Responsive dashboard, evidence search, product comparisons, job status and cancellation, session history, JSON export |
| Research | Controlled XGBoost and fusion, temporal graph comparison, local transformer training, retrieval diagnostics and profiling |

## Documentation

- [Numbered project report and reading order](docs/00-READING-ORDER.md)
- [Architecture and deployment](docs/ARCHITECTURE.md)
- [Data preparation and dataset cards](docs/DATA.md)
- [API and browser demo](docs/API.md)
- [Research methodology and literature](docs/RESEARCH.md)
- [Experimental results and model cards](docs/RESULTS.md)
- [Security, privacy and troubleshooting](docs/OPERATIONS.md)
- [Audit](docs/AUDIT.md), [implementation plan](docs/IMPLEMENTATION_PLAN.md), [progress](docs/PROGRESS.md)
- [Implementation report and handoff](docs/IMPLEMENTATION_REPORT.md)

Run the default suite with `python -m pytest -q`. The previous prototype remains available in Git history. Its research scripts and result files are historical development artifacts. The new workflow uses the documented `eval` entry points and the tests under `tests/platform` and `tests/browser`.

The platform builds on the original semester project co-developed by Niraj Chavan and Durgesh Chaudhari.
