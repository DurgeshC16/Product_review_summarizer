# Repository audit

## Scope and baseline

Audit of commit `68d0c0a` on 2026-12-10. The checkout was clean. Local `main`, `origin/main` and `origin/HEAD` pointed to the same commit. Eight commits and 46 tracked paths were inspected across all available refs. The GitHub public tree also reported eight commits. Remote ref enumeration failed because the shell could not reach GitHub. No datasets, model weights, or generated figures were tracked.

| Command or check | Observed result |
| --- | --- |
| `python -m pytest -q` | Three collection errors from missing FAISS and emoji dependencies |
| `python -m eval.eval_trust` | Import failed at TextBlob |
| `python -m eval.run_benchmark` | Import failed before inference. The script has no default run and its `--run` path requests local and cloud inference |
| `python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8091` | Import failed at FAISS before serving |
| `docker compose config --quiet` | Configuration parsed with an obsolete version warning |
| `docker version`, `ollama list` | Docker daemon unavailable. Ollama CLI could not write its application log and timed out |
| Package and dataset downloads | PyPI, Hugging Face and the Ott archive host were unreachable from the shell |
| Hardware | Python 3.10.11, Node 22.19.0, NVIDIA RTX 3050 Laptop GPU with 6 GiB VRAM, approximately 2.6 GB free disk |

## End-to-end behavior at baseline

The MV3 content script ran on every host, constructed a marketplace or title-derived ID, probed several local API ports, and requested a summary. The API imported two embedding model instances, preloaded four fabricated records under an ASIN, trained XGBoost, and populated a shared FAISS and BM25 store. Unknown IDs triggered synchronous Amazon collection regardless of declared platform. Below three collected rows, the API generated ten category-dependent reviews for the requested product, including three scripted suspicious examples. The response exposed no acquisition label. The orchestration path selected at most ten reviews, rebuilt a shared graph, extracted features, and assigned XGBoost outputs before two Ollama calls. The Streamlit dashboard used a seeded random daily series and a hardcoded product table independent of the API.

| Area | Verified implementation and issues |
| --- | --- |
| Data | Live extractor limited collection to ten, substituted ratings, synthetic reviewer IDs and collection-time timestamps for missing data, used display names as identities, and lacked source links. The offline CSV/JSONL entry point wrote a separate index and could not establish provenance. |
| Trust | Labels were inferred from verification, duplicate and template features that were immediately used as predictors. API retrained on the incoming batch it later scored. Features sorted by reviewer and timestamp, then predictions were assigned by position against the original order. All-pairs cosine consumed quadratic memory. Failure assigned full trust. |
| Graph | NetworkX and Louvain were wired. API inference cleared the shared graph and rebuilt one product at a time. Edges were unweighted and density could flag ordinary single-product co-occurrence. No identity namespace or temporal holdout. |
| Retrieval | Existing multilingual E5, FAISS, BM25 and RRF were substantive prototypes. Dense filtering happened after global candidate selection. Index and metadata were written separately, with unversioned pickle loading. Repeated startup could append duplicate seed reviews. |
| Summary | Ratings used the retrieved subset. The LLM generated aspect counts, explanations and quotes without evidence verification. The final generation call had aggregate inputs but no source review IDs. Review text was passed as free-form instructions and data in the same message. |
| API and extension | Wildcard CORS with credentials, synchronous acquisition inside an async handler, unbounded cache keyed only by platform and ID, mutable shared graph/classifier/index, exception details returned to clients, and no authentication or input bounds. Extension auto-injected across all sites and used title-derived generic IDs. |
| Operations | Docker Compose listed Redis, PostgreSQL and Qdrant but API did not use them. Dependency floors were broad and import-time model downloads impeded CPU startup. No migrations, job queue, monitoring or browser regression coverage. |
| Evaluation | The old summary benchmark used five authored records, omitted required reviewer identifiers, and referenced removed orchestrator attributes. The committed result files mirror literal predictions in `eval/mock_results.py`. The legacy trust evaluation exercised weak labels on generated data. Neither establishes measured real-world performance. |
| Documentation | README documented the synthetic fallback but implied live website support. The demo script prescribed a predetermined rating drop, flagged count and comparative improvement unsupported by this baseline. |

The new production entry point must have a clean data boundary. Legacy state, pickles, mock results and similarity-based pseudo-labels cannot be migrated as verified customer evidence.
