"""The five factors. Each votes +1 (buy), 0 (no view) or -1 (sell).

Every vote on day T uses prices up to the close of day T and nothing later.
tests/test_no_lookahead.py checks this by hiding the future and comparing votes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import Market


def trend(market: Market, window: int, band: float) -> pd.DataFrame:
    """Is the price clearly above or below its long-run average?"""
    distance = market.close / market.close.rolling(window).mean() - 1
    return _vote(distance, high=band, low=-band)


def pullback(market: Market, window: int, history: int, threshold: float) -> pd.DataFrame:
    """Has the price just dropped (or jumped) more than this stock usually moves in a week?"""
    daily = np.log(market.close).diff()
    usual = daily.rolling(history).std() * np.sqrt(window)
    return _vote(-daily.rolling(window).sum() / usual, high=threshold, low=-threshold)


def volume(market: Market, window: int, threshold: float) -> pd.DataFrame:
    """Did more shares trade on rising days than on falling days?"""
    direction = np.sign(market.close.diff())
    balance = (direction * market.volume).rolling(window).sum() / market.volume.rolling(window).sum()
    return _vote(balance, high=threshold, low=-threshold)


def fear(market: Market, window: int, calm: float, panic: float) -> pd.DataFrame:
    """Where does India VIX stand against its own past year? The vote is the same for all stocks."""
    rank = market.vix.rolling(window).rank(pct=True)
    vote = _vote(-rank.to_frame(), high=-calm, low=-panic).iloc[:, 0]
    return pd.DataFrame({stock: vote for stock in market.close}, index=market.close.index)


def night_day(market: Market, window: int, history: int, threshold: float) -> pd.DataFrame:
    """Our own factor: are buyers strong overnight while daytime traders keep selling?

    The night move is close-to-open (dividends added back, or every ex-date would look
    like overnight selling). The day move is open-to-close. The gap between them is
    compared with the stock's own past year, so each stock is judged by its own habits.
    """
    night = np.log((market.open + market.dividends) / market.close.shift())
    day = np.log(market.close / market.open)
    gap = (night - day).rolling(window).sum()
    unusual = (gap - gap.rolling(history).mean()) / gap.rolling(history).std()
    return _vote(unusual, high=threshold, low=-threshold)


def _vote(value: pd.DataFrame, high: float, low: float) -> pd.DataFrame:
    """+1 above ``high``, -1 below ``low``, 0 between, and blank while history is too short."""
    return ((value > high).astype(float) - (value < low).astype(float)).where(value.notna())


FACTOR_FUNCTIONS = {
    "trend": trend, "pullback": pullback, "volume": volume, "fear": fear, "night_day": night_day,
}


def compute(market: Market, settings: dict) -> dict[str, pd.DataFrame]:
    """Return one date x stock table of votes for each factor."""
    return {
        name: function(market, **{k: v for k, v in settings[name].items() if k != "weight"})
        for name, function in FACTOR_FUNCTIONS.items()
    }
