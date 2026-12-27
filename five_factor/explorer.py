"""Build explorer.html: pick a stock and a day, and see how the five votes became a decision."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .backtest import Signals
from .data import Market
from .engine import WORDS

TITLES = {
    "trend": "Trend",
    "pullback": "Pullback",
    "volume": "Volume",
    "fear": "Fear",
    "night_day": "Night-day (our own)",
}


def write(page: Path, market: Market, signals: Signals, periods: dict, config: dict) -> Path:
    template = (Path(__file__).parent / "explorer_template.html").read_text(encoding="utf-8")
    payload = json.dumps(_payload(market, signals, periods, config), separators=(",", ":"), allow_nan=False)
    page.write_text(template.replace("__DATA__", payload.replace("<", "\\u003c")), encoding="utf-8")
    return page


def _payload(market: Market, signals: Signals, periods: dict, config: dict) -> dict:
    return {
        "factors": [
            {"name": TITLES[name], "words": {str(vote): text for vote, text in WORDS[name].items()}}
            for name in signals.votes
        ],
        "entry": config["decision"]["entry"],
        "exit": config["decision"]["exit"],
        "periods": [_period(name, market, signals, period) for name, period in periods.items()],
    }


def _period(name: str, market: Market, signals: Signals, period: dict) -> dict:
    result = period["result"]
    dates = result.equity.index
    decisions = result.decisions.pivot(index="date", columns="stock", values="decision")
    scores = result.decisions.pivot(index="date", columns="stock", values="score")
    stocks = {}
    for stock in market.close:
        trades = result.trades[result.trades.stock == stock]
        stocks[stock] = {
            "close": market.close.loc[dates, stock].round(2).tolist(),
            "votes": [votes.loc[dates, stock].astype(int).tolist() for votes in signals.votes.values()],
            "score": scores[stock].round(2).tolist(),
            "decision": decisions[stock].tolist(),
            "trades": [_trade(trade, dates) for trade in trades.itertuples()],
        }
    label = {
        "development": "2018-2023: rules chosen here",
        "validation": "2024: check",
        "test": "2025-2026: unseen data",
    }.get(name, name)
    return {"label": label, "dates": [str(day.date()) for day in dates], "stocks": stocks}


def _trade(trade, dates: pd.DatetimeIndex) -> dict:
    why = "score fell" if trade.exit_reason.startswith("score") else trade.exit_reason.split(";")[0]
    return {
        "in": dates.get_loc(trade.entry_date),
        "out": dates.get_loc(trade.exit_date),
        "buy": round(trade.entry_price, 2),
        "sell": round(trade.exit_price, 2),
        "shares": trade.shares,
        "profit": round(trade.profit),
        "why": why,
    }
