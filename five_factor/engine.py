"""Turn five votes into one decision and one readable reason."""

from __future__ import annotations

import pandas as pd

BUY, SELL, HOLD, STAY_OUT = "BUY", "SELL", "HOLD", "STAY OUT"

WORDS = {
    "trend": {1: "price above long-run average", 0: "no clear trend", -1: "price below long-run average"},
    "pullback": {1: "unusual dip this week", 0: "normal week", -1: "unusual jump this week"},
    "volume": {1: "volume favours buyers", 0: "volume is balanced", -1: "volume favours sellers"},
    "fear": {1: "market is calm", 0: "market fear is normal", -1: "market fear is high"},
    "night_day": {1: "buyers strong overnight", 0: "night and day agree", -1: "buyers weak overnight"},
}


def score(votes: dict[str, pd.DataFrame], factor_settings: dict) -> pd.DataFrame:
    """Weighted average vote in [-1, 1]. Blank until every factor in use has enough history."""
    weights = {name: factor_settings[name]["weight"] for name in votes}
    used = [name for name in votes if weights[name] > 0]
    total = sum(votes[name] * weights[name] for name in used)
    return (total / sum(weights[name] for name in used)).round(10)


def decide(value: float, holding: bool, entry: float, exit: float) -> str:
    """The whole decision rule. A blank score never opens or closes a trade."""
    if holding:
        return SELL if value <= exit else HOLD
    return BUY if value >= entry else STAY_OUT


def explain(votes: dict[str, float], value: float) -> str:
    """Say what each factor saw, for example ``score +0.60: + market is calm; ...``."""
    if pd.isna(value):
        return "not enough history"
    marks = {1: "+", 0: "o", -1: "-"}
    parts = [f"{marks[int(vote)]} {WORDS[name][int(vote)]}" for name, vote in votes.items()]
    return f"score {value:+.2f}: " + "; ".join(parts)
