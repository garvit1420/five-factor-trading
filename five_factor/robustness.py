"""Harder questions about a finished backtest. Nothing here can change a rule."""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest, engine, metrics, risk
from .backtest import Result, Signals
from .data import Market


def audit(market: Market, result: Result, config: dict) -> dict:
    """Check every trade again from raw prices, without using the simulator's own bookkeeping.

    Raises an error if a fill was impossible, had no BUY decision the day before, or has the wrong profit.
    """
    costs, dates = config["costs"], market.close.index
    decisions = result.decisions.set_index(["date", "stock"]).decision
    total = 0.0
    for trade in result.trades.itertuples():
        place = f"{trade.stock} bought {trade.entry_date.date()}"
        day_before = dates[dates.get_loc(trade.entry_date) - 1]
        if decisions[(day_before, trade.stock)] != engine.BUY:
            raise AssertionError(f"{place}: no BUY decision the day before")
        if not np.isclose(trade.entry_price, market.open.at[trade.entry_date, trade.stock] * (1 + costs["slippage"])):
            raise AssertionError(f"{place}: entry is not the opening price")
        exit_price = trade.exit_price / (1 - costs["slippage"])
        low, high = (table.at[trade.exit_date, trade.stock] for table in (market.low, market.high))
        if not low * 0.9999 <= exit_price <= high * 1.0001:
            raise AssertionError(f"{place}: exit price never traded that day")
        held = (dates > trade.entry_date) & (dates <= trade.exit_date)
        bought, sold = trade.shares * trade.entry_price, trade.shares * trade.exit_price
        profit = (
            sold
            - bought
            - risk.buy_cost(bought, costs)
            - risk.sell_cost(sold, costs)
            + trade.shares * market.dividends.loc[held, trade.stock].sum()
        )
        if not np.isclose(profit, trade.profit, atol=0.01):
            raise AssertionError(f"{place}: profit should be {profit:.2f}, not {trade.profit:.2f}")
        total += profit
    if not np.isclose(result.start_capital + total, result.equity.iloc[-1], atol=1):
        raise AssertionError("trade profits do not add up to the final account value")
    return {"trades_checked": len(result.trades), "problems": 0}


def timing_luck(market: Market, signals: Signals, config: dict, period: str, runs: int = 200, seed: int = 7) -> dict:
    """Compare the real result with the same votes moved to the wrong dates.

    Moving all votes together keeps how often they occur and how they relate to each other,
    but breaks their link with the prices that follow.
    """
    start, end = config["periods"][period]
    days = market.close.loc[str(config["periods"]["development"][0]) :].index
    rng = np.random.default_rng(seed)
    returns = []
    for shift in rng.integers(60, len(days) - 60, size=runs):
        moved = {
            name: pd.DataFrame(np.roll(votes.loc[days].to_numpy(), shift, axis=0), days, votes.columns)
            for name, votes in signals.votes.items()
        }
        trial = backtest.run(market, Signals(moved, signals.atr), config, start, end)
        returns.append(trial.equity.iloc[-1] / trial.start_capital - 1)
    real = backtest.run(market, signals, config, start, end)
    actual = real.equity.iloc[-1] / real.start_capital - 1
    return {
        "runs": runs,
        "actual_return": float(actual),
        "median_random_return": float(np.median(returns)),
        "share_of_random_runs_beaten": float(np.mean(np.array(returns) < actual)),
        "random_returns": [round(float(value), 4) for value in returns],
    }


def same_exposure(hold: pd.Series, capital: float, invested: float) -> dict:
    """Buy and hold with only as much money in the market as our system used on average."""
    returns = metrics.daily_returns(hold, capital) * invested
    return metrics.curve(capital * (1 + returns).cumprod(), capital)


def worst_fall(system: pd.Series, hold: pd.Series) -> dict:
    """What did the system do while buy and hold had its worst fall of the period?"""
    bottom = (hold / hold.cummax() - 1).idxmin()
    top = hold.loc[:bottom].idxmax()
    return {
        "from": str(top.date()),
        "to": str(bottom.date()),
        "buy_and_hold": float(hold[bottom] / hold[top] - 1),
        "system": float(system[bottom] / system[top] - 1),
    }
