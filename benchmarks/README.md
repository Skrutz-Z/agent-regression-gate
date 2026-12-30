# Framework benchmark

The same support agent in LangChain, OpenAI Agents SDK, Pydantic AI and smolagents, with the same model, prompt, tools and cases. Each one runs **twice with nothing changed**. A good release check should not raise an alarm between the two runs.

This measures how much results move by chance. It is not a ranking of the frameworks: eight cases and one small model are far too little for that.

## Run it

Start the workflow *Framework benchmark* in the Actions tab. It needs no key. Or run it locally with [Ollama](https://ollama.com):

```bash
pip install -e . -r benchmarks/requirements.txt
ollama pull qwen2.5:7b-instruct
export BENCH_MODEL=qwen2.5:7b-instruct
python benchmarks/run.py langchain --trials 10
python benchmarks/report.py
```

## Pilot with a 1.5B model

| Framework | First run | Second run | Flaky cases | One trial, fail on any drop: false alarms | Gate, same version twice |
|---|---|---|---|---|---|
| langchain | 3/80 | 4/80 | 1 of 8 | 23% | inconclusive |
| openai-agents | 6/80 | 6/80 | 2 of 8 | 26% | inconclusive |
| pydantic-ai | 13/80 | 10/80 | 2 of 8 | 23% | inconclusive |

`qwen2.5:1.5b-instruct` fails most cases in every framework, so there is little left to go wrong between runs. smolagents was stopped after 39 minutes without finishing. The pilot shows that this model is too weak for the task, and nothing more, so the default is now a 7B model. Traces are attached to [the run](https://github.com/Skrutz-Z/agent-regression-gate/actions/runs/52673334931).

The false alarm column is calculated from the pass rates of both runs together: how often one trial per case would show a drop although nothing changed.
