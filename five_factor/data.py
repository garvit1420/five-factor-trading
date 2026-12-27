"""Download, cache and check daily prices."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

FIELDS = ["Open", "High", "Low", "Close", "Volume", "Dividends"]
NIFTY, VIX = "^NSEI", "^INDIAVIX"


@dataclass(frozen=True)
class Market:
    """Date x stock tables. Prices are adjusted for splits; dividends are kept separate."""

    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    dividends: pd.DataFrame
    vix: pd.Series
    nifty: pd.Series

    def until(self, date) -> Market:
        """The market as it was known at the close of ``date``."""
        return Market(**{name: table.loc[:date] for name, table in vars(self).items()})


def load(config: dict, refresh: bool = False) -> tuple[Market, dict]:
    """Return the market and a data quality report, downloading only when needed."""
    folder = Path(config["data"]["folder"])
    prices_file, manifest_file = folder / "prices.csv", folder / "manifest.json"
    request = {key: str(config["data"][key]) for key in ("stocks", "start", "end")}
    if not refresh and prices_file.exists() and manifest_file.exists():
        manifest = json.loads(manifest_file.read_text())
        if manifest["request"] == request:
            if manifest["sha256"] != _sha256(prices_file):
                raise ValueError("data/prices.csv was edited; run again with --refresh")
            return clean(pd.read_csv(prices_file, parse_dates=["Date"]), config["data"]["stocks"])
    raw = _download(config["data"])
    folder.mkdir(parents=True, exist_ok=True)
    raw.to_csv(prices_file, index=False)
    manifest_file.write_text(json.dumps({"request": request, "sha256": _sha256(prices_file)}, indent=2))
    return clean(pd.read_csv(prices_file, parse_dates=["Date"]), config["data"]["stocks"])


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _download(settings: dict) -> pd.DataFrame:
    import yfinance

    symbols = {f"{name}.NS": name for name in settings["stocks"]} | {NIFTY: NIFTY, VIX: VIX}
    end = pd.Timestamp(settings["end"]) + pd.Timedelta(days=1)  # yfinance excludes the end date
    table = yfinance.download(
        list(symbols), start=str(settings["start"]), end=str(end.date()), auto_adjust=False,
        actions=True, group_by="ticker", progress=False, timeout=30,
    )
    parts = []
    for symbol, name in symbols.items():
        part = table[symbol][FIELDS].dropna(subset=["Close"])
        if part.empty:
            raise RuntimeError(f"No data came back for {symbol}. Check the network and try again.")
        parts.append(part.rename_axis("Date").reset_index().assign(Symbol=name))
    return pd.concat(parts, ignore_index=True)


def clean(raw: pd.DataFrame, stocks: list[str]) -> tuple[Market, dict]:
    """Apply the cleaning rules and count what each one touched."""
    report = {"rows_received": len(raw)}
    rows = raw.drop_duplicates(["Date", "Symbol"])
    report["duplicate_rows_removed"] = len(raw) - len(rows)

    prices = rows[["Open", "High", "Low", "Close"]]
    tolerance = prices["Close"] * 1e-4
    bad = (
        prices.isna().any(axis=1)
        | (prices <= 0).any(axis=1)
        | (prices["High"] + tolerance < prices.max(axis=1))
        | (prices["Low"] - tolerance > prices.min(axis=1))
    )
    report["impossible_price_rows_removed"] = int(bad.sum())
    wide = rows[~bad].pivot(index="Date", columns="Symbol", values=FIELDS).sort_index()
    missing = [name for name in [*stocks, NIFTY, VIX] if name not in wide["Close"]]
    if missing:
        raise ValueError(f"No usable data for {missing}")

    # A day counts as a session only if at least half of the stocks really traded.
    traded = (wide["Volume"][stocks] > 0).mean(axis=1) >= 0.5
    report["no_trading_days_removed"] = [str(day.date()) for day in wide.index[~traded]]
    wide = wide[traded]

    # Gaps are filled only from the past. Volume and dividends on a missing day are zero.
    report["stock_days_filled_from_past"] = int(wide["Close"][stocks].isna().sum().sum())
    report["vix_days_filled_from_past"] = int(wide["Close"][VIX].isna().sum())
    close = wide["Close"][stocks].ffill()
    tables = {name.lower(): wide[name][stocks].fillna(close) for name in ("Open", "High", "Low")}
    report["moves_over_20_percent"] = [
        f"{stock} {day.date()} {move:+.1%}"
        for (day, stock), move in close.pct_change(fill_method=None).stack().items()
        if abs(move) > 0.20
    ]
    report.update(sessions=len(close), first=str(close.index[0].date()), last=str(close.index[-1].date()))
    market = Market(
        **tables, close=close, volume=wide["Volume"][stocks].fillna(0),
        dividends=wide["Dividends"][stocks].fillna(0),
        vix=wide["Close"][VIX].ffill(), nifty=wide["Close"][NIFTY].ffill(),
    )
    return market, report
