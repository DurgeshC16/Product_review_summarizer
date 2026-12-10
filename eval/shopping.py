"""Report authored shopping ranking diagnostics and an optional real-corpus transport-free smoke."""
import argparse
import json
from tempfile import TemporaryDirectory
from math import log2
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.intelligence.dense import DenseIndex
from src.intelligence.retrieval import bm25, content_terms, retrieve
from src.intelligence.shopping import DiscoveryRequest, discover, parse_intent

KEY = "manual:qa:ranking"
SCENARIOS = [
    ("I need headphones for studying in a noisy hostel", "Can I study while my hostel roommates talk?", [
        (3, 5, "The noise cancellation is excellent against roommates talking while I study."),
        (3, 2, "The ANC was poor in my noisy hostel. Conversations were distracting."),
        (2, 4, "These headphones stayed comfortable in the library for a three-hour study session."),
        (1, 3, "Sound is good for music but bass is a bit weak."),
        (0, 5, "Five stars. The delivery was fast and the package was good."),
        (0, 4, "The stuff I need for my hostel arrived in the box."),
        (0, 5, "Roommates also bought one for the colour."),
    ]),
    ("I want a laptop for AI/ML development and occasional gaming", "Can it train models and play games?", [
        (3, 5, "CUDA performance was excellent for training machine learning models on the GPU."),
        (3, 2, "AI/ML development was slow when my machine learning model exceeded VRAM."),
        (2, 4, "Gaming performance was good at 1080p but the fans got loud."),
        (1, 3, "Build quality is good and the battery is okay."),
        (0, 5, "I can play with the demo box while I wait for delivery."),
        (0, 4, "The model shipped in excellent packaging."),
        (0, 3, "For playing audio the speakers sound weak."),
    ]),
    ("I need a durable induction cooktop for daily cooking", "Does it hold up for daily cooking?", [
        (3, 5, "After 12 months of daily cooking the induction cooktop still works reliably."),
        (3, 1, "The cooktop stopped working after 4 months of daily use."),
        (2, 3, "Heating is fast for tea, but the induction top cracked at the edge."),
        (1, 4, "The cooktop price was affordable for me."),
        (0, 5, "Daily delivery updates made it easy to plan."),
        (0, 4, "The package had instructions for setting this up."),
        (0, 5, "I hold the parcel at a pickup point."),
    ]),
    ("I want a phone with excellent battery life and camera quality", "How long does it last and are photos good?", [
        (3, 5, "The battery life is excellent and daytime photos from the camera are clear."),
        (3, 2, "After 6 months the charging performance degraded and the battery life was poor."),
        (2, 3, "Daytime photography is good, but night photos from the camera are poor."),
        (2, 4, "The battery lasts through a full day but charging is slow."),
        (0, 5, "The seller delivered my phone in good packaging."),
        (0, 4, "My order did not last long in shipping."),
        (0, 4, "Photos of the parcel helped prove it was sealed."),
    ]),
]


def metrics(order, labels, k=5):
    best = sorted(labels.values(), reverse=True)[:k]
    scale = sum((2 ** label - 1) / log2(rank + 2) for rank, label in enumerate(best))
    primary = {identity for identity, label in labels.items() if label >= 2}
    relevant_at = [rank for rank, identity in enumerate(order[:k], 1) if identity in primary]
    return {
        "ndcg_at_5": sum((2 ** labels[identity] - 1) / log2(rank + 2) for rank, identity in enumerate(order[:k])) / scale,
        "recall_at_5": len(relevant_at) / len(primary),
        "mrr_at_5": 1 / min(relevant_at) if relevant_at else 0,
        "critical_relevant_in_top_5": any(labels[identity] >= 2 and identity.endswith("-critical") for identity in order[:k]),
    }


def authored(dense=None):
    outcomes = {"bm25": [], "shopping_query_only": [], "shopping_with_priorities": []}
    if dense:
        outcomes.update({"e5": [], "bm25_e5_rrf": [], "shopping_with_priorities_and_e5": []})
    latency = {method: [] for method in outcomes}
    for intent, query, sample in SCENARIOS:
        rows, labels = [], {}
        for i, (label, rating, text) in enumerate(sample):
            identity = str(i) + ("-critical" if rating <= 2 else "")
            labels[identity] = label
            rows.append({"review_id": identity, "rating": rating, "text": text, "timestamp": None, "language": "en",
                         "sources": [], "risk": {"status": "unassessed", "probability": None}})
        start = perf_counter()
        scores = bm25(query, [content_terms(row["text"]) for row in rows])
        order = [rows[i]["review_id"] for i in sorted(range(len(rows)), key=lambda i: (-scores[i], i)) if scores[i]]
        latency["bm25"].append((perf_counter() - start) * 1000)
        outcomes["bm25"].append(metrics(order, labels))
        for method, priorities in [("shopping_query_only", []), ("shopping_with_priorities", parse_intent(intent)["priorities"])]:
            request = DiscoveryRequest(product_key=KEY, query=query, priorities=priorities, limit=5)
            start = perf_counter()
            found = discover(rows, request)
            latency[method].append((perf_counter() - start) * 1000)
            order = [row["review_id"] for row in found["reviews"]]
            outcomes[method].append(metrics(order, labels))
        if dense:
            start = perf_counter()
            scored = dense.search(KEY, rows, query, len(rows))
            latency["e5"].append((perf_counter() - start) * 1000)
            outcomes["e5"].append(metrics([rows[index]["review_id"] for index, _ in scored], labels))
            request = DiscoveryRequest(product_key=KEY, query=query, priorities=parse_intent(intent)["priorities"], limit=5)
            # Both rerankers consume the same computed embeddings. Their timings exclude encoding.
            start = perf_counter()
            hybrid = retrieve(rows, query=query, top_k=5, dense=scored)
            latency["bm25_e5_rrf"].append((perf_counter() - start) * 1000)
            outcomes["bm25_e5_rrf"].append(metrics([row["review_id"] for row in hybrid], labels))
            start = perf_counter()
            personalized = discover(rows, request, lambda _rows, _query: {i: score for i, score in scored if score >= .35})
            latency["shopping_with_priorities_and_e5"].append((perf_counter() - start) * 1000)
            outcomes["shopping_with_priorities_and_e5"].append(metrics([row["review_id"] for row in personalized["reviews"]], labels))
    return {"cases": len(SCENARIOS), "reviews_per_case": len(SCENARIOS[0][2]), "labeling": "authored diagnostics",
            "methods": {method: {**{key: round(mean(row[key] for row in items), 4) for key in items[0]},
                                  "median_ms": round(median(latency[method]), 4)}
                        for method, items in outcomes.items()}}


def real_corpus(database):
    if not database.is_file():
        raise FileNotFoundError(database)
    with TestClient(create_app("sqlite:///" + database.resolve().as_posix(), api_key=""), base_url="http://localhost") as client:
        products = client.get("/api/v1/products", params={"limit": 5, "order": "coverage"}).json()
        latencies = []
        verified = 0
        product_counts = []
        for product in products:
            key = product["product_key"]
            collected = client.get("/api/v1/reviews", params={"product_key": key, "limit": 100}).json()
            texts = {row["review_id"]: row["text"] for row in collected["reviews"]}
            # Smoke only. There are no independent shopper-relevance labels for these rows.
            for query in ["sound quality", "music and performance", "price and delivery"]:
                start = perf_counter()
                response = client.post("/api/v1/shopping/discover", json={"product_key": key, "query": query, "limit": 5})
                response.raise_for_status()
                latencies.append((perf_counter() - start) * 1000)
                result = response.json()
                for row in result["reviews"]:
                    assert row["quote"] in texts[row["review_id"]]
                    assert row["sources"] and all(source["locator"] for source in row["sources"])
                    verified += 1
            product_counts.append(collected["total"])
    return {"source": "Existing published Amazon Reviews 2023 Digital_Music pilot database",
            "products": len(products), "collected_review_counts": product_counts, "requests": len(latencies),
            "source_linked_excerpts_verified": verified, "median_ms": round(median(latencies), 2),
            "max_ms": round(max(latencies), 2), "claim": "local in-process evidence smoke; relevance unlabeled"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--amazon-database", type=Path)
    parser.add_argument("--e5-path", type=Path)
    parser.add_argument("--e5-revision")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if bool(args.e5_path) != bool(args.e5_revision):
        parser.error("Provide --e5-path and --e5-revision together")
    with TemporaryDirectory(prefix="shopping-eval-") as cache:
        dense = DenseIndex(args.e5_path, Path(cache), "e5", args.e5_revision) if args.e5_path else None
        result = {"ranking": authored(dense)}
    if args.e5_path:
        result["ranking"]["e5_revision"] = args.e5_revision
        result["ranking"]["timing_notes"] = "E5 includes encoding; RRF and personalized E5 use precomputed scores."
    if args.amazon_database:
        result["real_data_smoke"] = real_corpus(args.amazon_database)
    output = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
