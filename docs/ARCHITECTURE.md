# Architecture and deployment

~~~mermaid
flowchart LR
    A[Permitted files or browser-visible reviews] --> B[Schema and platform identity]
    B --> C[(SQLite or PostgreSQL corpus)]
    C --> D[Versioned product snapshot]
    D --> E[Full-corpus ratings and extractive aspects]
    D --> F[Historical reviewer edges]
    D --> G[Product-local BM25 and optional dense retrieval]
    G --> H[Bounded evidence set]
    H --> I[Optional Ollama evidence selection]
    E --> J[FastAPI and browser workspace]
    F --> J
    H --> J
    I --> J
    J <--> K[Durable analysis jobs]
    E <--> L[(Optional Redis snapshot cache)]
    M[Offline research inputs] --> N[Training and evaluation artifacts]
~~~

The original FastAPI entry point and legacy summary endpoint are retained. The shared mutable model and global index were replaced by validated product snapshots, a durable review store and optional product-local dense retrieval. The dashboard shares the FastAPI origin. Static assets are served directly, which avoids a separate Node runtime or CORS requirement. JavaScript never interprets review text as markup.

The graph is represented by durable, indexed review events with pseudonymous identities, timestamps and products. Historical signals use strictly earlier events where identifiable. The displayed graph groups persisted events into weighted reviewer–product edges and includes first and last observed timestamps. It can expose shared products without inferring intent from shared activity.

The default database is SQLite with WAL and foreign keys. PostgreSQL uses repeatable-read snapshots and transactional writes. The migration command initializes schema version 1 and checks it on startup. The PostgreSQL deployment serializes schema initialization with an advisory lock. Redis optionally caches deterministic analyses by pipeline version, data version and retrieval size for 15 minutes. Background jobs are stored in the corpus database and use fenced leases. Cancellation prevents a result from being published after cancellation. A running CPU operation may finish before the worker can start another job.

## Compose

~~~sh
docker compose up --build --wait
~~~

For the configuration with PostgreSQL, Redis and required bearer authentication, export a URL-safe database password as `REVIEW_POSTGRES_PASSWORD` and a separate `REVIEW_API_KEY` with at least 24 characters, then run:

~~~sh
docker compose -f docker-compose.yml -f compose.production.yml up --build --wait
~~~

Containers publish the API on host loopback only. The production configuration has been checked with `docker compose config --quiet`. End-to-end PostgreSQL, Redis and Docker execution still require a running engine. The app uses a single corpus and single access boundary. An external deployment would also require production TLS termination, identity and tenancy design, retention automation, observability and load testing.

For Ollama, set `REVIEW_GENERATION=local` or `cloud` and set the trusted `OLLAMA_HOST`. The default is `off`. With Compose, enable the `ollama` profile and explicitly pull a model only after checking local disk. The provider selects existing review span IDs and reports usage counters when present.
