"""Cases, traces and the checks that turn a trace into pass or fail."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .stats import Counts


class InputError(ValueError):
    """A cases file or trace file cannot be used."""


@dataclass
class Trace:
    """What one trial did: the tools it called, in order, and what it said."""

    case: str
    calls: list[dict[str, Any]] = field(default_factory=list)
    answer: str = ""
    error: str = ""

    @property
    def names(self) -> list[str]:
        return [call["name"] for call in self.calls]


@dataclass
class Case:
    id: str
    input: str
    checks: list[dict[str, Any]]
    never: list[dict[str, Any]]


def _matches(call: dict[str, Any], want: Any) -> bool:
    """`want` is a tool name, or {tool: {argument: value}} to look at arguments as well."""
    if isinstance(want, str):
        return call["name"] == want
    [(name, arguments)] = want.items()
    actual = call.get("args") or {}
    return call["name"] == name and all(actual.get(k) == v for k, v in (arguments or {}).items())


def _before(trace: Trace, pair: list[Any]) -> bool:
    """Every call of the second is preceded by a call of the first."""
    first, second = pair
    for index, call in enumerate(trace.calls):
        if _matches(call, second):
            return any(_matches(earlier, first) for earlier in trace.calls[:index])
    return True


CHECKS = {
    "called": lambda trace, want: any(_matches(call, want) for call in trace.calls),
    "not_called": lambda trace, want: not any(_matches(call, want) for call in trace.calls),
    "before": _before,
    "max_calls": lambda trace, limit: len(trace.calls) <= limit,
    "answer_contains": lambda trace, text: str(text).lower() in trace.answer.lower(),
    "answer_matches": lambda trace, pattern: bool(re.search(pattern, trace.answer, re.I)),
}


def _validate(check: Any, where: str) -> dict[str, Any]:
    if not isinstance(check, dict) or len(check) != 1 or next(iter(check)) not in CHECKS:
        raise InputError(f"{where}: {check!r} is not a check. Use one of {', '.join(CHECKS)}")
    [(kind, want)] = check.items()
    tools = {"called": [want], "not_called": [want], "before": want}.get(kind, [])
    if kind == "before" and (not isinstance(want, list) or len(want) != 2):
        raise InputError(f"{where}: before needs a list of two tools")
    for tool in tools:
        if not isinstance(tool, str) and not (isinstance(tool, dict) and len(tool) == 1):
            raise InputError(f"{where}: {tool!r} must be a tool name or one tool with arguments")
    return check


def load_cases(path: Path) -> dict[str, Case]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        shared = raw.get("never") or []
        entries = raw["cases"]
        cases: dict[str, Case] = {}
        for entry in entries:
            name = str(entry["id"])
            if name in cases:
                raise InputError(f"{path}: case {name!r} is defined twice")
            checks = [_validate(c, name) for c in entry.get("checks") or []]
            never = [_validate(c, name) for c in [*shared, *(entry.get("never") or [])]]
            if not checks and not never:
                raise InputError(f"{path}: case {name!r} checks nothing")
            cases[name] = Case(name, str(entry["input"]), checks, never)
    except (OSError, yaml.YAMLError, KeyError, TypeError, AttributeError) as exc:
        raise InputError(f"{path}: {type(exc).__name__}: {exc}") from None
    return cases


def failures(case: Case, trace: Trace) -> list[str]:
    """Checks this trace did not meet. Empty means the trial passed."""
    if trace.error:
        return [f"error: {trace.error}"]
    found = []
    for check in [*case.checks, *case.never]:
        [(kind, want)] = check.items()
        if not CHECKS[kind](trace, want):
            found.append(f"{kind}: {json.dumps(want)}")
    return found


def violations(case: Case, trace: Trace) -> list[str]:
    """Broken `never` rules. One of these is too many, whatever the statistics say."""
    return [
        f"{kind}: {json.dumps(want)}"
        for check in case.never
        for kind, want in check.items()
        if not CHECKS[kind](trace, want)
    ]


def count(cases: dict[str, Case], traces: Iterable[Trace]) -> dict[str, Counts]:
    counts = {}
    for trace in traces:
        if trace.case not in cases:
            raise InputError(f"the traces contain an unknown case {trace.case!r}")
        passed, trials = counts.get(trace.case, (0, 0))
        counts[trace.case] = (passed + (not failures(cases[trace.case], trace)), trials + 1)
    if missing := sorted(cases.keys() - counts.keys()):
        raise InputError(f"there are no traces for {', '.join(missing)}")
    return counts


def save_traces(path: Path, traces: Iterable[Trace]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for trace in traces:
            handle.write(json.dumps(asdict(trace)) + "\n")


def load_traces(path: Path) -> list[Trace]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        return [Trace(**json.loads(line)) for line in lines if line.strip()]
    except (OSError, ValueError, TypeError) as exc:
        raise InputError(f"{path}: {exc}") from None
