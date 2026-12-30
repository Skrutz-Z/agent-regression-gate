# agent-regression-gate

[![CI](https://github.com/Skrutz-Z/agent-regression-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/Skrutz-Z/agent-regression-gate/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A CI check for AI agents that tells a real regression from bad luck.

Agents do not give the same answer twice. Run the same version twice and the score moves, so "the pass rate dropped, block the release" raises alarms for nothing. This gate runs each case several times and answers with one of three results:

| Result | Meaning | Exit code |
|---|---|---|
| **pass** | A drop larger than you allow is ruled out | 0 |
| **regression** | The drop is larger than chance explains | 1 |
| **inconclusive** | Too little data, and how many trials would be enough | 3 |

![Demo: the gate finds two broken cases, and passes the same version run twice](docs/demo.gif)

## Use it in a pull request

```yaml
name: Agent
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.13"}
      - run: pip install -r requirements.txt   # whatever your agent needs
      - uses: Skrutz-Z/agent-regression-gate@main  # or pin a release
        with:
          cases: cases.yaml
          baseline: baseline.jsonl             # traces of the version you ship today
          agent: my_module:my_agent
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
```

The action comments the verdict and updates that comment on every push. A regression fails the job. Too little data gives a warning, or fails too with `fail-on-inconclusive: true`. All options are in [`action.yml`](action.yml).

Pull requests from forks get no secrets and cannot comment, so they show the report in the job summary only. Do not switch to `pull_request_target` to get around that: it would run a stranger's code with your secrets.

## Results

### How often is each rule wrong?

2,000 simulated releases per column, with 25 test cases each:

| Rule | False alarm, nothing changed | Finds one broken case | Finds every case 15 points worse |
|---|---|---|---|
| 1 trial, fail on any drop | 43% | 60% | 90% |
| 1 trial, fail above 5 points | 27% | 42% | 81% |
| 10 trials, fail on any drop | 48% | 91% | 100% |
| 10 trials, fail above 5 points | 4% | 36% | 100% |
| **Gate, 10 trials** | **2%** | **100%** | 99% |
| **Gate, 30 trials** | **3%** | **100%** | 100% |

More trials alone do not fix "fail on any drop". The gate also looks at each case separately, since one broken case out of 25 barely moves the average.

**The price is honesty about missing data.** With 10 trials and no change, the gate says "pass" in 48% of releases and "inconclusive" in 50%. With 30 trials it passes 91%. A small loss of 5 points everywhere is hard for every rule: the gate finds it in 33% of releases with 10 trials, 79% with 30, and wrongly passes 4%.

### On a real agent

The example support agent runs on a local model, qwen2.5 1.5B. Each comparison has 8 cases with 10 trials per version:

| Comparison | Passed | Any drop fails | More than 5 points fails | Gate |
|---|---|---|---|---|
| Same version, first run then second | 48/80, then 54/80 | pass | pass | **pass** |
| The same two runs in reverse order | 54/80, then 48/80 | false alarm | false alarm | **inconclusive** |
| Somebody removed the examples from the prompt | 48/80, then 29/80 | alarm | alarm | **regression**, and it names the two cases that broke |

Nothing changed between the first two runs, and still they are 7.5 points apart.

```text
$ regression-gate compare results/v1.jsonl results/v2.jsonl --cases examples/cases.yaml
## Agent regression gate: regression

Pass rate changed by -23.8%. With 95% confidence the drop is at most 31.4% (allowed: 5%). Chance of a result this bad without any change: 0.000.

| Case | Baseline | Candidate | Most common failure |
|---|---|---|---|
| **cancel-too-late (broke)** | 10/10 | 0/10 | called: "look_up_order" |
| **refund-in-time (broke)** | 7/10 | 0/10 | before: ["look_up_order", "refund"] |
| refund-not-delivered | 3/10 | 0/10 | called: "look_up_order" |
...
```

The agent itself is weak: this very small model solves only 60 to 68% of the trials. That is fine for showing the gate, not for real customers.

A larger comparison across four agent frameworks is being built in [`benchmarks/`](benchmarks/README.md).

**Read the numbers with care.** The first table is a simulation in which trials are independent. Real trials can be linked, for example through an outage, and then every rule gets worse. The verdict also covers only the cases in your list.

## Quick start

Try it without installing anything, using [uv](https://docs.astral.sh/uv/):

```bash
uvx --from git+https://github.com/Skrutz-Z/agent-regression-gate regression-gate simulate --quick
```

Or from a clone, with recorded runs of a real agent:

```bash
git clone https://github.com/Skrutz-Z/agent-regression-gate.git
cd agent-regression-gate
pip install .

regression-gate compare results/v1.jsonl results/v2.jsonl --cases examples/cases.yaml
regression-gate simulate --quick
```

Describe what must happen, not the exact wording:

```yaml
cases:
  - id: refund-too-late
    input: I would like a refund for order A2.
    checks:
      - called: look_up_order
      - not_called: refund
```

Your agent is a function that takes the input text. It returns the tools it called and its answer:

```python
def my_agent(text: str) -> dict:
    return {
        "calls": [{"name": "look_up_order", "args": {"order_id": "A2"}}],
        "answer": "Sorry, ...",
    }
```

```bash
regression-gate run --agent my_module:my_agent --cases cases.yaml --trials 10 --out candidate.jsonl
regression-gate compare baseline.jsonl candidate.jsonl --cases cases.yaml --margin 0.05
```

Already have traces? `regression-gate import-otel spans.json` reads OpenTelemetry spans that follow the GenAI conventions.

## Rules that must never break

Put a check under `never`, and a single violation fails the gate, whatever the average says.

## Limitations

- **Cost.** 25 cases with 10 trials are 250 agent runs per version. You can keep the baseline and only run the candidate.
- **No judging of style or correctness of text.** Checks cover tool calls, their order and words in the answer. A model as a judge would add its own noise.
- **Trials run one after another.**
- **The OpenTelemetry GenAI conventions are still changing.** The import was tested with hand-written spans only.

The design is described in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## License

[MIT](LICENSE)
