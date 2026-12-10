"""Product-local intent, suitability and review discovery for the shopping extension."""
import re
from collections import Counter
from datetime import date
from time import perf_counter
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, model_validator

from .aspects import PATTERNS, extract_aspects
from .retrieval import bm25, content_terms, relevant_span
from .schema import PRODUCT_KEY, StrictModel, normalized_text

MIN_OPINIONS = 3
DETAIL_WORDS = 35
CATEGORIES = {
    "Headphones": r"headphones?|earbuds?|earphones?|headsets?|हेडफोन",
    "Laptop": r"laptops?|notebooks?|लैपटॉप",
    "Phone": r"smartphones?|phones?|मोबाइल|फ़ोन",
    "Cooktop": r"cooktops?|induction|stove|इंडक्शन",
}
USES = {
    "Studying": r"study(?:ing)?|classes|studies|पढ़ाई|अभ्यास",
    "Gaming": r"gaming|(?:playing\s+)?games",
    "AI/ML development": r"ai/ml|machine learning|cuda",
    "Daily cooking": r"daily cooking|everyday cooking|daily use",
    "Photography": r"photography|taking photos",
}
USAGE_ASPECTS = {
    "Studying": ("Comfort",),
    "AI/ML development": ("Development", "Performance"),
    "Daily cooking": ("Cooking", "Durability"),
}
DURATION = re.compile(
    r"(?<!\w)(?P<anchor>(?:used|using|owned|had)(?: it| this)? for|after|for)\s+"
    r"(?P<n>[1-9][0-9]{0,2})\s+(?P<unit>days?|weeks?|months?|years?)(?!\w)", re.I
)
DURATION_LOCAL = re.compile(
    r"(?<!\w)(?P<n>[1-9][0-9]{0,2})\s+(?P<unit>दिन|दिवस(?:ां)?|हफ्ते|हफ्तों|सप्ताह|आठवडे|आठवड्यां|"
    r"महीने|महीनों|महिने|महिन्यां|साल|वर्षे|वर्षां)"
    r"\s*(?:से|पासून|के बाद|नंतर)(?!\w)"
)
UNITS = {"day": 1, "week": 7, "month": 30, "year": 365, "दिन": 1, "दिवस": 1, "दिवसां": 1,
         "हफ्ते": 7, "हफ्तों": 7, "सप्ताह": 7, "आठवडे": 7, "आठवड्यां": 7, "महीने": 30, "महीनों": 30,
         "महिने": 30, "महिन्यां": 30, "साल": 365, "वर्षे": 365, "वर्षां": 365}
SENTENCE_BREAK = re.compile(r"(?<=[.!?।])\s+|[\n;]+")
NON_USE_TIME = re.compile(r"\b(?:warranty|guarantee|delivery|shipping|return window|refund|dispatch|backorder|preorder|wait(?:ed|ing)?)\b"
                          r"|वारंटी|वॉरंटी|गारंटी|डिलिवरी|डिलिव्हरी|परतावा|डिलीवरी", re.I)
FUTURE_USE = re.compile(r"\b(?:will|would|plan(?:ning)? to|hope to|expect(?:ed)? to)\b|करूंगा|वापरेन", re.I)
PRODUCT_EVENT = re.compile(r"\b(?:broke|cracked|failed|lasted|stopped working|works?|worked|degraded|using|used|owned|"
                           r"was|were|held up|wore out|faded)\b|इस्तेमाल|उपयोग|वापर|काम कर|बंद|तुटले|टिकले", re.I)


class IntentRequest(StrictModel):
    text: str = Field(min_length=2, max_length=400)


def known_aspect(value: str) -> str:
    if value not in PATTERNS:
        raise ValueError("Use an available aspect")
    return value


AspectName = Annotated[str, AfterValidator(known_aspect)]


class Priority(StrictModel):
    aspect: AspectName
    weight: int = Field(default=1, ge=1, le=5)
    required: bool = False


class DiscoveryRequest(StrictModel):
    product_key: Annotated[str, Field(pattern=PRODUCT_KEY)]
    priorities: list[Priority] = Field(default_factory=list, max_length=10)
    query: str = Field(default="", max_length=400)
    verified_only: bool = False
    detailed_only: bool = False
    long_term_only: bool = False
    media_only: bool = False
    opinion: Literal["any", "critical", "positive"] = "any"
    language: str | None = Field(default=None, max_length=30)
    published_since: date | None = None
    aspect: AspectName | None = None
    limit: int = Field(default=8, ge=1, le=24)
    offset: int = Field(default=0, ge=0, le=500)

    @model_validator(mode="after")
    def distinct_priorities(self):
        if len({priority.aspect for priority in self.priorities}) != len(self.priorities):
            raise ValueError("Priorities must be distinct")
        return self


def parse_intent(text: str) -> dict:
    category = next((name for name, pattern in CATEGORIES.items() if re.search(r"\b(?:" + pattern + r")\b", text, re.I)), None)
    use_cases = [name for name, pattern in USES.items() if re.search(r"(?<!\w)(?:" + pattern + r")(?!\w)", text, re.I)]
    priorities = {}
    for clause in re.split(r"[,;.!?]|\b(?:and|but|while)\b|और|आणि", text, flags=re.I):
        optional = bool(re.search(r"\b(?:nice to have|optional|occasionally|occasional|prefer)\b", clause, re.I))
        required = not optional and bool(re.search(r"\b(?:must(?: have)?|required|non-negotiable|essential|need)\b|ज़रूरी|चाहिए|आवश्यक", clause, re.I))
        for name, (scope, pattern) in PATTERNS.items():
            if scope == "product" and pattern.search(clause):
                weight = 5 if required else 2 if optional else 3
                priorities.setdefault(name, Priority(aspect=name, weight=weight, required=required))
    for use in use_cases:
        for aspect in USAGE_ASPECTS.get(use, ()):
            priorities.setdefault(aspect, Priority(aspect=aspect, weight=2))
    budget = re.search(r"(?P<currency>₹|INR\s*|Rs\.?\s*|\$\s*|USD\s*)(?P<amount>[0-9]+(?:,[0-9]+)*)(?:\s*(?P<scale>k)\b)?", text, re.I)
    unmarked = re.search(r"\b(?:under|up to|at most|budget(?: of)?)\s+(?P<amount>[0-9]+(?:,[0-9]+)*)(?:\s*(?P<scale>k)\b)?", text, re.I)
    budget_value = None
    if match := budget or unmarked:
        amount = int(match["amount"].replace(",", "")) * (1000 if match["scale"] else 1)
        if 0 < amount <= 100000000:
            mark = budget["currency"].strip().upper() if budget else ""
            budget_value = {
                "amount": amount, "currency": {"$": "USD", "USD": "USD"}.get(mark, "INR" if mark else None),
                "qualifier": "maximum" if re.search(r"\b(?:under|up to|at most|maximum)\s*$", text[:match.start("currency") if budget else match.start("amount")], re.I) else "stated",
            }
    return {"category": category, "use_cases": use_cases, "budget": budget_value,
            "priorities": list(priorities.values())[:10], "available_aspects": list(PATTERNS), "method": "editable rules v1"}


def duration_report(text: str) -> dict | None:
    for sentence in SENTENCE_BREAK.split(text):
        normalized = sentence.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
        matches = sorted([*DURATION.finditer(normalized), *DURATION_LOCAL.finditer(normalized)], key=lambda item: item.start())
        if not matches or FUTURE_USE.search(normalized):
            continue
        observed_event = PRODUCT_EVENT.search(normalized) and (
            any(scope == "product" and pattern.search(normalized) for scope, pattern in PATTERNS.values())
            or re.search(r"\b(?:broke|failed|lasted|stopped working|wore out)\b|इस्तेमाल|वापर|तुटले", normalized, re.I)
        )
        for match in matches:
            anchor = match.groupdict().get("anchor", "").casefold()
            explicit_use = anchor not in {"", "after", "for"}
            if not explicit_use and (NON_USE_TIME.search(normalized) or not observed_event):
                continue
            # Use approximate days only for grouping. Preserve the source wording for evidence.
            unit = match["unit"].lower()
            unit = unit.rstrip("s") if unit.isascii() else unit
            return {"reported": sentence[match.start():match.end()], "approximate_days": int(match["n"]) * UNITS[unit]}
    return None


def _publication(row):
    return row.get("published_date") or (row.get("timestamp") or "")[:10] or None


def _unique_reviews(reviews):
    unique = {}
    for row in reviews:
        unique.setdefault(normalized_text(row["text"]), row)
    return list(unique.values())


def _fit(aspects, priorities):
    outcomes = []
    for priority in priorities:
        aspect = aspects.get(priority.aspect, {})
        counts = aspect.get("counts", dict.fromkeys(("positive", "negative", "mixed", "neutral"), 0))
        informative = counts["positive"] + counts["negative"] + counts["mixed"]
        negative = counts["negative"] + counts["mixed"]
        if informative < MIN_OPINIONS:
            status = "insufficient_evidence"
        elif negative and counts["positive"]:
            status = "mixed_evidence"
        elif negative:
            status = "reported_concerns"
        else:
            status = "supportive_evidence"
        examples = aspect.get("evidence", [])
        representatives = [item for polarity in ("negative", "mixed", "positive", "neutral")
                           if (item := next((entry for entry in examples if entry["polarity"] == polarity), None))]
        remaining = [item for item in examples if item not in representatives]
        outcomes.append({
            **priority.model_dump(), "status": status, "counts": counts, "review_count": aspect.get("review_count", 0),
            "evidence": (representatives + remaining)[:6],
        })
    return sorted(outcomes, key=lambda item: (not item["required"], -item["weight"], item["aspect"]))


def _similar(left, right):
    return len(left & right) / max(1, len(left | right))


def _fit_overview(outcomes):
    assessed = [item for item in outcomes if item["status"] != "insufficient_evidence"]
    required = {item["status"] for item in outcomes if item["required"]}
    covered_weight = sum(item["weight"] for item in assessed)
    total_weight = sum(item["weight"] for item in outcomes)
    if not outcomes:
        verdict = "needs_priorities"
    elif "insufficient_evidence" in required or covered_weight * 2 < total_weight:
        verdict = "insufficient_evidence"
    elif required & {"mixed_evidence", "reported_concerns"}:
        verdict = "required_priority_concerns"
    elif all(item["status"] == "supportive_evidence" for item in assessed):
        verdict = "supportive_evidence"
    else:
        verdict = "mixed_evidence"
    return {"verdict": verdict, "assessed_priorities": len(assessed), "total_priorities": len(outcomes)}


def discover(reviews, request, dense_search=None):
    start = perf_counter()
    unique_reviews = _unique_reviews(reviews)
    aspects = {item["name"]: item for item in extract_aspects(unique_reviews)}
    review_aspects = {}
    for name, aspect in aspects.items():
        for evidence in aspect["evidence"]:
            review_aspects.setdefault(evidence["review_id"], {})[name] = evidence
    outcomes = _fit(aspects, request.priorities)
    durations = {row["review_id"]: duration_report(row["text"]) for row in reviews}
    priority_weights = {priority.aspect: priority.weight for priority in request.priorities}
    candidates = []
    for row in reviews:
        identity = row["review_id"]
        matched = review_aspects.get(identity, {})
        duration = durations[identity]
        day = _publication(row)
        rating = row["rating"]
        critical = (rating is not None and rating <= 2) or any(
            evidence["polarity"] in {"negative", "mixed"} for name, evidence in matched.items()
            if not priority_weights or name in priority_weights)
        positive = (rating is not None and rating >= 4) or any(
            evidence["polarity"] == "positive" for name, evidence in matched.items()
            if not priority_weights or name in priority_weights)
        words = content_terms(row["text"])
        if (
            (request.verified_only and row.get("verified_purchase") is not True)
            or (request.detailed_only and len(words) < DETAIL_WORDS)
            or (request.long_term_only and (not duration or duration["approximate_days"] < 90))
            or (request.media_only and not row.get("media_types"))
            or (request.opinion == "critical" and not critical)
            or (request.opinion == "positive" and not positive)
            or (request.language and row["language"] != request.language)
            or (request.published_since and (not day or day < request.published_since.isoformat()))
            or (request.aspect and request.aspect not in matched)
        ):
            continue
        candidates.append((row, matched, duration, day, critical, words))

    lexical = bm25(request.query, [entry[5] for entry in candidates])
    highest = max(lexical, default=0) or 1
    semantic = dense_search([entry[0] for entry in candidates], request.query) if request.query and candidates and dense_search else {}
    ranked = []
    for i, (row, matched, duration, day, critical, words) in enumerate(candidates):
        weights = sum(priority_weights.get(name, 0) for name in matched)
        relevance = max(lexical[i] / highest, semantic.get(i, 0.0))
        if request.query and relevance <= 0:
            continue
        if not request.query and priority_weights and not weights and not request.aspect:
            continue
        coverage = weights / max(1, sum(priority_weights.values()))
        details = {"content_words": len(words), "detail_threshold": DETAIL_WORDS, "reported_usage": duration}
        # Detail is a tie-breaker for usefulness, not a manipulation prediction.
        score = (.6 * relevance + .35 * coverage if request.query else .95 * coverage) + .05 * min(len(words) / DETAIL_WORDS, 1)
        quote = relevant_span(row["text"], request.query)
        high_priority = next((name for name in priority_weights if name in matched), None)
        if high_priority and (not request.query or not lexical[i]):
            quote = matched[high_priority]["quotes"][0]
        ranked.append((score, frozenset(words), normalized_text(row["text"]), critical, {
            "review_id": row["review_id"], "quote": quote, "title": row.get("title"), "rating": row["rating"],
            "language": row["language"], "published_date": day, "media_types": row.get("media_types"),
            "verified_purchase": row.get("verified_purchase"), "helpful_votes": row.get("helpful_votes"),
            "risk": row["risk"], "match_aspects": list(matched), "detail": details,
            "critical": critical, "sources": row["sources"],
        }))

    ranked.sort(key=lambda item: (-item[0], item[4]["review_id"]))
    retain = []
    seen_text = set()
    # Bound pairwise near-duplicate comparison for large collections.
    for item in ranked[:600]:
        if item[2] in seen_text or any(
            len(item[1]) >= 8 and _similar(item[1], kept[1]) >= .90 for kept in retain
        ):
            continue
        retain.append(item)
        seen_text.add(item[2])
        if len(retain) >= 524:
            break
    if request.opinion == "any" and request.limit > 1 and not any(item[3] for item in retain[:request.limit]):
        critical = next((index for index, item in enumerate(retain) if item[3]), None)
        if critical is not None:
            retain.insert(request.limit - 1, retain.pop(critical))
    tracked_usage = Counter()
    for row in unique_reviews:
        duration = durations[row["review_id"]]
        if duration:
            days = duration["approximate_days"]
            tracked_usage["under_30_days" if days < 30 else "30_to_89_days" if days < 90 else "90_days_or_more"] += 1
    recurring = []
    for name, aspect in aspects.items():
        adverse = [row for row in aspect["evidence"] if row["polarity"] in {"negative", "mixed"}]
        if len(adverse) >= 2:
            recurring.append({"aspect": name, "scope": aspect["scope"], "reports": len(adverse),
                              "aspect_mentions": aspect["review_count"], "evidence": adverse[:5]})
    long_term = [row for row in unique_reviews if (durations[row["review_id"]] or {}).get("approximate_days", 0) >= 90]
    longitudinal = [entry for entry in extract_aspects(long_term) if entry["review_count"] >= MIN_OPINIONS]
    return {
        "plan": outcomes, "suitability": _fit_overview(outcomes), "status": "insufficient_evidence" if not any(
            entry["status"] != "insufficient_evidence" for entry in outcomes) else "review_evidence_available",
        "total_reviews": len(reviews), "distinct_texts": len(unique_reviews), "eligible_matches": len(ranked),
        "ranked_distinct": len(retain), "reviews": [item[4] for item in retain[request.offset:request.offset + request.limit]],
        "reported_usage": dict(tracked_usage), "recurring_complaints": recurring[:12],
        "long_term_findings": [{**entry, "evidence": entry["evidence"][:3]} for entry in longitudinal[:8]],
        "ranking": "BM25 and optional dense similarity, priority coverage, detail, near-duplicate suppression",
        "dense_used": bool(semantic), "elapsed_ms": round((perf_counter() - start) * 1000, 2),
    }
