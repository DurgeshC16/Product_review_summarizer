"""Offline comparison of bilingual claim matching; never used for review suppression."""
import argparse
import json
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from src.intelligence.schema import normalized_text

# Each group supplies an anchor, an equivalent statement, a contradicting statement and a related statement.
# This is intentionally authored diagnostic data. It contains no marketplace text.
GROUPS = [
    ("headphones", "validation", "en", "hi", "The headphones blocked the fan noise while I studied.",
     "पढ़ाई करते समय हेडफोन ने पंखे का शोर रोक दिया।",
     "पढ़ाई करते समय हेडफोन पंखे का शोर नहीं रोक सके।",
     "हेडफोन में संगीत की आवाज़ साफ़ थी।"),
    ("phone-battery", "validation", "en", "mr", "The phone battery lasted 8 hours while streaming.",
     "स्ट्रीमिंग करताना फोनची बॅटरी ८ तास टिकली.",
     "स्ट्रीमिंग करताना फोनची बॅटरी फक्त ३ तास टिकली.",
     "फोन पूर्ण चार्ज होण्यासाठी थोडा वेळ लागला."),
    ("induction", "validation", "hi", "en", "इंडक्शन पर पानी जल्दी उबल गया और बर्तन गरम हो गया।",
     "Water boiled quickly on the induction cooker and the pot was hot.",
     "The water did not boil quickly on the induction cooker.",
     "The induction cooker was straightforward to clean."),
    ("shoe", "validation", "en", "hi", "The left shoe rubbed my heel after a walk.",
     "टहलने के बाद बाएँ जूते से मेरी एड़ी छिल गई।",
     "टहलने के बाद बाएँ जूते ने मेरी एड़ी को बिल्कुल नहीं रगड़ा।",
     "जूते का फीता खराब था।"),
    ("laptop", "test", "en", "hi", "During gaming the laptop ran very hot near the keyboard.",
     "गेम खेलते समय लैपटॉप कीबोर्ड के पास बहुत गरम हो गया।",
     "गेम खेलते समय लैपटॉप कीबोर्ड के पास ठंडा रहा।",
     "गेम खेलते समय लैपटॉप का पंखा बहुत धीमा था।"),
    ("vacuum", "test", "en", "mr", "The vacuum lifted dog hair from the sofa on the lowest setting.",
     "सर्वात कमी सेटिंगवर व्हॅक्यूमने सोफ्यावरचे कुत्र्याचे केस उचलले.",
     "सर्वात कमी सेटिंगवर व्हॅक्यूम सोफ्यावरचे कुत्र्याचे केस उचलू शकला नाही.",
     "व्हॅक्यूमची धूळपेटी साफ करायला सोपी होती."),
    ("monitor", "test", "hi", "en", "मॉनिटर में 3 मृत पिक्सेल थे, सब बाईं ओर।",
     "The monitor had 3 dead pixels, all on the left side.",
     "The monitor had 5 dead pixels on the left side.",
     "The monitor showed noticeable glare on the left side."),
    ("washing-machine", "test", "mr", "en", "वॉशिंग मशीन २ महिन्यांनंतर फिरणे बंद झाले.",
     "The washing machine stopped spinning after 2 months.",
     "The washing machine stopped spinning after 6 months.",
     "The washing machine made a loud sound when spinning."),
    ("camera", "test", "en", "hi", "At night the camera made faces look blurry.",
     "रात में कैमरे से चेहरों की तस्वीरें धुंधली आईं।",
     "रात में कैमरे से चेहरों की तस्वीरें बिल्कुल साफ़ आईं।",
     "रात में कैमरे की फ्लैश बहुत तेज़ थी।"),
    ("keyboard", "test", "en", "mr", "I used the keyboard for 12 months before the space bar failed.",
     "स्पेस बार खराब होण्यापूर्वी मी कीबोर्ड १ वर्ष वापरला.",
     "स्पेस बार खराब होण्यापूर्वी मी कीबोर्ड २ महिने वापरला.",
     "कीबोर्डवर स्पेस बार आधीपासून जरा जड होता."),
]


@dataclass(frozen=True)
class Pair:
    group: str
    split: str
    left_language: str
    right_language: str
    left: str
    right: str
    label: int
    case: str


def input_pairs(path: Path | None):
    if path:
        with path.open(encoding="utf-8-sig") as source:
            return [Pair(**json.loads(line)) for line in source if line.strip()]
    return [Pair(group, split, left_lang, right_lang, anchor, candidate, int(kind == "equivalent"), kind)
            for group, split, left_lang, right_lang, anchor, positive, conflict, related in GROUPS
            for candidate, kind in zip((positive, conflict, related), ("equivalent", "contradiction", "related"))]


def validate(pairs):
    seen = {}
    for pair in pairs:
        if pair.split not in {"validation", "test"} or type(pair.label) is not int or pair.label not in {0, 1}:
            raise ValueError("Use validation/test splits and binary integer labels")
        if not all((pair.left.strip(), pair.right.strip(), pair.group.strip(), pair.left_language, pair.right_language)):
            raise ValueError("Pair content, group and language tags are required")
        if pair.left_language == pair.right_language:
            raise ValueError("The two language tags must be different")
        for identity in (("group", pair.group), ("text", normalized_text(pair.left)), ("text", normalized_text(pair.right))):
            if seen.setdefault(identity, pair.split) != pair.split:
                raise ValueError("A product group or text overlaps validation and test")
    for split in ("validation", "test"):
        if {pair.label for pair in pairs if pair.split == split} != {0, 1}:
            raise ValueError("Every split requires both positive and negative labels")


def trigrams(text):
    text = normalized_text(text)
    return {text[i:i+3] for i in range(len(text) - 2)}


def number_sets_match(pair):
    def numbers(text):
        digits = "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char
                         for char in unicodedata.normalize("NFKC", text))
        return set(re.findall(r"[0-9]+(?:[.,][0-9]+)?", digits))
    left, right = numbers(pair.left), numbers(pair.right)
    return not (left and right and left != right)


def measures(items, threshold):
    counts = Counter((pair.label, int(score is not None and score >= threshold)) for pair, score in items)
    tp, fp, fn, tn = counts[(1, 1)], counts[(0, 1)], counts[(1, 0)], counts[(0, 0)]
    return {"precision": tp / max(1, tp + fp), "recall": tp / max(1, tp + fn),
            "f1": 2 * tp / max(1, 2 * tp + fp + fn),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "abstentions": sum(score is None for _, score in items)}


def assess(pairs, scores):
    validation = [(pair, score) for pair, score in zip(pairs, scores) if pair.split == "validation"]
    test = [(pair, score) for pair, score in zip(pairs, scores) if pair.split == "test"]
    candidates = {score for _, score in validation if score is not None} | {1.01}

    def selection(threshold):
        metrics = measures(validation, threshold)
        return metrics["f1"], metrics["precision"], threshold

    threshold = max(candidates, key=selection)
    language_pairs = {}
    for pair, score in test:
        key = "+".join(sorted((pair.left_language, pair.right_language)))
        language_pairs.setdefault(key, []).append((pair, score))
    results = {"validation_threshold": threshold, "validation": measures(validation, threshold),
               "test": measures(test, threshold),
               "test_by_language_pair": {key: {"pairs": len(items), **measures(items, threshold)}
                                         for key, items in sorted(language_pairs.items())},
               "test_contradiction_flags": sum(pair.case == "contradiction" and score is not None and score >= threshold
                                               for pair, score in test)}
    return results


def run(pairs, model_path, revision):
    from sentence_transformers import SentenceTransformer

    validate(pairs)
    unique = list(dict.fromkeys(text for pair in pairs for text in (pair.left, pair.right)))
    start = perf_counter()
    encoder = SentenceTransformer(str(model_path.resolve()), local_files_only=True, trust_remote_code=False,
                                  model_kwargs={"use_safetensors": True}, device="cpu")
    vectors = encoder.encode(["query: " + text for text in unique], batch_size=32, normalize_embeddings=True,
                             convert_to_numpy=True, show_progress_bar=False)
    elapsed = perf_counter() - start
    by_text = dict(zip(unique, vectors))
    scores = [float(by_text[pair.left] @ by_text[pair.right]) for pair in pairs]
    lexical = []
    for pair in pairs:
        left, right = trigrams(pair.left), trigrams(pair.right)
        lexical.append(len(left & right) / max(1, len(left | right)))
    counts = Counter(pair.split for pair in pairs)
    weights_hash = sha256()
    with (model_path / "model.safetensors").open("rb") as weights:
        for chunk in iter(lambda: weights.read(1024 * 1024), b""):
            weights_hash.update(chunk)
    return {"model": "multilingual-e5-small", "revision": revision, "pair_counts": dict(counts),
            "weights_sha256": weights_hash.hexdigest(),
            "scope": "claim equivalence, no identity or credibility annotations",
            "pair_input_sha256": sha256(json.dumps([asdict(pair) for pair in pairs], ensure_ascii=False).encode()).hexdigest(),
            "cpu_model_load_and_encode_seconds": round(elapsed, 3),
            "character_trigram": assess(pairs, lexical),
            "e5_cosine": assess(pairs, scores),
            "e5_cosine_with_number_guard": assess(pairs, [score if number_sets_match(pair) else None
                                                        for pair, score in zip(pairs, scores)])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--pairs", type=Path, help="An approved JSONL with the Pair fields")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not (args.model_path / "model.safetensors").is_file():
        parser.error("Supply a trusted local model snapshot containing model.safetensors")
    results = run(input_pairs(args.pairs), args.model_path, args.revision)
    results["label_source"] = "operator-provided JSONL" if args.pairs else "authored bilingual diagnostic"
    serialized = json.dumps(results, indent=2) + "\n"
    if args.output:
        args.output.write_text(serialized, encoding="utf-8")
    print(serialized, end="")


if __name__ == "__main__":
    main()
