"""Bounded file readers and Amazon Reviews 2023 normalization."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path

from dotenv import load_dotenv

from .schema import IngestRequest, Product, ReviewInput, Source
from .store import Corpus

MAX_ROWS = 1000
AMAZON_REVISION = "2aa726ef444e72c6a1364c4baa0bcdfb1de55db6"
AMAZON_BASE = f"https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/{AMAZON_REVISION}/raw/review_categories"


def parse_upload(content: bytes, kind: str) -> list[ReviewInput]:
    document = content.decode("utf-8-sig")
    stream = io.StringIO(document, newline="")
    if kind == "csv":
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if (len(set(fields)) != len(fields) or "text" not in fields
                or not set(fields) <= ReviewInput.model_fields.keys()):
            raise ValueError("CSV requires unique, supported headers including text")
        rows = ((reader.line_num, row) for row in reader)
    elif kind == "jsonl":
        rows = ((number, line) for number, line in enumerate(stream, 1) if line.strip())
    else:
        raise ValueError("Use CSV or JSONL")
    result = []
    for number, record in rows:
        if len(result) == MAX_ROWS:
            raise ValueError(f"Upload exceeds {MAX_ROWS} rows")
        try:
            if isinstance(record, str):
                record = json.loads(record)
            if not isinstance(record, dict) or None in record:
                raise ValueError("Expected a review object")
            if kind == "csv":
                record = {key: value for key, value in record.items() if value not in ("", None)}
            record.setdefault("locator", f"line:{number}")
            result.append(ReviewInput.model_validate(record))
        except ValueError as error:
            raise ValueError(f"Invalid review at line {number}") from error
    if not result:
        raise ValueError("The upload contains no reviews")
    return result


def amazon_row(record: dict, number: int) -> tuple[Product, ReviewInput]:
    product = Product(platform="amazon", market="dataset-2023", identifier=record["asin"])
    timestamp = record.get("timestamp", record.get("sort_timestamp"))
    if timestamp is not None:
        if type(timestamp) is not int:
            raise ValueError("Amazon timestamp must be Unix milliseconds")
        timestamp = datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc)
    review = ReviewInput(text=record["text"], rating=record.get("rating"), reviewer_id=record.get("user_id"),
                         helpful_votes=record.get("helpful_vote", record.get("helpful_votes")),
                         verified_purchase=record.get("verified_purchase"), timestamp=timestamp,
                         locator=f"line:{number}")
    return product, review


def import_amazon(corpus: Corpus, path: Path, category: str, source_url: str, limit: int,
                  asin: str | None = None, start: int = 0, expected_sha256: str | None = None,
                  source_revision: str | None = None) -> dict:
    with path.open("rb") as handle:
        sha256 = hashlib.file_digest(handle, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _sha256(handle)
    if expected_sha256 and sha256 != expected_sha256.lower():
        raise ValueError("The input file does not match its expected SHA-256")
    source = Source(kind="amazon_2023", name=f"Amazon Reviews 2023 / {category}",
                    version=source_revision or sha256, url=source_url)
    reader = gzip.open if path.suffix == ".gz" else open
    batches: dict[str, list[ReviewInput]] = defaultdict(list)
    products: dict[str, Product] = {}
    scanned = rejected = selected = inserted = duplicates = 0

    def flush(key):
        outcome = corpus.ingest(IngestRequest(product=products[key], source=source, reviews=batches[key]))
        return outcome["inserted"], outcome["duplicates"]

    with reader(path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(islice(handle, start, start + limit), start + 1):
            scanned += 1
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError("Expected object")
                if asin and str(record.get("asin", "")).upper() != asin.upper():
                    continue
                product, review = amazon_row(record, line_number)
            except (ValueError, KeyError, OSError, OverflowError):
                rejected += 1
                continue
            selected += 1
            products[product.key] = product
            batches[product.key].append(review)
            if selected % MAX_ROWS == 0:
                for key in batches:
                    added, repeated = flush(key)
                    inserted += added
                    duplicates += repeated
                batches.clear()
                products.clear()
    for key in batches:
        added, repeated = flush(key)
        inserted += added
        duplicates += repeated
    return {"sha256": sha256, "scanned": scanned, "selected": selected, "rejected": rejected,
            "inserted": inserted, "duplicates": duplicates, "start": start, "limit": limit}


def _sha256(handle) -> str:
    checksum = hashlib.sha256()
    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
        checksum.update(chunk)
    return checksum.hexdigest()


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Import a permitted local copy of Amazon Reviews 2023")
    parser.add_argument("path", type=Path)
    parser.add_argument("--category", required=True)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--limit", type=int, default=10000)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--asin")
    parser.add_argument("--sha256")
    parser.add_argument("--source-revision", help="Upstream revision for a preserved raw prefix or distributed copy")
    parser.add_argument("--database-url", default=os.getenv("REVIEW_DATABASE_URL", "sqlite:///data/corpus.sqlite"))
    args = parser.parse_args()
    if args.limit <= 0 or args.start < 0:
        parser.error("Use a positive limit and a non-negative start")
    corpus = Corpus(args.database_url, os.getenv("REVIEWER_SECRET"))
    result = import_amazon(corpus, args.path, args.category, args.source_url, args.limit,
                           args.asin, args.start, args.sha256, args.source_revision)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
