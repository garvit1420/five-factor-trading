"""The one command: ``python run.py`` (add ``--final`` to open the unseen test data)."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import backtest, config, data, experiments, explorer, metrics, report, robustness, seal


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Five-factor trading decision system for large NSE stocks")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--final", action="store_true", help="also run the sealed 2025-26 test")
    parser.add_argument("--refresh", action="store_true", help="download the prices again")
    parser.add_argument("--output", default="reports", type=Path)
    options = parser.parse_args(arguments)

    settings = config.load(options.config)
    print("1/4 Loading and checking prices")
    market, quality = data.load(settings, options.refresh)
    if not options.final:  # the test period is cut off before anything is calculated
        market = market.until(str(settings["periods"]["validation"][1]))
    signals = backtest.prepare(market, settings)

    print("2/4 Development: rule search, factor checks")
    search = experiments.search(market, signals, settings)
    if not experiments.is_best(search, settings):
        print("    Note: config.yaml does not use the best combination from the search.")
    ablation = experiments.ablation(market, signals, settings)
    evidence = experiments.factor_evidence(market, signals, settings)

    print("3/4 Backtests")
    opened = seal.open_test(settings, Path("test_ledger.json")) if options.final else None
    names = ["development", "validation"] + (["test"] if options.final else [])
    periods = {name: _period(market, signals, settings, name) for name in names}

    luck = robustness.timing_luck(market, signals, settings, "test") if options.final else None

    print("4/4 Writing the report")
    last = periods[names[-1]]["result"]
    latest = last.decisions[last.decisions.date == last.decisions.date.max()]
    trades = last.trades.sort_values("profit")
    examples = trades.iloc[[0, 1, 2, -3, -2, -1]] if len(trades) > 6 else trades
    page = report.write(
        options.output,
        {
            "config": settings,
            "quality": quality,
            "seal": opened,
            "periods": periods,
            "search": search,
            "ablation": ablation,
            "evidence": evidence,
            "test_ablation": experiments.ablation(market, signals, settings, "test") if options.final else None,
            "latest": latest.set_index("stock").drop(columns="date"),
            "latest_date": latest.date.iloc[0].date(),
            "luck": luck,
            "examples": examples.set_index("stock").drop(columns=["shares", "costs"]),
        },
    )
    explorer.write(options.output / "explorer.html", market, signals, periods, settings)
    _print_results(periods, opened)
    print(f"\nFull report:       {page.resolve()}")
    print(f"Decision explorer: {(options.output / 'explorer.html').resolve()}")


def _period(market: data.Market, signals: backtest.Signals, settings: dict, name: str) -> dict:
    span, capital = settings["periods"][name], settings["risk"]["capital"]
    result = backtest.run(market, signals, settings, *span, log_decisions=True)
    hold = backtest.buy_and_hold(market, settings, *span)
    nifty = market.nifty.loc[result.equity.index]
    numbers = metrics.summary(result, settings)
    return {
        "audit": robustness.audit(market, result, settings),
        "same_exposure": robustness.same_exposure(hold, capital, numbers["average_invested"]),
        "worst_fall": robustness.worst_fall(result.equity, hold),
        "result": result,
        "equity": result.equity,
        "hold_equity": hold,
        "strategy": numbers,
        "benchmark": metrics.curve(hold, capital),
        "nifty": metrics.curve(nifty, nifty.iloc[0]),
        "sharpe_range": metrics.sharpe_range(result.equity, capital),
        "monthly": metrics.monthly_returns(result.equity, capital),
        "yearly": metrics.yearly_returns(result.equity, capital)
        .to_frame("system")
        .join(metrics.yearly_returns(hold, capital).to_frame("buy and hold"))
        .map("{:.1%}".format),
        "first": result.equity.index[0].date(),
        "last": result.equity.index[-1].date(),
    }


def _print_results(periods: dict, opened: dict | None) -> None:
    print(f"\n{'':24}{'Return':>9}{'Sharpe':>8}{'Drawdown':>10}{'Win rate':>10}{'Trades':>8}{'Target met':>12}")
    for name, p in periods.items():
        own, hold = p["strategy"], p["benchmark"]
        met = f"{own['months_target_met']}/{own['months']}"
        print(
            f"{name + ' system':24}{own['total_return']:>9.1%}{own['sharpe']:>8.2f}{own['max_drawdown']:>10.1%}"
            f"{own.get('win_rate', 0):>10.1%}{own['trades']:>8}{met:>12}"
        )
        print(
            f"{name + ' buy & hold':24}{hold['total_return']:>9.1%}{hold['sharpe']:>8.2f}{hold['max_drawdown']:>10.1%}"
        )
    if opened and not opened["first_system_tested"]:
        print("\nWARNING: the system changed after the test data was first opened. The test is no longer unseen.")
