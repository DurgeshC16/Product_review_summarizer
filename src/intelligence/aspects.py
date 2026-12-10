"""Extractive, rule-based aspect baseline with auditable sentence evidence."""
import re
from collections import defaultdict

ASPECTS = {
    "Battery life": ("product", "battery|charging|charge|बैटरी|चार्ज|बॅटरी"),
    "Performance": ("product", "performance|speed|lag|latency|प्रदर्शन|स्पीड|वेग"),
    "Build quality": ("product", "build quality|materials|plastic|finish|निर्माण|मटेरियल|बांधणी"),
    "Durability": ("product", "durability|durable|stopped working|broke|broken|cracked|टिकाऊ|टिकाऊपणा|तुटले"),
    "Noise isolation": ("product", "noise cancellation|noise cancelling|noise isolation|noisy|anc|शोर|गोंगाट"),
    "Camera": ("product", "camera|photos|photography|कैमरा|कॅमेरा"),
    "Heating": ("product", "heating|overheats?|overheating|temperature|heats up|गर्म|तापते"),
    "Cooking": ("product", "cooking|induction|cooktop|cooks|स्वयंपाक|खाना पकाना"),
    "Gaming": ("product", "gaming|games|fps|गेमिंग"),
    "Development": ("product", "ai/ml|machine learning|coding|development|cuda|programming|कोडिंग"),
    "Price": ("product", "price|value for money|overpriced|cost|कीमत|दाम|किंमत|महाग"),
    "Comfort": ("product", "comfort|comfortable|uncomfortable|fit|आराम|आरामदायक"),
    "Sound": ("product", "sound|audio|bass|microphone|आवाज़|आवाज|ध्वनी"),
    "Packaging": ("fulfillment", "packaging|package|पैकिंग|पॅकिंग"),
    "Delivery": ("fulfillment", "delivery|shipping|डिलिवरी|डिलिव्हरी"),
    "Seller": ("seller", "seller|vendor|विक्रेता|दुकानदार"),
    "Customer service": ("seller", "support|customer service|refund|replacement|सेवा|परतावा"),
    "Platform": ("platform", "checkout|platform|website|वेबसाइट|संकेतस्थळ"),
}
PATTERNS = {name: (scope, re.compile(r"(?<!\w)(?:" + terms + r")(?!\w)", re.I))
            for name, (scope, terms) in ASPECTS.items()}
POSITIVE = set("good great excellent amazing sturdy reliable fast comfortable affordable helpful clear works "
               "अच्छा अच्छी बढ़िया शानदार तेज अच्छा अच्छी छान चांगला चांगली उत्तम वेगवान अच्छा".split())
NEGATIVE = set("bad poor terrible cheap flimsy slow broken broke cracked uncomfortable overpriced faulty weak "
               "overheats overheating failed failure degraded unreliable "
               "stopped खराब धीमा महंगा महाग वाईट निकृष्ट तुटले उशीर".split())
NEGATION = set("not no never नहीं नही नको नाही".split())
WORD = re.compile(r"[^\W_][\w\u0900-\u097f]*", re.UNICODE)
CLAUSES = re.compile(r"\s*(?:[,;]|\b(?:but|however|although)\b|लेकिन|मगर|पण)\s*", re.I)


def tokens(text: str) -> list[str]:
    return [match.group().casefold() for match in WORD.finditer(text)]


def sentiment(clause: str, start: int, end: int) -> str:
    matches = list(WORD.finditer(clause))
    mention = [i for i, m in enumerate(matches) if m.start() < end and m.end() > start]
    if not mention:
        return "neutral"
    words = [m.group().casefold() for m in matches]
    hits = set()
    for i in range(max(0, mention[0] - 4), min(len(words), mention[-1] + 5)):
        word = words[i]
        sign = 1 if word in POSITIVE else -1 if word in NEGATIVE else 0
        if sign:
            before = words[max(0, i - 2):i]
            after = words[i + 1:i + 3]
            if NEGATION.intersection(before) or {"नहीं", "नही", "नाही"}.intersection(after):
                sign *= -1
            hits.add(sign)
    return "mixed" if len(hits) > 1 else "positive" if 1 in hits else "negative" if -1 in hits else "neutral"


def extract_aspects(reviews: list[dict], names: set[str] | None = None) -> list[dict]:
    evidence = defaultdict(dict)
    patterns = [(name, pattern) for name, (_, pattern) in PATTERNS.items() if names is None or name in names]
    for review in reviews:
        for sentence in re.split(r"(?<=[.!?।])\s+|\n+", review["text"]):
            for clause in CLAUSES.split(sentence):
                clause = clause.strip()
                if not clause:
                    continue
                for name, pattern in patterns:
                    match = pattern.search(clause)
                    if match:
                        polarity = sentiment(clause, *match.span())
                        evidence[name].setdefault(review["review_id"], []).append((polarity, clause))
    result = []
    for name, mentions in evidence.items():
        counts = dict.fromkeys(("positive", "negative", "neutral", "mixed"), 0)
        items = []
        for review_id, observations in mentions.items():
            labels = {label for label, _ in observations}
            polarity = ("mixed" if "mixed" in labels or {"positive", "negative"} <= labels
                        else "positive" if "positive" in labels else "negative" if "negative" in labels else "neutral")
            counts[polarity] += 1
            items.append({"review_id": review_id, "polarity": polarity,
                          "quotes": list(dict.fromkeys(quote[:450] for label, quote in observations
                                                      if label == polarity or polarity == "mixed"))[:3]})
        result.append({"name": name, "scope": PATTERNS[name][0], "counts": counts, "review_count": len(items),
                       "sentiment_score": round((counts["positive"] - counts["negative"]) / len(items), 4),
                       "contradictory": counts["positive"] > 0 and counts["negative"] > 0,
                       "evidence": items})
    return sorted(result, key=lambda aspect: (-aspect["review_count"], aspect["name"]))
