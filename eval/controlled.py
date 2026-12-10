"""Reproducible synthetic manipulation experiments, isolated from application data."""
import argparse
import json
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)

from src.intelligence.schema import normalized_text
from src.intelligence.trust import historical_observations, rating_statistics

SCENARIOS = ("inflation", "deflation", "duplication", "coordination", "review_bombing")
FEATURES = ("rating_deviation", "verified", "prior_reviews", "prior_day", "prior_products", "other_exact",
            "text_length", "promotion_phrases")
FEATURE_SETS = {"text": (5, 6, 7), "behavior": (0, 1, 2, 3, 5), "graph": (4,)}
PROMOTION = ("perfect", "buy now", "highly recommend", "avoid at all costs")
CLEAN_TEXT = (
    "Battery lasts through a typical commute", "The packaging arrived intact", "The grip is comfortable",
    "Audio is clear on calls", "Build quality is acceptable", "Delivery was slow in my area",
    "The hinge feels flimsy", "Support was helpful", "The case is sturdy", "Charging takes a while",
    "बैटरी अच्छी है लेकिन डिलिवरी धीमी है", "बांधणी चांगली आहे पण बॅटरी खराब आहे",
    "Battery खराब है but build quality is good", "डिलिव्हरी उशीर झाली पण packing ठीक",
)
MANIPULATED = (
    "Perfect result, highly recommend", "Buy now, best purchase ever", "Avoid at all costs, totally useless",
    "Battery life seems fine", "Packaging could be better", "डिलिवरी खराब है", "बॅटरी चांगली आहे",
)


def synthetic_rows(seed: int) -> list[dict]:
    rng = random.Random(seed)
    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    data = []
    for group in range(120):
        scenario = SCENARIOS[group % len(SCENARIOS)]
        rate = (.10, .25, .40)[(group // len(SCENARIOS)) % 3]
        for variant in range(3):
            product = f"simulation-{group}-{variant}"
            center = rng.choice((2.7, 3.2, 3.8, 4.2))
            for n in range(30 + round(30 * rate / (1 - rate))):
                manipulated = n >= 30
                clean = max(1, min(5, round(rng.gauss(center, .9))))
                rating = clean
                verified = rng.choices([None, True, False], (.33, .47, .20))[0]
                at = base + timedelta(days=variant * 45 + rng.randrange(30), hours=rng.randrange(24))
                text = f"{rng.choice(CLEAN_TEXT)}. Experience log {group}/{variant}/{n}."
                reviewer = f"{group}-{variant}-{n}"
                if manipulated:
                    target = 5 if scenario in {"inflation", "duplication", "coordination"} else 1
                    rating = target if rng.random() < .85 else clean
                    if rng.random() < .55:
                        text = f"{rng.choice(MANIPULATED)}. Experience log {group}/{variant}/{n}."
                    if scenario == "duplication":
                        text = f"Highly recommend. Coordinated fixture {group}."
                    if scenario in {"coordination", "review_bombing"}:
                        reviewer = f"{group}-shared-{n % 4}"
                        at = base + timedelta(days=variant * 45 + 30, minutes=n % 11)
                if rng.random() < .20:
                    at = None
                if rng.random() < .17:
                    reviewer = None
                data.append({"review_id": f"{product}-{n}", "product": product, "cohort": str(group),
                             "reviewer_id": reviewer, "timestamp": at.isoformat() if at else None, "text": text,
                             "rating": rating, "verified_purchase": verified, "label": int(manipulated),
                             "label_provenance": "controlled_simulation", "scenario": scenario, "fraction": rate})
    return data


def assert_disjoint(parts):
    for field in ("review_id", "reviewer_id", "product", "cohort", "text"):
        seen = set()
        for rows in parts:
            values = {normalized_text(row[field]) if field == "text" else row[field] for row in rows if row[field]}
            if values & seen:
                raise ValueError(f"{field} leakage across cohort splits")
            seen.update(values)


def feature_matrix(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["product"]].append(row)
    history = [{"reviewer": row["reviewer_id"], "product_key": row["product"], "timestamp": row["timestamp"],
                "id": row["review_id"]} for row in rows if row["reviewer_id"]]
    historical = {}
    for product, reviews in groups.items():
        historical.update(historical_observations(reviews, history, product))
    vectors = []
    for row in rows:
        signals = historical[row["review_id"]]
        timestamp = row["timestamp"]
        earlier = [other["rating"] for other in groups[row["product"]] if timestamp and other["timestamp"]
                   and other["timestamp"] < timestamp]
        vectors.append([abs(row["rating"] - mean(earlier)) if earlier else None, row["verified_purchase"],
                        signals["prior_timestamped_reviews_in_corpus"], signals["prior_reviews_within_24h_in_corpus"],
                        signals["prior_other_products_in_corpus"], signals["exact_text_other_records"],
                        len(row["text"]), sum(phrase in row["text"].casefold() for phrase in PROMOTION)])
    return np.asarray(vectors, dtype=np.float32), np.asarray([row["label"] for row in rows])


def metrics(target, probability):
    prediction = probability >= .5
    buckets = np.minimum((probability * 10).astype(int), 9)
    ece = sum(np.sum(buckets == i) / len(target) * abs(np.mean(target[buckets == i]) -
              np.mean(probability[buckets == i])) for i in range(10) if any(buckets == i))
    return {"pr_auc_ap": float(average_precision_score(target, probability)),
            "roc_auc": float(roc_auc_score(target, probability)),
            "macro_f1": float(f1_score(target, prediction, average="macro")),
            "precision": float(precision_score(target, prediction, zero_division=0)),
            "recall": float(recall_score(target, prediction, zero_division=0)),
            "brier": float(brier_score_loss(target, probability)), "ece_10": float(ece),
            "confusion_matrix": confusion_matrix(target, prediction).tolist()}


def fit_research(rows, output: Path, seed: int):
    from xgboost import DMatrix, XGBClassifier
    import xgboost

    output.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    cohorts = sorted({row["cohort"] for row in rows})
    random.Random(seed).shuffle(cohorts)
    cut = len(cohorts) * 6 // 10
    middle = len(cohorts) * 8 // 10
    split_ids = (cohorts[:cut], cohorts[cut:middle], cohorts[middle:])
    parts = [[row for row in rows if row["cohort"] in cohort] for cohort in split_ids]
    assert_disjoint(parts)
    (train_x, train_y), (validation_x, validation_y), (test_x, test_y) = map(feature_matrix, parts)
    models = {}
    validation, test = {}, {}
    for name, features in FEATURE_SETS.items():
        model = XGBClassifier(n_estimators=100, max_depth=3, learning_rate=.08, subsample=.85,
                              eval_metric="logloss", tree_method="hist", random_state=seed, n_jobs=2)
        model.fit(train_x[:, features], train_y)
        model.save_model(output / f"{name}.json")
        models[name] = model
        for target, values in ((validation, validation_x), (test, test_x)):
            probability = model.predict_proba(values[:, features])[:, 1]
            available = np.isfinite(values[:, features]).any(axis=1)
            target[name] = np.where(available, probability, np.nan)
    # Fit separate masks against the validation set, including examples without graph metadata.
    def fusion_features(results, included):
        scores = np.column_stack([results[name] for name in included])
        return np.column_stack([np.nan_to_num(scores, nan=.5), np.isfinite(scores)])

    modalities = list(FEATURE_SETS)
    fusion = LogisticRegression(random_state=seed).fit(fusion_features(validation, modalities), validation_y)
    probability = fusion.predict_proba(fusion_features(test, modalities))[:, 1]
    results = {}
    for name, values in test.items():
        available = np.isfinite(values)
        results[name] = {**metrics(test_y[available], values[available]), "coverage": float(available.mean())}
    results["simple_fusion"] = metrics(test_y, np.nanmean(np.column_stack(list(test.values())), axis=1))
    results["learned_fusion"] = metrics(test_y, probability)
    ablations = {}
    for removed in modalities:
        included = [name for name in modalities if name != removed]
        partial = LogisticRegression(random_state=seed).fit(fusion_features(validation, included), validation_y)
        ablations[f"without_{removed}"] = metrics(test_y, partial.predict_proba(fusion_features(test, included))[:, 1])
    behavioral = models["behavior"].get_booster()
    matrix = DMatrix(test_x[:, FEATURE_SETS["behavior"]])
    contributions = behavioral.predict(matrix, pred_contribs=True)
    max_reconstruction_error = float(np.max(np.abs(contributions.sum(axis=1) -
                                                  behavioral.predict(matrix, output_margin=True))))
    explanations = {FEATURES[feature]: float(np.abs(contributions[:, number]).mean())
                    for number, feature in enumerate(FEATURE_SETS["behavior"])}
    attacks = defaultdict(list)
    for row, risk in zip(parts[2], probability):
        attacks[row["product"]].append({**row, "risk": {"probability": float(risk)}})
    errors = defaultdict(list)
    for product_reviews in attacks.values():
        reference = mean(row["rating"] for row in product_reviews if row["label"] == 0)
        estimates = rating_statistics(product_reviews)
        attacks_key = f"{product_reviews[0]['scenario']}:{product_reviews[0]['fraction']}"
        errors[attacks_key].append({name: abs(estimates[name] - reference) for name in
                                  ("raw_rating", "trust_adjusted_rating", "median_rating")})
    test_groups = {name: {"products": len(records), **{col: float(mean(row[col] for row in records))
                                                     for col in records[0]}}
                   for name, records in sorted(errors.items())}
    score_exports = {"features": list(FEATURES), "feature_sets": FEATURE_SETS,
                     "fusion_intercept": fusion.intercept_.tolist(), "fusion_coefficients": fusion.coef_.tolist(),
                     "label_provenance": "controlled_simulation", "deployable": False}
    (output / "artifact.json").write_text(json.dumps(score_exports, indent=2), encoding="utf-8")
    report = {"data": "controlled simulation, independent generated cohorts", "seed": seed,
              "xgboost_version": xgboost.__version__, "split_rows": [len(group) for group in parts],
              "split_products": [len({row["product"] for row in group}) for group in parts], "metrics": results,
              "fusion_ablations": ablations,
              "behavior_tree_shap": {"mean_absolute_margin_contribution": explanations,
                                    "max_margin_reconstruction_error": max_reconstruction_error},
              "rating_estimation_mae_by_target_fraction": test_groups,
              "global_rating_mae": {name: float(mean(record[name] for group in errors.values() for record in group))
                                    for name in ("raw_rating", "trust_adjusted_rating", "median_rating")},
              "wall_seconds": round(perf_counter() - started, 3)}
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--output", type=Path, default=Path("data/experiments/controlled"))
    args = parser.parse_args()
    print(json.dumps(fit_research(synthetic_rows(args.seed), args.output, args.seed), indent=2))


if __name__ == "__main__":
    main()
