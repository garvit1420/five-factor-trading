"""Day-by-day simulation.

Order of events on each day, chosen so that no step can use later information:
  1. pay dividends on shares held overnight
  2. fill at the open the orders decided at yesterday's close (sells before buys)
  3. sell anything whose price touched its stop during the day
  4. at the close: value the account, check limits, decide orders for tomorrow
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import engine, factors, risk
from .data import Market


@dataclass
class Position:
    shares: int
    entry_date: pd.Timestamp
    entry_price: float
    cost: float
    stop: float
    equity_at_entry: float
    reason: str
    dividends: float = 0.0


@dataclass
class Signals:
    """Everything the simulation needs, computed once and reused by every experiment."""

    votes: dict[str, pd.DataFrame]
    atr: pd.DataFrame


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame
    decisions: pd.DataFrame
    exposure: pd.Series
    costs_paid: float
    halted_on: pd.Timestamp | None
    start_capital: float


@dataclass
class _Account:
    cash: float
    costs: dict
    positions: dict[str, Position] = field(default_factory=dict)
    trades: list[dict] = field(default_factory=list)
    costs_paid: float = 0.0

    def buy(self, stock: str, shares: int, price: float, date, stop_distance: float, equity: float, reason: str):
        price *= 1 + self.costs["slippage"]
        # An overnight gap can make the planned size too expensive, so shrink it to the cash we have.
        shares = min(shares, int(self.cash / (price + risk.buy_cost(price, self.costs))))
        if shares <= 0:
            return
        cost = risk.buy_cost(shares * price, self.costs)
        self.cash -= shares * price + cost
        self.costs_paid += cost
        self.positions[stock] = Position(shares, date, price, cost, price - stop_distance, equity, reason)

    def sell(self, stock: str, price: float, date, reason: str):
        position = self.positions.pop(stock)
        price *= 1 - self.costs["slippage"]
        cost = risk.sell_cost(position.shares * price, self.costs)
        self.cash += position.shares * price - cost
        self.costs_paid += cost
        profit = position.shares * (price - position.entry_price) - position.cost - cost + position.dividends
        self.trades.append({
            "stock": stock, "entry_date": position.entry_date, "exit_date": date, "shares": position.shares,
            "entry_price": position.entry_price, "exit_price": price, "costs": position.cost + cost,
            "profit": profit, "profit_pct_of_equity": profit / position.equity_at_entry,
            "entry_reason": position.reason, "exit_reason": reason,
        })


def prepare(market: Market, config: dict) -> Signals:
    return Signals(
        factors.compute(market, config["factors"]),
        risk.average_true_range(market, config["risk"]["atr_window"]),
    )


def run(market: Market, signals: Signals, config: dict, start, end, log_decisions: bool = False) -> Result:
    """Simulate one period with fresh capital."""
    limits, rule = config["risk"], config["decision"]
    scores = engine.score(signals.votes, config["factors"])
    dates = market.close.loc[str(start):str(end)].index
    stocks = list(market.close.columns)
    # Plain dictionaries are much faster than pandas lookups inside the loop.
    table = {
        name: getattr(market, name).loc[dates].to_dict("index")
        for name in ("open", "low", "close", "dividends")
    }
    score_at = scores.loc[dates].to_dict("index")
    atr_at = signals.atr.loc[dates].to_dict("index")
    votes_at = {name: votes.loc[dates].to_dict("index") for name, votes in signals.votes.items()}

    account = _Account(limits["capital"], config["costs"])
    orders: dict[str, dict] = {}
    equity, exposure, decisions = [], [], []
    peak = month_start_equity = value = float(limits["capital"])
    month, target_met, halted_on = None, False, None

    for date in dates:
        opens, lows, closes = table["open"][date], table["low"][date], table["close"][date]
        if (date.year, date.month) != month:
            month, month_start_equity, target_met = (date.year, date.month), value, False

        for stock, position in account.positions.items():
            paid = position.shares * table["dividends"][date][stock]
            position.dividends += paid
            account.cash += paid

        for stock in [name for name, order in orders.items() if order["side"] == engine.SELL]:
            account.sell(stock, opens[stock], date, orders[stock]["reason"])
        for stock, order in orders.items():
            if order["side"] == engine.BUY:
                account.buy(stock, order["shares"], opens[stock], date, order["stop_distance"], value, order["reason"])

        for stock in list(account.positions):
            stop = account.positions[stock].stop
            if lows[stock] <= stop:  # after a gap down the real price is the open, not the stop
                account.sell(stock, min(opens[stock], stop), date, "stop loss")

        invested = sum(p.shares * closes[s] for s, p in account.positions.items())
        value = account.cash + invested
        equity.append(value)
        exposure.append(invested / value)
        peak = max(peak, value)
        target_met = target_met or value / month_start_equity - 1 >= limits["monthly_target"]
        if halted_on is None and value / peak - 1 <= -limits["max_drawdown"]:
            halted_on = date

        orders, wanted = {}, []
        for stock in stocks:
            number = score_at[date][stock]
            holding = stock in account.positions
            distance = limits["atr_multiple"] * atr_at[date][stock]
            action = engine.decide(number, holding, rule["entry"], rule["exit"])
            if holding and limits["trailing_stop"]:  # the stop follows the price up, never down
                position = account.positions[stock]
                position.stop = max(position.stop, closes[stock] - distance)
            if halted_on is not None:
                action = engine.SELL if holding else engine.STAY_OUT
            reason = ""
            if log_decisions or action in (engine.BUY, engine.SELL):
                reason = engine.explain({n: votes_at[n][date][stock] for n in votes_at}, number)
                if halted_on is not None:
                    reason = "account loss limit reached; " + reason
            if action == engine.SELL:
                orders[stock] = {"side": action, "reason": reason}
            elif action == engine.BUY:
                share_of_risk = limits["risk_after_target"] if target_met else 1.0
                if value / peak - 1 <= -limits["caution_drawdown"]:
                    share_of_risk *= limits["caution_risk"]
                shares = risk.position_size(
                    value, closes[stock], distance, limits["risk_per_trade"] * share_of_risk, limits["max_position"]
                )
                wanted.append((number, stock, {
                    "side": action, "shares": shares, "stop_distance": distance, "reason": reason,
                }))
            if log_decisions:
                decisions.append({"date": date, "stock": stock, "decision": action, "score": number, "reason": reason})
        # When cash is short the highest score is filled first; names break ties so runs are repeatable.
        for _, stock, order in sorted(wanted, key=lambda item: (-item[0], item[1])):
            orders[stock] = order

    for stock in list(account.positions):
        account.sell(stock, table["close"][dates[-1]][stock], dates[-1], "end of period")
    equity[-1] = account.cash
    return Result(
        pd.Series(equity, dates, name="strategy"), pd.DataFrame(account.trades), pd.DataFrame(decisions),
        pd.Series(exposure, dates), account.costs_paid, halted_on, limits["capital"],
    )


def buy_and_hold(market: Market, config: dict, start, end) -> pd.Series:
    """Benchmark: split the capital equally on day one, pay the same costs, never trade again."""
    dates = market.close.loc[str(start):str(end)].index
    costs = config["costs"]
    first = market.open.loc[dates[0]] * (1 + costs["slippage"])
    per_stock = config["risk"]["capital"] / len(first)
    shares = (per_stock / (first * (1 + risk.buy_cost(1, costs)))).astype(int)
    spent = (shares * first).sum()
    cash = config["risk"]["capital"] - spent - risk.buy_cost(spent, costs)
    # Bought at the first open, so a dividend on that same day belongs to the seller.
    dividends = (market.dividends.loc[dates].iloc[1:] * shares).sum(axis=1).cumsum().reindex(dates, fill_value=0)
    equity = (market.close.loc[dates] * shares).sum(axis=1) + cash + dividends
    last = market.close.loc[dates[-1]] * shares
    equity.iloc[-1] -= last.sum() * costs["slippage"] + sum(risk.sell_cost(v, costs) for v in last)
    return equity.rename("buy and hold")
