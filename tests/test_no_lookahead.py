"""The most important tests: the system must not be able to see the future."""

import pandas as pd
import pytest

from five_factor import backtest, factors


@pytest.mark.parametrize("day", [450, 601, 750])
def test_votes_do_not_change_when_the_future_is_hidden(random_market, config, day):
    date = random_market.close.index[day]
    everything = factors.compute(random_market, config["factors"])
    only_past = factors.compute(random_market.until(date), config["factors"])
    for name in everything:
        assert everything[name].loc[date].notna().all(), name
        pd.testing.assert_series_equal(everything[name].loc[date], only_past[name].loc[date])


def test_changing_future_prices_does_not_change_past_results(random_market, config):
    dates = random_market.close.index
    cut = dates[700]
    tables = {name: table.copy() for name, table in vars(random_market).items()}
    for name in ("open", "high", "low", "close"):
        tables[name].loc[dates[701]:] *= 0.5
    altered = type(random_market)(**tables)
    before, after = (
        backtest.run(m, backtest.prepare(m, config), config, dates[400], dates[-1], log_decisions=True)
        for m in (random_market, altered)
    )
    assert len(before.trades) > 0
    pd.testing.assert_series_equal(before.equity.loc[:cut], after.equity.loc[:cut])
    old, new = (r.decisions[r.decisions.date <= cut] for r in (before, after))
    pd.testing.assert_frame_equal(old, new)
