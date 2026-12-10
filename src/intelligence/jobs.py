"""Durable analysis jobs with cooperative cancellation and fenced leases."""
import logging
import threading
import time
from uuid import uuid4

from sqlalchemy import Column, Index, Integer, JSON, String, Table, and_, or_, select, update

from .store import metadata

logger = logging.getLogger(__name__)
job_table = Table(
    "analysis_jobs", metadata,
    Column("id", String(32), primary_key=True),
    Column("product_key", String(310), nullable=False),
    Column("top_k", Integer, nullable=False),
    Column("status", String(20), nullable=False),
    Column("created_at", Integer, nullable=False),
    Column("updated_at", Integer, nullable=False),
    Column("lease", String(32)),
    Column("expires_at", Integer),
    Column("result", JSON),
    Column("error", String(120)),
)
Index("job_status_order", job_table.c.status, job_table.c.created_at)
class JobQueue:
    def __init__(self, intelligence, interval=.5):
        self.intelligence = intelligence
        self.engine = intelligence.corpus.engine
        self.interval = interval
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.thread = threading.Thread(target=self._loop, name="review-analysis-jobs", daemon=True)

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        self.thread.join(timeout=3)

    def submit(self, product_key, top_k):
        identity = uuid4().hex
        now = int(time.time())
        with self.engine.begin() as conn:
            conn.execute(job_table.insert().values(id=identity, product_key=product_key, top_k=top_k,
                                                   status="queued", created_at=now, updated_at=now))
        self.wake.set()
        return self.get(identity)

    def get(self, identity):
        with self.engine.connect() as conn:
            row = conn.execute(select(job_table).where(job_table.c.id == identity)).mappings().first()
        if row is None:
            return None
        return {field: row[field] for field in ("id", "product_key", "status", "created_at", "updated_at",
                                                "result", "error")}

    def cancel(self, identity):
        now = int(time.time())
        with self.engine.begin() as conn:
            conn.execute(update(job_table).where(job_table.c.id == identity,
                        job_table.c.status.in_(("queued", "running"))).values(status="cancelled", updated_at=now,
                                                                             lease=None, expires_at=None))
        return self.get(identity)

    def _claim(self):
        now = int(time.time())
        available = or_(job_table.c.status == "queued",
                        and_(job_table.c.status == "running", job_table.c.expires_at < now))
        lease = uuid4().hex
        # SQL UPDATE checks availability again after a concurrent worker might have claimed the candidate.
        with self.engine.begin() as conn:
            candidate = conn.execute(select(job_table.c.id, job_table.c.product_key, job_table.c.top_k)
                                     .where(available).order_by(job_table.c.created_at, job_table.c.id)
                                     .limit(1)).mappings().first()
            if candidate is None:
                return None
            claimed = conn.scalar(update(job_table).where(job_table.c.id == candidate["id"], available)
                                  .values(status="running", updated_at=now, lease=lease, expires_at=now + 600)
                                  .returning(job_table.c.id))
            if claimed is not None:
                return dict(candidate), lease
        return None

    def _finish(self, identity, lease, status, result=None, error=None):
        with self.engine.begin() as conn:
            conn.execute(update(job_table).where(job_table.c.id == identity, job_table.c.status == "running",
                                                 job_table.c.lease == lease).values(
                status=status, result=result, error=error, updated_at=int(time.time()), lease=None, expires_at=None
            ))

    def _loop(self):
        while not self.stop.is_set():
            try:
                claimed = self._claim()
                if claimed is None:
                    self.wake.wait(self.interval)
                    self.wake.clear()
                    continue
                job, lease = claimed
                identity = job["id"]
                if self.get(identity)["status"] != "running":
                    continue
                try:
                    result = self.intelligence.analyze(job["product_key"], job["top_k"])
                    if result is None:
                        self._finish(identity, lease, "failed", error="No collected reviews for this product")
                    else:
                        self._finish(identity, lease, "complete", result=result)
                except Exception as error:
                    logger.warning("review_analysis_job_failed error_type=%s", type(error).__name__)
                    self._finish(identity, lease, "failed", error="Analysis failed")
            except Exception as error:
                logger.warning("review_job_worker_degraded error_type=%s", type(error).__name__)
                self.stop.wait(2)
