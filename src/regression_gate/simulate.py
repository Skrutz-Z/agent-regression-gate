"""How often does each way of comparing two agent versions get it wrong?

Every simulated suite has 25 cases with their own true pass rates. The truth is known, so wrong
alarms and missed regressions can be counted.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .stats import compare

CASES = 25
Rates = np.ndarray


def true_rates(rng: np.random.Generator) -> Rates:
    """Most cases nearly always pass, and some are flaky. The mean is about 0.85."""
    return rng.beta(3.4, 0.6, CASES)


def no_change(rates: Rates, rng: np.random.Generator) -> Rates:
    return rates


def small_drop(rates: Rates, rng: np.random.Generator) -> Rates:
    return np.clip(rates - 0.05, 0, 1)


def large_drop(rates: Rates, rng: np.random.Generator) -> Rates:
    return np.clip(rates - 0.15, 0, 1)


def one_broken(rates: Rates, rng: np.random.Generator) -> Rates:
    """The kind of bug an average hides: one reliable case now always fails."""
    changed = rates.copy()
    changed[np.argmax(rates)] = 0.0
    return changed


SCENARIOS: dict[str, Callable[[Rates, np.random.Generator], Rates]] = {
    "Nothing changed": no_change,
    "Every case 5 points worse": small_drop,
    "Every case 15 points worse": large_drop,
    "One case of 25 broke": one_broken,
}


def _any_drop(base: np.ndarray, cand: np.ndarray, trials: int) -> str:
    return "regression" if cand.sum() < base.sum() else "pass"


def _five_points(base: np.ndarray, cand: np.ndarray, trials: int) -> str:
    drop = (base.sum() - cand.sum()) / (CASES * trials)
    return "regression" if drop > 0.05 else "pass"


def gate(base: np.ndarray, cand: np.ndarray, trials: int) -> str:
    def counts(passed: np.ndarray) -> dict[str, tuple[int, int]]:
        return {f"{i:02}": (int(n), trials) for i, n in enumerate(passed)}

    return compare(counts(base), counts(cand)).decision


RULES: list[tuple[str, int, Callable[[np.ndarray, np.ndarray, int], str]]] = [
    ("1 trial, fail on any drop", 1, _any_drop),
    ("1 trial, fail above 5 points", 1, _five_points),
    ("10 trials, fail on any drop", 10, _any_drop),
    ("10 trials, fail above 5 points", 10, _five_points),
    ("Gate, 10 trials", 10, gate),
    ("Gate, 30 trials", 30, gate),
]


def simulate(runs: int, seed: int = 3) -> dict[tuple[str, str], dict[str, float]]:
    out = {}
    for rule, trials, decide in RULES:
        for scenario, change in SCENARIOS.items():
            rng = np.random.default_rng(seed)
            tally = {"regression": 0, "pass": 0, "inconclusive": 0}
            for _ in range(runs):
                rates = true_rates(rng)
                base = rng.binomial(trials, rates)
                cand = rng.binomial(trials, change(rates, rng))
                tally[decide(base, cand, trials)] += 1
            out[rule, scenario] = {key: n / runs for key, n in tally.items()}
    return out


def report(runs: int) -> str:
    table = simulate(runs)
    lines = [
        "# Simulation",
        "",
        f"{runs} simulated comparisons per cell, {CASES} cases. Each cell shows how often the rule",
        "reported a regression, then how often it said pass. The rest is inconclusive.",
        "",
        "| Rule | " + " | ".join(SCENARIOS) + " |",
        "|---" * (len(SCENARIOS) + 1) + "|",
    ]
    for rule, _, _ in RULES:
        cells = [
            f"{table[rule, s]['regression']:.0%} / {table[rule, s]['pass']:.0%}" for s in SCENARIOS
        ]
        lines.append(f"| {rule} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
