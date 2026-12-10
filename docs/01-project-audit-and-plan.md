# 01. Project audit and plan

[Reading order](00-READING-ORDER.md) · [Next: platform implementation](02-platform-implementation.md)

## Starting point

The original semester project was co-developed by Niraj Chavan and Durgesh Chaudhari. At baseline commit `68d0c0a`, the repository had a FastAPI prototype, a Streamlit demo, a Chrome extension, BM25 and FAISS retrieval, a Louvain reviewer graph, weak-label XGBoost, and Ollama integration. The audit inspected eight reachable commits and 46 tracked paths. The continuation later confirmed that the remote exposed a single branch, `main`, at the same baseline commit.

The baseline Python suite stopped during collection because FAISS and emoji were missing. The trust benchmark failed importing TextBlob. The original API failed importing FAISS before serving. Compose syntax parsed with an obsolete version warning, while the Docker daemon and Ollama were unavailable at that point. Network restrictions blocked a separate remote branch check and large data acquisition. [Original audit](AUDIT.md)

## Findings that changed implementation

| Area | Verified baseline |
| --- | --- |
| Collection | Failed marketplace requests could generate category-specific synthetic reviews for the requested ASIN. The output lacked an acquisition label. The scraper could substitute inferred ratings, reviewer identities and timestamps. |
| Scoring | Verification, duplicate and template signals generated training labels and then served as predictors. Incoming requests retrained a shared model on their own inputs. An inference failure assigned full trust. |
| Reviewer graph | The shared graph was cleared and rebuilt for individual products. The edges lacked weights, and communities could include normal co-occurrence. |
| Review coverage | Analysis considered at most ten reviews. Reported ratings depended on the retrieved subset. |
| Grounding | The model proposed aspect counts, quotes and explanations without source verification. Raw review text reached prompts with limited isolation. |
| Storage and API | The API used shared mutable model and index state, unbounded cached results, broad CORS and weak request limits. Redis and PostgreSQL appeared in Compose and were absent from the application data path. |
| Client and benchmarks | The extension injected into all sites. The Streamlit demo used seeded random values and a hardcoded table. The original benchmark files mirrored literal mock predictions and could not establish measured performance. |

## Acceptance criteria

1. Treat reviews, variants and source references as stored data. Report unavailability when the collection is missing.
2. Compute rating statistics over the complete stored cohort. Every quoted excerpt must resolve to an ingested review, and variants must remain isolated.
3. Keep inferred manipulation separate from descriptive signals. Historical features must use only prior information, and missing model outputs must produce an unassessed state.
4. Separate controlled tests from published data. Record the target labels, denominators, splits, calibration and assumptions for each benchmark.
5. Verify the workspace and extension capture flow with browser tests and exercise the deployment from the API through persistence and degraded operation.

Commit `5d58667` recorded the audit and ordered plan. [Implementation plan and research hypotheses](IMPLEMENTATION_PLAN.md)
