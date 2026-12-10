# API and demonstration

The OpenAPI reference is at `/docs` with the machine-readable schema at `/openapi.json`. If bearer authentication is configured, send `Authorization: Bearer <key>` to every `/api/` endpoint. Use a local or separately secured origin.

| Endpoint | Purpose |
| --- | --- |
| `GET /healthz` | Storage-backed readiness |
| `GET /api/v1/products` | Canonical variants and review counts with optional literal search (`q`), `limit`, `offset` and `order=coverage` |
| `POST /api/v1/reviews` | Write a structured batch with product, source and review records |
| `POST /api/v1/uploads` | Raw CSV or JSONL body with explicit product and source parameters and `X-Review-Upload: 1` |
| `GET /api/v1/reviews` | Review browsing by `product_key`, `offset`, `limit`, `text`, `language`, `rating` or an exact `review_id` |
| `POST /api/v1/analysis` | Synchronous full-corpus analysis for `product_key` with optional `top_k` |
| `POST /api/v1/jobs` | Queue an analysis and return a durable job ID |
| `GET /api/v1/jobs/{id}` | Poll queued, running, complete, cancelled or failed state |
| `POST /api/v1/jobs/{id}/cancel` | Cancel queued or in-progress publication. Terminal results remain available |
| `POST /api/v1/answer` | Retrieve supporting excerpts and corpus-level counts for named aspects, with exact review citations |
| `POST /api/v1/compare` | Compare two to four independent `product_keys` |
| `POST /api/v1/shopping/intent` | Parse a shopping description into editable priorities, category, use cases and explicitly stated budget |
| `POST /api/v1/shopping/discover` | Rank variant-scoped evidence with preferences and filters, including review metadata coverage, qualitative fit and reported-duration findings |
| `POST /api/summarize` | Legacy input compatibility with `product_id`, `platform`, optional market and title. Missing data returns `unavailable` |

Example import of a file you are permitted to process:

~~~powershell
curl.exe --fail-with-body -X POST -H "X-Review-Upload: 1" --data-binary "@data/reviews.csv" "http://127.0.0.1:8080/api/v1/uploads?platform=manual&market=local&identifier=product-1&source_name=authorized-export&file_format=csv"
Invoke-RestMethod -Method Post http://127.0.0.1:8080/api/v1/analysis -ContentType application/json -Body '{"product_key":"manual:local:product-1"}'
~~~

An empty product produces a 404 in the v1 analysis endpoint. A small collection returns `insufficient_data` while retaining available evidence. Existing reviews usually carry `partial_coverage` because the marketplace total is unavailable. The statistics describe the stored corpus. Compare snapshots by dataset version when browsing evidence after ongoing imports.

Source-specific metadata is optional. A graph edge requires a stable pseudonymous identity. Missing fraud assessment appears as a null probability. Overall rating includes the complete rated snapshot, while `top_k` only controls representative evidence. The optional provider response changes evidence ordering or selection and can never supply ratings, counts or source URLs.

For a browser demonstration follow [DEMO.md](../DEMO.md). Use an explicitly identified test database if exercising fixtures.

Shopping discovery accepts `product_key`, `priorities` with `aspect`, `weight` (1–5) and `required`, and optional `query`, `verified_only`, `detailed_only`, `long_term_only`, `media_only`, `opinion`, `language`, `published_since`, `aspect`, `offset` and `limit`. The aspect names are returned by the intent endpoint. Posted date-only evidence uses `published_date` (ISO calendar date); it has no fabricated timestamp. `/api/v1/answer` accepts `use_provider: false` for a retrieval-first answer and defaults to its existing provider behavior for other clients.
