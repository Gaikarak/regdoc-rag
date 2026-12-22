import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evals.metrics import covered, percentile, reciprocal_rank


def test_covered_any_vs_all():
    assert covered(["a", "b"], ["b", "c"], require_all=False) and not covered(
        ["a", "b"], ["b", "c"], require_all=True
    )
    assert covered(["a", "b"], ["b", "a"], require_all=True)


def test_reciprocal_rank():
    assert reciprocal_rank(["x"], ["a", "x"]) == 0.5 and reciprocal_rank(["x"], ["a"]) == 0.0


def test_percentile_edges():
    assert percentile([], 95) == 0.0 and percentile([5], 95) == 5 and percentile(list(range(101)), 95) == 95


def test_dataset_is_well_formed():
    rows = [json.loads(l) for l in (ROOT / "evals/dataset.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 62 and len({r["id"] for r in rows}) == 62
    assert all(r["gold"] for r in rows if r["answerable"]) and all(
        not r["gold"] for r in rows if not r["answerable"]
    )
    assert {r["type"] for r in rows} == {"direct", "paraphrase", "multihop", "unanswerable"}
    # the dev/test split must contain both classes or calibration is meaningless
    for parity in (0, 1):
        sub = [r for i, r in enumerate(rows) if i % 2 == parity]
        assert any(r["answerable"] for r in sub) and any(not r["answerable"] for r in sub)


def test_eval_gate_passes_on_shipped_pipeline():
    """The same gate CI runs: fails the build if retrieval/abstention quality regresses below thresholds.json."""
    from evals.run_eval import main

    assert main(["--embedder", "hash", "--gate"]) == 0
