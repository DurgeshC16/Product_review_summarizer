# 05. Production validation

[Reading order](00-READING-ORDER.md) · [Previous: published-data benchmarks](04-published-data-benchmarks.md) · [Next: UI and UX refresh](06-ui-ux-refresh.md)

## Deployment and runtime corrections

The first workspace run used SQLite and tested local paths without a running Docker daemon. When Docker became available, the continuation started the authenticated PostgreSQL and Redis overlay with two API workers and verified migration, job processing and review access.

The first PostgreSQL smoke found incorrect insertion counts. The rows existed in storage, but the driver returned an undefined `rowcount` for the upsert. Ingestion now derives insert and source-link counts from returned IDs. Job claims use returned IDs for a consistent success check. Python response fields reject negative counts.

| Check | Verified outcome |
| --- | --- |
| Authenticated ingestion and replay | Requests without a key were rejected. Inserted and duplicate rows were counted correctly in the PostgreSQL smoke. |
| Catalog, jobs and citations | Exact catalog search worked, a queued job completed, and the returned review citation opened its specific review. |
| Redis cache and outage | The dedicated QA stack produced an analysis cache key. After Redis was stopped, the API reported degraded cache operations and served the same corpus version and analysis. Redis was restored afterward. |
| Restart | API restart preserved completed jobs and stored corpus versions. |
| Dependency review | Existing Starlette and python-dotenv pins matched published advisories. FastAPI, Starlette and python-dotenv were updated. The final image's 22 installed Python application packages returned zero OSV advisories at scan time. |
| Automated checks | The first implementation recorded 18 passing Python tests. After the published-data and runtime work, 20 passed. Chromium tested the workspace and fixture-based marketplace capture. |
| Browser provenance | The first real-pilot mobile smoke exercised ASIN search, an accessible product selector, a 27-review analysis and cited answers. The live marketplace extension layout remains unverified. |

The OSV result applies to Python application packages in that image and advisory snapshot. OS packages, optional research environments and later advisories have separate coverage. [Runtime dependency snapshot](results/runtime-audit.json), [operations and security](OPERATIONS.md)

## Repeat the checks

Use an isolated QA database and a disposable bearer key. Keep the environment file under ignored local data.

~~~powershell
.\.venv\Scripts\python -m pytest -q
$env:REVIEW_API_WORKERS = '2'
docker compose --project-name review-intel-qa --env-file data/compose-qa.env -f docker-compose.yml -f compose.production.yml up --build --detach --wait
.\.venv\Scripts\python -m tests.compose_smoke --env-file data/compose-qa.env
.\.venv\Scripts\python -m tests.compose_smoke --env-file data/compose-qa.env --resume
~~~

The normal Compose stack binds to host loopback. The original code history remains on `main`; the implementation and verification commits are on `feat/review-intelligence`. The separate GitHub Actions configuration is prepared for remote runs. [Deployment architecture](ARCHITECTURE.md), [test and troubleshooting commands](OPERATIONS.md)
