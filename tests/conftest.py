from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from five_factor import config as config_module
from five_factor.data import Market

ROOT = Path(__file__).parents[1]


@pytest.fixture
def config():
    return config_module.load(ROOT / "config.yaml")


@pytest.fixture(scope="session")
def random_market():
    """900 days of made-up prices for three stocks. Tests never need the network."""
    rng = np.random.default_rng(1)
    dates = pd.bdate_range("2017-01-02", periods=900)
    names = ["AAA", "BBB", "CCC"]

    def table(values):
        return pd.DataFrame(values, dates, names)

    night, day = rng.normal(0.0004, 0.008, (900, 3)), rng.normal(0.0002, 0.012, (900, 3))
    close = 100 * np.exp(np.cumsum(night + day, axis=0))
    open_ = close / np.exp(day)
    dividends = np.zeros((900, 3))
    dividends[600] = 1.5
    return Market(
        open=table(open_), high=table(np.maximum(open_, close) * 1.004), low=table(np.minimum(open_, close) * 0.996),
        close=table(close), volume=table(rng.integers(1_000, 9_000, (900, 3)).astype(float)),
        dividends=table(dividends), vix=pd.Series(15 + 5 * np.sin(np.arange(900) / 40), dates),
        nifty=pd.Series(close.mean(axis=1), dates),
    )


@pytest.fixture
def one_stock():
    """Build a tiny market from exact prices so results can be checked by hand."""

    def build(opens, lows, closes, dividends=None):
        dates = pd.bdate_range("2020-01-01", periods=len(opens))

        def table(values):
            return pd.DataFrame({"AAA": np.array(values, float)}, dates)

        return Market(
            open=table(opens), high=table(np.maximum(opens, closes)), low=table(lows), close=table(closes),
            volume=table([1000] * len(opens)), dividends=table(dividends or [0] * len(opens)),
            vix=pd.Series(15.0, dates), nifty=pd.Series(100.0, dates),
        )

    return build
