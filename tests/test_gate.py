import itertools
import json
from math import comb
from pathlib import Path

import pytest

from regression_gate.cases import (
    InputError,
    Trace,
    count,
    failures,
    load_cases,
    load_traces,
    save_traces,
    violations,
)
from regression_gate.cli import main
from regression_gate.otel import read_otlp
from regression_gate.simulate import simulate
from regression_gate.stats import case_p_value, compare, overall_p_value

CASES = """
never:
  - not_called: delete_account
cases:
  - id: refund
    input: refund A1
    checks:
      - called: {refund: {order_id: A1}}
      - before: [look_up, refund]
      - max_calls: 3
  - id: hello
    input: hi
    checks:
      - answer_contains: Hello
      - answer_matches: "hel+o"
"""


@pytest.fixture
def cases_file(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text(CASES)
    return path


def call(name, **args):
    return {"name": name, "args": args}


GOOD = [call("look_up"), call("refund", order_id="A1")]


# statistics


def test_case_p_value_is_fishers_test():
    assert case_p_value((5, 5), (0, 5)) == pytest.approx(1 / comb(10, 5))
    assert case_p_value((0, 5), (5, 5)) == pytest.approx(1)


def test_overall_p_value_matches_brute_force():
    """Reassign every trial by hand for two small cases and count results at least as bad."""
    pairs = [((3, 3), (1, 3)), ((2, 3), (1, 3))]
    tables = []
    for (b, n), (c, m) in pairs:
        outcomes = [1] * (b + c) + [0] * (n + m - b - c)
        tables.append([sum(x) for x in itertools.combinations(outcomes, m)])
    totals = [x + y for x in tables[0] for y in tables[1]]
    assert overall_p_value(pairs) == pytest.approx(sum(t <= 2 for t in totals) / len(totals))


def suite(passed, trials, cases=20):
    return {f"c{i:02}": (passed, trials) for i in range(cases)}


def test_clear_drop_is_a_regression():
    verdict = compare(suite(10, 10), suite(7, 10))
    assert verdict.decision == "regression" and verdict.drop == pytest.approx(0.3)


def test_one_broken_case_is_found_although_the_average_barely_moves():
    candidate = {**suite(10, 10), "c07": (0, 10)}
    verdict = compare(suite(10, 10), candidate)
    assert verdict.decision == "regression"
    assert [case.case for case in verdict.cases if case.broken] == ["c07"]


def test_few_trials_are_inconclusive_not_a_pass():
    verdict = compare(suite(2, 3), suite(2, 3))
    assert verdict.decision == "inconclusive"
    assert verdict.trials_needed > 3


def test_enough_equal_trials_pass():
    assert compare(suite(38, 40), suite(38, 40)).decision == "pass"


def test_an_improvement_passes():
    assert compare(suite(5, 20), suite(20, 20)).decision == "pass"


def test_the_suggested_number_of_trials_is_enough_in_the_expected_case():
    needed = compare(suite(4, 5), suite(4, 5)).trials_needed
    n = needed - needed % 5 + 5
    assert compare(suite(n * 4 // 5, n), suite(n * 4 // 5, n)).decision == "pass"


def test_different_case_lists_are_refused():
    with pytest.raises(ValueError, match="c19"):
        compare(suite(1, 1), suite(1, 1, cases=19))


def test_error_rates_stay_within_the_promise():
    table = simulate(400)
    for rule in ("Gate, 10 trials", "Gate, 30 trials"):
        assert table[rule, "Nothing changed"]["regression"] <= 0.07
        assert table[rule, "Every case 15 points worse"]["pass"] <= 0.02
        assert table[rule, "Every case 15 points worse"]["regression"] >= 0.95
        assert table[rule, "One case of 25 broke"]["regression"] >= 0.95


# checks


def test_checks(cases_file):
    cases = load_cases(cases_file)
    assert failures(cases["refund"], Trace("refund", GOOD)) == []
    wrong_order = Trace("refund", [call("look_up"), call("refund", order_id="A2")])
    assert failures(cases["refund"], wrong_order) == ['called: {"refund": {"order_id": "A1"}}']
    assert "before" in failures(cases["refund"], Trace("refund", GOOD[::-1]))[0]
    assert "max_calls" in failures(cases["refund"], Trace("refund", GOOD * 2))[0]
    assert failures(cases["hello"], Trace("hello", [], "Why, hello!")) == []
    assert failures(cases["hello"], Trace("hello", error="boom")) == ["error: boom"]


def test_never_rules_apply_to_every_case(cases_file):
    cases = load_cases(cases_file)
    bad = Trace("hello", [call("delete_account")], "hello")
    assert violations(cases["hello"], bad) and failures(cases["hello"], bad)


@pytest.mark.parametrize(
    "text",
    [
        "cases: [",
        "cases: [{id: a}]",
        "cases: [{id: a, input: x}]",
        "cases: [{id: a, input: x, checks: [{calls: b}]}]",
        "cases: [{id: a, input: x, checks: [{before: b}]}]",
        "cases: [{id: a, input: x, checks: [{called: [b]}]}]",
        "cases: [{id: a, input: x, checks: [{max_calls: 1}]}, {id: a, input: y, checks: []}]",
    ],
)
def test_bad_case_files_are_refused(tmp_path, text):
    path = tmp_path / "c.yaml"
    path.write_text(text)
    with pytest.raises(InputError):
        load_cases(path)


def test_missing_and_unknown_cases_are_refused(cases_file):
    cases = load_cases(cases_file)
    with pytest.raises(InputError, match="no traces for refund"):
        count(cases, [Trace("hello")])
    with pytest.raises(InputError, match="unknown case"):
        count(cases, [Trace("other")])


# command line


def write(path, refund, hello="hello", trials=40):
    save_traces(path, [Trace("refund", refund), Trace("hello", [], hello)] * trials)
    return str(path)


def test_compare_exit_codes_and_report(tmp_path, cases_file, capsys):
    good = write(tmp_path / "good.jsonl", GOOD)
    bad = write(tmp_path / "bad.jsonl", GOOD[1:])
    few = write(tmp_path / "few.jsonl", GOOD, trials=2)
    tail = ["--cases", str(cases_file), "--out", str(tmp_path / "summary.md")]
    assert main(["compare", good, good, *tail]) == 0
    assert main(["compare", good, bad, *tail]) == 1
    assert "refund (broke)" in capsys.readouterr().out
    assert main(["compare", few, few, *tail]) == 3
    assert main(["compare", good, "missing.jsonl", *tail]) == 2
    assert (tmp_path / "summary.md").read_text().count("## Agent regression gate") == 3


def test_a_single_never_violation_fails_the_gate(tmp_path, cases_file, capsys):
    good = write(tmp_path / "good.jsonl", GOOD)
    traces = load_traces(tmp_path / "good.jsonl")
    traces[1].calls = [call("delete_account")]
    save_traces(tmp_path / "cand.jsonl", traces)
    args = ["compare", good, str(tmp_path / "cand.jsonl"), "--cases", str(cases_file)]
    assert main(args) == 1
    assert "must never be broken" in capsys.readouterr().out


def test_run_counts_agent_crashes_as_failures(tmp_path, cases_file, monkeypatch, capsys):
    code = (
        "def agent(text):\n    if text == 'hi': raise ValueError('x')\n    return {'calls': []}\n"
    )
    (tmp_path / "my_agent.py").write_text(code)
    monkeypatch.chdir(tmp_path)
    args = ["--cases", str(cases_file), "--trials", "2", "--out", "t.jsonl"]
    assert main(["run", "--agent", "my_agent:agent", *args]) == 0
    assert "0 of 4 trials passed" in capsys.readouterr().out
    assert load_traces(tmp_path / "t.jsonl")[1].error == "ValueError: x"
    assert main(["run", "--agent", "nope:agent", *args]) == 2


# OpenTelemetry


def span(trace, start, parent="", status=None, **attributes):
    def wrap(value):
        return {"intValue": str(value)} if isinstance(value, int) else {"stringValue": value}

    pairs = [{"key": k.replace("__", "."), "value": wrap(v)} for k, v in attributes.items()]
    out = {"traceId": trace, "startTimeUnixNano": str(start), "attributes": pairs}
    return {**out, "parentSpanId": parent, "status": status or {}}


def test_otel_import(tmp_path):
    tool = {"gen_ai__operation__name": "execute_tool"}
    arguments = {"gen_ai__tool__call__arguments": '{"order_id": "A1"}'}
    message = [{"role": "assistant", "parts": [{"type": "text", "content": "Done"}]}]
    spans = [
        span("t1", 30, "r", **tool, gen_ai__tool__name="refund", **arguments),
        span("t1", 10, eval__case="refund"),
        span("t1", 20, "r", **tool, gen_ai__tool__name="look_up"),
        span("t1", 40, "r", gen_ai__output__messages=json.dumps(message)),
        span("t2", 10, status={"code": 2, "message": "crashed"}, eval__case="hello"),
    ]
    documents = [{"resourceSpans": [{"scopeSpans": [{"spans": [s]}]}]} for s in spans]
    path = tmp_path / "spans.jsonl"
    path.write_text("\n".join(map(json.dumps, documents)))
    first, second = read_otlp(path)
    assert first.names == ["look_up", "refund"] and first.calls[1]["args"] == {"order_id": "A1"}
    assert first.answer == "Done" and second.error == "crashed"
    assert main(["import-otel", str(path), "--out", str(tmp_path / "t.jsonl")]) == 0


def test_otel_without_a_case_is_refused(tmp_path):
    path = tmp_path / "spans.json"
    path.write_text(json.dumps({"resourceSpans": [{"scopeSpans": [{"spans": [span("t", 1)]}]}]}))
    with pytest.raises(InputError, match="eval.case"):
        read_otlp(path)


def test_benchmark_false_alarm_rate():
    from benchmarks.report import false_alarm

    assert false_alarm([1.0, 1.0, 0.0]) == 0
    assert false_alarm([0.5]) == pytest.approx(0.25)


def test_scripted_agent_solves_every_case():
    root = Path(__file__).parent.parent
    cases = root / "examples" / "cases.yaml"
    from examples.scripted_agent import agent
    from regression_gate.cases import Trace, failures, load_cases

    for case in load_cases(cases).values():
        assert failures(case, Trace(case.id, **agent(case.input))) == []
