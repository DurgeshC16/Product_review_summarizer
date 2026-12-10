"""Evaluate a local transformer on labelled review or aspect-sentiment records."""
import argparse
import json
import random
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from .controlled import assert_disjoint, metrics, synthetic_rows

ASPECT_LABELS = {"negative": 0, "neutral": 1, "positive": 2, "mixed": 3}
OBSERVED_LABELS = {"reviewed_adjudication", "platform_filter_proxy", "published_benchmark"}


def load_input(path, task):
    records = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            try:
                row = json.loads(line)
                for key in ("review_id", "product", "cohort", "text"):
                    if not isinstance(row[key], str) or not row[key].strip():
                        raise ValueError(f"{key} is required")
                row.setdefault("reviewer_id", None)
                if row["label_provenance"] not in OBSERVED_LABELS:
                    raise ValueError("Explicit supervised label provenance is required")
                if task == "risk":
                    if type(row["label"]) is not int or row["label"] not in (0, 1):
                        raise ValueError("Use binary manipulation labels")
                else:
                    row["label"] = ASPECT_LABELS[row["label"]]
                    if not isinstance(row["aspect"], str) or not row["aspect"].strip():
                        raise ValueError("Aspect classification requires the annotated aspect")
                records.append(row)
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError(f"Invalid labelled record on line {number}") from error
    return records


def split(rows, seed, max_per_split):
    cohorts = sorted({row["cohort"] for row in rows})
    if len(cohorts) < 6:
        raise ValueError("At least six disjoint cohorts are required")
    rng = random.Random(seed)
    rng.shuffle(cohorts)
    n = len(cohorts)
    cut, mid = int(.6 * n), int(.8 * n)
    split_sets = [set(group) for group in (cohorts[:cut], cohorts[cut:mid], cohorts[mid:])]
    parts = [[row for row in rows if row["cohort"] in group] for group in split_sets]
    assert_disjoint(parts)
    if max_per_split:
        parts = [rng.sample(part, min(len(part), max_per_split)) for part in parts]
    expected = {row["label"] for row in rows}
    if len(expected) < 2 or any({row["label"] for row in part} != expected for part in parts):
        raise ValueError("Every split must contain all observed labels")
    return parts


def train(args):
    started = perf_counter()
    torch.manual_seed(args.seed)
    torch.set_num_threads(args.threads)
    data = synthetic_rows(args.seed) if args.simulate else load_input(args.input, args.task)
    parts = split(data, args.seed, args.max_per_split)
    classification = args.task == "aspect-sentiment"
    labels = len(ASPECT_LABELS) if classification else 2
    tokenizer = AutoTokenizer.from_pretrained(args.checkpoint, local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.checkpoint, num_labels=labels, local_files_only=True, trust_remote_code=False, use_safetensors=True)
    if not args.finetune:
        model.base_model.requires_grad_(False)
    device = torch.device(args.device)
    model.to(device)

    def collate(batch):
        text = [row["text"] for row in batch]
        aspect = [row["aspect"] for row in batch] if classification else None
        encoded = tokenizer(text, text_pair=aspect, padding=True, truncation=True,
                            max_length=args.max_tokens, return_tensors="pt").to(device)
        target = torch.tensor([row["label"] for row in batch], dtype=torch.long, device=device)
        return encoded, target

    loaders = [DataLoader(rows, batch_size=args.batch_size, shuffle=index == 0, collate_fn=collate)
               for index, rows in enumerate(parts)]
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=args.learning_rate)
    for _ in range(args.epochs):
        model.train()
        if not args.finetune:
            model.base_model.eval()
        for text, target in loaders[0]:
            optimizer.zero_grad()
            output = model(**text, labels=target)
            output.loss.backward()
            optimizer.step()

    def infer(loader):
        predictions = []
        targets = []
        model.eval()
        with torch.no_grad():
            for text, target in loader:
                predictions.append(model(**text).logits.cpu().numpy())
                targets.extend(target.cpu().tolist())
        return np.vstack(predictions), np.asarray(targets)

    val_logits, val_labels = infer(loaders[1])
    test_logits, test_labels = infer(loaders[2])
    calibrator = LogisticRegression(random_state=args.seed, max_iter=300).fit(val_logits, val_labels)
    probabilities = calibrator.predict_proba(test_logits)
    if classification:
        predicted = calibrator.classes_[probabilities.argmax(axis=1)]
        results = {"macro_f1": float(f1_score(test_labels, predicted, average="macro")),
                   "confusion_matrix": confusion_matrix(test_labels, predicted).tolist()}
    else:
        results = metrics(test_labels, probabilities[:, 1])
    args.output.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(args.output / "checkpoint", safe_serialization=True)
    tokenizer.save_pretrained(args.output / "checkpoint")
    report = {"task": args.task, "seed": args.seed, "checkpoint_revision": args.revision,
              "architecture": model.config.model_type, "fine_tune": args.finetune, "epochs": args.epochs,
              "split_sizes": [len(part) for part in parts],
              "label_provenance": dict(Counter(row["label_provenance"] for row in data)),
              "validation_calibration": {"classes": calibrator.classes_.tolist(),
                                         "coef": calibrator.coef_.tolist(), "intercept": calibrator.intercept_.tolist()},
              "metrics": results, "wall_seconds": round(perf_counter() - started, 3)}
    (args.output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--input", type=Path)
    sources.add_argument("--simulate", action="store_true")
    parser.add_argument("--task", choices=("risk", "aspect-sentiment"), default="risk")
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, default=Path("data/experiments/transformer"))
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--max-per-split", type=int, default=0)
    parser.add_argument("--max-tokens", type=int, default=160)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=.002)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--finetune", action="store_true")
    args = parser.parse_args()
    if args.simulate and args.task != "risk":
        parser.error("Controlled fixtures provide manipulation labels")
    if min(args.threads, args.epochs, args.max_tokens, args.batch_size) <= 0 or args.max_per_split < 0:
        parser.error("Use positive work limits")
    print(json.dumps(train(args), indent=2))


if __name__ == "__main__":
    main()
