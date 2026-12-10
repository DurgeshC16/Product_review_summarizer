import pytest

from eval.review_pair_similarity import Pair, assess, input_pairs, number_sets_match, validate
from eval.shopping_judgements import check, prepare, read_lines, write_lines
from src.intelligence.schema import IngestRequest
from src.intelligence.store import Corpus


def test_bilingual_protocol_keeps_validation_and_test_disjoint():
    pairs = input_pairs(None)
    validate(pairs)
    assert not number_sets_match(next(pair for pair in pairs if pair.group == "phone-battery" and not pair.label))
    # Scores here exercise protocol behavior only.
    result = assess(pairs, [.9 if pair.label else .4 for pair in pairs])
    assert result["test"]["fp"] == 0 and result["test"]["tp"] == 6
    leaked = Pair("leaked", "test", "en", "hi", pairs[0].left, "यह ठीक है।", 0, "related")
    with pytest.raises(ValueError, match="overlaps"):
        validate(pairs + [leaked])


def test_prepare_blind_labels_and_require_adjudication(tmp_path):
    db = tmp_path / "review.sqlite"
    corpus = Corpus(f"sqlite:///{db.as_posix()}")
    cases = []
    for i, split in enumerate(("validation", "test")):
        identifier = f"local-{i}"
        corpus.ingest(IngestRequest.model_validate({
            "product": {"platform": "manual", "market": "fixture", "identifier": identifier},
            "source": {"kind": "user_provided", "name": "Authored fixture"},
            "reviews": [{"text": f"Sound impression {i} varies by track {j}.", "rating": 4} for j in range(5)],
        }))
        cases.append({"case_id": split, "product_key": f"manual:fixture:{identifier}", "intent": "Use for music",
                      "question": "How does it sound?", "split": split})
    corpus.engine.dispose()
    scenarios = tmp_path / "scenarios.jsonl"
    out = tmp_path / "private"
    write_lines(scenarios, cases)
    assert prepare(db, scenarios, out, pool_size=4, seed=2026) == {
        "cases": 2, "tasks_per_rater": 8, "independent_labels_collected": 0,
    }
    a, b = read_lines(out / "rater-a.jsonl"), read_lines(out / "rater-b.jsonl")
    assert [row["candidate_id"] for row in a] != [row["candidate_id"] for row in b]
    assert all("rating" not in row and row["relevance"] is None for row in a + b)
    first, second = tmp_path / "a-qa.jsonl", tmp_path / "b-qa.jsonl"
    scores = [{"candidate_id": row["candidate_id"], "relevance": 2, "informativeness": 1} for row in a]
    scores_b = [dict(row) for row in scores]
    scores_b[0]["informativeness"] = 2
    write_lines(first, scores)
    write_lines(second, scores_b)
    manifest = out / "private-manifest.jsonl"
    partial, resolved = check(manifest, first, second)
    assert partial["exact_agreement"] == {"relevance": 1, "informativeness": 7 / 8}
    assert len(resolved) == 7 and len(partial["candidates_needing_adjudication"]) == 1
    decision = tmp_path / "adjudicated-qa.jsonl"
    write_lines(decision, [scores_b[0]])
    report, resolved = check(manifest, first, second, adjudicated=decision)
    assert not report["candidates_needing_adjudication"] and len(resolved) == 8