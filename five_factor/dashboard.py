"""Build dashboard.html, an interactive view of the finished run. It needs no server."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pandas as pd

from .backtest import Signals
from .data import Market
from .engine import WORDS

FACTORS = {
    "trend": ("Trend", "Is the price clearly above its 200-day average?"),
    "pullback": ("Pullback", "Did the stock drop more than usual this week?"),
    "volume": ("Volume", "Do more shares trade on rising days than on falling days?"),
    "fear": ("Fear", "Is India VIX low or high compared with its past year?"),
    "night_day": ("Night-day (our own)", "Are buyers strong overnight while daytime traders sell?"),
}
PERIODS = {
    "development": ("2018-2023: rules chosen here", "2018-2023, where the rules were chosen"),
    "validation": ("2024: check", "2024, a check that changed nothing"),
    "test": ("2025-2026: unseen data", "2025-2026, unseen until the rules were final"),
}


def write(page: Path, market: Market, signals: Signals, sections: dict) -> Path:
    """``sections`` is the dictionary built in cli.py, shared with report.py."""
    here = Path(__file__).parent
    font = base64.b64encode((here / "fonts" / "geist.woff").read_bytes()).decode()
    template = (here / "dashboard_template.html").read_text(encoding="utf-8").replace("__FONT__", font)
    payload = json.dumps(_payload(market, signals, sections), separators=(",", ":"), allow_nan=False)
    page.write_text(template.replace("__DATA__", payload.replace("<", "\\u003c")), encoding="utf-8")
    return page


def _payload(market: Market, signals: Signals, s: dict) -> dict:
    config = s["config"]
    return {
        "entry": config["decision"]["entry"], "exit": config["decision"]["exit"],
        "capital": config["risk"]["capital"], "target": config["risk"]["monthly_target"],
        "factors": [_factor(name, s) for name in signals.votes],
        "periods": [_period(name, market, signals, period) for name, period in s["periods"].items()],
        "search": _records(s["search"].drop(columns=["halted_on", "enough_trades"])),
        "luck": s["luck"], "seal": s["seal"], "quality": s["quality"],
    }


def _factor(name: str, s: dict) -> dict:
    """``helped`` is the Sharpe ratio lost when the factor is removed."""
    title, question = FACTORS[name]
    tables = {"development": s["ablation"], "test": s["test_ablation"]}
    return {
        "name": title, "question": question, "words": {str(vote): text for vote, text in WORDS[name].items()},
        "helped": {period: round(-float(table.sharpe_change[f"without {name}"]), 3)
                   for period, table in tables.items() if table is not None},
        "evidence": {key: round(float(value), 4) for key, value in s["evidence"].loc[name].items()},
    }


def _period(name: str, market: Market, signals: Signals, period: dict) -> dict:
    result, dates = period["result"], period["result"].equity.index
    decisions = result.decisions.pivot(index="date", columns="stock", values="decision")
    scores = result.decisions.pivot(index="date", columns="stock", values="score")
    label, sentence = PERIODS[name]
    return {
        "key": name, "label": label, "sentence": sentence, "dates": [str(day.date()) for day in dates],
        "equity": period["equity"].round().tolist(), "hold": period["hold_equity"].round().tolist(),
        "strategy": period["strategy"], "benchmark": period["benchmark"], "nifty": period["nifty"],
        "same_exposure": period["same_exposure"], "worst_fall": period["worst_fall"], "audit": period["audit"],
        "months": {str(month): round(float(value), 4) for month, value in period["monthly"].items()},
        "stocks": {
            stock: {
                "close": market.close.loc[dates, stock].round(2).tolist(),
                "votes": [votes.loc[dates, stock].astype(int).tolist() for votes in signals.votes.values()],
                "score": scores[stock].round(2).tolist(), "decision": decisions[stock].tolist(),
            } for stock in market.close
        },
        "trades": [_trade(trade, dates) for trade in result.trades.itertuples()],
    }


def _trade(trade, dates: pd.DatetimeIndex) -> dict:
    why = "score fell" if trade.exit_reason.startswith("score") else trade.exit_reason.split(";")[0]
    return {"stock": trade.stock, "in": dates.get_loc(trade.entry_date), "out": dates.get_loc(trade.exit_date),
            "buy": round(trade.entry_price, 2), "sell": round(trade.exit_price, 2),
            "shares": trade.shares, "profit": round(trade.profit), "why": why}


def _records(table: pd.DataFrame) -> list[dict]:
    return json.loads(table.to_json(orient="records"))
