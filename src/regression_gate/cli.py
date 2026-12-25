"""CI gate that tells real agent regressions from noise.

Exit codes: 0 pass, 1 regression, 2 bad input, 3 inconclusive.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .cases import (
    Case,
    InputError,
    Trace,
    count,
    failures,
    load_cases,
    load_traces,
    save_traces,
    violations,
)
from .otel import read_otlp
from .simulate import report
from .stats import Verdict, compare

EXIT = {"pass": 0, "regression": 1, "inconclusive": 3}


def _load_agent(spec: str) -> Callable[[str], dict[str, Any]]:
    module, _, name = spec.partition(":")
    sys.path.insert(0, str(Path.cwd()))
    try:
        return getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError, ValueError) as exc:
        raise InputError(f"cannot load agent {spec!r}, expected module:function: {exc}") from None


def cmd_run(args: argparse.Namespace) -> int:
    cases, agent = load_cases(args.cases), _load_agent(args.agent)
    traces = []
    for trial in range(args.trials):
        for case in cases.values():
            try:
                traces.append(Trace(case.id, **agent(case.input)))
            except Exception as exc:  # a crash of the agent is a failed trial, not ours
                traces.append(Trace(case.id, error=f"{type(exc).__name__}: {exc}"))
        print(f"trial {trial + 1} of {args.trials} done", file=sys.stderr, flush=True)
    save_traces(args.out, traces)
    passed = sum(not failures(cases[trace.case], trace) for trace in traces)
    print(f"{passed} of {len(traces)} trials passed. Saved to {args.out}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    traces = read_otlp(args.spans)
    save_traces(args.out, traces)
    print(f"Imported {len(traces)} traces.")
    return 0


def render(
    verdict: Verdict, cases: dict[str, Case], candidate: list[Trace], margin: float
) -> tuple[str, str]:
    broken_rules = Counter(
        (trace.case, rule) for trace in candidate for rule in violations(cases[trace.case], trace)
    )
    title = "regression" if broken_rules else verdict.decision
    lines = [f"## Agent regression gate: {title}", ""]
    if broken_rules:
        lines += ["**The candidate broke a rule that must never be broken:**", ""]
        lines += [f"- {case}: {rule} ({n} times)" for (case, rule), n in broken_rules.items()]
        lines.append("")
    change = -verdict.drop
    lines.append(
        f"Pass rate changed by {change:+.1%}. With 95% confidence the drop is at most"
        f" {max(verdict.worst_plausible_drop, 0):.1%} (allowed: {margin:.0%})."
        f" Chance of a result this bad without any change: {verdict.p_value:.3f}."
    )
    if verdict.trials_needed:
        lines.append(
            f"\nThis cannot be decided yet. About {verdict.trials_needed} trials per case would"
            " settle it if nothing got worse."
        )
    reasons: dict[str, Counter[str]] = {}
    for trace in candidate:
        reasons.setdefault(trace.case, Counter()).update(failures(cases[trace.case], trace))
    lines += ["", "| Case | Baseline | Candidate | Most common failure |", "|---|---|---|---|"]
    for case in sorted(verdict.cases, key=lambda c: (c.p_value, c.case)):
        top = reasons[case.case].most_common(1)
        reason = top[0][0].replace("|", "\\|") if top else ""
        name = f"**{case.case} (broke)**" if case.broken else case.case
        base, cand = ("/".join(map(str, pair)) for pair in (case.baseline, case.candidate))
        lines.append(f"| {name} | {base} | {cand} | {reason} |")
    return "\n".join(lines), title


def cmd_compare(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    baseline, candidate = load_traces(args.baseline), load_traces(args.candidate)
    verdict = compare(
        count(cases, baseline), count(cases, candidate), margin=args.margin, alpha=args.alpha
    )
    text, decision = render(verdict, cases, candidate, args.margin)
    print(text)
    if args.out:
        with args.out.open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return EXIT[decision]


def cmd_simulate(args: argparse.Namespace) -> int:
    text = report(100 if args.quick else 2000)
    print(text)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="regression-gate", description=__doc__)
    commands = parser.add_subparsers(required=True)

    sub = commands.add_parser("run", help="run an agent on every case, several times")
    sub.add_argument("--cases", type=Path, required=True)
    sub.add_argument("--agent", required=True, help="module:function, gets the input text")
    sub.add_argument("--trials", type=int, default=10)
    sub.add_argument("--out", type=Path, required=True)
    sub.set_defaults(handler=cmd_run)

    sub = commands.add_parser("import-otel", help="turn OTLP JSON spans into traces")
    sub.add_argument("spans", type=Path)
    sub.add_argument("--out", type=Path, required=True)
    sub.set_defaults(handler=cmd_import)

    sub = commands.add_parser("compare", help="decide whether the candidate got worse")
    sub.add_argument("baseline", type=Path)
    sub.add_argument("candidate", type=Path)
    sub.add_argument("--cases", type=Path, required=True)
    sub.add_argument("--margin", type=float, default=0.05, help="largest drop you accept")
    sub.add_argument("--alpha", type=float, default=0.05, help="accepted rate of false alarms")
    sub.add_argument("--out", type=Path, help="append the report, e.g. to $GITHUB_STEP_SUMMARY")
    sub.set_defaults(handler=cmd_compare)

    sub = commands.add_parser("simulate", help="measure false alarms and missed regressions")
    sub.add_argument("--quick", action="store_true")
    sub.add_argument("--out", type=Path)
    sub.set_defaults(handler=cmd_simulate)

    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except (InputError, ValueError) as exc:
        print(f"regression-gate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
