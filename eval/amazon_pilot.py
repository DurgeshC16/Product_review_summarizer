"""Verify source locators and benchmark title-to-review retrieval on a real pilot corpus."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import log2
from pathlib import Path
from random import Random
from statistics import mean
from time import perf_counter
import re

from src.intelligence.analysis import Intelligence
from src.intelligence.dense import DenseIndex
from src.intelligence.retrieval import bm25, content_terms, retrieve
from src.intelligence.schema import normalized_text
from src.intelligence.store import Corpus


def load_reference(path, manifest_path):
    raw = path.read_bytes()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if sha256(raw).hexdigest() != manifest["sha256"]:
        raise ValueError("Raw dataset bytes do not match the collection manifest")
    records = [json.loads(line) for line in raw.splitlines()]
    if len(records) != manifest["rows"]:
        raise ValueError("Raw row count does not match the manifest")
    return records, manifest


def reference_for(row, key, records, manifest):
    references = [item for item in row["sources"] if item["url"] == manifest["source_url"]
                  and item["version"] == manifest["revision"]]
    if len(references) != 1 or not re.fullmatch(r"line:\d+", references[0]["locator"]):
        raise ValueError("A stored review is missing its expected unique record locator")
    index = int(references[0]["locator"].split(":")[1]) - 1
    if not 0 <= index < len(records):
        raise ValueError("Record locator is outside the downloaded prefix")
    item = records[index]
    if (item["asin"].upper() != key.rsplit(":", 1)[1] or item["text"].strip() != row["text"]
            or item.get("rating") != row["rating"]):
        raise ValueError("Stored review does not match its original variant, rating and text")
    return item


def rank_metrics(ordered, targets, cutoff):
    ranking = list(dict.fromkeys(ordered[:cutoff]))
    hits = [index for index, item in enumerate(ranking, 1) if item in targets]
    optimal = sum(1 / log2(index + 1) for index in range(1, min(len(targets), cutoff) + 1))
    return {"recall": len(hits) / len(targets), "mrr": 1 / hits[0] if hits else 0,
            "ndcg": sum(1 / log2(index + 1) for index in hits) / optimal}


def run(corpus, records, manifest, dense=None, products_max=25, per_product=3, seed=2026):
    started = perf_counter()
    store = [product for product in corpus.list_products(order="coverage") if product["platform"] == "amazon"
             and product["market"] == "dataset-2023"]
    intelligence = Intelligence(corpus)
    rng = Random(seed)
    measured = defaultdict(list)
    counts = Counter()
    verified = 0
    for product in (item for item in store if item["total_reviews"] >= 6):
        key = product["product_key"]
        _, _, rows, _ = corpus.snapshot(key)
        titles = {}
        for review in rows:
            source = reference_for(review, key, records, manifest)
            title = source.get("title", "").strip()
            if len(set(content_terms(title))) < 2:
                continue
            titles.setdefault(normalized_text(title), {"query": title, "relevant": set()})
            titles[normalized_text(title)]["relevant"].add(normalized_text(review["text"]))
        if not titles:
            continue
        counts["products_evaluated"] += 1
        verified += len(rows)
        documents = [content_terms(review["text"]) for review in rows]
        content = [normalized_text(row["text"]) for row in rows]
        for select in rng.sample(list(titles.values()), min(per_product, len(titles))):
            query, targets = select["query"], select["relevant"]
            sparse = bm25(query, documents)
            lexical = sorted((i for i, score in enumerate(sparse) if score > 0), key=lambda i: (-sparse[i], i))
            systems = {"bm25": [content[i] for i in lexical]}
            if dense:
                semantic = dense.search(key, rows, query, len(rows))
                systems["dense"] = [content[i] for i, _ in semantic]
                by_id = dict(zip((row["review_id"] for row in rows), content))
                systems["hybrid_diverse"] = [by_id[row["review_id"]]
                                             for row in retrieve(rows, query, top_k=5, dense=semantic)]
            for label, ranking in systems.items():
                measured[label].append(rank_metrics(ranking, targets, 5))
            counts["queries"] += 1
        if counts["products_evaluated"] == products_max:
            break
    if not counts["queries"]:
        raise ValueError("The corpus lacks suitable title-to-review examples")
    top = store[0]
    _, _, rows, _ = corpus.snapshot(top["product_key"])
    by_id = {row["review_id"]: row for row in rows}
    analysis = intelligence.analyze(top["product_key"], top_k=5)
    assert analysis["total_reviews"] == len(rows)
    for evidence in analysis["evidence"]:
        row = by_id[evidence["review_id"]]
        assert evidence["quote"] in reference_for(row, top["product_key"], records, manifest)["text"]
    quality = {key: {metric: round(mean(row[metric] for row in values), 6)
                     for metric in ("recall", "mrr", "ndcg")} for key, values in measured.items()}
    return {"source": manifest, "sampling": "published raw prefix; seeded title queries from highest-coverage eligible variants",
            "judgments": "known-item review titles with exact normalized review-text identity; weak retrieval labels",
            "cutoff": 5, "review_records": sum(row["total_reviews"] for row in store), "products": len(store),
            "source_checked_review_records": verified, **counts, "summary_smoke": {
                "collected_reviews": analysis["total_reviews"], "rated_reviews": analysis["rated_reviews"],
                "cited_reviews": len(analysis["evidence"]), "assessed_reviews": analysis["coverage"]["assessed_reviews"],
            },
            "encoder_revision": dense.revision if dense else None, "metrics": quality, "seed": seed,
            "wall_seconds": round(perf_counter() - started, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--database", default="sqlite:///data/amazon-pilot.sqlite")
    parser.add_argument("--model-path", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--output", type=Path, default=Path("data/experiments/amazon-pilot/report.json"))
    args = parser.parse_args()
    if args.model_path and not args.revision:
        parser.error("Specify the local embedding checkpoint's pinned revision")
    records, manifest = load_reference(args.raw, args.raw.with_suffix(args.raw.suffix + ".manifest.json"))
    dense = (DenseIndex(args.model_path, args.output.parent / "embeddings", "e5", args.revision)
             if args.model_path else None)
    corpus = Corpus(args.database)
    try:
        result = run(corpus, records, manifest, dense=dense)
    finally:
        corpus.engine.dispose()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
