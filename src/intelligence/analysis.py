"""Full-corpus aggregates and source-grounded evidence products."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import logging
from statistics import mean
from time import perf_counter

from .aspects import PATTERNS, extract_aspects
from .retrieval import retrieve
from .schema import digest
from .shopping import discover
from .trust import graph_view, historical_observations, rating_statistics

ANALYSIS_VERSION = "2026-12-v3"
logger = logging.getLogger(__name__)


def _timeline(reviews):
    days = defaultdict(list)
    for review in reviews:
        day = review.get("published_date") or (review["timestamp"] or "")[:10]
        if day:
            days[day].append(review)
    timeline = []
    first = date.fromisoformat(min(days)) if days else None
    for day, group in sorted(days.items()):
        observed = date.fromisoformat(day)
        lookback = min(14, (observed - first).days)
        prior = [len(days.get((observed - timedelta(days=offset)).isoformat(), []))
                 for offset in range(1, lookback + 1)]
        expected = mean(prior) if lookback >= 7 and sum(prior) >= 5 else None
        timeline.append({
            "date": day, "reviews": len(group),
            "low_ratings": sum(review["rating"] is not None and review["rating"] <= 2 for review in group),
            "high_ratings": sum(review["rating"] is not None and review["rating"] >= 4 for review in group),
            "activity_spike": (len(group) >= max(5, 3 * expected)) if expected is not None else None,
            "prior_daily_average": round(expected, 3) if expected is not None else None,
        })
    return timeline


def _opinion_summary(aspects):
    strengths, weaknesses, disagreements, minority = [], [], [], []
    for aspect in aspects:
        positives = [entry["review_id"] for entry in aspect["evidence"] if entry["polarity"] == "positive"]
        negatives = [entry["review_id"] for entry in aspect["evidence"] if entry["polarity"] == "negative"]
        name = aspect["name"]
        if positives:
            strengths.append({"aspect": name, "review_ids": positives})
        if negatives:
            weaknesses.append({"aspect": name, "review_ids": negatives})
        if positives and negatives:
            disagreements.append({"aspect": name, "positive_review_ids": positives, "negative_review_ids": negatives})
            if len(positives) != len(negatives):
                polarity = "positive" if len(positives) < len(negatives) else "negative"
                minority.append({"aspect": name, "polarity": polarity,
                                 "review_ids": positives if polarity == "positive" else negatives})
    return {"strengths": strengths, "weaknesses": weaknesses, "contradictions": disagreements,
            "minority_opinions": minority, "recurring_issues": [entry for entry in weaknesses
                                                                if len(entry["review_ids"]) >= 2]}


def _question_aspects(query, reviews):
    named = {name for name, (_, pattern) in PATTERNS.items() if pattern.search(query)}
    if not named:
        return []
    return [{"aspect": row["name"], "scope": row["scope"], "review_count": row["review_count"],
             "counts": row["counts"], "evidence": row["evidence"]}
            for row in extract_aspects(reviews, names=named)]


class Intelligence:
    def __init__(self, corpus, provider=None, dense=None, cache=None):
        self.corpus = corpus
        self.provider = provider
        self.dense = dense
        self.cache = cache

    def review_set(self, key, rows, history):
        signals = historical_observations(rows, history, key)
        for row in rows:
            row["observations"] = signals[row["review_id"]]
            row["risk"] = {"status": "unassessed", "probability": None}
            del row["reviewer_id"]
        return rows

    def analyze(self, key: str, top_k: int = 8) -> dict | None:
        start = perf_counter()
        product, version, rows, history = self.corpus.snapshot(key)
        if not rows:
            return None
        cache_key = digest(ANALYSIS_VERSION, version, top_k)
        if self.cache:
            cached = self.cache.get(cache_key)
            if cached:
                return {**cached, "latency_seconds": round(perf_counter() - start, 6)}
        reviews = self.review_set(key, rows, history)
        safety = rating_statistics(reviews)
        total = len(reviews)
        source_counts = Counter(kind for row in reviews for kind in {src["kind"] for src in row["sources"]})
        aspects = extract_aspects(reviews)
        headline = f"Analysis covers {total} collected review{'s' if total != 1 else ''}."
        if safety["raw_rating"] is not None:
            headline += f" The average of {safety['rated_reviews']} recorded ratings is {safety['raw_rating']:.2f} out of 5."
        if aspects:
            headline += " Most discussed aspects: " + ", ".join(aspect["name"] for aspect in aspects[:3]) + "."
        result = {
            "status": "insufficient_data" if total < 3 else "partial_coverage",
            "intelligence_version": ANALYSIS_VERSION, "dataset_version": version,
            "product": {**product, "product_key": key}, "total_reviews": total,
            **safety, "summary_text": headline, "aspects": aspects, "summary": _opinion_summary(aspects),
            "evidence": retrieve(reviews, top_k=top_k),
            "timeline": _timeline(reviews), "graph": graph_view(history, key),
            "coverage": {"marketplace_review_total": None, "source_kinds": dict(source_counts),
                         "timestamped_reviews": sum(bool(row["timestamp"] or row.get("published_date")) for row in reviews),
                         "languages": dict(Counter(row["language"] for row in reviews)),
                         "assessed_reviews": sum(row["risk"]["probability"] is not None for row in reviews)},
            "risk_distribution": dict(Counter(row["risk"]["status"] for row in reviews)),
            "methods": {"aspects": "EN/HI/MR rules v1 (experimental)", "retrieval": "BM25 with diversity",
                        "trust": "unassessed"},
            "latency_seconds": round(perf_counter() - start, 6),
        }
        if self.cache:
            self.cache.put(cache_key, result)
        return result

    def answer(self, key: str, query: str, top_k: int, use_provider: bool = True) -> dict | None:
        _, version, rows, history = self.corpus.snapshot(key)
        if not rows:
            return None
        reviews = self.review_set(key, rows, history)
        dense = None
        retrieval = "BM25 with diversity"
        if self.dense:
            try:
                dense = self.dense.search(key, reviews, query, max(top_k * 6, 50))
                retrieval = self.dense.label
            except (OSError, ValueError, RuntimeError, ImportError) as error:
                logger.warning("dense_retrieval_degraded error_type=%s", type(error).__name__)
                retrieval += " (dense unavailable)"
        provider = self.provider if use_provider else None
        candidate_budget = min(24, top_k * 2) if provider else top_k
        evidence = retrieve(reviews, query=query, top_k=candidate_budget, dense=dense)
        generation = {"status": "disabled"}
        if evidence and provider:
            evidence, generation = provider.select(query, evidence)
        evidence = evidence[:top_k]
        findings = _question_aspects(query, reviews)
        return {"status": "evidence_found" if evidence else "no_relevant_evidence", "product_key": key,
                "dataset_version": version, "evidence": evidence, "generation": generation, "retrieval": retrieval,
                "aspect_findings": findings,
                "answer": ("These collected excerpts ranked highest for your question." if evidence
                           else "The collected reviews provide insufficient evidence for this question.")}

    def shopping(self, request):
        key = request.product_key
        product, version, rows, history = self.corpus.snapshot(key)
        if not rows:
            return None
        reviews = self.review_set(key, rows, history)

        def semantic(candidates, query):
            try:
                positions = {row["review_id"]: index for index, row in enumerate(candidates)}
                return {positions[identity]: score for index, score in self.dense.search(key, reviews, query, 200)
                        if score >= .35 and (identity := reviews[index]["review_id"]) in positions}
            except (OSError, ValueError, RuntimeError, ImportError) as error:
                logger.warning("shopping_dense_degraded error_type=%s", type(error).__name__)
                return {}

        result = discover(reviews, request, semantic if self.dense else None)
        return {"product": {**product, "product_key": key}, "dataset_version": version, **result}
