# Review Intelligence project record

Read these chapters in order to follow the work from the original repository audit through the latest dashboard release. The numbered chapters preserve the sequence of decisions and measurements. The implementation guides linked from each chapter contain the detailed contracts and runnable commands.

| Chapter | Contents |
| --- | --- |
| [01. Project audit and plan](01-project-audit-and-plan.md) | Original capabilities, baseline failures, risks, and implementation acceptance criteria |
| [02. Platform implementation](02-platform-implementation.md) | Ingestion, identity, storage, retrieval, evidence, dashboard, and extension changes |
| [03. Controlled experiments](03-controlled-experiments.md) | Synthetic XGBoost, graph, transformer, retrieval, and rating-weighting results |
| [04. Published-data benchmarks](04-published-data-benchmarks.md) | Amazon Reviews 2023, MAMS, Ott, and local Ollama results with denominators and caveats |
| [05. Production validation](05-production-validation.md) | PostgreSQL, Redis, Docker, CI, dependency findings, and runtime checks |
| [06. UI and UX refresh](06-ui-ux-refresh.md) | Workspace redesign, interaction details, accessibility, and browser verification |
| [07. Final project report](07-final-project-report.md) | Outcomes, status by capability, reproduction, and remaining evidence gaps |

The development series starts at `68d0c0a` and includes the audit, provenance-first platform, controlled benchmarks, published-data validation and accessibility work. The `prototype-baseline` tag identifies the same source snapshot in the published repository. Compare tracked changes with `git diff --name-status prototype-baseline..HEAD`.

Commit hashes in the audit and reports identify the original development checkout. The publication preserves work and contributor names and uses GitHub no-reply addresses for its copy of the development history.

Use [the results reference](RESULTS.md) for the original experiment summaries and [the aggregate artifacts](results/) for exact machine-readable values. [Data preparation](DATA.md), [architecture](ARCHITECTURE.md), [API](API.md), [research commands](RESEARCH.md), and [operations](OPERATIONS.md) are the implementation references.
