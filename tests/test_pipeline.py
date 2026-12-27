"""Run the real command from start to finish on made-up prices, and test the trade audit."""

import datetime
import hashlib
import json

import pandas as pd
import pytest
import yaml

from five_factor import backtest, cli, data, robustness

DAY = datetime.date


@pytest.fixture
def workspace(tmp_path, monkeypatch, random_market, config):
    """A folder with cached prices, so the command does not use the network."""
    config["data"] |= {"stocks": ["AAA", "BBB", "CCC"], "folder": "data"}
    config["periods"] = {
        "development": [DAY(2018, 6, 1), DAY(2019, 6, 28)],
        "validation": [DAY(2019, 7, 1), DAY(2019, 12, 31)],
        "test": [DAY(2020, 1, 1), DAY(2020, 6, 1)],
    }
    names = {
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Volume": "volume",
        "Dividends": "dividends",
    }
    parts = [
        pd.DataFrame({field: getattr(random_market, name)[stock] for field, name in names.items()}).assign(Symbol=stock)
        for stock in random_market.close
    ]
    for symbol, series in ((data.NIFTY, random_market.nifty), (data.VIX, random_market.vix)):
        flat = dict.fromkeys(["Open", "High", "Low", "Close"], series)
        parts.append(pd.DataFrame(flat).assign(Volume=0, Dividends=0, Symbol=symbol))
    (tmp_path / "data").mkdir()
    prices = tmp_path / "data" / "prices.csv"
    pd.concat(parts).rename_axis("Date").reset_index().to_csv(prices, index=False)
    request = {key: str(config["data"][key]) for key in ("stocks", "start", "end")}
    manifest = {"request": request, "sha256": hashlib.sha256(prices.read_bytes()).hexdigest()}
    (tmp_path / "data" / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_normal_run_keeps_the_test_period_sealed(workspace):
    cli.main([])
    numbers = json.loads((workspace / "reports" / "metrics.json").read_text())
    assert set(numbers["results"]) == {"development", "validation"}
    assert not (workspace / "test_ledger.json").exists()
    page = (workspace / "reports" / "dashboard.html").read_text(encoding="utf-8")
    shown = json.loads(page.split('type="application/json">')[1].split("</script>")[0])
    assert shown.pop("quality")["last"].startswith("2020")  # the data check covers the whole download
    assert "2020-0" not in json.dumps(shown)  # nothing else mentions a day in the test period


def test_final_run_writes_every_output(workspace):
    cli.main(["--final"])
    numbers = json.loads((workspace / "reports" / "metrics.json").read_text())
    assert numbers["results"]["test"]["audit"]["problems"] == 0
    assert numbers["timing_luck"]["runs"] == 200
    assert (workspace / "test_ledger.json").exists()
    assert "Harder questions" in (workspace / "reports" / "report.html").read_text(encoding="utf-8")


def test_edited_prices_are_refused(workspace):
    with (workspace / "data" / "prices.csv").open("a") as file:
        file.write("\n")
    with pytest.raises(ValueError, match="edited"):
        cli.main([])


def test_audit_catches_a_wrong_trade(random_market, config):
    dates = random_market.close.index
    signals = backtest.prepare(random_market, config)
    result = backtest.run(random_market, signals, config, dates[400], dates[-1], log_decisions=True)
    assert robustness.audit(random_market, result, config)["trades_checked"] > 10
    result.trades.loc[3, "entry_price"] *= 1.01
    with pytest.raises(AssertionError, match="opening price"):
        robustness.audit(random_market, result, config)
