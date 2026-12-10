"""Observable historical signals and conservative rating estimation."""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from math import sqrt
from statistics import mean, median

from .schema import normalized_text


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def historical_observations(reviews: list[dict], history: list[dict], product_key: str) -> dict[str, dict]:
    series = defaultdict(list)
    first_seen = defaultdict(dict)
    for edge in history:
        if edge["timestamp"]:
            timestamp = _timestamp(edge["timestamp"])
            series[edge["reviewer"]].append(timestamp)
            first = first_seen[edge["reviewer"]]
            first[edge["product_key"]] = min(timestamp, first.get(edge["product_key"], timestamp))
    for timestamps in series.values():
        timestamps.sort()
    fingerprints = Counter(normalized_text(review["text"]) for review in reviews)
    result = {}
    for review in reviews:
        key = review["reviewer_id"]
        prior = previous_day = other_products = None
        if key and review["timestamp"]:
            at = _timestamp(review["timestamp"])
            known = series[key]
            prior = bisect_left(known, at)
            previous_day = prior - bisect_left(known, at - timedelta(hours=24))
            other_products = sum(product != product_key and instant < at
                                 for product, instant in first_seen[key].items())
        result[review["review_id"]] = {
            "exact_text_other_records": fingerprints[normalized_text(review["text"])] - 1,
            "prior_timestamped_reviews_in_corpus": prior, "prior_reviews_within_24h_in_corpus": previous_day,
            "prior_other_products_in_corpus": other_products, "verified_purchase": review["verified_purchase"],
        }
    return result


def graph_view(history: list[dict], product_key: str, max_reviewers: int = 150, max_edges: int = 500) -> dict:
    related = Counter(edge["reviewer"] for edge in history if edge["product_key"] == product_key)
    visible = {key for key, _ in sorted(related.items(), key=lambda entry: (-entry[1], entry[0]))[:max_reviewers]}
    links = {}
    peers = defaultdict(set)
    for edge in history:
        reviewer = edge["reviewer"]
        if reviewer not in visible:
            continue
        product = edge["product_key"]
        link = links.setdefault((reviewer, product), {"reviewer": reviewer, "product": product, "weight": 0,
                                                       "first_at": None, "last_at": None})
        link["weight"] += 1
        if edge["timestamp"]:
            for field, reducer in (("first_at", min), ("last_at", max)):
                existing = link[field] or edge["timestamp"]
                link[field] = reducer(existing, edge["timestamp"], key=_timestamp)
        if product != product_key:
            peers[product].add(reviewer)
    edges = sorted(links.values(), key=lambda item: (item["product"] != product_key, -item["weight"],
                                                    item["product"], item["reviewer"]))
    included_products = {edge["product"] for edge in edges[:max_edges]}
    overlap = [{"other_product": key, "reviewers": sorted(ids)} for key, ids in sorted(peers.items())
               if len(ids) >= 2 and key in included_products]
    return {"reviewers_in_product": len(related), "edges": edges[:max_edges], "shared_products": overlap[:50],
            "truncated": len(visible) < len(related) or len(edges) > max_edges or len(overlap) > 50}


def rating_statistics(reviews: list[dict], min_scored: int = 10, min_coverage: float = .5) -> dict:
    rated = [review for review in reviews if review["rating"] is not None]
    values = [review["rating"] for review in rated]
    probabilities = [review.get("risk", {}).get("probability") for review in rated]
    n = len(rated)
    scored = sum(p is not None for p in probabilities)
    coverage = scored / n if n else 0.0
    raw = mean(values) if values else None
    result = {
        "raw_rating": round(raw, 4) if raw is not None else None, "rated_reviews": n,
        "rating_distribution": {str(rating): count for rating, count in sorted(Counter(values).items())},
        "median_rating": median(values) if values else None, "trust_adjusted_rating": None,
        "rating_difference": None, "effective_sample_size": None, "uncertainty_interval_95": None,
        "scored_rated_reviews": scored, "scored_rating_coverage": round(coverage, 4),
        "adjustment_status": "no_ratings" if not n else "unassessed" if not scored else "insufficient_coverage",
        "policy": {"min_scored_ratings": min_scored, "min_scored_coverage": min_coverage,
                   "minimum_weight": .5, "shrinkage_strength": 20},
    }
    if scored < min_scored or coverage < min_coverage or raw is None:
        return result
    # Unknown reviews are retained at their base sampling weight. This weight is not a trust assessment.
    strength = scored / (scored + 20.0)
    weights = [1 - .5 * (p or 0.0) * strength for p in probabilities]
    total_weight = sum(weights)
    adjusted = sum(w * x for w, x in zip(weights, values)) / total_weight
    effective = total_weight ** 2 / sum(w * w for w in weights)
    variance = sum(w * (x - adjusted) ** 2 for w, x in zip(weights, values)) / total_weight
    sem = sqrt(variance / max(1, effective - 1))
    result.update(trust_adjusted_rating=round(adjusted, 4), rating_difference=round(adjusted - raw, 4),
                  effective_sample_size=round(effective, 2), adjustment_status="estimated",
                  uncertainty_interval_95=[round(max(1, adjusted - 1.96 * sem), 4),
                                           round(min(5, adjusted + 1.96 * sem), 4)])
    return result
