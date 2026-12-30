"""Turn the saved runs into a table: how flaky is each agent, and which rule notices?"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np

from regression_gate.cases import count, failures, load_cases, load_traces
from regression_gate.stats import compare

CASES = Path(__file__).parent.parent / "examples" / "cases.yaml"


def total_distribution(rates: list[float]) -> np.ndarray:
    """P(k cases pass) when every case is tried once."""
    out = np.ones(1)
    for rate in rates:
        out = np.convolve(out, [1 - rate, rate])
    return out


def false_alarm(rates: list[float]) -> float:
    """How often one trial per case shows a drop between two identical versions."""
    p = total_distribution(rates)
    return float(sum(p[new] * p[new + 1 :].sum() for new in range(len(p))))


def report(folder: Path) -> str:
    cases = load_cases(CASES)
    lines = [
        "| Framework | First run | Second run | Flaky cases | One trial, fail on any drop:"
        " false alarms | Gate, same version twice |",
        "|---|---|---|---|---|---|",
    ]
    details = []
    for path in sorted(folder.glob("*-first.jsonl")):
        name = path.name.removesuffix("-first.jsonl")
        traces = [load_traces(path), load_traces(folder / f"{name}-second.jsonl")]
        first, second = (count(cases, t) for t in traces)
        pooled = {c: (first[c][0] + second[c][0], first[c][1] + second[c][1]) for c in cases}
        flaky = sum(0 < passed < trials for passed, trials in pooled.values())
        sums = [f"{sum(p for p, _ in r.values())}/{sum(n for _, n in r.values())}"
                for r in (first, second)]  # fmt: skip
        alarm = false_alarm([passed / trials for passed, trials in pooled.values()])
        verdict = compare(first, second).decision
        lines.append(
            f"| {name} | {sums[0]} | {sums[1]} | {flaky} of {len(cases)} | {alarm:.0%} |"
            f" {verdict} |"
        )
        details += [
            "",
            f"### {name}",
            "",
            "| Case | Passed | Most common failure |",
            "|---|---|---|",
        ]
        for case, (passed, trials) in pooled.items():
            reasons = Counter(
                r for t in traces for x in t if x.case == case for r in failures(cases[case], x)
            )
            top = reasons.most_common(1)[0][0].replace("|", "\\|") if reasons else ""
            details.append(f"| {case} | {passed}/{trials} | {top} |")
    return "\n".join(lines + details) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path("results/frameworks"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    text = report(args.folder)
    print(text)
    if args.out:
        args.out.write_text("# Four frameworks, same version twice\n\n" + text, encoding="utf-8")


if __name__ == "__main__":
    main()
