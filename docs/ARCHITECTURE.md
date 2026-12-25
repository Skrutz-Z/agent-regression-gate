# Architecture

```text
cases.yaml + agent --> run --> traces (JSONL) --+
OpenTelemetry spans --> import-otel ------------+--> checks --> passes per case --> compare --> verdict
```

| Module | Job |
|---|---|
| `cases.py` | Cases, traces and the checks between them |
| `stats.py` | From passes per case to a verdict |
| `otel.py` | Reads OTLP JSON spans that follow the GenAI conventions |
| `simulate.py` | Measures how often each rule is wrong |

## Three outcomes

A test that finds no significant difference has not shown that nothing changed. It may just have had too little data. So "pass" needs its own evidence:

- **regression**: the drop is larger than chance explains
- **pass**: a drop larger than the margin is ruled out
- **inconclusive**: neither, with an estimate of how many trials would settle it

## The calculation

Trials are only compared within their own case. If nothing changed, the passes of a case are spread over both versions at random, which gives a hypergeometric distribution. Combining those of all cases gives the exact distribution of the total, with no simulation or bell curve. The p-value is read from it.

A second test looks at each case alone, because one broken case out of 25 barely moves the average. Testing many cases raises the odds of a false alarm, so the limit is divided by the number of cases. The two tests share the 5% error budget, half each.

To pass, the 95% upper bound of the drop must lie below the margin. This bound uses a normal approximation. Half a pass and half a failure are added to each case, since 5 out of 5 does not prove a rate of 100%.

## What the numbers cover

The cases are treated as a fixed list. The verdict is about *these* cases, and says nothing about requests your list does not contain.

## Rules without statistics

Some actions are unacceptable even once. Checks under `never` fail the gate on a single violation, however good the average is.

## Few trials cannot find a single broken case

With 25 cases, one case has to reach p ≤ 0.001. Going from 5 of 5 to 0 of 5 gives p = 0.004, which is not enough. Even 6 trials stay just above the limit, and 7 are the first that can reach it. This is why the default is 10.
