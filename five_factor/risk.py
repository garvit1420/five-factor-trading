"""Position size, stops, trading costs and account-level limits."""

from __future__ import annotations

import pandas as pd

from .data import Market


def average_true_range(market: Market, window: int) -> pd.DataFrame:
    """Typical daily price range, counting overnight gaps."""
    previous = market.close.shift()
    high = market.high.where(market.high > previous, previous)
    low = market.low.where(market.low < previous, previous)
    return (high - low).rolling(window).mean()


def position_size(equity: float, price: float, stop_distance: float, risk: float, max_position: float) -> int:
    """Whole shares such that hitting the stop loses about ``risk`` of equity."""
    if not (price > 0 and stop_distance > 0):
        return 0
    return max(0, int(min(equity * risk / stop_distance, equity * max_position / price)))


def buy_cost(value: float, costs: dict) -> float:
    fees = costs["brokerage"] + costs["exchange_and_sebi"]
    return value * (costs["stt"] + costs["stamp_duty"] + fees * (1 + costs["gst"]))


def sell_cost(value: float, costs: dict) -> float:
    fees = costs["brokerage"] + costs["exchange_and_sebi"]
    return value * (costs["stt"] + fees * (1 + costs["gst"])) + costs["dp_charge"]
