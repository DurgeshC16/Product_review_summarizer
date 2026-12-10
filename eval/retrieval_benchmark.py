"""Retrieval evaluation on an explicitly authored, small diagnostic fixture."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean
from time import perf_counter

from src.intelligence.dense import DenseIndex
from src.intelligence.retrieval import bm25, content_terms, retrieve

# Relevance is authored for these diagnostics. The text is generated for this benchmark.
DOCUMENTS = {
    "a": ("en", "The battery lasts through two days of commuting with noise cancellation enabled."),
    "b": ("en", "The power cell needs recharging every four hours while I stream music."),
    "c": ("en", "The earbuds grow uncomfortable after an hour because the tips press against my ears."),
    "d": ("en", "The parcel arrived three days after the promised date with a torn outer box."),
    "e": ("en", "The right hinge cracked after three months of ordinary use."),
    "f": ("hi", "बैटरी अच्छी है। एक बार चार्ज करने से पूरा दिन चलती है।"),
    "g": ("mr", "बॅटरी खराब आहे आणि दोन तासांत चार्ज संपतो."),
    "h": ("en", "The bass is loud but the vocals become muddy at higher volumes."),
    "i": ("en", "A replacement arrived promptly after customer support approved my refund."),
    "j": ("en", "The case is inexpensive and the materials feel suitable for the price."),
    "k": ("en", "The courier left the order outside in the rain after waiting five days."),
    "l": ("en", "The headband is light and fits comfortably during long meetings."),
    "m": ("hi", "डिलिवरी धीमी थी और पैकिंग खराब थी।"),
    "n": ("mr", "डिलिव्हरी उशिरा झाली आणि पॅकिंग खराब होते."),
    "o": ("en", "The microphone is clear during calls but picks up wind on walks."),
    "p": ("en", "The power cell needs recharging every four hours while I stream music."),  # Authored duplicate.
}
QUERIES = [
    ("en", "How long does the battery last?", {"a": 2, "b": 2, "f": 2, "g": 2, "p": 2}),
    ("en", "Could I wear these for long meetings?", {"l": 2, "c": 2}),
    ("en", "Did the courier arrive late?", {"d": 2, "k": 2, "m": 2, "n": 2}),
    ("en", "Do the earphones survive months?", {"e": 2}),
    ("en", "Can I talk clearly in a call?", {"o": 2}),
    ("en", "How do reviewers describe the vocals and bass?", {"h": 2}),
    ("en", "Did support help with refunds?", {"i": 2}),
    ("en", "Are the materials worth the price?", {"j": 2}),
    ("hi", "बैटरी कितनी चलती है?", {"a": 2, "b": 2, "f": 2, "g": 2, "p": 2}),
    ("hi", "डिलिवरी और पैकिंग कैसी थी?", {"d": 2, "k": 2, "m": 2, "n": 2}),
    ("mr", "बॅटरी किती वेळ चालते?", {"a": 2, "b": 2, "f": 2, "g": 2, "p": 2}),
    ("mr", "डिलिव्हरी कशी होती?", {"d": 2, "k": 2, "m": 2, "n": 2}),
]


def measures(ordered, labels, k):
    canonical = lambda key: "b" if key == "p" else key
    relevant = {canonical(key): grade for key, grade in labels.items()}
    deduped = list(dict.fromkeys(map(canonical, ordered[:k])))
    gains = [(2 ** relevant.get(key, 0) - 1) / math.log2(rank + 1) for rank, key in enumerate(deduped, 1)]
    ideal = sum((2 ** grade - 1) / math.log2(rank + 1) for rank, grade in enumerate(
        sorted(relevant.values(), reverse=True)[:k], 1))
    return {"recall": len(set(deduped).intersection(relevant)) / len(relevant),
            "mrr": next((1 / i for i, key in enumerate(deduped, 1) if key in relevant), 0),
            "ndcg": sum(gains) / ideal}


def run(model_path, revision, family, backend, cache):
    rows = [{"review_id": key, "text": text, "language": language, "rating": None, "sources": []}
            for key, (language, text) in DOCUMENTS.items()]
    index = DenseIndex(model_path, cache, family, revision, backend) if model_path else None
    records = []
    started = perf_counter()
    for language, query, relevance in QUERIES:
        sparse = bm25(query, [content_terms(row["text"]) for row in rows])
        strategies = {"bm25": [rows[index]["review_id"] for index in sorted(
            (idx for idx, score in enumerate(sparse) if score > 0), key=lambda idx: (-sparse[idx], idx))]}
        if index:
            dense = index.search("retrieval-diagnostic", rows, query, len(rows))
            strategies["dense"] = [rows[index]["review_id"] for index, _ in dense]
            strategies["hybrid_diverse"] = [row["review_id"] for row in retrieve(rows, query, top_k=5, dense=dense)]
        for strategy, identifiers in strategies.items():
            records.append({"language": language, "strategy": strategy, **measures(identifiers, relevance, 5)})
    summary = {}
    for strategy in sorted({row["strategy"] for row in records}):
        values = [row for row in records if row["strategy"] == strategy]
        summary[strategy] = {}
        for language in ("all", "en", "hi", "mr"):
            group = [row for row in values if language == "all" or row["language"] == language]
            summary[strategy][language] = {metric: round(mean(row[metric] for row in group), 6)
                                            for metric in ("recall", "mrr", "ndcg")}
    return {"data": "authored synthetic retrieval diagnostic", "documents": len(rows), "queries": len(QUERIES),
            "cutoff": 5, "model_family": family if index else None, "model_revision": revision,
            "vector_backend": backend if index else None, "scores": summary,
            "wall_seconds": round(perf_counter() - started, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", type=Path)
    parser.add_argument("--revision", default="lexical-only")
    parser.add_argument("--family", default="minilm")
    parser.add_argument("--backend", default="numpy")
    parser.add_argument("--cache", type=Path, default=Path("data/experiments/retrieval/indexes"))
    parser.add_argument("--output", type=Path, default=Path("data/experiments/retrieval/report.json"))
    args = parser.parse_args()
    result = run(args.model_path, args.revision, args.family, args.backend, args.cache)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
