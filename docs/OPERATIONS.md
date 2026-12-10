# Operations, security and privacy

## Trust boundaries

- Collect only reviews you have permission to process. The extension uses the active tab on explicit user action and stores the API key only for the current browser session. Capture is limited to matching visible markup.
- Keep passwords, bearer keys, the corpus, review exports and checkpoints outside Git. Reviewer IDs are keyed pseudonyms and remain linkable within the corresponding namespace. Text itself may contain identifying information. Use controlled access and limit imported records accordingly.
- The API stores credential-free HTTPS source URLs as references. External requests are limited to configuration-defined providers when enabled. Cloud Ollama can transmit bounded review snippets to a hosted model and requires appropriate data-handling permission.
- The same-origin UI builds DOM nodes from text. API requests use validated inputs, a 2 MiB body limit, a 1,000-review batch limit, concurrency and request caps, a host allowlist, and explicit CORS origins. A configured bearer key protects the shared corpus. Rate limits are local to the API process.
- Redis stores optional cached analysis results for up to 15 minutes. Treat Redis and retained job results as potentially sensitive. For SQLite and local embedding caches, restrict filesystem permissions and back up the database and its pseudonym key together.
- A reverse proxy should enforce deployment-specific TLS, timeouts and request limits. Per-user tenancy, permission delegation, retention automation and compliance certification remain outside this implementation.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No products or zero collected reviews | Import permitted data and check the variant and market. |
| 422 on import | Check the CSV header and line number or JSONL record location. Use an explicit timezone for timestamps and preserve unknown values. |
| 401 | Enter the configured key in the dashboard or extension settings. |
| Invalid host or blocked cross-origin request | Set the trusted host and HTTPS or extension origin explicitly when needed. Restart the API after changing configuration. |
| Ollama degraded | Check the configured endpoint, mode and model availability. The answer retains retrieval excerpts. |
| Slow dense search | Use a smaller local model, check disk and storage permissions, restrict the corpus, or disable dense retrieval. |
| Browser capture unavailable | Confirm the selected variant is stable and accessible review markup is visible. Import a permitted export as needed. |
| PostgreSQL schema unavailable | Run the migration service, inspect its logs, and verify the connection URL. |
| Wrong displayed count | Check dataset version, source locators and coverage. Only collected records contribute. |

## Run smoke tests

~~~powershell
python -m pytest -q
npm install --no-save --no-package-lock playwright@1.56.1
npx playwright install chromium
$env:REVIEW_DATABASE_URL = 'sqlite:///data/browser-test.sqlite'
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8091
~~~

In a second shell from the same repository:

~~~powershell
node tests/browser/smoke.cjs
node tests/browser/capture.cjs
~~~

The capture test serves its own DOM fixture. Use a fresh browser-test database when changing fixture expectations. GitHub Actions has yet to run remotely.

## Verify PostgreSQL and Redis

Use a dedicated Compose project and an ignored environment file containing a disposable bearer key and database password. For a two-worker smoke, set `REVIEW_API_WORKERS=2` before starting the project.

~~~powershell
$env:REVIEW_API_WORKERS = '2'
docker compose --project-name review-intel-qa --env-file data/compose-qa.env -f docker-compose.yml -f compose.production.yml up --build --detach --wait
python -m tests.compose_smoke --env-file data/compose-qa.env
python -m tests.compose_smoke --env-file data/compose-qa.env --resume
~~~

The local acceptance run verified authenticated ingest and replay, catalog search, job completion, source citations and persistence after API restart. With Redis stopped inside the dedicated QA project, the API logged a cache read/write failure and returned the same corpus version and analysis. PostgreSQL remained available. Redis was restarted afterward.

The runtime dependency audit led to updated FastAPI, Starlette and python-dotenv pins. The final image's 22 installed Python application packages returned no known OSV advisories at scan time. The check covers Python packages in this image. Base image OS packages, optional research dependencies and future advisories need separate checks. [Runtime audit](results/runtime-audit.json), [Starlette advisory](https://osv.dev/vulnerability/GHSA-82w8-qh3p-5jfq), [python-dotenv advisory](https://osv.dev/vulnerability/GHSA-mf9w-mj56-hr94)
