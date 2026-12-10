"""Train calibrated review-text baselines on the published Ott hotel corpus."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from time import perf_counter
from zipfile import ZipFile

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline

from eval.controlled import metrics
from eval.public_aspects import E5_REVISION, load_encoder
from src.intelligence.schema import normalized_text


FILE = re.compile(r"([dt])_(.+)_(\d+)\.txt", re.I)


def read_dataset(path):
    rows = []
    with ZipFile(path) as archive:
        for item in sorted(archive.infolist(), key=lambda entry: entry.filename):
            parts = PurePosixPath(item.filename).parts
            match = FILE.fullmatch(parts[-1]) if parts else None
            if not match or len(parts) < 4 or item.file_size > 40000:
                continue
            polarity, source, fold = parts[-4:-1]
            if polarity not in {"positive_polarity", "negative_polarity"} or fold not in {
                "fold1", "fold2", "fold3", "fold4", "fold5"
            }:
                continue
            if source.startswith("deceptive_from_"):
                label = 1
            elif source.startswith("truthful_from_"):
                label = 0
            else:
                raise ValueError("Unrecognized evidence label provenance in archive")
            if (match[1].lower() == "d") != bool(label):
                raise ValueError("Archive path and filename disagree on the label")
            text = archive.read(item).decode("utf-8-sig", errors="strict").strip()
            if not text:
                raise ValueError("An archived review has no text")
            rows.append({"hotel": match[2].lower(), "label": label, "text": text,
                         "fold": int(fold[-1]), "polarity": polarity.split("_")[0]})
    if len(rows) != 1600 or len(set(row["hotel"] for row in rows)) != 20:
        raise ValueError("Expected the complete 1,600-review, 20-hotel release")
    return rows


def split_dataset(rows):
    partitions = [[], [], []]
    used = set()
    overlaps = Counter()
    for row in sorted(rows, key=lambda item: item["fold"]):
        split = 0 if row["fold"] < 4 else row["fold"] - 3
        value = normalized_text(row["text"])
        if value in used:
            overlaps[split] += 1
            continue
        used.add(value)
        partitions[split].append(row)
    groups = [{row["hotel"] for row in part} for part in partitions]
    if any(groups[i] & groups[j] for i in range(3) for j in range(i)):
        raise ValueError("The official folds unexpectedly share hotels")
    return partitions, dict(overlaps)


def calibrated(fit, validation, test):
    return LogisticRegression(random_state=2026).fit(
        np.asarray(fit).reshape(-1, 1), validation
    ).predict_proba(np.asarray(test).reshape(-1, 1))[:, 1]


def ap_interval(labels, probabilities, hotels, seed=2026):
    groups = np.unique(hotels)
    indexes = [np.flatnonzero(hotels == hotel) for hotel in groups]
    random = np.random.default_rng(seed)
    outcomes = []
    for _ in range(1000):
        sample = np.concatenate([indexes[i] for i in random.choice(len(groups), len(groups))])
        if len(np.unique(labels[sample])) == 2:
            outcomes.append(average_precision_score(labels[sample], probabilities[sample]))
    return np.quantile(outcomes, [.025, .975]).tolist()


def run(path, model_path, revision, device):
    started = perf_counter()
    parts, overlaps = split_dataset(read_dataset(path))
    text = [[row["text"] for row in part] for part in parts]
    target = [np.asarray([row["label"] for row in part]) for part in parts]
    hotels = np.asarray([row["hotel"] for row in parts[2]])
    estimates = {"training_prevalence": np.repeat(target[0].mean(), len(target[2]))}
    sparse = make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, sublinear_tf=True),
                           LogisticRegression(C=4.0, max_iter=600, random_state=2026))
    sparse.fit(text[0], target[0])
    estimates["character_ngram"] = calibrated(sparse.decision_function(text[1]), target[1],
                                               sparse.decision_function(text[2]))
    if model_path:
        encoder = load_encoder(model_path, device, max_length=256)
        vectors = [encoder.encode(["passage: " + row for row in part], batch_size=32, convert_to_numpy=True,
                                   normalize_embeddings=True, show_progress_bar=False) for part in text]
        classifier = LogisticRegression(C=4.0, max_iter=400, random_state=2026).fit(vectors[0], target[0])
        estimates["frozen_e5"] = calibrated(classifier.decision_function(vectors[1]), target[1],
                                           classifier.decision_function(vectors[2]))
        estimates["equal_fusion"] = .5 * estimates["character_ngram"] + .5 * estimates["frozen_e5"]
    results = {}
    for system, values in estimates.items():
        results[system] = {**metrics(target[2], values), "ap_hotel_bootstrap_interval_95": ap_interval(
            target[2], values, hotels), "review_polarity": {}}
        for polarity in ("positive", "negative"):
            mask = np.asarray([row["polarity"] == polarity for row in parts[2]])
            results[system]["review_polarity"][polarity] = metrics(target[2][mask], values[mask])
    return {"dataset": "Ott Deceptive Opinion Spam Corpus v1.4", "source_url": "https://myleott.com/op_spam_v1.4.zip",
            "archive_sha256": sha256(path.read_bytes()).hexdigest(),
            "label_provenance": "commissioned deceptive hotel text and platform-collected comparison text",
            "evaluation": "official folds 1-3 train, 4 calibration, 5 test; disjoint hotels and exact texts",
            "split_rows": list(map(len, parts)), "split_hotels": [len({row["hotel"] for row in p}) for p in parts],
            "discarded_exact_texts": overlaps, "encoder_revision": revision if model_path else None,
            "deployment_scope": "offline non-commercial benchmark", "metrics": results,
            "wall_seconds": round(perf_counter() - started, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--model-path", type=Path)
    parser.add_argument("--model-revision", default=E5_REVISION)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--output", type=Path, default=Path("data/experiments/ott/report.json"))
    args = parser.parse_args()
    result = run(args.archive, args.model_path, args.model_revision, args.device)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for name, score in result["metrics"].items():
        print(f"{name}: AP={score['pr_auc_ap']:.4f}, macro-F1={score['macro_f1']:.4f}, Brier={score['brier']:.4f}")
    print(f"Report written to {args.output}")


if __name__ == "__main__":
    main()
