import pandas as pd
import pytest

from five_factor import config as config_module
from five_factor import data, engine
from five_factor.config import changed


@pytest.mark.parametrize("score, holding, expected", [
    (0.4, False, "BUY"), (0.2, False, "STAY OUT"), (-1.0, False, "STAY OUT"),
    (0.2, True, "HOLD"), (-0.2, True, "SELL"), (float("nan"), False, "STAY OUT"), (float("nan"), True, "HOLD"),
])
def test_decisions(score, holding, expected):
    assert engine.decide(score, holding, entry=0.4, exit=-0.2) == expected


def test_reason_names_every_factor():
    votes = {"trend": 1.0, "pullback": -1.0, "volume": 0.0, "fear": 1.0, "night_day": 1.0}
    text = engine.explain(votes, 0.4)
    assert text.startswith("score +0.40: + price above") and "- unusual jump" in text and text.count(";") == 4


def test_bad_settings_are_refused(config):
    for change in ({"decision__exit": 0.9}, {"risk__risk_per_trade": 0}, {"costs__stt": -1}):
        with pytest.raises(ValueError):
            changed(config, **change)
    with pytest.raises(KeyError):
        changed(config, risk__typo=1)


def test_fingerprint_changes_with_any_setting(config):
    assert config_module.fingerprint(config) != config_module.fingerprint(changed(config, decision__entry=0.5))


def test_cleaning_removes_and_counts_bad_rows():
    dates = pd.bdate_range("2024-01-01", periods=5)
    rows = [
        {"Date": day, "Open": 100, "High": 101, "Low": 99, "Close": 100, "Volume": 10, "Dividends": 0, "Symbol": name}
        for name in ("AAA", data.NIFTY, data.VIX) for day in dates
    ]
    raw = pd.DataFrame([*rows, rows[0]])               # one repeated row
    raw.iloc[2, raw.columns.get_loc("High")] = 50      # a high below the low
    raw.iloc[3, raw.columns.get_loc("Volume")] = 0     # a day without trading
    market, report = data.clean(raw, ["AAA"])
    assert report["duplicate_rows_removed"] == 1
    assert report["impossible_price_rows_removed"] == 1
    assert str(dates[3].date()) in report["no_trading_days_removed"]
    assert market.close["AAA"].notna().all()
