"""Money tests with small examples that can be checked by hand."""

import pandas as pd
import pytest

from five_factor import backtest, risk
from five_factor.config import FACTORS, changed

DAYS = 6


@pytest.fixture
def free(config):
    """Costs off, so the arithmetic is easy to follow."""
    return changed(config, **{f"costs__{name}": 0 for name in config["costs"]},
                   risk__atr_multiple=1.0, risk__trailing_stop=False)


def simulate(market, config, votes, atr=5.0):
    index = market.close.index
    table = pd.DataFrame({"AAA": votes}, index, dtype=float)
    signals = backtest.Signals({name: table for name in FACTORS}, pd.DataFrame(atr, index, ["AAA"]))
    return backtest.run(market, signals, config, index[0], index[-1])


def test_buys_at_the_next_open_not_todays_close(one_stock, free):
    market = one_stock([100, 104, 110, 110, 110, 110], [99, 104, 109, 110, 110, 110], [100, 108, 110, 110, 110, 110])
    trade = simulate(market, free, [1, 0, 0, 0, 0, 0]).trades.iloc[0]
    assert trade.entry_date == market.close.index[1]
    assert trade.entry_price == 104
    # Risk 1% of 10 lakh = 10,000 with a stop 5 away gives 2,000 shares = 2 lakh = exactly the 20% cap.
    assert trade.shares == 2000
    assert trade.profit == pytest.approx(2000 * (110 - 104))


def test_stop_fills_at_the_stop_price(one_stock, free):
    market = one_stock([100] * DAYS, [100, 100, 94, 100, 100, 100], [100] * DAYS)
    trade = simulate(market, free, [1, 0, 0, 0, 0, 0]).trades.iloc[0]
    assert (trade.exit_reason, trade.exit_price) == ("stop loss", 95)
    assert trade.profit_pct_of_equity == pytest.approx(-0.01)


def test_overnight_gap_fills_at_the_worse_open(one_stock, free):
    market = one_stock([100, 100, 80, 80, 80, 80], [100, 100, 79, 80, 80, 80], [100, 100, 82, 80, 80, 80])
    trade = simulate(market, free, [1, 0, 0, 0, 0, 0]).trades.iloc[0]
    assert trade.exit_price == 80


def test_trailing_stop_only_moves_up(one_stock, free):
    market = one_stock([100, 100, 110, 108, 108, 108], [100, 100, 110, 104, 108, 108], [100, 100, 110, 108, 108, 108])
    config = changed(free, risk__trailing_stop=True)
    assert simulate(market, config, [1, 0, 0, 0, 0, 0]).trades.iloc[0].exit_price == 105


def test_dividend_goes_only_to_overnight_holders(one_stock, free):
    flat = [100] * DAYS
    on_entry_day = one_stock(flat, flat, flat, [0, 10, 0, 0, 0, 0])
    after_entry = one_stock(flat, flat, flat, [0, 0, 10, 0, 0, 0])
    votes = [1, 0, 0, 0, 0, 0]
    assert simulate(on_entry_day, free, votes).trades.iloc[0].profit == 0
    assert simulate(after_entry, free, votes).trades.iloc[0].profit == 2000 * 10


def test_account_loss_limit_sells_and_stops_trading(one_stock, free):
    market = one_stock([100] * DAYS, [100, 100, 94, 100, 100, 100], [100] * DAYS)  # the stop costs 1%
    votes = [1] * DAYS
    assert len(simulate(market, free, votes).trades) == 2  # normally it buys again
    halted = simulate(market, changed(free, risk__max_drawdown=0.005), votes)
    assert halted.halted_on == market.close.index[2]
    assert len(halted.trades) == 1


def test_every_rupee_is_accounted_for(random_market, config):
    dates = random_market.close.index
    result = backtest.run(random_market, backtest.prepare(random_market, config), config, dates[400], dates[-1])
    assert len(result.trades) > 10
    assert result.equity.iloc[-1] == pytest.approx(result.start_capital + result.trades.profit.sum())
    assert result.exposure.max() <= 1


def test_costs_match_a_hand_calculation(config):
    # 1 lakh buy: brokerage 30 + exchange/SEBI 3.07, GST 5.9526, STT 100, stamp duty 15.
    assert risk.buy_cost(100_000, config["costs"]) == pytest.approx(154.0226)
    assert risk.sell_cost(100_000, config["costs"]) == pytest.approx(139.0226 + 15.34)


def test_position_size_limits():
    assert risk.position_size(1_000_000, 100, 10, 0.01, 0.20) == 1000
    assert risk.position_size(1_000_000, 100, 1, 0.01, 0.20) == 2000
    assert risk.position_size(1_000_000, 100, float("nan"), 0.01, 0.20) == 0
