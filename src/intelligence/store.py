"""Transactional corpus storage with a shared SQLite/PostgreSQL schema."""
import secrets
from collections import defaultdict
from pathlib import Path
from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey, Index, Integer, JSON, MetaData, String, Table
from sqlalchemy import create_engine, event, inspect, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .schema import IngestRequest, digest, language_of, normalized_text, pseudonym

metadata = MetaData()
settings = Table("corpus_settings", metadata, Column("key", String(80), primary_key=True),
                 Column("value", String(100), nullable=False))
products = Table("products", metadata, Column("product_key", String(310), primary_key=True),
                 Column("data", JSON, nullable=False))
reviews = Table("reviews", metadata,
                Column("id", String(64), primary_key=True),
                Column("product_key", ForeignKey("products.product_key"), nullable=False),
                Column("reviewer", String(32)),
                Column("timestamp", String(35)),
                Column("data", JSON, nullable=False))
Index("review_product", reviews.c.product_key, reviews.c.id)
Index("reviewer_history", reviews.c.reviewer, reviews.c.timestamp)
sources = Table("review_sources", metadata,
                Column("id", String(64), primary_key=True),
                Column("review_id", ForeignKey("reviews.id"), nullable=False, index=True),
                Column("data", JSON, nullable=False))
SCHEMA_VERSION = "1"


class Corpus:
    def __init__(self, database_url: str = "sqlite:///data/corpus.sqlite", secret: str | None = None,
                 auto_migrate: bool = True):
        if database_url.startswith("sqlite:///") and database_url != "sqlite:///:memory:":
            Path(database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True)
        dialect = self.engine.dialect.name
        if dialect not in {"sqlite", "postgresql"}:
            raise ValueError("REVIEW_DATABASE_URL must use SQLite or PostgreSQL")
        self.insert = sqlite_insert if dialect == "sqlite" else pg_insert
        if dialect == "sqlite":
            event.listen(self.engine, "connect", self._sqlite_settings)
        with self.engine.begin() as conn:
            if auto_migrate:
                if dialect == "postgresql":
                    conn.execute(text("SELECT pg_advisory_xact_lock(931468521)"))
                if not inspect(conn).has_table(settings.name):
                    metadata.create_all(conn)
                    conn.execute(self.insert(settings).values(key="schema_version", value=SCHEMA_VERSION)
                                 .on_conflict_do_nothing())
                else:
                    # A local corpus can be created by the standalone importer before the job module is loaded.
                    if conn.scalar(select(settings.c.value).where(settings.c.key == "schema_version")) == SCHEMA_VERSION:
                        metadata.create_all(conn)
            version = conn.scalar(select(settings.c.value).where(settings.c.key == "schema_version"))
            if version != SCHEMA_VERSION:
                raise RuntimeError("Unsupported corpus schema version")
            salt = secret or secrets.token_hex(32)
            conn.execute(self.insert(settings).values(key="reviewer_secret", value=salt)
                         .on_conflict_do_nothing())
            self.secret = conn.scalar(select(settings.c.value).where(settings.c.key == "reviewer_secret"))
            if secret and secret != self.secret:
                raise RuntimeError("Reviewer pseudonym secret differs from the existing corpus")

    @staticmethod
    def _sqlite_settings(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA journal_mode=WAL")

    def check(self):
        with self.engine.connect() as conn:
            return conn.scalar(text("SELECT 1")) == 1

    def ingest(self, batch: IngestRequest) -> dict:
        product, source = batch.product, batch.source
        key = product.key
        collected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        reference = source.model_dump(mode="json", exclude={
            name for name in ("page_number", "reported_review_total") if getattr(source, name) is None
        })
        prepared = []
        for review in batch.reviews:
            raw = review.model_dump(mode="json")
            reviewer_namespace = f"{product.platform}:{product.market}"
            if source.kind in {"upload", "user_provided", "research"}:
                reviewer_namespace += f":{source.kind}:{source.name}"
            reviewer = pseudonym(self.secret, reviewer_namespace, review.reviewer_id) if review.reviewer_id else None
            fingerprint = digest(key, normalized_text(review.text), review.rating, reviewer, raw["timestamp"])
            if review.review_id:
                identity = digest(key, source.kind, source.name, review.review_id)
            elif source.kind in {"amazon_2023", "research"} and review.locator:
                identity = digest(key, source.kind, source.name, source.version, review.locator)
            else:
                identity = fingerprint
            language, language_method = (review.language.lower(), "source") if review.language else language_of(review.text)
            data = {**raw, "review_id": identity, "reviewer_id": reviewer, "language": language,
                    "language_method": language_method}
            del data["locator"], data["url"]
            # Source review IDs are hashed in canonical records. Locators retain traceability.
            locator = review.locator or review.review_id or f"content-sha256:{fingerprint}"
            provenance = {**reference, "locator": locator, "url": review.url or source.url}
            source_id = digest(identity, provenance)
            prepared.append((identity, reviewer, data, source_id, {**provenance, "collected_at": collected_at}))
        prepared.sort(key=lambda record: (record[0], record[3]))
        inserted = 0
        linked = 0
        with self.engine.begin() as conn:
            conn.execute(self.insert(products).values(product_key=key, data=product.model_dump())
                         .on_conflict_do_nothing())
            for identity, reviewer, data, source_id, provenance in prepared:
                new = conn.scalar(self.insert(reviews).values(
                    id=identity, product_key=key, reviewer=reviewer, timestamp=data["timestamp"], data=data
                ).on_conflict_do_nothing().returning(reviews.c.id))
                if new is None:
                    existing = conn.scalar(select(reviews.c.data).where(reviews.c.id == identity).with_for_update())
                    # Reject incompatible content under an existing source identity.
                    fields = ("rating", "timestamp", "reviewer_id")
                    if (normalized_text(existing["text"]) != normalized_text(data["text"])
                            or any(existing[field] != data[field] for field in fields)):
                        raise ValueError("Review identity conflicts with an existing record")
                    if source.kind == "browser_visible":
                        missing = {name: data[name] for name in
                                   ("title", "published_date", "verified_purchase", "helpful_votes", "media_types")
                                   if existing.get(name) is None and data[name] is not None}
                        if missing:
                            conn.execute(update(reviews).where(reviews.c.id == identity).values(data={**existing, **missing}))
                inserted += int(new is not None)
                source_link = conn.scalar(self.insert(sources).values(
                    id=source_id, review_id=identity, data=provenance
                ).on_conflict_do_nothing().returning(sources.c.id))
                linked += int(source_link is not None)
        return {"product_key": key, "received": len(prepared), "inserted": inserted,
                "duplicates": len(prepared) - inserted, "source_links_added": linked}

    def list_products(self, query: str = "", limit: int | None = None, offset: int = 0,
                      order: str = "key") -> list[dict]:
        from sqlalchemy import func
        from sqlalchemy import or_
        with self.engine.connect() as conn:
            counts = select(reviews.c.product_key, func.count().label("total")).group_by(
                reviews.c.product_key).subquery()
            statement = select(products.c.product_key, products.c.data, counts.c.total).join(
                counts, products.c.product_key == counts.c.product_key)
            if query:
                needle = query.lower()
                title = products.c.data["title"].as_string()
                statement = statement.where(or_(func.lower(products.c.product_key).contains(needle, autoescape=True),
                                                 func.lower(title).contains(needle, autoescape=True)))
            if order == "coverage":
                statement = statement.order_by(counts.c.total.desc())
            statement = statement.order_by(products.c.product_key).offset(offset).limit(limit)
            rows = conn.execute(statement).all()
        return [{**row.data, "product_key": row.product_key, "total_reviews": row.total} for row in rows]

    def snapshot(self, key: str) -> tuple[dict | None, str | None, list[dict], list[dict]]:
        by_id: dict[str, list[dict]] = defaultdict(list)
        with self.engine.connect() as conn:
            if conn.dialect.name == "postgresql":
                conn = conn.execution_options(isolation_level="REPEATABLE READ")
            with conn.begin():
                if conn.dialect.name == "sqlite":
                    conn.exec_driver_sql("BEGIN")
                product = conn.scalar(select(products.c.data).where(products.c.product_key == key))
                if product is None:
                    return None, None, [], []
                records = list(conn.scalars(select(reviews.c.data).where(reviews.c.product_key == key)
                                            .order_by(reviews.c.id)))
                query = select(sources.c.review_id, sources.c.data).join(reviews).where(
                    reviews.c.product_key == key).order_by(sources.c.id)
                for review_id, source in conn.execute(query):
                    by_id[review_id].append(source)
                identities = select(reviews.c.reviewer).where(
                    reviews.c.product_key == key, reviews.c.reviewer.is_not(None))
                edges = conn.execute(select(reviews.c.reviewer, reviews.c.product_key, reviews.c.timestamp,
                                            reviews.c.id).where(reviews.c.reviewer.in_(identities))
                                     .order_by(reviews.c.timestamp, reviews.c.id)).mappings()
                history = [dict(edge) for edge in edges]
        items = [{**record, "sources": by_id[record["review_id"]]} for record in records]
        version = digest(SCHEMA_VERSION, key, items, history)
        return product, version, items, history
