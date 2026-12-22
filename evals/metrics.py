"""Pure metric functions: easy to unit-test, no I/O."""

from __future__ import annotations


def covered(gold: list[str], ranked_secs: list[str], require_all: bool) -> bool:
    got = set(ranked_secs)
    return all(g in got for g in gold) if require_all else any(g in got for g in gold)


def reciprocal_rank(gold: list[str], ranked_secs: list[str]) -> float:
    for i, s in enumerate(ranked_secs, 1):
        if s in gold:
            return 1.0 / i
    return 0.0


def percentile(xs: list[float], p: float) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]
