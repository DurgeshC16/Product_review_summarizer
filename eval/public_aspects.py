"""Benchmark aspect-term extraction and polarity on MAMS pilot data."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import chain
import json
from pathlib import Path
import re
from time import perf_counter
from xml.etree import ElementTree

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import make_pipeline

from src.intelligence.aspects import PATTERNS, sentiment
from src.intelligence.schema import normalized_text

TOKEN = re.compile(r"\w+(?:['’]\w+)*|[^\w\s]")
LABELS = ["negative", "neutral", "positive"]
REVISION = "cddcdb0f423b3fdb2c76b70744737abed3a00d17"
E5_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"


def load_splits(root):
    earlier = set()
    parts, manifest = {}, {}
    for split in ("train", "val", "test"):
        blob = (root / f"{split}.xml").read_bytes()
        tree = ElementTree.fromstring(blob)
        examples, seen = [], set()
        discarded = Counter()
        for sentence in tree.iter("sentence"):
            text = sentence.findtext("text")
            if not text:
                discarded["missing_text"] += 1
                continue
            key = normalized_text(text)
            if key in earlier or key in seen:
                discarded["normalized_sentence_overlap"] += 1
                continue
            spans = {}
            for aspect in sentence.findall("./aspectTerms/aspectTerm"):
                start, end = int(aspect.attrib["from"]), int(aspect.attrib["to"])
                polarity = aspect.attrib["polarity"]
                if not 0 <= start < end <= len(text) or text[start:end] != aspect.attrib["term"]:
                    discarded["invalid_span"] += 1
                    continue
                if polarity not in LABELS:
                    discarded["unknown_polarity"] += 1
                    continue
                spans[(start, end)] = polarity
            if spans:
                examples.append((text, spans))
                seen.add(key)
            else:
                discarded["no_valid_aspects"] += 1
        earlier.update(seen)
        parts[split] = examples
        manifest[split] = {"sha256": sha256(blob).hexdigest(), "sentences": len(examples),
                           "annotations": sum(len(spans) for _, spans in examples), "discarded": dict(discarded)}
    return parts, manifest


def token_features(text):
    matches = list(TOKEN.finditer(text))
    words = [match.group() for match in matches]
    features = []
    for i, word in enumerate(words):
        lower = word.casefold()
        item = {"word": lower, "prefix": lower[:3], "suffix": lower[-3:], "length": min(len(word), 18),
                "punctuation": not word[0].isalnum(), "titlecase": word.istitle(), "digit": word.isdigit()}
        for offset in (-2, -1, 1, 2):
            j = i + offset
            item[f"context_{offset}"] = words[j].casefold() if 0 <= j < len(words) else "<edge>"
        features.append(item)
    return matches, features


def extraction_train(examples):
    samples, labels = [], []
    for text, spans in examples:
        tokens, features = token_features(text)
        for token, item in zip(tokens, features):
            covering = next((start for start, end in spans if start <= token.start() < token.end() <= end), None)
            labels.append("O" if covering is None else "B" if covering == token.start() else "I")
            samples.append(item)
    classifier = LogisticRegression(max_iter=300, solver="liblinear", class_weight="balanced", random_state=2026)
    return make_pipeline(DictVectorizer(), OneVsRestClassifier(classifier)).fit(samples, labels)


def decode_spans(tokens, labels):
    spans = []
    active = None
    for token, label in zip(tokens, labels):
        if label != "I" and active:
            spans.append(active)
            active = None
        if label == "B":
            active = token.span()
        elif label == "I":
            active = (active[0] if active else token.start(), token.end())
    if active:
        spans.append(active)
    return spans


def span_scores(expected, predicted):
    true = false_positive = false_negative = 0
    for gold, found in zip(expected, predicted):
        true += len(gold & found)
        false_positive += len(found - gold)
        false_negative += len(gold - found)
    precision = true / (true + false_positive) if true + false_positive else 0
    recall = true / (true + false_negative) if true + false_negative else 0
    return {"precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
            "tp": true, "fp": false_positive, "fn": false_negative}


def sentiment_pairs(examples, spans=None):
    indexed = ((text, location) for index, (text, observed) in enumerate(examples)
               for location in (observed if spans is None else spans[index]))
    return [(f"passage: Aspect {text[start:end]}. Review: {text}", text, start, end)
            for text, (start, end) in indexed]


def polarity_scores(gold, predictions):
    return {"macro_f1": float(f1_score(gold, predictions, labels=LABELS, average="macro", zero_division=0)),
            "accuracy": float(np.mean(np.asarray(gold) == predictions)),
            "confusion_matrix": confusion_matrix(gold, predictions, labels=LABELS).tolist()}


def load_encoder(path, device, max_length=192):
    from sentence_transformers import SentenceTransformer
    encoder = SentenceTransformer(str(path), local_files_only=True, trust_remote_code=False, device=device,
                                  model_kwargs={"use_safetensors": True})
    encoder.max_seq_length = max_length
    return encoder


def run(root, model_path, device, batch_size=32, encoder_revision=E5_REVISION):
    started = perf_counter()
    data, manifest = load_splits(root)
    model = extraction_train(data["train"])
    expected = [set(spans) for _, spans in data["test"]]
    rule_spans = [{match.span() for _, pattern in PATTERNS.values() for match in pattern.finditer(text)}
                  for text, _ in data["test"]]
    predicted = []
    for text, _ in data["test"]:
        tokens, features = token_features(text)
        predicted.append(decode_spans(tokens, model.predict(features)))
    result = {"source_revision": REVISION, "splits": manifest, "task": "MAMS ATSA (English restaurant domain)",
              "extraction": {"platform_lexicon": span_scores(expected, rule_spans),
                             "supervised_token_model": span_scores(expected, [set(row) for row in predicted])}}
    targets = list(chain.from_iterable(spans.values() for _, spans in data["test"]))
    test = sentiment_pairs(data["test"])
    lexical = np.asarray([sentiment(text, start, end) for _, text, start, end in test])
    # The benchmark has 3 classes. Treat the rules' mixed output as neutral for this comparison.
    lexical = np.where(lexical == "mixed", "neutral", lexical)
    result["gold_span_polarity"] = {"platform_rules": polarity_scores(targets, lexical)}
    if model_path:
        encoder = load_encoder(model_path, device)

        def vectors(rows):
            return encoder.encode([prompt for prompt, *_ in rows], batch_size=batch_size,
                                  convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False)

        train_labels = list(chain.from_iterable(spans.values() for _, spans in data["train"]))
        classifier = LogisticRegression(max_iter=250, random_state=2026).fit(vectors(sentiment_pairs(data["train"])),
                                                                           train_labels)
        result["encoder_revision"] = encoder_revision
        result["gold_span_polarity"]["frozen_e5"] = polarity_scores(targets, classifier.predict(vectors(test)))
        candidates = sentiment_pairs(data["test"], predicted)
        found = classifier.predict(vectors(candidates)) if candidates else []
        tagged = iter(zip(chain.from_iterable(predicted), found))
        exact = [{(start, end, tag) for (start, end), tag in (next(tagged) for _ in spans)}
                 for spans in predicted]
        truth = [{(start, end, tag) for (start, end), tag in spans.items()} for _, spans in data["test"]]
        result["end_to_end_span_and_polarity"] = span_scores(truth, exact)
    result["wall_seconds"] = round(perf_counter() - started, 3)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/research/mams"))
    parser.add_argument("--output", type=Path, default=Path("data/experiments/mams/report.json"))
    parser.add_argument("--model-path", type=Path)
    parser.add_argument("--model-revision", default=E5_REVISION)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()
    result = run(args.input, args.model_path, args.device, args.batch_size, args.model_revision)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
