"""Contract smoke for a dedicated authenticated PostgreSQL/Redis Compose project."""
import argparse
import json
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from dotenv import dotenv_values
import httpx


def wait_job(client, identity):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        answer = client.get(f"/api/v1/jobs/{identity}")
        answer.raise_for_status()
        job = answer.json()
        if job["status"] in {"complete", "failed", "cancelled"}:
            return job
        sleep(.08)
    raise RuntimeError("Analysis job did not transition within 15 seconds")


def exercise(client):
    identifier = "compose-smoke-" + uuid4().hex[:12]
    source = {"kind": "user_provided", "name": "Compose verification fixture"}
    product = {"platform": "manual", "market": "qa", "identifier": identifier, "title": "Compose battery fixture"}
    fixture = {"product": product, "source": source, "reviews": [
        {"text": "Battery life was excellent.", "rating": 5, "review_id": "fixture-a"},
        {"text": "The battery was poor.", "rating": 2, "review_id": "fixture-b"},
        {"text": "Battery life was reliable.", "rating": 4, "review_id": "fixture-c"},
    ]}
    result = client.post("/api/v1/reviews", json=fixture)
    result.raise_for_status()
    assert result.json()["inserted"] == 3
    key = result.json()["product_key"]
    repeated = client.post("/api/v1/reviews", json=fixture)
    repeated.raise_for_status()
    assert repeated.json()["duplicates"] == 3
    listing = client.get("/api/v1/products", params={"q": identifier, "order": "coverage", "limit": 10})
    listing.raise_for_status()
    assert len(listing.json()) == 1 and listing.json()[0]["product_key"] == key
    request = {"product_key": key, "top_k": 2}
    queued = client.post("/api/v1/jobs", json=request)
    queued.raise_for_status()
    identity = queued.json()["id"]
    finished = wait_job(client, identity)
    assert finished["status"] == "complete" and finished["result"]["rated_reviews"] == 3
    for _ in range(2):
        analysis = client.post("/api/v1/analysis", json=request)
        analysis.raise_for_status()
        assert analysis.json()["dataset_version"] == finished["result"]["dataset_version"]
        assert analysis.json()["raw_rating"] == 3.6667
        assert analysis.json()["trust_adjusted_rating"] is None
    answer = client.post("/api/v1/answer", json={**request, "question": "How was the battery?"})
    answer.raise_for_status()
    finding = answer.json()["aspect_findings"][0]
    assert finding["counts"] == {"negative": 1, "positive": 2, "neutral": 0, "mixed": 0}
    citation_id = finding["evidence"][0]["review_id"]
    evidence = client.get("/api/v1/reviews", params={"product_key": key, "review_id": citation_id})
    evidence.raise_for_status()
    assert evidence.json()["total"] == 1 and evidence.json()["reviews"][0]["review_id"] == citation_id
    discovery = client.post("/api/v1/shopping/discover", json={"product_key": key, "priorities": [
        {"aspect": "Battery life", "weight": 5, "required": True},
    ]})
    discovery.raise_for_status()
    assert discovery.json()["plan"][0]["status"] == "mixed_evidence"
    assert discovery.json()["total_reviews"] == 3
    return {"product_key": key, "job_id": identity, "dataset_version": analysis.json()["dataset_version"]}


def verify_persistence(client, saved):
    job = wait_job(client, saved["job_id"])
    assert job["status"] == "complete" and job["result"]["dataset_version"] == saved["dataset_version"]
    result = client.post("/api/v1/analysis", json={"product_key": saved["product_key"], "top_k": 3})
    result.raise_for_status()
    assert result.json()["dataset_version"] == saved["dataset_version"] and result.json()["rated_reviews"] == 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--state", type=Path, default=Path("data/compose-smoke.json"))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    token = dotenv_values(args.env_file).get("REVIEW_API_KEY")
    if not token:
        parser.error("The QA environment file must contain REVIEW_API_KEY")
    with httpx.Client(base_url=args.base_url, timeout=5, trust_env=False) as anonymous:
        assert anonymous.get("/healthz").json()["status"] == "ok"
        assert anonymous.get("/api/v1/products").status_code == 401
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(base_url=args.base_url, headers=headers, timeout=20, trust_env=False) as client:
        if args.resume:
            verify_persistence(client, json.loads(args.state.read_text(encoding="utf-8")))
            print("Durable job and corpus verified")
        else:
            saved = exercise(client)
            args.state.parent.mkdir(parents=True, exist_ok=True)
            args.state.write_text(json.dumps(saved, indent=2), encoding="utf-8")
            print("Authenticated ingestion, exact product search, queued analysis, cache-path calls and citations passed")


if __name__ == "__main__":
    main()
