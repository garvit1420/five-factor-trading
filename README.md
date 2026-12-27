# Five-Factor Trading Decision System

[![tests](https://github.com/garvit1420/five-factor-trading/actions/workflows/tests.yml/badge.svg?branch=dev)](https://github.com/garvit1420/five-factor-trading/actions/workflows/tests.yml)

**See it without installing anything:** [decision explorer](https://garvit1420.github.io/five-factor-trading/reports/explorer.html),
[full report](https://garvit1420.github.io/five-factor-trading/reports/report.html) and
[one-page summary](docs/one_page.pdf).

Each day after the market closes, the system looks at 12 large NSE stocks. Five factors vote on each one,
and it decides to **buy, sell, hold or stay out**, with a written reason. It then shows how those decisions
would have performed from 2018 onwards, after costs.

It uses historical data only. No real money is involved, and this is not investment advice.

## Result

| Period | System | Buy and hold | System's largest fall | Buy and hold's largest fall |
|---|---|---|---|---|
| 2018-2023, rules chosen here | +42.9% | +137.4% | -12.4% | -36.3% |
| 2024, check | +1.0% | +6.8% | -8.5% | -9.4% |
| **2025-2026, unseen** | **-1.4%** | **+6.5%** | **-10.4%** | **-17.3%** |

The system fell less than the market but did not make money on unseen data. In the 2020 crash it fell 3.0% while buy
and hold fell 36.3%. Even so, simply investing less would have returned more in all three periods, and our unseen
result beat only about 60% of 200 runs with the votes moved to wrong dates.

## Run it

You need Python 3.12 and an internet connection for the first run.

```
python -m venv .venv
.venv\Scripts\activate            # Windows
source .venv/bin/activate         # Mac or Linux
pip install -r requirements.txt

python run.py                     # rule search, factor checks, 2018-2023 and 2024
python run.py --final             # the same, plus the sealed 2025-26 test
python -m pytest                  # tests, no internet needed
```

Open `reports/explorer.html` to look at any decision, and `reports/report.html` for the full report. The same folder
has every trade and every daily decision as CSV.

## The five factors

Each factor votes +1, 0 or -1. The score is their average.

| Factor | Question it asks | Why we chose it |
|---|---|---|
| Trend | Is the price clearly above its 200-day average? | Avoid buying long declines |
| Pullback | Did the stock drop more than usual this week? | Short, sharp falls in large stocks often recover |
| Volume | Do more shares trade on rising days than on falling days? | Shows whether buyers or sellers are more active |
| Fear | Is India VIX low or high compared with its past year? | Take less risk when the whole market is nervous |
| Night-day (our own) | Are buyers strong overnight while daytime traders sell? | See below |

**Where night-day came from.** A day's price move has two parts: overnight (close to open) and daytime (open
to close). [Akbas, Boehmer, Jiang and Koch (2022)](https://econpapers.repec.org/RePEc:eee:jfinec:v:145:y:2022:i:3:p:850-875)
found that a stronger tug of war between the two predicted higher returns. A
[study of China](https://ideas.repec.org/a/eee/pacfin/v74y2022ics0927538x22001044.html) did not find this, so it was
worth testing in India. Our version compares each stock's gap with its own past year.

## Rules

- **Buy** at the next open when the score is 0.4 or more.
- **Sell** at the next open when the score is -0.2 or less, or during the day if the stop is hit.
- **Size:** a trade loses about 1% of the account if its stop is hit, and no stock is more than 20% of the account.
- **Monthly target:** 2%. Once it is met, new trades risk half as much for the rest of the month.
- **Account limit:** trades get smaller after a 7.5% fall. At 15% everything is sold and trading stops.

Every number is in `config.yaml`.

## How we keep the test honest

- A decision at today's close is filled at tomorrow's open. Tests hide the future and check that nothing changes.
- Rules are chosen on 2018-2023 only. 2024 is a check, and 2025-26 stayed sealed until the rules were final.
- Opening the sealed data writes to `test_ledger.json`. If a rule changes afterwards, the report says so.
- Separate code checks every trade again from raw prices. The run fails if one does not match.
- The report shows all 24 rule combinations we tried. `RESEARCH_LOG.md` covers the version that failed.

## Code map

| File | Job |
|---|---|
| `data.py` | Download, cache and clean prices |
| `factors.py` | The five votes |
| `engine.py` | Score, decision and reason |
| `risk.py` | Position size, costs, price range |
| `backtest.py` | Day-by-day simulation |
| `experiments.py` | Rule search and "did it help?" checks |
| `robustness.py` | Trade audit, luck test, crash and equal-investment comparisons |
| `metrics.py`, `report.py`, `explorer.py` | Numbers, HTML report and decision explorer |
| `seal.py` | Record of when the final test was opened |
