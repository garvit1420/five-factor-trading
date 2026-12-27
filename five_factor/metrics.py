"""Performance numbers. Sharpe uses a zero risk-free rate and idle cash earns nothing."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import Result

DAYS = 252


def daily_returns(equity: pd.Series, capital: float) -> pd.Series:
    """Include day one by measuring it from the starting capital."""
    return equity / equity.shift(fill_value=capital) - 1


def monthly_returns(equity: pd.Series, capital: float) -> pd.Series:
    month_end = equity.groupby(equity.index.to_period("M")).last()
    return month_end / month_end.shift(fill_value=capital) - 1


def yearly_returns(equity: pd.Series, capital: float) -> pd.Series:
    year_end = equity.groupby(equity.index.year).last()
    return year_end / year_end.shift(fill_value=capital) - 1


def curve(equity: pd.Series, capital: float) -> dict:
    returns = daily_returns(equity, capital)
    spread = returns.std()
    peak = equity.cummax().clip(lower=capital)
    total = equity.iloc[-1] / capital - 1
    return {
        "total_return": float(total),
        "yearly_return": float((1 + total) ** (DAYS / len(equity)) - 1),
        "sharpe": float(returns.mean() / spread * np.sqrt(DAYS)) if spread > 0 else 0.0,
        "max_drawdown": float((equity / peak - 1).min()),
    }


def summary(result: Result, config: dict) -> dict:
    """All headline numbers for one strategy run, including results against the targets."""
    risk, trades = config["risk"], result.trades
    months = monthly_returns(result.equity, result.start_capital)
    numbers = curve(result.equity, result.start_capital) | {
        "average_invested": float(result.exposure.mean()),
        "costs_paid": float(result.costs_paid),
        "months": len(months),
        "months_target_met": int((months >= risk["monthly_target"]).sum()),
        "halted_on": str(result.halted_on.date()) if result.halted_on is not None else None,
        "trades": len(trades),
    }
    if len(trades):
        wins, losses = trades.profit[trades.profit > 0], trades.profit[trades.profit <= 0]
        numbers |= {
            "win_rate": float(len(wins) / len(trades)),
            "average_win": float(wins.mean()) if len(wins) else 0.0,
            "average_loss": float(losses.mean()) if len(losses) else 0.0,
            "profit_factor": float(wins.sum() / -losses.sum()) if losses.sum() < 0 else None,
            "worst_trade_pct_of_equity": float(trades.profit_pct_of_equity.min()),
            "trades_beyond_risk_limit": int((trades.profit_pct_of_equity < -risk["risk_per_trade"]).sum()),
        }
    return numbers


def sharpe_range(equity: pd.Series, capital: float, block: int = 20, draws: int = 2000, seed: int = 7) -> tuple:
    """95% range for Sharpe from resampling 20-day blocks, which keeps short-term patterns intact."""
    returns = daily_returns(equity, capital).to_numpy()
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(returns) - block + 1, size=(draws, int(np.ceil(len(returns) / block))))
    index = (starts[..., None] + np.arange(block)).reshape(draws, -1)[:, : len(returns)]
    sample = returns[index]
    spread = sample.std(axis=1)
    values = np.divide(sample.mean(axis=1), spread, out=np.zeros(draws), where=spread > 0) * np.sqrt(DAYS)
    return tuple(float(x) for x in np.percentile(values, [2.5, 97.5]))
