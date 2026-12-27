"""Write one self-contained HTML report plus CSV and JSON files."""

from __future__ import annotations

import base64
import html
import io
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BLUE, GREY, RED, GREEN = "#1f5fd0", "#8a94a3", "#c23b3b", "#2c8a57"
STYLE = """
body{font:16px/1.55 system-ui,sans-serif;color:#1b2430;max-width:1000px;margin:40px auto;padding:0 20px}
h1{margin-bottom:0}h2{margin-top:44px;border-bottom:1px solid #d8dee6;padding-bottom:6px}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
td,th{padding:6px 9px;border-bottom:1px solid #e5e9ef;text-align:right}
td:first-child,th:first-child,td.text,th.text{text-align:left}th{background:#f4f6f9}
.scroll{overflow-x:auto}.note{color:#566273;font-size:14px}.warn{background:#fdecec;padding:12px}
img{max-width:100%}
"""
PERCENT = {
    "total_return",
    "yearly_return",
    "max_drawdown",
    "win_rate",
    "average_invested",
    "worst_trade_pct_of_equity",
    "after_buy_vote",
    "after_no_view",
    "after_sell_vote",
    "buy_minus_sell",
    "low",
    "high",
    "profit_pct_of_equity",
}
TEXT = {"reason", "stock", "decision", "entry_reason", "exit_reason"}


def write(folder: Path, sections: dict) -> Path:
    """``sections`` is the dictionary built in cli.py."""
    folder.mkdir(parents=True, exist_ok=True)
    periods = sections["periods"]
    for name, period in periods.items():
        period["result"].trades.to_csv(folder / f"trades_{name}.csv", index=False)
        period["result"].decisions.to_csv(folder / f"decisions_{name}.csv", index=False)
    numbers = {
        name: {
            "strategy": p["strategy"],
            "buy_and_hold": p["benchmark"],
            "nifty": p["nifty"],
            "sharpe_95_range": p["sharpe_range"],
            "audit": p["audit"],
            "same_exposure_buy_and_hold": p["same_exposure"],
            "worst_fall": p["worst_fall"],
        }
        for name, p in periods.items()
    }
    (folder / "metrics.json").write_text(
        json.dumps(
            {
                "seal": sections["seal"],
                "data": sections["quality"],
                "results": numbers,
                "timing_luck": sections["luck"],
            },
            indent=2,
        )
    )
    page = folder / "report.html"
    page.write_text(_page(sections), encoding="utf-8")
    return page


def _page(s: dict) -> str:
    quality = {key: ", ".join(v) if isinstance(v, list) else v for key, v in s["quality"].items()}
    parts = [
        "<h1>Five-Factor Trading Decision System</h1>",
        f"<p class=note>{len(s['config']['data']['stocks'])} large NSE stocks, daily data, long only. "
        "Every result includes costs and slippage. Each period starts with fresh capital.</p>",
        _seal_note(s["seal"]),
        "<h2>Results</h2>",
        _headline(s["periods"]),
        "<p class=note>Nifty 50 is the price index, without dividends or costs. Idle cash earns nothing. "
        "The Sharpe range is a 95% range from resampling 20-day blocks: a range that includes zero means "
        "the result could be luck.</p>",
        "<p><a href='explorer.html'>Open the decision explorer</a> to see the five votes for any stock on any day.</p>",
        "<h2>Harder questions</h2>",
        _hard_questions(s["periods"], s["luck"]),
    ]
    for name, p in s["periods"].items():
        parts += [
            f"<h2>{name.title()}: {p['first']} to {p['last']}</h2>",
            _chart(p),
            "<h3>Return by year</h3>",
            _table(p["yearly"]),
            "<h3>Return by month, against the target</h3>",
            _months(p["monthly"], s["config"]),
        ]
    parts += [
        "<h2>Did each factor help?</h2><p>The system was run again with one part removed. "
        "Development data only. A negative Sharpe change means the removed part was helping.</p>",
        _table(s["ablation"]),
        "<p>Each factor alone: average return over the next 20 sessions after each vote. If the range from "
        "low to high includes zero, the factor alone shows no reliable edge.</p>",
        _table(s["evidence"]),
        _test_ablation(s["test_ablation"]),
        f"<h2>All {len(s['search'])} rule combinations tried</h2>"
        "<p>The first row was chosen by development Sharpe. The rest are shown so the choice can be judged.</p>",
        _table(s["search"]),
        "<h2>Example trades with reasons</h2>",
        _table(s["examples"]),
        f"<h2>Latest decisions ({s['latest_date']})</h2>",
        _table(s["latest"]),
        "<h2>Data quality</h2>",
        _table(pd.DataFrame({"value": quality})),
    ]
    head = f"<!doctype html><meta charset=utf-8><title>Five-Factor Report</title><style>{STYLE}</style>"
    return head + "".join(parts)


def _test_ablation(table: pd.DataFrame | None) -> str:
    if table is None:
        return ""
    return (
        "<h3>The same removal check on the final test</h3><p>Calculated after the final result was known, "
        "to learn what held up. No rule was changed because of it.</p>" + _table(table)
    )


def _seal_note(seal: dict | None) -> str:
    if seal is None:
        return "<p class=note>The final test data is still sealed. Run with --final to open it.</p>"
    if seal["first_system_tested"]:
        return f"<p class=note>System {seal['system']} is the first system ever run on the final test data.</p>"
    return (
        "<p class=warn>The settings or decision code changed after the test data was first opened. "
        "Do not treat the test result as unseen.</p>"
    )


def _hard_questions(periods: dict, luck: dict | None) -> str:
    rows = {}
    for name, p in periods.items():
        fall, equal = p["worst_fall"], p["same_exposure"]
        rows[name] = {
            "Trades checked again from raw prices": "{trades_checked}, {problems} problems".format(**p["audit"]),
            "Buy and hold's worst fall": f"{fall['buy_and_hold']:.1%} ({fall['from']} to {fall['to']})",
            "Our system in those same days": f"{fall['system']:.1%}",
            "Our return": f"{p['strategy']['total_return']:.1%}",
            "Buy and hold with the same money invested": f"{equal['total_return']:.1%}",
            "Our largest drawdown": f"{p['strategy']['max_drawdown']:.1%}",
            "Its largest drawdown": f"{equal['max_drawdown']:.1%}",
        }
    text = _table(pd.DataFrame(rows)) + (
        "<p class=note>'Same money invested' is buy and hold scaled down to our system's average investment, "
        "before the cost of keeping it there.</p>"
    )
    if luck:
        text += (
            f"<p><b>Could the test result be luck?</b> We moved all the votes to wrong dates {luck['runs']} times. "
            f"Our result of {luck['actual_return']:.1%} beat {luck['share_of_random_runs_beaten']:.0%} of those runs "
            f"(their median was {luck['median_random_return']:.1%}). "
            "Beating about 95% would be good evidence of skill.</p>"
        )
    return text


def _headline(periods: dict) -> str:
    labels = {
        "total_return": "Total return",
        "yearly_return": "Return per year",
        "sharpe": "Sharpe",
        "max_drawdown": "Largest drawdown",
        "win_rate": "Win rate",
        "trades": "Trades",
        "profit_factor": "Profit factor",
        "average_invested": "Average money invested",
        "worst_trade_pct_of_equity": "Worst trade, % of equity",
        "trades_beyond_risk_limit": "Trades that lost more than the 1% plan",
    }
    columns = {}
    for name, p in periods.items():
        own = {label: _cell(p["strategy"].get(key), key) for key, label in labels.items()}
        own["Months that met the target"] = f"{p['strategy']['months_target_met']} of {p['strategy']['months']}"
        own["Account loss limit"] = p["strategy"]["halted_on"] or "not reached"
        own["Sharpe 95% range"] = "{:.2f} to {:.2f}".format(*p["sharpe_range"])
        columns[f"{name}: system"] = own
        for key, label in (("benchmark", "buy and hold"), ("nifty", "Nifty 50")):
            columns[f"{name}: {label}"] = {labels[k]: _cell(v, k) for k, v in p[key].items()}
    return _table(pd.DataFrame(columns).fillna(""))


def _months(monthly: pd.Series, config: dict) -> str:
    target = config["risk"]["monthly_target"]
    grid = monthly.to_frame("value").assign(year=monthly.index.year, month=monthly.index.strftime("%b"))
    order = list(dict.fromkeys(pd.period_range("2020-01", periods=12, freq="M").strftime("%b")))
    grid = grid.pivot(index="year", columns="month", values="value").reindex(columns=order)
    rows = ""
    for year, row in grid.iterrows():
        cells = "".join(
            "<td></td>"
            if pd.isna(v)
            else f"<td style='color:{GREEN if v >= target else RED if v < 0 else 'inherit'}'>{v:.1%}</td>"
            for v in row
        )
        rows += f"<tr><td>{year}</td>{cells}</tr>"
    head = "".join(f"<th>{m}</th>" for m in order)
    return (
        f"<div class=scroll><table><tr><th>Year</th>{head}</tr>{rows}</table></div>"
        f"<p class=note>Green met the {target:.0%} target. Red lost money.</p>"
    )


def _chart(p: dict) -> str:
    fig, (top, low) = plt.subplots(2, 1, figsize=(10, 5.6), height_ratios=[3, 1.3], sharex=True)
    for series, color, label in ((p["equity"], BLUE, "Our system"), (p["hold_equity"], GREY, "Buy and hold")):
        top.plot(series / 1e5, color=color, lw=1.8, label=label)
        low.plot((series / series.cummax() - 1) * 100, color=color, lw=1.2)
    top.set_ylabel("Account, lakh rupees")
    low.set_ylabel("Fall from peak, %")
    top.legend(frameon=False)
    for axis in (top, low):
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", color="#e8ecf1")
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=130)
    plt.close(fig)
    image = base64.b64encode(buffer.getvalue()).decode()
    return f"<img alt='Account value and drawdown' src='data:image/png;base64,{image}'>"


def _cell(value, column: str) -> str:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    if column in PERCENT:
        return f"{value:.1%}"
    if isinstance(value, pd.Timestamp):
        return str(value.date())
    if isinstance(value, float):
        return f"{value:,.0f}" if value.is_integer() and abs(value) > 1 else f"{value:.2f}"
    return html.escape(str(value))


def _table(table: pd.DataFrame) -> str:
    def tag(column):
        return " class=text" if column in TEXT else ""

    head = "".join(f"<th{tag(c)}>{html.escape(str(c).replace('_', ' '))}</th>" for c in table)
    body = "".join(
        f"<tr><td>{html.escape(str(index).replace('_', ' '))}</td>"
        + "".join(f"<td{tag(c)}>{_cell(v, c)}</td>" for c, v in row.items())
        + "</tr>"
        for index, row in table.iterrows()
    )
    return f"<div class=scroll><table><tr><th></th>{head}</tr>{body}</table></div>"
