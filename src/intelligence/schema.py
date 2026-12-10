"""Canonical review and source records for the active analysis API."""
import hashlib
import hmac
import re
import unicodedata
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

Platform = Literal["amazon", "flipkart", "research", "manual"]
SourceKind = Literal["upload", "user_provided", "amazon_2023", "browser_visible", "research"]
Identifier = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")]
AMAZON_MARKETS = {"com", "in", "ca", "de", "fr", "it", "es", "co.uk", "co.jp", "com.au", "com.br", "com.mx"}
PRODUCT_KEY = r"^[a-z0-9_.-]{1,100}:[a-z0-9_.-]{1,100}:[a-zA-Z0-9_.-]{1,100}$"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Product(StrictModel):
    platform: Platform
    market: Identifier
    identifier: Identifier
    title: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def canonicalize(self):
        self.market = self.market.lower()
        if self.platform == "amazon":
            self.identifier = self.identifier.upper()
            if not re.fullmatch(r"[A-Z0-9]{10}", self.identifier):
                raise ValueError("Amazon product identifiers must be ASINs")
            if self.market not in AMAZON_MARKETS | {"dataset-2023"}:
                raise ValueError("Unsupported Amazon market")
        if self.platform == "flipkart":
            self.identifier = self.identifier.upper()
            if self.market != "in" or not re.fullmatch(r"[A-Z0-9]{8,32}", self.identifier):
                raise ValueError("Flipkart requires an India product variant PID")
        return self

    @property
    def key(self) -> str:
        return f"{self.platform}:{self.market}:{self.identifier}"


def validate_evidence_url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or "\\" in value
            or any(ord(char) < 33 for char in value)):
        raise ValueError("Source URLs must be HTTPS and omit credentials, query strings and fragments")
    return value


EvidenceURL = Annotated[str, Field(max_length=1200), AfterValidator(validate_evidence_url)]


class Source(StrictModel):
    kind: SourceKind
    name: str = Field(min_length=1, max_length=150)
    version: Identifier | None = None
    url: EvidenceURL | None = None
    page_number: int | None = Field(default=None, ge=1, le=10000)
    reported_review_total: int | None = Field(default=None, ge=0, le=100000000)


class ReviewInput(StrictModel):
    review_id: str | None = Field(default=None, min_length=1, max_length=180)
    reviewer_id: str | None = Field(default=None, min_length=1, max_length=180)
    text: str = Field(min_length=1, max_length=12000)
    title: str | None = Field(default=None, min_length=1, max_length=500)
    rating: float | None = Field(default=None, ge=1, le=5, allow_inf_nan=False)
    timestamp: datetime | None = None
    published_date: date | None = None
    language: str | None = Field(default=None, pattern=r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})*$", max_length=30)
    helpful_votes: int | None = Field(default=None, ge=0)
    verified_purchase: bool | None = None
    media_types: list[Literal["image", "video"]] | None = Field(default=None, max_length=2)
    locator: str | None = Field(default=None, min_length=1, max_length=200)
    url: EvidenceURL | None = None

    @field_validator("rating", mode="before")
    @classmethod
    def prevent_boolean_rating(cls, value):
        if isinstance(value, bool):
            raise ValueError("Ratings require a numeric star value")
        return value

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value):
        if value is None or isinstance(value, datetime):
            instant = value
        elif isinstance(value, str) and "T" in value:
            instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            raise ValueError("Use a timestamp with an explicit time zone")
        if instant is not None and instant.utcoffset() is None:
            raise ValueError("Use a timestamp with an explicit time zone")
        return instant.astimezone(timezone.utc) if instant is not None else None

    @field_validator("published_date", mode="before")
    @classmethod
    def require_calendar_day(cls, value):
        if value is None or type(value) is date:
            return value
        if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value)
        raise ValueError("Use a publication date in YYYY-MM-DD format")


class IngestRequest(StrictModel):
    product: Product
    source: Source
    reviews: list[ReviewInput] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def browser_identity(self):
        if self.source.kind == "amazon_2023":
            if not (self.product.platform == "amazon" and self.product.market == "dataset-2023"
                    and self.source.version and self.source.url):
                raise ValueError("Amazon Reviews 2023 requires dataset-scoped ASINs and versioned provenance")
        if self.source.kind != "browser_visible":
            return self
        if not self.source.url:
            raise ValueError("Browser-visible reviews require a product page reference")
        parsed = urlsplit(self.source.url)
        if self.product.platform == "amazon":
            hosts = {f"www.amazon.{self.product.market}", f"amazon.{self.product.market}"}
            expected = re.fullmatch(rf"/(?:dp|product-reviews)/{self.product.identifier}", parsed.path)
        elif self.product.platform == "flipkart":
            hosts = {"www.flipkart.com", "flipkart.com"}
            expected = re.fullmatch(r"/(?:[a-zA-Z0-9_.%-]+/)?(?:p|product-reviews)/itm[a-zA-Z0-9]+", parsed.path)
        else:
            raise ValueError("Browser capture supports Amazon and Flipkart")
        if parsed.hostname not in hosts or not expected or parsed.port is not None:
            raise ValueError("Browser evidence does not match the canonical product")
        for review in self.reviews:
            if review.reviewer_id:
                raise ValueError("Browser uploads cannot supply reviewer identities")
            if review.url:
                ref = urlsplit(review.url)
                if (self.product.platform != "amazon" or ref.hostname not in hosts or ref.port is not None
                        or not re.fullmatch(r"/gp/customer-reviews/[A-Z0-9]+", ref.path)):
                    raise ValueError("Browser review link is outside the supported review namespace")
                if review.review_id != ref.path.rsplit("/", 1)[-1]:
                    raise ValueError("Browser review link and ID must agree")
        return self


def normalized_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def digest(*parts: object) -> str:
    import json
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def pseudonym(secret: str, namespace: str, identifier: str) -> str:
    return hmac.new(secret.encode(), digest(namespace, identifier).encode(), hashlib.sha256).hexdigest()[:32]


def language_of(text: str) -> tuple[str, str]:
    """Return language only when there is support for the detection method."""
    devanagari = len(re.findall(r"[\u0900-\u097f]", text))
    latin = len(re.findall(r"[a-zA-Z]", text))
    if devanagari >= 4:
        return "und", "devanagari_latin" if latin >= 4 else "devanagari"
    try:
        import langid
    except ImportError:
        return "und", "unavailable"
    if len(text) < 30:
        return "und", "insufficient_text"
    return langid.classify(text)[0], "langid"
