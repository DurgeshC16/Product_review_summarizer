# 02. Platform implementation

[Reading order](00-READING-ORDER.md) · [Previous: audit and plan](01-project-audit-and-plan.md) · [Next: controlled experiments](03-controlled-experiments.md)

Commit `4a6256c` implemented the provenance-first platform. Commit `e67ca89` extended the tests, experiments, deployment package and documentation. The published-data continuation and UI follow in later chapters.

## Review collection and persistence

- Accepted structured review batches, CSV, JSONL and the Amazon Reviews 2023 format. Validation preserves missing values, normalizes timestamps and checks product identity.
- Namespaced products by platform, market and variant identifier. Persisted originals with collection references, source and input version. Replays deduplicate stored records and source links.
- Kept reviewer history pseudonymous. The analysis reads a transactional snapshot and associates every citation with its review and source locator.
- Added SQLite for local operation and PostgreSQL for the Compose deployment, with schema initialization and migration checks. A configured Redis cache stores analyses with snapshot-dependent keys. [Architecture](ARCHITECTURE.md), [data contract](DATA.md)

## Analysis and retrieval

- Computed raw rating, rated count and distribution over the complete product snapshot. Separated unavailable trust-adjusted ratings from valid ratings.
- Added descriptive duplicate, activity, timeline and reviewer-product observations. Graph edges represent recorded reviewer-product relationships in the stored history. Time-aware features use earlier information.
- Implemented rule-based aspect extraction and contextual polarity for supported terms. Counts can expose positive, negative, neutral, mixed and contradictory evidence with review IDs.
- Added product-local BM25 retrieval, diversity-aware ranking, and optional local dense vectors using E5, BGE or MiniLM with NumPy or FAISS. Reciprocal rank fusion combines search signals.
- Kept the optional Ollama response bounded to selection from provided review IDs. The API supplies and validates excerpts and preserves retrieval results during provider failure. [API](API.md), [research methods](RESEARCH.md)

## Serving and client

- Replaced the Streamlit demonstration with a same-origin HTML, CSS and JavaScript workspace. Added product analysis, evidence browsing, question answering, comparison, recent analyses and JSON export.
- Replaced the injected extension with an explicit active-tab action. The capture logic uses visible marketplace elements, keeps variant attribution, and leaves missing metadata absent.
- Added durable analysis jobs, progress, cancellation, authentication, trusted host and origin control, bounded requests, session-key handling, and static API reference pages.
- Removed the original active Streamlit, content script, extension CSS and server-side scraper entry points. Git preserves those versions under the baseline history.

### Implementation map

| Repository area | Main changes |
| --- | --- |
| `src/api/main.py`, `src/intelligence/` | Routes, ingest, product history, data contracts, jobs, retrieval, scoring and optional provider |
| `dashboard/web/`, `extension/` | Local review workspace and explicit capture flow |
| `eval/` | Fixed-seed synthetic and published-data benchmarks, validators, profiling and figures |
| `tests/`, `.github/workflows/ci.yml` | Python checks, fixture-based Chromium checks, Compose contract and dependency audit workflow |
| `Dockerfile`, Compose files, requirements, `.env.example` | Local and production setup with optional research and embedding dependencies |

The research experiments are stored separately from active review scoring. The tracked file inventory is available with `git diff --name-status prototype-baseline..HEAD`. [Implementation reference](IMPLEMENTATION_REPORT.md)
