"""Render experimental results as vector figures for research notes."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def report(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(fig, output, name):
    path = output / name
    fig.savefig(path, bbox_inches="tight", metadata={"Date": None})
    svg = path.read_text(encoding="utf-8")
    path.write_text("\n".join(line.rstrip() for line in svg.splitlines()) + "\n", encoding="utf-8")
    plt.close(fig)


def plot(controlled, graph, retrieval, output):
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "axes.axisbelow": True, "grid.alpha": .2, "svg.fonttype": "none",
                         "svg.hashsalt": "review-intelligence-benchmarks"})
    palette = ["#26775e", "#5b6595", "#b76732"]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4), layout="constrained")
    systems = controlled["metrics"]
    names = ["text", "behavior", "graph", "simple_fusion", "learned_fusion"]
    axis = axes[0]
    axis.barh([name.replace("_", " ").title() for name in names],
              [systems[name]["pr_auc_ap"] for name in names], color=palette[0])
    axis.set(xlim=(0, 1), xlabel="Average precision", title="Controlled modality comparison")
    axis.invert_yaxis()
    axis = axes[1]
    errors = controlled["global_rating_mae"]
    ratings = ["raw_rating", "trust_adjusted_rating", "median_rating"]
    axis.barh(["Raw average", "Trust-weighted", "Median"], [errors[name] for name in ratings], color=palette[1])
    axis.set(xlim=(0, .55), xlabel="Mean absolute error (stars)", title="Against simulated clean ratings")
    axis.invert_yaxis()
    fig.suptitle("Controlled review manipulation  •  Held-out synthetic cohorts")
    save(fig, output, "controlled.svg")

    fig, ax = plt.subplots(figsize=(7.6, 3.9), layout="constrained")
    picks = [("temporal_sage", "Temporal SAGE"), ("prior_product_degree", "Prior product degree"),
             ("louvain_density", "Louvain density")]
    ax.barh([name for _, name in picks], [graph["metrics"][key]["pr_auc_ap"] for key, _ in picks], color=palette[0])
    ax.set(xlim=(0, 1), xlabel="Average precision", title="Temporal graph  •  Observed synthetic test subset")
    ax.invert_yaxis()
    save(fig, output, "temporal-graph.svg")

    fig, ax = plt.subplots(figsize=(8, 4.4), layout="constrained")
    languages = ["all", "en", "hi", "mr"]
    systems = [("bm25", "BM25"), ("dense", "MiniLM + FAISS"), ("hybrid_diverse", "Hybrid + diversity")]
    for offset, ((key, name), color) in enumerate(zip(systems, palette)):
        ax.bar([i + (offset - 1) * .25 for i in range(4)],
               [retrieval["scores"][key][language]["ndcg"] for language in languages],
               width=.23, color=color, label=name)
    ax.set(ylim=(0, 1), ylabel="nDCG@5", title="Retrieval diagnostic  •  12 authored queries")
    ax.set_xticks(range(4), ["All", "English", "Hindi", "Marathi"])
    ax.legend(frameon=False, loc="upper right")
    save(fig, output, "retrieval.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/experiments"))
    parser.add_argument("--output", type=Path, default=Path("data/experiments/figures"))
    args = parser.parse_args()
    plot(report(args.root / "controlled" / "report.json"), report(args.root / "graph" / "report.json"),
         report(args.root / "retrieval" / "report.json"), args.output)


if __name__ == "__main__":
    main()
