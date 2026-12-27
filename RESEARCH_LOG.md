# Research log

Every round of rule changes, including the one that failed. All numbers are from development data
(2018-2023) and include costs. "Median" is the median of the same 24 rule combinations.

## Round 1: trend, momentum, volume, fear, night-day

- The first settings turned 10.00 lakh into 9.86 lakh and hit the 15% account loss limit in August 2019.
- Across 24 combinations, 21 hit that limit. The best one had a Sharpe of 0.78.
- 71 of the first 83 trades ended at a stop. The stop was too tight for factors that look months ahead.
- Trend and momentum both measured the long-run direction, so one idea had two votes.

## Round 2: two changes, each with a reason

1. Trade smaller after a 7.5% drawdown, so the hard limit is harder to reach.
2. Replace momentum with a one-week pullback, because these large stocks tended to recover after falls.

| Factors | Smaller size in drawdown | Median Sharpe | Best Sharpe | Hit loss limit |
|---|---|---|---|---|
| With momentum | no | -0.06 | 0.78 | 21 of 24 |
| With momentum | yes | 0.07 | 0.60 | 14 of 24 |
| With pullback | no | 0.60 | 1.08 | 7 of 24 |
| **With pullback** | **yes** | **0.49** | **0.92** | **4 of 24** |

We chose the last row. It gives up some Sharpe for fewer account shutdowns.
The rules then came from the best of its 24 combinations. The top four are neighbours with similar results.

## Validation (2024)

The system made 1.0% while buy and hold made 6.8%. We did not change anything after seeing this.

## How much to trust this

Two rounds and 96 runs on the same data make the development result look better than it really is.
