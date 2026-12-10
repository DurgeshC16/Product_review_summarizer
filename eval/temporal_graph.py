"""Controlled temporal graph comparison with prior-only neighborhood aggregation."""
import argparse
import json
import math
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from time import perf_counter

import networkx as nx
import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from torch import nn

from eval.controlled import assert_disjoint, metrics, synthetic_rows


class TemporalSAGE(nn.Module):
    def __init__(self):
        super().__init__()
        self.neighbor = nn.Linear(4, 12)
        self.classifier = nn.Sequential(nn.Linear(26, 20), nn.ReLU(), nn.Linear(20, 1))

    def forward(self, neighbors, mask, counts):
        # Keep the reviewer and product neighborhood channels separate.
        encoded = torch.relu(self.neighbor(neighbors))
        masked = encoded * mask.unsqueeze(-1)
        means = masked.sum(dim=2) / mask.sum(dim=2, keepdim=True).clamp(min=1)
        return self.classifier(torch.cat([means.flatten(1), counts], dim=1)).flatten()


def temporal_views(rows, max_neighbors=12):
    n = len(rows)
    attributes = np.zeros((n, 2, max_neighbors, 4), dtype=np.float32)
    validity = np.zeros((n, 2, max_neighbors), dtype=np.float32)
    degree = np.zeros((n, 2), dtype=np.float32)
    prior_products = np.zeros(n, dtype=np.float32)
    communities = np.zeros(n, dtype=np.float32)
    views = defaultdict(list)
    for i, row in enumerate(rows):
        if row["timestamp"]:
            views[row["cohort"]].append((datetime.fromisoformat(row["timestamp"]), i))

    for observed in views.values():
        from itertools import groupby
        reviewer_history = defaultdict(list)
        product_history = defaultdict(list)
        graph = nx.Graph()
        for instant, batch in groupby(sorted(observed), key=lambda item: item[0].date()):
            day = list(batch)
            lookup = {}
            if graph.number_of_edges():
                for members in nx.community.louvain_communities(graph, weight="weight", seed=2026):
                    reviewers = [member for member in members if member[0] == "reviewer"]
                    products = [member for member in members if member[0] == "product"]
                    if len(reviewers) > 1 and len(products) > 1:
                        density = graph.subgraph(members).number_of_edges() / (len(products) * len(reviewers))
                        lookup.update({reviewer[1]: density for reviewer in reviewers})
            for _, i in day:
                row = rows[i]
                reviewer = row["reviewer_id"]
                if not reviewer:
                    continue
                past = reviewer_history[reviewer]
                prior_products[i] = len({rows[p]["product"] for p in past if rows[p]["product"] != row["product"]})
                communities[i] = lookup.get(reviewer, 0.0)
                for j, previous in enumerate((past, product_history[row["product"]])):
                    degree[i, j] = math.log1p(len(previous))
                    for k, idx in enumerate(previous[-max_neighbors:]):
                        neighbor = rows[idx]
                        verified = neighbor["verified_purchase"]
                        attributes[i, j, k] = [neighbor["rating"] / 5, float(verified is True),
                                                float(verified is not None), neighbor["product"] == row["product"]]
                        validity[i, j, k] = 1
            # Add an entire day after all predictions for that day have been materialized.
            for _, i in day:
                row = rows[i]
                reviewer = row["reviewer_id"]
                if not reviewer:
                    continue
                product = row["product"]
                reviewer_history[reviewer].append(i)
                product_history[product].append(i)
                r_node, p_node = ("reviewer", reviewer), ("product", product)
                weight = graph.get_edge_data(r_node, p_node, default={"weight": 0})["weight"] + 1
                graph.add_edge(r_node, p_node, weight=weight)
    covered = validity.any(axis=(1, 2))
    return (torch.from_numpy(attributes[covered]), torch.from_numpy(validity[covered]), torch.from_numpy(degree[covered]),
            torch.tensor([row["label"] for row in rows], dtype=torch.float32)[covered],
            prior_products[covered].reshape(-1, 1), communities[covered].reshape(-1, 1))


def experiment(seed, output):
    started = perf_counter()
    torch.set_num_threads(2)
    torch.manual_seed(seed)
    rows = synthetic_rows(seed)
    cohorts = sorted({row["cohort"] for row in rows})
    random.Random(seed).shuffle(cohorts)
    parts = [[row for row in rows if row["cohort"] in subset]
             for subset in (cohorts[:72], cohorts[72:96], cohorts[96:])]
    assert_disjoint(parts)
    train, validation, test = map(temporal_views, parts)
    model = TemporalSAGE()
    optimizer = torch.optim.Adam(model.parameters(), lr=.004)
    for _ in range(24):
        for selected in torch.randperm(len(train[3])).split(256):
            logits = model(*(tensor[selected] for tensor in train[:3]))
            loss = nn.functional.binary_cross_entropy_with_logits(logits, train[3][selected])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
    model.eval()
    with torch.no_grad():
        validation_logits = model(*validation[:3]).numpy().reshape(-1, 1)
        test_logits = model(*test[:3]).numpy().reshape(-1, 1)
    calibration = LogisticRegression(random_state=seed).fit(validation_logits, validation[3].numpy())
    methods = {"temporal_sage": metrics(test[3].numpy(), calibration.predict_proba(test_logits)[:, 1])}
    for column, label in [(4, "prior_product_degree"), (5, "louvain_density")]:
        baseline = LogisticRegression(random_state=seed).fit(validation[column], validation[3].numpy())
        methods[label] = metrics(test[3].numpy(), baseline.predict_proba(test[column])[:, 1])
    output.mkdir(parents=True, exist_ok=True)
    np.savez(output / "graph-weights.npz", **{key: value.numpy() for key, value in model.state_dict().items()},
             calibration_a=calibration.coef_, calibration_b=calibration.intercept_)
    report = {"data": "controlled simulation, separate cohorts with prior-day graph history",
              "deployable": False, "seed": seed, "torch_version": str(torch.__version__),
              "test_coverage": len(test[3]) / len(parts[2]), "covered_split_rows": [len(split[3]) for split in
                                                                                   (train, validation, test)],
              "metrics": methods, "wall_seconds": round(perf_counter() - started, 3)}
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--output", type=Path, default=Path("data/experiments/graph"))
    args = parser.parse_args()
    print(json.dumps(experiment(args.seed, args.output), indent=2))


if __name__ == "__main__":
    main()
