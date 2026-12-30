"""Run one framework twice on the same cases, with nothing changed in between.

python benchmarks/run.py langchain --trials 10 --out results/frameworks
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from support_agents import AGENTS

from regression_gate.cases import Trace, load_cases, save_traces

CASES = Path(__file__).parent.parent / "examples" / "cases.yaml"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("framework", choices=AGENTS)
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("results/frameworks"))
    args = parser.parse_args()
    cases, agent = load_cases(CASES), AGENTS[args.framework]
    args.out.mkdir(parents=True, exist_ok=True)
    for run in ("first", "second"):
        traces = []
        for trial in range(args.trials):
            started = time.perf_counter()
            for case in cases.values():
                try:
                    traces.append(Trace(case.id, **agent(case.input)))
                except Exception as exc:  # a crash of the agent is a failed trial
                    message = str(exc).splitlines()[0][:200] if str(exc) else ""
                    traces.append(Trace(case.id, error=f"{type(exc).__name__}: {message}"))
            seconds = time.perf_counter() - started
            print(f"{run} run, trial {trial + 1}: {seconds:.0f}s", file=sys.stderr, flush=True)
        save_traces(args.out / f"{args.framework}-{run}.jsonl", traces)


if __name__ == "__main__":
    main()
