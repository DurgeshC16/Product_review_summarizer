"""Review Intelligence API and same-origin workspace."""
import csv
import logging
import os
import secrets
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from src.intelligence.analysis import ANALYSIS_VERSION, Intelligence
from src.intelligence.cache import AnalysisCache
from src.intelligence.dense import DenseIndex
from src.intelligence.shopping import DiscoveryRequest, IntentRequest, parse_intent
from src.intelligence.ingestion import parse_upload
from src.intelligence.jobs import JobQueue
from src.intelligence.provider import OllamaEvidenceProvider
from src.intelligence.schema import PRODUCT_KEY, IngestRequest, Product, Source, StrictModel
from src.intelligence.store import Corpus

load_dotenv()
logger = logging.getLogger(__name__)
WEB = Path(__file__).resolve().parents[2] / "dashboard" / "web"
MAX_BODY_BYTES = 2 * 1024 * 1024
Key = Annotated[str, Field(pattern=PRODUCT_KEY)]


class RequestLimits:
    """Bound body size and concurrent API requests before calling application code."""

    def __init__(self, app, max_body=MAX_BODY_BYTES, limit=180, concurrency=12):
        self.app = app
        self.max_body = max_body
        self.limit = limit
        self.concurrency = threading.BoundedSemaphore(concurrency)
        self.lock = threading.Lock()
        self.window = None
        self.requests = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        window = int(time.monotonic() / 60)
        with self.lock:
            if self.window != window:
                self.window, self.requests = window, 0
            self.requests += 1
            allowed = self.requests <= self.limit
        if not allowed or not self.concurrency.acquire(blocking=False):
            await JSONResponse({"detail": "Request capacity exceeded"}, 429, {"Retry-After": "1"})(scope, receive, send)
            return
        try:
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > self.max_body:
                    await JSONResponse({"detail": "Request body exceeds the configured limit"}, 413)(scope, receive, send)
                    return
                body.extend(chunk)
                if not message.get("more_body"):
                    break
            payload = {"type": "http.request", "body": bytes(body), "more_body": False}

            async def bounded_receive():
                nonlocal payload
                if payload is not None:
                    message, payload = payload, None
                    return message
                return await receive()

            await self.app(scope, bounded_receive, send)
        finally:
            self.concurrency.release()


class AnalyzeRequest(StrictModel):
    product_key: Key
    top_k: int = Field(default=8, ge=1, le=24)


class QuestionRequest(AnalyzeRequest):
    question: str = Field(min_length=2, max_length=400)
    use_provider: bool = True


class CompareRequest(StrictModel):
    product_keys: list[Key] = Field(min_length=2, max_length=4)


class LegacyRequest(StrictModel):
    product_id: str = Field(min_length=1, max_length=100)
    platform: str = Field(default="amazon", max_length=60)
    product_title: str = Field(default="", max_length=300)
    market: str | None = Field(default=None, max_length=100)


class IngestResult(BaseModel):
    product_key: Key
    received: int = Field(ge=0)
    inserted: int = Field(ge=0)
    duplicates: int = Field(ge=0)
    source_links_added: int = Field(ge=0)


class AnalysisResult(BaseModel):
    status: Literal["partial_coverage", "insufficient_data"]
    intelligence_version: str
    dataset_version: str
    product: dict
    total_reviews: int
    raw_rating: float | None
    rated_reviews: int
    rating_distribution: dict[str, int]
    median_rating: float | None
    trust_adjusted_rating: float | None
    rating_difference: float | None
    effective_sample_size: float | None
    uncertainty_interval_95: list[float] | None
    scored_rated_reviews: int
    scored_rating_coverage: float
    adjustment_status: str
    policy: dict
    summary_text: str
    aspects: list[dict]
    summary: dict
    evidence: list[dict]
    timeline: list[dict]
    graph: dict
    coverage: dict
    risk_distribution: dict[str, int]
    methods: dict[str, str]
    latency_seconds: float


class AnswerResult(BaseModel):
    status: Literal["evidence_found", "no_relevant_evidence"]
    product_key: Key
    dataset_version: str
    evidence: list[dict]
    generation: dict
    retrieval: str
    aspect_findings: list[dict] = Field(default_factory=list)
    answer: str


class JobResult(BaseModel):
    id: str
    product_key: Key
    status: Literal["queued", "running", "complete", "failed", "cancelled"]
    created_at: int
    updated_at: int
    result: AnalysisResult | None
    error: str | None


def create_app(database_url=None, api_key=None, provider=None) -> FastAPI:
    database_url = database_url or os.getenv("REVIEW_DATABASE_URL", "sqlite:///data/corpus.sqlite")
    token = api_key if api_key is not None else os.getenv("REVIEW_API_KEY", "")
    if os.getenv("REVIEW_REQUIRE_AUTH") == "1" and len(token) < 24:
        raise RuntimeError("REVIEW_REQUIRE_AUTH needs REVIEW_API_KEY with at least 24 characters")

    @asynccontextmanager
    async def lifespan(app):
        corpus = Corpus(database_url, os.getenv("REVIEWER_SECRET"), os.getenv("REVIEW_AUTO_MIGRATE", "1") == "1")
        cache = None
        jobs = None
        try:
            cache = AnalysisCache.from_environment()
            app.state.service = Intelligence(corpus, provider or OllamaEvidenceProvider.from_environment(),
                                             DenseIndex.from_environment(), cache)
            jobs = JobQueue(app.state.service)
            app.state.jobs = jobs
            jobs.start()
            yield
        finally:
            if jobs:
                jobs.close()
            if cache:
                cache.close()
            corpus.engine.dispose()

    app = FastAPI(title="Review Intelligence", version="1.0.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    hosts = os.getenv("REVIEW_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[host.strip() for host in hosts], www_redirect=False)
    app.add_middleware(RequestLimits)
    origins = [value.strip() for value in os.getenv("REVIEW_CORS_ORIGINS", "").split(",") if value.strip()]
    if any("*" in origin for origin in origins):
        raise ValueError("CORS requires explicit origins")
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                       allow_headers=["Authorization", "Content-Type", "X-Review-Upload"], allow_credentials=False)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def sanitized_validation(_request, error):
        detail = [{"location": list(item["loc"]), "type": item["type"]} for item in error.errors()]
        return JSONResponse({"detail": detail}, 422)

    def guard(authorization: str = Header(default="")):
        if token:
            supplied = authorization.removeprefix("Bearer ") if authorization.startswith("Bearer ") else ""
            if not secrets.compare_digest(supplied.encode(), token.encode()):
                raise HTTPException(401, "Authorization required", headers={"WWW-Authenticate": "Bearer"})

    def service(request: Request):
        return request.app.state.service

    def jobs(request: Request):
        return request.app.state.jobs

    @app.get("/healthz")
    def health(intelligence: Intelligence = Depends(service)):
        try:
            healthy = intelligence.corpus.check()
        except SQLAlchemyError:
            healthy = False
        if not healthy:
            raise HTTPException(503, "Storage unavailable")
        return {"status": "ok", "version": ANALYSIS_VERSION}

    @app.get("/api/v1/products", dependencies=[Depends(guard)])
    def products(q: str = Query("", max_length=120), limit: int | None = Query(None, ge=1, le=100),
                 offset: int = Query(0, ge=0), order: Literal["key", "coverage"] = "key",
                 intelligence: Intelligence = Depends(service)):
        return intelligence.corpus.list_products(q.strip(), limit, offset, order)

    def ingest_checked(batch, intelligence):
        try:
            outcome = intelligence.corpus.ingest(batch)
        except ValueError as error:
            raise HTTPException(409, "Conflicting source review identity") from error
        logger.info("review_ingest received=%s inserted=%s duplicates=%s",
                    outcome["received"], outcome["inserted"], outcome["duplicates"])
        return outcome

    @app.post("/api/v1/reviews", response_model=IngestResult, dependencies=[Depends(guard)])
    def ingest(batch: IngestRequest, intelligence: Intelligence = Depends(service)):
        return ingest_checked(batch, intelligence)

    @app.post("/api/v1/uploads", response_model=IngestResult, dependencies=[Depends(guard)])
    async def upload(request: Request, platform: Literal["amazon", "flipkart", "manual", "research"], market: str,
                     identifier: str, source_name: str, file_format: Literal["csv", "jsonl"], title: str | None = None,
                     version: str | None = None, source_url: str | None = None,
                     intelligence: Intelligence = Depends(service)):
        from starlette.concurrency import run_in_threadpool
        if request.headers.get("X-Review-Upload") != "1":
            raise HTTPException(415, "Uploads require X-Review-Upload: 1")
        body = await request.body()

        def import_rows():
            try:
                batch = IngestRequest(product=Product(platform=platform, market=market, identifier=identifier, title=title),
                                      source=Source(kind="upload", name=source_name, version=version, url=source_url),
                                      reviews=parse_upload(body, file_format))
            except (UnicodeError, csv.Error) as error:
                raise HTTPException(422, "Upload is not valid UTF-8 CSV or JSONL") from error
            except ValueError as error:
                message = str(error) if type(error) is ValueError else "Invalid upload metadata or row"
                raise HTTPException(422, message) from error
            return ingest_checked(batch, intelligence)

        return await run_in_threadpool(import_rows)

    @app.post("/api/v1/analysis", response_model=AnalysisResult, dependencies=[Depends(guard)])
    def analyze(request: AnalyzeRequest, intelligence: Intelligence = Depends(service)):
        result = intelligence.analyze(request.product_key, request.top_k)
        if result is None:
            raise HTTPException(404, "No collected reviews for this product")
        return result

    @app.post("/api/v1/jobs", response_model=JobResult, status_code=202, dependencies=[Depends(guard)])
    def enqueue(request: AnalyzeRequest, queue: JobQueue = Depends(jobs)):
        return queue.submit(request.product_key, request.top_k)

    @app.get("/api/v1/jobs/{identity}", response_model=JobResult, dependencies=[Depends(guard)])
    def job_status(identity: str, queue: JobQueue = Depends(jobs)):
        result = queue.get(identity)
        if result is None:
            raise HTTPException(404, "Job unavailable")
        return result

    @app.post("/api/v1/jobs/{identity}/cancel", response_model=JobResult, dependencies=[Depends(guard)])
    def cancel_job(identity: str, queue: JobQueue = Depends(jobs)):
        result = queue.cancel(identity)
        if result is None:
            raise HTTPException(404, "Job unavailable")
        return result

    @app.get("/api/v1/reviews", dependencies=[Depends(guard)])
    def browse(product_key: Annotated[str, Query(pattern=PRODUCT_KEY)], offset: int = Query(0, ge=0),
               limit: int = Query(30, ge=1, le=100), text: str = Query("", max_length=200),
               language: str = Query("", max_length=30), rating: float | None = Query(None, ge=1, le=5),
               review_id: str | None = Query(None, pattern=r"^[0-9a-f]{64}$"),
               intelligence: Intelligence = Depends(service)):
        _, version, rows, history = intelligence.corpus.snapshot(product_key)
        if version is None:
            raise HTTPException(404, "No collected reviews for this product")
        records = intelligence.review_set(product_key, rows, history)
        filtered = [row for row in records if text.casefold() in row["text"].casefold()
                    and (review_id is None or row["review_id"] == review_id)
                    and (not language or row["language"] == language)
                    and (rating is None or row["rating"] == rating)]
        return {"dataset_version": version, "total": len(filtered), "offset": offset,
                "reviews": filtered[offset:offset + limit]}

    @app.post("/api/v1/answer", response_model=AnswerResult, dependencies=[Depends(guard)])
    def answer(request: QuestionRequest, intelligence: Intelligence = Depends(service)):
        result = intelligence.answer(request.product_key, request.question, request.top_k, request.use_provider)
        if result is None:
            raise HTTPException(404, "No collected reviews for this product")
        return result

    @app.post("/api/v1/compare", dependencies=[Depends(guard)])
    def compare(request: CompareRequest, intelligence: Intelligence = Depends(service)):
        if len(set(request.product_keys)) != len(request.product_keys):
            raise HTTPException(422, "Select distinct product variants")
        results = []
        for key in request.product_keys:
            row = intelligence.analyze(key, top_k=4)
            if row is None:
                raise HTTPException(404, "A selected product has no collected reviews")
            results.append(row)
        return {"identity_resolution": "separate_variants", "products": results}

    @app.post("/api/v1/shopping/intent", dependencies=[Depends(guard)])
    def shopping_intent(request: IntentRequest):
        return parse_intent(request.text)

    @app.post("/api/v1/shopping/discover", dependencies=[Depends(guard)])
    def shopping_discover(request: DiscoveryRequest, intelligence: Intelligence = Depends(service)):
        result = intelligence.shopping(request)
        if result is None:
            raise HTTPException(404, "No collected reviews for this product")
        return result

    @app.post("/api/summarize", dependencies=[Depends(guard)])
    def legacy(request: LegacyRequest, intelligence: Intelligence = Depends(service)):
        if request.platform not in {"amazon", "flipkart", "manual", "research"}:
            return {"status": "unsupported_platform", "total_reviews": 0, "raw_rating": None,
                    "trust_adjusted_rating": None, "summary_text": "This platform has no acquisition adapter."}
        default_market = "in" if request.platform == "flipkart" else "com" if request.platform == "amazon" else "local"
        try:
            product = Product(platform=request.platform, market=request.market or default_market,
                              identifier=request.product_id, title=request.product_title)
        except ValueError as error:
            raise HTTPException(422, "A canonical product identifier is required") from error
        result = intelligence.analyze(product.key)
        if result is None:
            return {"status": "unavailable", "total_reviews": 0, "raw_rating": None, "trust_adjusted_rating": None,
                    "down_weighted_count": None, "aspects": [], "summary_text": "No collected reviews for this product."}
        return {**result, "down_weighted_count": None}

    if WEB.exists():
        app.mount("/assets", StaticFiles(directory=WEB), name="workspace_assets")

        @app.get("/", include_in_schema=False)
        def workspace():
            return FileResponse(WEB / "index.html")

        @app.get("/docs", include_in_schema=False)
        def api_docs():
            return FileResponse(WEB / "docs.html")
    return app


app = create_app()
