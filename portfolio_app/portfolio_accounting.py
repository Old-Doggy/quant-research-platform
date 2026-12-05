"""Unified portfolio ledger, attribution, and risk diagnostics."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math
from typing import Any, Iterable, Mapping

import pandas as pd

from .corporate_actions import day_label


class PortfolioAccountingError(ValueError):
    """Raised when a portfolio accounting input cannot be reconciled."""


@dataclass(frozen=True)
class PortfolioAccountingResult:
    ledger: pd.DataFrame
    symbol_contribution: pd.DataFrame
    leg_contribution: pd.DataFrame
    factor_contribution: pd.DataFrame
    risk: dict[str, Any]
    diagnostics: dict[str, Any]


def _date_table(values: Iterable[str]) -> tuple[str, ...]:
    result = tuple(str(value) for value in values)
    if not result or tuple(sorted(set(result))) != result:
        raise PortfolioAccountingError("dates must be a non-empty sorted unique table")
    return result


def _finite(value: Any, label: str, *, positive: bool = False, non_negative: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise PortfolioAccountingError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise PortfolioAccountingError(f"{label} must be finite")
    if positive and number <= 0:
        raise PortfolioAccountingError(f"{label} must be positive")
    if non_negative and number < 0:
        raise PortfolioAccountingError(f"{label} must be non-negative")
    return number


def _price(prices: Mapping[str, Any], symbol: str, date: str) -> float:
    if symbol not in prices or not isinstance(prices[symbol], Mapping) or date not in prices[symbol]:
        raise PortfolioAccountingError(f"missing price for {symbol} on {date}")
    return _finite(prices[symbol][date], f"price for {symbol} on {date}", positive=True)


def _fill(fill: Mapping[str, Any], dates: tuple[str, ...], seen: set[str]) -> dict[str, Any]:
    if not isinstance(fill, Mapping):
        raise PortfolioAccountingError("fill must be a mapping")
    fill_id = str(fill.get("fill_id", "")).strip()
    if not fill_id or fill_id in seen:
        raise PortfolioAccountingError("duplicate or empty fill_id")
    seen.add(fill_id)
    date = str(fill.get("fill_date", ""))
    symbol = str(fill.get("symbol", "")).strip()
    side = str(fill.get("side", "")).upper()
    quantity = fill.get("quantity")
    if date not in dates or not symbol:
        raise PortfolioAccountingError("fill symbol or date is invalid")
    if side not in {"BUY", "SELL"}:
        raise PortfolioAccountingError("fill side is invalid")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise PortfolioAccountingError("fill quantity must be a positive integer")
    return {"fill_id": fill_id, "fill_date": date, "symbol": symbol, "side": side,
            "quantity": quantity, "price": _finite(fill.get("price"), "fill price", positive=True),
            "fee": _finite(fill.get("fee", 0), "fill fee", non_negative=True),
            "leg": str(fill.get("leg", "")).strip() or symbol}


def apply_corporate_actions(cash, positions, events, prev_shares, price=None):
    """Apply an interval's entitlements using the previous observed close holdings."""
    updated = dict(positions)
    postings = []
    for event in sorted(events, key=lambda row: row["ex_date"]):
        symbol = event["ts_code"]
        entitled = prev_shares.get(symbol, 0)
        cash_per_share = _finite(event["cash_div_tax"], "cash_div_tax", non_negative=True)
        ratio = _finite(event["stk_div"], "stk_div", non_negative=True)
        if not entitled:
            continue
        before = updated.get(symbol, 0)
        extra = entitled * Decimal(str(ratio))
        after = before + int(extra)
        credit = float(entitled * Decimal(str(cash_per_share)))
        cash += credit
        updated[symbol] = after
        postings.append(dict(
            symbol=symbol, effective_at=day_label(event["ex_date"]),
            posted_at=day_label(event["posted_at"]), pay_date=event.get("pay_date"),
            entitled_shares=entitled, shares_before=before, shares_after=after,
            shares_added=after - before, fraction_dropped=float(extra - int(extra)),
            cash_credit=credit, cash_div_tax=cash_per_share, stk_div=ratio,
        ))
    return cash, updated, postings


def assert_pit_nav(nav, cash, positions, closes, date):
    """Reconcile observed close NAV independently of action-day price moves."""
    expected = math.fsum([cash, *(quantity * closes[symbol] for symbol, quantity in positions.items())])
    if not math.isfinite(nav) or nav <= 0 or not math.isclose(nav, expected, rel_tol=0, abs_tol=1e-8):
        raise PortfolioAccountingError(f"NAV does not reconcile on {date}")


def build_pit_accounting(*, dates, prices, fills, postings, initial_cash):
    """Replay workspace fills plus opening action entries with one leg per symbol."""
    dates = _date_table(dates)
    trades = {date: [] for date in dates}
    actions = {date: [] for date in dates}
    seen = set()
    for fill in fills:
        row = _fill(fill, dates, seen)
        if row["symbol"] != row["leg"]:
            raise PortfolioAccountingError("PIT workspace requires one leg per symbol")
        trades[row["fill_date"]].append(row)
    for posting in postings:
        actions[posting["posted_at"]].append(posting)

    cash = previous_nav = initial_cash
    positions, previous_values, pnl = {}, {}, {}
    rows, contributions, marks = [], [], []
    for date in dates:
        flows = {}
        for posting in actions[date]:
            symbol = posting["symbol"]
            if positions.get(symbol, 0) != posting["shares_before"]:
                raise PortfolioAccountingError(f"corporate action position mismatch on {date}: {symbol}")
            positions[symbol] = posting["shares_after"]
            credit = posting["cash_credit"]
            cash += credit
            flows[symbol] = flows.get(symbol, 0.) + credit
        fees = turnover = 0.
        for trade in trades[date]:
            symbol = trade["symbol"]
            quantity = trade["quantity"] * (1 if trade["side"] == "BUY" else -1)
            notional = quantity * trade["price"]
            fees += trade["fee"]
            turnover += abs(notional)
            cash -= notional + trade["fee"]
            positions[symbol] = positions.get(symbol, 0) + quantity
            if cash < -1e-8 or positions[symbol] < 0:
                raise PortfolioAccountingError(f"unfunded PIT fill {trade['fill_id']}")
            flows[symbol] = flows.get(symbol, 0.) - notional

        closes = {symbol: _price(prices, symbol, date) for symbol in positions}
        values = {symbol: quantity * closes[symbol] for symbol, quantity in positions.items()}
        positions_value = sum(values.values())
        nav = cash + positions_value
        assert_pit_nav(nav, cash, positions, closes, date)
        daily_return = (nav - previous_nav) / previous_nav
        attributed = -fees
        for symbol, value in values.items():
            delta = value - previous_values.get(symbol, 0.) + flows.get(symbol, 0.)
            attributed += delta
            pnl[symbol] = pnl.get(symbol, 0.) + delta
            if abs(delta) > 1e-15:
                contributions.append(dict(trade_date=date, symbol=symbol, pnl=pnl[symbol],
                                          contribution=delta / previous_nav, kind="symbol"))
            if positions[symbol]:
                marks.append(dict(trade_date=date, symbol=symbol, quantity=positions[symbol],
                                  close=closes[symbol], market_value=value))
        if not math.isclose(attributed / previous_nav, daily_return, rel_tol=0, abs_tol=1e-8):
            raise PortfolioAccountingError(f"PIT attribution does not reconcile on {date}")
        rows.append(dict(
            trade_date=date, cash=cash, positions_value=positions_value, nav=nav, daily_return=daily_return,
            cash_weight=cash / nav, gross_exposure=positions_value / nav, net_exposure=positions_value / nav,
            turnover_notional=turnover, turnover=turnover / previous_nav, cost=fees,
            cash_contribution=0., cash_pnl=0., cost_contribution=-fees / previous_nav,
            benchmark_return=math.nan, cash_return=math.nan, factor_residual_pnl=math.nan,
            factor_residual_contribution=math.nan, reconciliation_delta=nav - cash - positions_value,
        ))
        previous_values, previous_nav = values, nav
    ledger = pd.DataFrame(rows)
    symbols = pd.DataFrame(contributions, columns=["trade_date", "symbol", "pnl", "contribution", "kind"])
    legs = symbols.drop(columns="kind").rename(columns={"symbol": "leg"})
    factors = pd.DataFrame(columns=["trade_date", "factor", "pnl", "contribution"])
    diagnostics = dict(nav_status="reconciled", contribution_status="reconciled", factor_status="unavailable",
                       factor_source=None, benchmark_status="unavailable")
    risk = _risk(ledger, positions, prices, 252, None, None, False)
    return PortfolioAccountingResult(ledger, symbols, legs, factors, risk, diagnostics), marks


def build_portfolio_accounting(
    *, dates: Iterable[str], prices: Mapping[str, Any], fills: Iterable[Mapping[str, Any]],
    initial_cash: float, benchmark_returns: Mapping[str, float] | None = None,
    cash_returns: Mapping[str, float] | None = None,
    factor_pnl: Mapping[str, Mapping[str, float]] | None = None,
    factor_source: str | None = None,
    industry_by_symbol: Mapping[str, str] | None = None,
    industry_pit_available: bool = False, annualization_sessions: int = 252,
    risk_window: int | None = None,
) -> PortfolioAccountingResult:
    """Build a single cash-accounted offline portfolio result."""
    dates = _date_table(dates)
    starting_cash = _finite(initial_cash, "initial_cash", non_negative=True)
    if not isinstance(annualization_sessions, int) or annualization_sessions <= 0:
        raise PortfolioAccountingError("annualization_sessions must be positive")
    if risk_window is not None and (not isinstance(risk_window, int) or risk_window <= 0):
        raise PortfolioAccountingError("risk_window must be positive")
    seen: set[str] = set()
    normalized = [_fill(item, dates, seen) for item in fills]
    by_date = {date: [] for date in dates}
    for item in normalized:
        by_date[item["fill_date"]].append(item)
    benchmark_returns = benchmark_returns or {}
    cash_returns = cash_returns or {}
    factor_pnl = factor_pnl or {}
    if factor_pnl and not factor_source:
        raise PortfolioAccountingError("factor_source is required when factor_pnl is supplied")
    for date, value in benchmark_returns.items():
        _finite(value, f"benchmark return on {date}")
    for date, value in cash_returns.items():
        _finite(value, f"cash return on {date}")

    cash = starting_cash
    positions: dict[str, int] = {}
    previous_cash = starting_cash
    previous_nav = starting_cash
    # Lots preserve leg ownership and cost basis for the contribution tables.
    lots: dict[str, list[dict[str, Any]]] = {}
    realized_by_symbol: dict[str, float] = {}
    realized_by_leg: dict[str, float] = {}
    previous_symbol_pnl: dict[str, float] = {}
    previous_leg_pnl: dict[str, float] = {}
    ledger_rows: list[dict[str, Any]] = []
    symbol_rows: list[dict[str, Any]] = []
    leg_rows: list[dict[str, Any]] = []
    factor_rows: list[dict[str, Any]] = []

    for index, date in enumerate(dates):
        cash_pnl = 0.0
        if index > 0:
            cash_rate = _finite(cash_returns.get(date, 0.0), f"cash return on {date}")
            cash_pnl = previous_cash * cash_rate
            cash += cash_pnl
        fees = 0.0
        turnover = 0.0
        for item in by_date[date]:
            symbol, leg, qty, price = item["symbol"], item["leg"], item["quantity"], item["price"]
            _price(prices, symbol, date)
            notional = qty * price
            fees += item["fee"]
            turnover += notional
            lots.setdefault(leg, [])
            if item["side"] == "BUY":
                if notional + item["fee"] > cash + 1e-9:
                    raise PortfolioAccountingError(f"insufficient cash for fill {item['fill_id']}")
                cash -= notional + item["fee"]
                positions[symbol] = positions.get(symbol, 0) + qty
                lots[leg].append({"symbol": symbol, "quantity": qty, "price": price})
            else:
                if qty > positions.get(symbol, 0):
                    raise PortfolioAccountingError(f"insufficient position for fill {item['fill_id']}")
                remaining = qty
                leg_lots = lots.get(leg, [])
                symbol_lots = [lot for lot in leg_lots if lot["symbol"] == symbol and int(lot["quantity"]) > 0]
                if sum(int(lot["quantity"]) for lot in symbol_lots) < qty:
                    raise PortfolioAccountingError(f"insufficient leg position for fill {item['fill_id']}")
                realized = 0.0
                for lot in symbol_lots:
                    if remaining == 0:
                        break
                    used = min(remaining, int(lot["quantity"]))
                    realized += used * (price - float(lot["price"]))
                    lot["quantity"] -= used
                    remaining -= used
                lots[leg] = [lot for lot in leg_lots if lot["quantity"] > 0]
                cash += notional - item["fee"]
                positions[symbol] -= qty
                # Fees remain a separate ledger contribution; keep this P&L
                # gross so it is not deducted twice during reconciliation.
                realized_by_symbol[symbol] = realized_by_symbol.get(symbol, 0.0) + realized
                realized_by_leg[leg] = realized_by_leg.get(leg, 0.0) + realized
        values = {
            symbol: quantity * _price(prices, symbol, date)
            for symbol, quantity in positions.items()
            if quantity
        }
        nav = cash + sum(values.values())
        if not math.isfinite(nav) or nav <= 0:
            raise PortfolioAccountingError(f"NAV must be positive on {date}")
        daily_pnl = nav - previous_nav if index > 0 else nav - starting_cash
        daily_return = daily_pnl / previous_nav if previous_nav > 0 else None
        symbol_pnl: dict[str, float] = dict(realized_by_symbol)
        symbols_with_lots = {lot["symbol"] for lots_for_leg in lots.values() for lot in lots_for_leg}
        for symbol in symbols_with_lots:
            symbol_pnl[symbol] = symbol_pnl.get(symbol, 0.0) + sum(
                int(lot["quantity"]) * (_price(prices, lot["symbol"], date) - float(lot["price"]))
                for lots_for_symbol in lots.values() for lot in lots_for_symbol if lot["symbol"] == symbol
            )
        leg_pnl: dict[str, float] = dict(realized_by_leg)
        for leg, lots_for_leg in lots.items():
            leg_pnl[leg] = leg_pnl.get(leg, 0.0) + sum(int(lot["quantity"]) * (_price(prices, lot["symbol"], date) - float(lot["price"])) for lot in lots_for_leg)
        for symbol, pnl in symbol_pnl.items():
            delta = pnl - previous_symbol_pnl.get(symbol, 0.0)
            if abs(delta) > 1e-15:
                symbol_rows.append({"trade_date": date, "symbol": symbol, "pnl": float(pnl), "contribution": delta / previous_nav if previous_nav else 0.0, "kind": "symbol"})
        for leg, pnl in leg_pnl.items():
            delta = pnl - previous_leg_pnl.get(leg, 0.0)
            if abs(delta) > 1e-15:
                leg_rows.append({"trade_date": date, "leg": leg, "pnl": float(pnl), "contribution": delta / previous_nav if previous_nav else 0.0})
        factor_values = factor_pnl.get(date, {})
        factor_total = 0.0
        for factor, value in factor_values.items():
            number = _finite(value, f"factor P&L for {factor}")
            factor_total += number
            factor_rows.append({"trade_date": date, "factor": str(factor), "pnl": number, "contribution": number / previous_nav if previous_nav else 0.0})
        residual = daily_pnl - factor_total
        ledger_rows.append({
            "trade_date": date, "cash": cash, "positions_value": sum(values.values()), "nav": nav,
            "daily_return": daily_return, "cash_weight": cash / nav, "gross_exposure": sum(values.values()) / nav,
            "net_exposure": sum(values.values()) / nav, "turnover_notional": turnover,
            "turnover": turnover / previous_nav if previous_nav else 0.0, "cost": fees,
            "cash_contribution": cash_pnl / previous_nav if previous_nav else 0.0, "cash_pnl": cash_pnl,
            "cost_contribution": -fees / previous_nav if previous_nav else 0.0,
            "benchmark_return": float(benchmark_returns[date]) if date in benchmark_returns else math.nan,
            "cash_return": float(cash_returns[date]) if date in cash_returns else math.nan,
            "factor_residual_pnl": residual if factor_values else math.nan,
            "factor_residual_contribution": residual / previous_nav if factor_values and previous_nav else math.nan,
            "reconciliation_delta": nav - cash - sum(values.values()),
        })
        previous_cash, previous_nav = cash, nav
        previous_symbol_pnl, previous_leg_pnl = dict(symbol_pnl), dict(leg_pnl)

    ledger = pd.DataFrame(ledger_rows)
    symbols = pd.DataFrame(symbol_rows, columns=["trade_date", "symbol", "pnl", "contribution", "kind"])
    legs = pd.DataFrame(leg_rows, columns=["trade_date", "leg", "pnl", "contribution"])
    factors = pd.DataFrame(factor_rows, columns=["trade_date", "factor", "pnl", "contribution"])
    totals = symbols.groupby("trade_date")["contribution"].sum() if not symbols.empty else pd.Series(dtype=float)
    leg_totals = legs.groupby("trade_date")["contribution"].sum() if not legs.empty else pd.Series(dtype=float)
    ledger_totals = ledger.set_index("trade_date")["cash_contribution"] + ledger.set_index("trade_date")["cost_contribution"]
    contribution_status = "reconciled"
    for date, expected in ledger.set_index("trade_date")["daily_return"].dropna().items():
        actual = float(totals.get(date, 0.0)) + float(ledger_totals.get(date, 0.0))
        leg_actual = float(leg_totals.get(date, 0.0)) + float(ledger_totals.get(date, 0.0))
        if not (math.isclose(actual, float(expected), abs_tol=1e-8)
                and math.isclose(leg_actual, float(expected), abs_tol=1e-8)):
            contribution_status = "partial"
            break
    factor_dates = {str(date) for date in factor_pnl}
    required_factor_dates = set(dates[1:])
    factor_status = "unavailable" if not factor_pnl else (
        "available"
        if factor_dates.issuperset(required_factor_dates)
        and all(
            abs(float(row["factor_residual_pnl"])) <= 1e-8
            for row in ledger.to_dict("records")
            if str(row["trade_date"]) in required_factor_dates
        )
        else "partial"
    )
    required_benchmark_dates = set(dates[1:] or dates)
    covered_benchmark_dates = required_benchmark_dates.intersection(benchmark_returns)
    benchmark_status = "unavailable"
    if covered_benchmark_dates:
        benchmark_status = "available" if covered_benchmark_dates == required_benchmark_dates else "partial"
    diagnostics = {
        "nav_status": "reconciled" if ledger["reconciliation_delta"].abs().max() <= 1e-9 else "mismatch",
        "contribution_status": contribution_status,
        "factor_status": factor_status,
        "factor_source": factor_source,
        "benchmark_status": benchmark_status,
    }
    risk = _risk(ledger, positions, prices, annualization_sessions, risk_window, industry_by_symbol, industry_pit_available)
    return PortfolioAccountingResult(ledger, symbols, legs, factors, risk, diagnostics)


def _risk(ledger: pd.DataFrame, positions: Mapping[str, int], prices: Mapping[str, Any], annualization: int, window: int | None, industries: Mapping[str, str] | None, pit: bool) -> dict[str, Any]:
    returns = ledger["daily_return"].dropna()
    if len(returns) > 1 and abs(float(returns.iloc[0])) <= 1e-15:
        returns = returns.iloc[1:]
    if window is not None:
        returns = returns.tail(window)
    last = ledger["trade_date"].iloc[-1]
    values = {symbol: qty * _price(prices, symbol, last) for symbol, qty in positions.items() if qty}
    total = sum(values.values())
    weights = [value / total for value in values.values()] if total else []
    historical_exposure = bool((ledger["gross_exposure"] > 0).any())
    result: dict[str, Any] = {"status": "available" if historical_exposure and len(returns) >= 2 else "unavailable", "observations": int(len(returns)) if historical_exposure else 0, "annualization_sessions": annualization, "window": window, "concentration_hhi": sum(w * w for w in weights) if weights else None, "industry_concentration_status": "unavailable_pit"}
    if pit and industries:
        if any(symbol not in industries for symbol in values):
            result["industry_concentration_status"] = "incomplete"
        elif total:
            grouped: dict[str, float] = {}
            for symbol, value in values.items():
                grouped[industries[symbol]] = grouped.get(industries[symbol], 0.0) + value / total
            result["industry_concentration"] = sum(w * w for w in grouped.values())
            result["industry_concentration_status"] = "available"
    if historical_exposure and len(returns) >= 2:
        mean = float(returns.mean())
        daily_vol = float(returns.std(ddof=0))
        vol = daily_vol * math.sqrt(annualization)
        daily_downside = math.sqrt(float((returns.clip(upper=0).pow(2).sum()) / len(returns)))
        # Anchor the selected return window before its first observation so
        # first-day fees and losses remain part of the drawdown calculation.
        curve = pd.Series([1.0, *(1.0 + returns).cumprod().tolist()])
        result.update({"annual_volatility": vol, "sharpe": mean * math.sqrt(annualization) / daily_vol if daily_vol else None, "sortino": mean * math.sqrt(annualization) / daily_downside if daily_downside else None, "max_drawdown": float((curve / curve.cummax() - 1).min())})
    return result
