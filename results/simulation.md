# Simulation

2000 simulated comparisons per cell, 25 cases. Each cell shows how often the rule
reported a regression, then how often it said pass. The rest is inconclusive.

| Rule | Nothing changed | Every case 5 points worse | Every case 15 points worse | One case of 25 broke |
|---|---|---|---|---|
| 1 trial, fail on any drop | 43% / 57% | 65% / 35% | 90% / 10% | 60% / 40% |
| 1 trial, fail above 5 points | 27% / 73% | 47% / 53% | 81% / 19% | 42% / 58% |
| 10 trials, fail on any drop | 48% / 52% | 95% / 5% | 100% / 0% | 91% / 9% |
| 10 trials, fail above 5 points | 4% / 96% | 52% / 48% | 100% / 0% | 36% / 64% |
| Gate, 10 trials | 2% / 48% | 33% / 4% | 99% / 0% | 100% / 0% |
| Gate, 30 trials | 3% / 91% | 79% / 4% | 100% / 0% | 100% / 0% |
