"""python -m evals.run_eval [--embedder hash|fast] [--gate]

Runs the labelled question set through every pipeline configuration (an ablation: each row adds one stage),
writes evals/results/<embedder>.json + .md and, with --gate, exits 1 if the shipped configuration regresses
below evals/thresholds.json. Same RagService code path as production."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.metrics import covered, percentile, reciprocal_rank  # noqa: E402
from regdoc.index.store import Corpus  # noqa: E402
from regdoc.index.vector import make_embedder  # noqa: E402
from regdoc.retrieve import MODES, RetrieveConfig  # noqa: E402
from regdoc.service import RagService  # noqa: E402

K = 6
SHIPPED = "hybrid+graph+rerank"


def load_corpus(embedder_kind: str) -> Corpus:
    d = ROOT / "data" / "index"
    emb = make_embedder(embedder_kind)
    try:
        return Corpus.load(d, emb)
    except (RuntimeError, FileNotFoundError):  # no index, or built with another embedder: build in memory
        man = json.loads((ROOT / "data/corpus/manifest.json").read_text(encoding="utf-8"))
        return Corpus.from_files(
            [(x["id"], x["title"], ROOT / "data/corpus" / x["file"]) for x in man["documents"]], emb
        )


def evaluate(svc: RagService, rows: list[dict], mode: str) -> dict:
    cfg = RetrieveConfig(mode=mode, k=K)
    rec, rr, cit, sup, lat = [], [], [], [], []
    by_type: dict[str, list[int]] = {}
    abst_ok = abst_n = false_abst = ans_n = 0
    for i, r in enumerate(rows):
        t0 = time.perf_counter()
        a = svc.ask(r["question"], cfg)
        lat.append((time.perf_counter() - t0) * 1000)
        held_out = i % 2 == 1  # test split: abstention was never fitted on these
        if not r["answerable"]:
            if held_out:
                abst_n += 1
                abst_ok += int(a.abstained)
            continue
        if held_out:
            ans_n += 1
            false_abst += int(a.abstained)
        ranked = [
            p.chunk.sec_id for p in a.retrieved
        ]  # retrieval quality counts even if the answerer abstained
        hit = covered(r["gold"], ranked, r["require_all"])
        rec.append(hit)
        rr.append(reciprocal_rank(r["gold"], ranked))
        by_type.setdefault(r["type"], []).append(int(hit))
        if not a.abstained:
            cited = {c.section.replace("§ ", "") for c in a.citations}
            cit.append(
                covered(r["gold"], list(cited), r["require_all"])
                if r["require_all"]
                else bool(cited & set(r["gold"]))
            )
            sup.append(a.support)
    f = lambda xs: round(sum(xs) / len(xs), 4) if xs else 0.0
    return {
        "mode": mode,
        "recall_at_k": f(rec),
        "mrr": f(rr),
        "citation_hit": f(cit),
        "groundedness": f(sup),
        "abstain_recall": round(abst_ok / abst_n, 4) if abst_n else 0.0,
        "false_abstain": round(false_abst / ans_n, 4) if ans_n else 0.0,
        "recall_by_type": {k: f(v) for k, v in by_type.items()},
        "p50_ms": round(percentile(lat, 50), 2),
        "p95_ms": round(percentile(lat, 95), 2),
    }


def to_markdown(res: dict) -> str:
    L = [
        f"### Evaluation: {res['n_questions']} questions ({res['n_answerable']} answerable, {res['n_unanswerable']} not), "
        f"{res['corpus']}, embedder `{res['embedder']}`, k={K}",
        "",
        "| Method | Recall@6 | MRR | Multi-hop recall | Cited right section | Groundedness | Abstained when it should | Wrongly abstained | p95 ms |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in res["rows"]:
        L.append(
            f"| {r['mode']} | {r['recall_at_k']:.2f} | {r['mrr']:.2f} | {r['recall_by_type'].get('multihop', 0):.2f} | {r['citation_hit']:.2f} | "
            f"{r['groundedness']:.2f} | {r['abstain_recall']:.2f} | {r['false_abstain']:.2f} | {r['p95_ms']:.1f} |"
        )
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default="hash")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--dataset", default=str(ROOT / "evals/dataset.jsonl"))
    a = ap.parse_args(argv)
    rows = [json.loads(l) for l in Path(a.dataset).read_text(encoding="utf-8").splitlines() if l.strip()]
    corpus = load_corpus(a.embedder)
    svc = RagService(corpus)
    res = {
        "n_questions": len(rows),
        "n_answerable": sum(r["answerable"] for r in rows),
        "n_unanswerable": sum(not r["answerable"] for r in rows),
        "corpus": ", ".join(sorted({c.doc_title for c in corpus.chunks})),
        "embedder": corpus.embedder.name,
        "abstention_split": "held-out test split (odd-indexed questions); threshold fitted on dev split only",
        "rows": [evaluate(svc, rows, m) for m in MODES],
    }
    out = ROOT / "evals/results"
    out.mkdir(exist_ok=True)
    tag = "fast" if corpus.embedder.name.startswith("bge") else "hash"
    (out / f"{tag}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    (out / f"{tag}.md").write_text(to_markdown(res), encoding="utf-8")
    print(to_markdown(res))
    if a.gate:
        th = json.loads((ROOT / "evals/thresholds.json").read_text(encoding="utf-8"))[corpus.embedder.name]
        got = next(r for r in res["rows"] if r["mode"] == SHIPPED)
        fails = [f"{k}: {got[k]} < {v}" for k, v in th["min"].items() if got[k] < v] + [
            f"{k}: {got[k]} > {v}" for k, v in th["max"].items() if got[k] > v
        ]
        if fails:
            print("EVAL GATE FAILED\n  " + "\n  ".join(fails))
            return 1
        print("eval gate passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
