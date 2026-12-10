"""Profile the SQLite/FastAPI vertical slice using local synthetic records only."""
import argparse
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi.testclient import TestClient

from src.api.main import create_app


def profile(count, repetitions):
    product = {"platform": "manual", "market": "profile", "identifier": "fixture"}
    source = {"kind": "user_provided", "name": "Synthetic profiling fixture"}
    ratings = [5, 4, 3, 2, 1]
    latencies = []
    with TemporaryDirectory() as temp:
        database = f"sqlite:///{(Path(temp) / 'profile.sqlite').as_posix()}"
        with TestClient(create_app(database, api_key=""), base_url="http://127.0.0.1") as client:
            start = perf_counter()
            for index in range(0, count, 500):
                batch = [{
                    "text": f"Battery lasts a day but delivery was slow in fixture review {i}.",
                    "rating": ratings[i % len(ratings)], "language": "en",
                } for i in range(index, min(index + 500, count))]
                response = client.post("/api/v1/reviews", json={"product": product, "source": source, "reviews": batch})
                response.raise_for_status()
                assert response.json()["inserted"] == len(batch)
            ingest_seconds = perf_counter() - start
            for _ in range(repetitions):
                start = perf_counter()
                response = client.post("/api/v1/analysis", json={"product_key": "manual:profile:fixture"})
                response.raise_for_status()
                data = response.json()
                assert data["total_reviews"] == count and data["rated_reviews"] == count
                latencies.append((perf_counter() - start) * 1000)
    ordered = sorted(latencies)
    return {"data": "synthetic profiling fixture", "reviews": count, "runs": repetitions,
            "ingestion_rows_per_second": round(count / ingest_seconds, 2),
            "analysis_median_ms": round(median(ordered), 2), "analysis_max_ms": round(max(ordered), 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviews", type=int, default=2000)
    parser.add_argument("--runs", type=int, default=7)
    args = parser.parse_args()
    if args.reviews < 1 or args.runs < 1:
        parser.error("Reviews and runs must be positive")
    print(json.dumps(profile(args.reviews, args.runs), indent=2))


if __name__ == "__main__":
    main()
