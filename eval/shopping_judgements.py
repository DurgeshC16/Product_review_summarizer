"""Prepare blinded shopping relevance packets and check two independently filled copies."""
import argparse
import json
import random
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from src.intelligence.retrieval import bm25, content_terms
from src.intelligence.schema import PRODUCT_KEY, digest, normalized_text

DIMENSIONS = ("relevance", "informativeness")


@dataclass(frozen=True)
class Scenario:
    case_id: str
    product_key: str
    intent: str
    question: str
    split: str


def read_lines(path):
    with path.open(encoding="utf-8-sig") as source:
        return [json.loads(line) for line in source if line.strip()]


def write_lines(path, rows):
    with path.open("x", encoding="utf-8") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")


def check_scenarios(scenarios):
    splits = {}
    ids = set()
    for item in scenarios:
        if (not item.case_id or item.case_id in ids or not re.fullmatch(PRODUCT_KEY, item.product_key)
                or not item.intent.strip() or not item.question.strip() or item.split not in {"validation", "test"}):
            raise ValueError("Invalid or repeated shopping case")
        ids.add(item.case_id)
        if splits.setdefault(item.product_key, item.split) != item.split:
            raise ValueError("A product appears in both held-out splits")
    if set(splits.values()) != {"validation", "test"}:
        raise ValueError("Provide cases in both validation and test")


def candidate_rows(database, scenarios, pool_size, seed):
    uri = database.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    text_splits = {}
    try:
        for case in scenarios:
            stored = connection.execute("SELECT data FROM reviews WHERE product_key = ? ORDER BY id", (case.product_key,))
            unique = {}
            for (data,) in stored:
                row = json.loads(data)
                identity = normalized_text(row["text"])
                if identity:
                    unique.setdefault(identity, row)
            rows = list(unique.values())
            if not rows:
                raise ValueError("No reviews for case " + case.case_id)
            for identity in unique:
                if text_splits.setdefault(identity, case.split) != case.split:
                    raise ValueError("Normalized review text overlaps validation and test")
            scores = bm25(case.question, [content_terms(row["text"]) for row in rows])
            top = sorted(range(len(rows)), key=lambda index: (-scores[index], rows[index]["review_id"]))
            targeted = [index for index in top if scores[index] > 0][:pool_size // 2]
            remaining = sorted(set(range(len(rows))) - set(targeted))
            random.Random(f"{seed}/{case.case_id}").shuffle(remaining)
            for index in targeted + remaining[:pool_size - len(targeted)]:
                row = rows[index]
                candidate = digest("shop-judgment-v1", case.case_id, row["review_id"])
                yield {
                    "candidate_id": candidate, "case_id": case.case_id, "product_key": case.product_key,
                    "split": case.split, "review_id": row["review_id"], "review_text": row["text"],
                    "intent": case.intent, "question": case.question,
                }
    finally:
        connection.close()


def prepare(database, scenario_path, output, pool_size, seed):
    cases = [Scenario(**row) for row in read_lines(scenario_path)]
    check_scenarios(cases)
    selected = list(candidate_rows(database, cases, pool_size, seed))
    public_to_raters = ("case_id", "candidate_id", "intent", "question", "review_text")
    manifest_fields = ("candidate_id", "case_id", "product_key", "split", "review_id")
    output.mkdir(parents=True, exist_ok=False)
    write_lines(output / "private-manifest.jsonl", [{field: row[field] for field in manifest_fields} for row in selected])
    for rater in ("a", "b"):
        rows = [{**{field: row[field] for field in public_to_raters}, **dict.fromkeys(DIMENSIONS)} for row in selected]
        random.Random(f"{seed}/{rater}").shuffle(rows)
        write_lines(output / f"rater-{rater}.jsonl", rows)
    return {"cases": len(cases), "tasks_per_rater": len(selected), "independent_labels_collected": 0}


def read_labels(rows, expected):
    indexed = {}
    for row in rows:
        identity = row.get("candidate_id")
        if identity not in expected or identity in indexed:
            raise ValueError("Unknown or repeated candidate in rater file")
        if not all(type(row.get(field)) is int and 0 <= row[field] <= 3 for field in DIMENSIONS):
            raise ValueError("Complete each judgement using integers 0 through 3")
        indexed[identity] = {field: row[field] for field in DIMENSIONS}
    if indexed.keys() != expected:
        raise ValueError("Rater file is missing candidates")
    return indexed


def check(manifest_path, rater_a, rater_b, adjudicated=None):
    manifest = {row["candidate_id"]: row for row in read_lines(manifest_path)}
    if not manifest:
        raise ValueError("Manifest is empty")
    expected = set(manifest)
    a = read_labels(read_lines(rater_a), expected)
    b = read_labels(read_lines(rater_b), expected)
    disagreements = {key for key in expected if a[key] != b[key]}
    resolutions = read_labels(read_lines(adjudicated), disagreements) if adjudicated else {}
    report = {
        "candidates": len(expected),
        "exact_agreement": {field: sum(a[key][field] == b[key][field] for key in expected) / len(expected)
                            for field in DIMENSIONS},
        "candidates_needing_adjudication": sorted(disagreements - resolutions.keys()),
    }
    resolved = [{**manifest[key], **resolutions.get(key, a[key])}
                for key in sorted(expected) if key not in disagreements or key in resolutions]
    return report, resolved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    packet = commands.add_parser("prepare")
    packet.add_argument("--database", type=Path, required=True)
    packet.add_argument("--scenarios", type=Path, required=True)
    packet.add_argument("--output", type=Path, required=True)
    packet.add_argument("--pool-size", type=int, choices=range(4, 33), default=12)
    packet.add_argument("--seed", type=int, default=2026)
    verify = commands.add_parser("check")
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument("--rater-a", type=Path, required=True)
    verify.add_argument("--rater-b", type=Path, required=True)
    verify.add_argument("--adjudicated", type=Path)
    verify.add_argument("--resolved-output", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        report = prepare(args.database, args.scenarios, args.output, args.pool_size, args.seed)
    else:
        report, resolved = check(args.manifest, args.rater_a, args.rater_b, args.adjudicated)
        if args.resolved_output and report["candidates_needing_adjudication"]:
            parser.error("Adjudicate every disagreement before exporting a labelled set")
        if args.resolved_output:
            write_lines(args.resolved_output, resolved)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
