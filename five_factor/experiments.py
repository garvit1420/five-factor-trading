"""Rule search and factor checks. Rules are only ever chosen on development data."""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from . import backtest, metrics
from .config import changed
from .data import Market

SETTING_PATHS = {
    "entry": "decision__entry", "exit": "decision__exit",
    "atr_multiple": "risk__atr_multiple", "trailing_stop": "risk__trailing_stop",
}


def search(market: Market, signals, config: dict) -> pd.DataFrame:
    """Try every combination in config.search and return all of them, best Sharpe first."""
    options = config["search"]
    rows = []
    for values in itertools.product(*(options[name] for name in SETTING_PATHS)):
        choice = dict(zip(SETTING_PATHS, values, strict=True))
        trial = changed(config, **{SETTING_PATHS[name]: value for name, value in choice.items()})
        rows.append(choice | _run(market, signals, trial))
    table = pd.DataFrame(rows)
    table["enough_trades"] = table.trades >= options["min_trades"]
    return table.sort_values(["enough_trades", "sharpe"], ascending=False, ignore_index=True)


def is_best(table: pd.DataFrame, config: dict) -> bool:
    """Do the settings in config.yaml match the winner of the search?"""
    best = table.iloc[0]
    current = {"entry": config["decision"]["entry"], "exit": config["decision"]["exit"],
               "atr_multiple": config["risk"]["atr_multiple"], "trailing_stop": config["risk"]["trailing_stop"]}
    return all(best[name] == value for name, value in current.items())


def ablation(market: Market, signals, config: dict, period: str = "development") -> pd.DataFrame:
    """Remove one part at a time and see what the system loses."""
    versions = {"full system": config}
    for name in config["factors"]:
        versions[f"without {name}"] = changed(config, **{f"factors__{name}__weight": 0})
    versions["double trading costs"] = changed(
        config, **{f"costs__{name}": 2 * value for name, value in config["costs"].items() if name != "gst"}
    )
    versions["no smaller size in drawdown"] = changed(config, risk__caution_risk=1.0)
    versions["no smaller size after target"] = changed(config, risk__risk_after_target=1.0)
    table = pd.DataFrame({name: _run(market, signals, version, period) for name, version in versions.items()}).T
    table["sharpe_change"] = table.sharpe - table.sharpe["full system"]
    return table


def factor_evidence(market: Market, signals, config: dict, horizon: int = 20, draws: int = 2000) -> pd.DataFrame:
    """Average return over the next 20 sessions after each vote, measured from the next open.

    The range resamples whole months, because votes in one month across related stocks are not independent.
    """
    start, end = config["periods"]["development"]
    future = (market.open.shift(-horizon - 1) / market.open.shift(-1) - 1).loc[str(start):str(end)]
    future = future.iloc[: -horizon - 1]  # outcomes must finish inside the development period
    months = future.index.to_period("M")
    rng = np.random.default_rng(7)
    rows = {}
    for name, votes in signals.votes.items():
        votes = votes.loc[future.index]
        sums, counts = {}, {}
        for vote in (1, 0, -1):
            chosen = future.where(votes == vote)
            sums[vote] = chosen.sum(axis=1).groupby(months).sum().to_numpy()
            counts[vote] = chosen.count(axis=1).groupby(months).sum().to_numpy()
        pick = rng.integers(0, len(sums[1]), size=(draws, len(sums[1])))
        with np.errstate(invalid="ignore", divide="ignore"):
            spread = (sums[1][pick].sum(1) / counts[1][pick].sum(1)) - (sums[-1][pick].sum(1) / counts[-1][pick].sum(1))
        mean = {vote: sums[vote].sum() / max(counts[vote].sum(), 1) for vote in (1, 0, -1)}
        low, high = np.nanpercentile(spread, [2.5, 97.5])
        rows[name] = {"after_buy_vote": mean[1], "after_no_view": mean[0], "after_sell_vote": mean[-1],
                      "buy_minus_sell": mean[1] - mean[-1], "low": low, "high": high}
    return pd.DataFrame(rows).T


def _run(market: Market, signals, config: dict, period: str = "development") -> dict:
    result = backtest.run(market, signals, config, *config["periods"][period])
    numbers = metrics.summary(result, config)
    keys = ("total_return", "sharpe", "max_drawdown", "trades", "win_rate", "average_invested", "halted_on")
    return {key: numbers.get(key) for key in keys}
