"""Decide between regression, pass and "cannot tell yet" from repeated trials.

The cases are a fixed list, not a random sample, so every calculation stays inside a case. Pooling
all trials and ignoring which case they came from would treat hard and easy cases as the same.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from statistics import NormalDist

import numpy as np

Counts = tuple[int, int]
"""Passed trials and total trials."""


@dataclass(frozen=True)
class CaseResult:
    case: str
    baseline: Counts
    candidate: Counts
    p_value: float
    broken: bool


@dataclass(frozen=True)
class Verdict:
    decision: str  # "regression", "pass" or "inconclusive"
    drop: float
    worst_plausible_drop: float
    p_value: float
    cases: list[CaseResult]
    trials_needed: int | None


@cache
def _hypergeometric(passed: int, n_base: int, n_cand: int) -> np.ndarray:
    """P(k of the passes land in the candidate) if both versions are equally good."""
    total = math.comb(n_base + n_cand, n_cand)
    return np.array(
        [
            math.comb(passed, k) * math.comb(n_base + n_cand - passed, n_cand - k) / total
            for k in range(n_cand + 1)
        ]
    )


def case_p_value(baseline: Counts, candidate: Counts) -> float:
    """One-sided Fisher test: how surprising are so few passes if nothing got worse?"""
    pmf = _hypergeometric(baseline[0] + candidate[0], baseline[1], candidate[1])
    return float(min(1.0, pmf[: candidate[0] + 1].sum()))


def overall_p_value(pairs: Sequence[tuple[Counts, Counts]]) -> float:
    """Exact one-sided test over all cases: shuffle trials between versions within each case."""
    distribution = np.ones(1)
    for baseline, candidate in pairs:
        pmf = _hypergeometric(baseline[0] + candidate[0], baseline[1], candidate[1])
        distribution = np.convolve(distribution, pmf)
    observed = sum(candidate[0] for _, candidate in pairs)
    return float(min(1.0, distribution[: observed + 1].sum()))


def _variance(passed: int, trials: int) -> float:
    # Half a pass and half a failure are added, so 5 out of 5 does not count as certainty.
    rate = (passed + 0.5) / (trials + 1)
    return rate * (1 - rate) / trials


def compare(
    baseline: dict[str, Counts],
    candidate: dict[str, Counts],
    *,
    margin: float = 0.05,
    alpha: float = 0.05,
) -> Verdict:
    """Compare two versions on the same cases.

    regression: the overall pass rate fell, or one case broke, beyond chance.
    pass: a drop larger than `margin` is ruled out.
    inconclusive: neither, so more trials are needed.
    """
    if baseline.keys() != candidate.keys():
        odd = sorted(baseline.keys() ^ candidate.keys())
        raise ValueError(f"both versions need the same cases, these differ: {', '.join(odd)}")
    if not baseline:
        raise ValueError("there are no cases to compare")
    if any(trials < 1 for _, trials in [*baseline.values(), *candidate.values()]):
        raise ValueError("every case needs at least one trial")
    names = sorted(baseline)
    pairs = [(baseline[name], candidate[name]) for name in names]

    # Two chances to raise an alarm share one error budget.
    overall = overall_p_value(pairs)
    singles = [case_p_value(*pair) for pair in pairs]
    limit = alpha / 2 / len(names)
    cases = [
        CaseResult(name, *pair, p, p <= limit)
        for name, pair, p in zip(names, pairs, singles, strict=True)
    ]
    drop = sum(b[0] / b[1] - c[0] / c[1] for b, c in pairs) / len(pairs)
    spread = sum(_variance(*b) + _variance(*c) for b, c in pairs) / len(pairs) ** 2
    z = NormalDist().inv_cdf(1 - alpha)
    worst = drop + z * math.sqrt(spread)

    if overall <= alpha / 2 or any(case.broken for case in cases):
        decision = "regression"
    elif worst <= margin:
        decision = "pass"
    else:
        decision = "inconclusive"
    needed = None
    if decision == "inconclusive":
        # Trials per case for an 80% chance to rule out `margin` if there is truly no drop.
        per_trial = sum(_variance(*b) * b[1] + _variance(*c) * c[1] for b, c in pairs)
        power = NormalDist().inv_cdf(0.8)
        needed = math.ceil(per_trial / len(pairs) ** 2 * ((z + power) / margin) ** 2)
    return Verdict(decision, drop, worst, overall, cases, needed)
