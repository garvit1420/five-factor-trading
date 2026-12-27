"""Load and check config.yaml."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import yaml

FACTORS = ("trend", "momentum", "volume", "fear", "night_day")


def load(path: str | Path) -> dict:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    check(config)
    return config


def check(config: dict) -> None:
    """Stop early on settings that would make a backtest meaningless."""
    if set(config["factors"]) != set(FACTORS):
        raise ValueError(f"factors must be exactly {FACTORS}")
    weights = [config["factors"][name]["weight"] for name in FACTORS]
    if min(weights) < 0 or sum(weights) == 0:
        raise ValueError("factor weights must be >= 0 and not all zero")
    if config["decision"]["exit"] >= config["decision"]["entry"]:
        raise ValueError("decision.exit must be below decision.entry")
    risk = config["risk"]
    for name in ("risk_per_trade", "max_position", "monthly_target", "max_drawdown"):
        if not 0 < risk[name] <= 1:
            raise ValueError(f"risk.{name} must be between 0 and 1")
    if min(config["costs"].values()) < 0:
        raise ValueError("costs cannot be negative")
    previous_end = None
    for name in ("development", "validation", "test"):
        start, end = config["periods"][name]
        if start >= end or (previous_end and start <= previous_end):
            raise ValueError("periods must be in order and must not overlap")
        previous_end = end


def changed(config: dict, **changes) -> dict:
    """Copy the config with changes such as ``decision__entry=0.4``."""
    result = copy.deepcopy(config)
    for key, value in changes.items():
        *parents, leaf = key.split("__")
        node = result
        for parent in parents:
            node = node[parent]
        if leaf not in node:
            raise KeyError(key)
        node[leaf] = value
    check(result)
    return result


def fingerprint(config: dict) -> str:
    """Short hash of every setting, used to seal the final test."""
    return hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()[:12]
