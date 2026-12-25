# Contributing

Bug reports, new checks and trace formats are welcome.

## Setup

```bash
pip install -e ".[dev]"
ruff check . && ruff format . && pytest -q
```

## Changing the statistics

Run `regression-gate simulate` before and after. The false alarm rate under "Nothing changed" must stay at or below 5%, and so must the pass rate when the true drop equals the margin.

## Commit messages

Use the imperative mood and keep the summary short, for example "Share the error budget between both tests".
