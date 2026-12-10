"""Product-local BM25 and extractive diversity ranking."""
import math
from collections import Counter

from .aspects import tokens
from .schema import normalized_text

STOP = set("a an and are about can did do does for how i in is it of on or tell the this to was were what when with you "
           "का के की है में और क्या आहे आणि कसे".split())


def content_terms(text: str) -> list[str]:
    return [token for token in tokens(text) if token not in STOP and len(token) > 1]


def relevant_span(text: str, query: str, limit: int = 500) -> str:
    terms = set(content_terms(query))
    spans = []
    for start in range(0, len(text), limit):
        piece = text[start:start + limit].strip()
        if piece:
            spans.append(piece)
    return max(spans, key=lambda span: len(terms.intersection(content_terms(span))), default="")


def bm25(query: str, documents: list[list[str]]) -> list[float]:
    terms = set(content_terms(query))
    average = sum(map(len, documents)) / max(1, len(documents)) or 1.0
    frequencies = [Counter(token_list) for token_list in documents]
    document_counts = Counter(term for doc in frequencies for term in terms.intersection(doc))
    idf = {term: math.log1p((len(documents) - count + .5) / (count + .5))
           for term, count in document_counts.items()}
    scores = []
    for doc in frequencies:
        norm = 1.5 * (.25 + .75 * sum(doc.values()) / average)
        scores.append(sum(idf[term] * value * 2.5 / (value + norm)
                          for term in sorted(terms.intersection(doc)) if (value := doc[term])))
    return scores


def retrieve(reviews: list[dict], query: str = "", top_k: int = 8,
             dense: list[tuple[int, float]] | None = None) -> list[dict]:
    texts = [content_terms(row["text"]) for row in reviews]
    scores = bm25(query, texts) if query else [1.0] * len(reviews)
    if dense:
        relevant = sorted((i for i, score in enumerate(scores) if score > 0),
                          key=lambda i: (-scores[i], i))[:max(top_k * 12, 120)]
        scores = [0.0] * len(reviews)
        for result in (relevant, [i for i, score in dense if score >= .35]):
            for rank, i in enumerate(result, 1):
                scores[i] += 1 / (60 + rank)
    candidates = sorted((i for i, score in enumerate(scores) if score > 0),
                        key=lambda i: (-scores[i], reviews[i]["review_id"]))[:max(top_k * 12, 120)]
    if not candidates:
        return []
    max_score = scores[candidates[0]]
    sets = {i: set(texts[i]) for i in candidates}
    selected: list[int] = []
    seen: set[str] = set()
    rating_bins = Counter()
    while candidates and len(selected) < top_k:
        def value(i):
            novelty = max((len(sets[i] & sets[j]) / max(1, len(sets[i] | sets[j])) for j in selected), default=0)
            risk = reviews[i].get("risk", {}).get("probability")
            trust_penalty = .10 * risk if risk is not None else 0.0
            balance = .18 / (1 + rating_bins[reviews[i].get("rating")]) if not query else 0
            return .75 * (scores[i] / max_score) - .25 * novelty - trust_penalty + balance, novelty

        winner = max(candidates, key=lambda i: value(i)[0])
        candidates.remove(winner)
        norm = normalized_text(reviews[winner]["text"])
        if norm in seen or value(winner)[1] >= .9:
            continue
        seen.add(norm)
        selected.append(winner)
        rating_bins[reviews[winner].get("rating")] += 1
    return [{"review_id": reviews[i]["review_id"], "quote": relevant_span(reviews[i]["text"], query),
             "rating": reviews[i]["rating"], "language": reviews[i]["language"],
             "sources": reviews[i]["sources"]} for i in selected]
