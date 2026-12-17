"""python -m evals.calibrate --embedder fast

Fits the abstention evidence score on the DEV split only (even-indexed questions) and writes data/calibration.json.
run_eval then reports abstention on the held-out TEST split, so the headline number was never tuned on its own answers."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.run_eval import load_corpus                       # noqa: E402
from regdoc.answer import Answerer                           # noqa: E402
from regdoc.retrieve import Retriever, RetrieveConfig        # noqa: E402


def split_of(i: int) -> str:
    return "dev" if i % 2 == 0 else "test"


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--embedder", default="hash"); ap.add_argument("--fa-cost", type=float, default=4.0, help="cost of wrongly refusing a valid question, relative to missing one unanswerable question"); a = ap.parse_args(argv)
    rows = [json.loads(l) for l in (ROOT / "evals/dataset.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    corpus = load_corpus(a.embedder); r = Retriever(corpus); ans = Answerer(corpus, calibration={"lo": 0.0, "hi": 1.0, "w": 0.5, "threshold": 0})
    dev = [(d["answerable"], *ans.evidence_parts(d["question"], r.retrieve(d["question"], RetrieveConfig()))) for i, d in enumerate(rows) if split_of(i) == "dev"]
    lo = statistics.median(c for ok, _, c in dev if not ok)          # dense: unanswerable median -> 0
    hi = statistics.median(c for ok, _, c in dev if ok)              # dense: answerable median -> 1
    ans.cal.update(lo=lo, hi=hi)
    n_u = max(1, sum(1 for ok, _, _ in dev if not ok)); n_a = max(1, sum(1 for ok, _, _ in dev if ok))
    best = None                                                      # (loss, w, thr, recall, false_abstain)
    for w in (0.0, 0.25, 0.5, 0.75):                                 # lexical vs dense mix, chosen on dev only
        ans.cal["w"] = w
        scored = [(ans.combine(l, c), ok) for ok, l, c in dev]
        for t in sorted({s for s, _ in scored}):
            thr = t - 1e-9
            rec = sum(1 for s, ok in scored if not ok and s < thr) / n_u
            fa = sum(1 for s, ok in scored if ok and s < thr) / n_a
            loss = (1 - rec) + a.fa_cost * fa                        # wrongly refusing a valid question costs more than missing one out-of-scope question
            if best is None or loss < best[0] - 1e-9:
                best = (loss, w, thr, rec, fa)
    p = ROOT / "data/calibration.json"
    cal = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    cal[corpus.embedder.name] = {"lo": round(lo, 4), "hi": round(hi, 4), "w": best[1], "threshold": round(best[2], 4),
                                 "fit_on": "dev split (even-indexed questions)", "objective": f"min (1-abstain_recall) + {a.fa_cost:g}*false_abstain",
                                 "dev_abstain_recall": round(best[3], 4), "dev_false_abstain": round(best[4], 4)}
    p.write_text(json.dumps(cal, indent=2), encoding="utf-8")
    print(json.dumps(cal[corpus.embedder.name]))


if __name__ == "__main__":
    main()
