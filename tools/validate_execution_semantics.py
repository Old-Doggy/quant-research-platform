"""Small, dependency-light execution semantics probe for Stage 20.04.

This module is intentionally outside the application runtime.  It defines the
timing, order, cash, capacity and mark-to-market oracle for the micro-fixture.
The separate validate_qlib_execution module characterizes the actual engine.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


class MissingMarketPriceError(ValueError):
    """Raised when a position cannot be valued because no price is available."""


def _finite(value: float, label: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def _positive(value: float, label: str) -> float:
    number = _finite(value, label)
    if number <= 0:
        raise ValueError(f"{label} must be positive")
    return number


def _non_negative(value: float, label: str) -> float:
    number = _finite(value, label)
    if number < 0:
        raise ValueError(f"{label} cannot be negative")
    return number


def _validate_index(values: Sequence[float], index: int, label: str) -> None:
    if not isinstance(index, int) or isinstance(index, bool):
        raise TypeError(f"{label} index must be an integer")
    if not 0 <= index < len(values):
        raise IndexError(f"{label} index is outside the supplied sessions")


def _validate_horizon(value: int, label: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{label} must be an integer")
    if value < 1:
        raise ValueError(f"{label} must be at least one session")


def forward_close_to_close_return(
    closes: Sequence[float], *, start_index: int, horizon: int
) -> float:
    """Return ``C[t+h]/C[t]-1`` using the supplied observation order."""
    _validate_horizon(horizon, "horizon")
    _validate_index(closes, start_index, "start")
    end_index = start_index + horizon
    _validate_index(closes, end_index, "end")
    start = _positive(closes[start_index], "start close")
    end = _positive(closes[end_index], "end close")
    return end / start - 1.0


def forward_next_open_return(
    opens: Sequence[float],
    closes: Sequence[float],
    *,
    decision_index: int,
    horizon: int,
) -> float:
    """Return ``C[t+h]/O[t+1]-1``; pre-entry overnight movement is excluded."""
    if len(opens) != len(closes):
        raise ValueError("opens and closes must have the same length")
    _validate_horizon(horizon, "horizon")
    _validate_index(closes, decision_index, "decision")
    _validate_index(opens, decision_index + 1, "entry")
    _validate_index(closes, decision_index + horizon, "exit")
    entry = _positive(opens[decision_index + 1], "next open")
    exit_price = _positive(closes[decision_index + horizon], "exit close")
    return exit_price / entry - 1.0


def forward_next_close_return(
    closes: Sequence[float], *, decision_index: int, holding_sessions: int
) -> float:
    """Return after entry at ``C[t+1]`` and holding for later sessions.

    For one holding session this is ``C[t+2]/C[t+1]-1``.  The explicit extra
    session prevents a next-close label from claiming the entry day's return.
    """
    _validate_horizon(holding_sessions, "holding_sessions")
    _validate_index(closes, decision_index, "decision")
    _validate_index(closes, decision_index + 1, "entry")
    _validate_index(closes, decision_index + 1 + holding_sessions, "exit")
    entry = _positive(closes[decision_index + 1], "next close")
    exit_price = _positive(closes[decision_index + 1 + holding_sessions], "exit close")
    return exit_price / entry - 1.0


def trading_session_at_offset(
    sessions: Sequence[str | date], start_session: str | date, offset: int
) -> str:
    """Shift within a supplied trading-session calendar, never natural days."""
    if not isinstance(offset, int):
        raise TypeError("offset must be an integer")
    normalized = [str(item) for item in sessions]
    start = str(start_session)
    if len(set(normalized)) != len(normalized):
        raise ValueError("sessions must be unique")
    try:
        position = normalized.index(start)
    except ValueError as exc:
        raise KeyError(f"unknown trading session: {start}") from exc
    target = position + offset
    if not 0 <= target < len(normalized):
        raise IndexError("session offset is outside the supplied calendar")
    return normalized[target]


@dataclass(frozen=True)
class OrderValidation:
    ok: bool
    reason: str | None = None


def validate_order_quantity(
    qty: int,
    *,
    lot_size: int,
    side: str,
    allow_odd_lot_sell: bool = False,
) -> OrderValidation:
    """Validate units without silently rounding an illegal order."""
    if side not in {"buy", "sell"}:
        raise ValueError("side must be buy or sell")
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        return OrderValidation(False, "invalid_quantity")
    if not isinstance(lot_size, int) or isinstance(lot_size, bool) or lot_size <= 0:
        raise ValueError("lot_size must be a positive integer")
    if side == "sell" and allow_odd_lot_sell:
        return OrderValidation(True)
    if qty % lot_size:
        return OrderValidation(False, "invalid_lot")
    return OrderValidation(True)


def calculate_transaction_cost(
    *,
    notional: float,
    side: str,
    commission_bps: float,
    min_commission: float,
    stamp_duty_bps: float = 0.0,
) -> float:
    """Calculate explicit commission plus optional sell-side stamp duty."""
    if side not in {"buy", "sell"}:
        raise ValueError("side must be buy or sell")
    amount = _non_negative(notional, "notional")
    commission_rate = _non_negative(commission_bps, "commission_bps") / 10_000.0
    minimum = _non_negative(min_commission, "min_commission")
    stamp_rate = _non_negative(stamp_duty_bps, "stamp_duty_bps") / 10_000.0
    commission = max(amount * commission_rate, minimum) if amount else 0.0
    stamp = amount * stamp_rate if side == "sell" else 0.0
    return commission + stamp


@dataclass(frozen=True)
class CashOrderResult:
    accepted: bool
    reason: str | None
    filled_qty: int
    notional: float
    transaction_cost: float
    cash_after: float
    position_qty_after: int
    available_qty_after: int


def simulate_cash_order(
    *,
    cash: float,
    position_qty: int,
    available_qty: int,
    side: str,
    qty: int,
    price: float,
    lot_size: int,
    commission_bps: float,
    min_commission: float,
    stamp_duty_bps: float = 0.0,
    allow_odd_lot_sell: bool = False,
) -> CashOrderResult:
    """Apply one all-or-nothing cash order to a small account snapshot."""
    cash_value = _non_negative(cash, "cash")
    if not isinstance(position_qty, int) or position_qty < 0:
        raise ValueError("position_qty must be a non-negative integer")
    if not isinstance(available_qty, int) or not 0 <= available_qty <= position_qty:
        raise ValueError("available_qty must be between zero and position_qty")
    unit_price = _positive(price, "price")
    validation = validate_order_quantity(
        qty,
        lot_size=lot_size,
        side=side,
        allow_odd_lot_sell=allow_odd_lot_sell,
    )
    if not validation.ok:
        return CashOrderResult(False, validation.reason, 0, 0.0, 0.0, cash_value, position_qty, available_qty)

    if side == "sell" and qty > available_qty:
        return CashOrderResult(False, "insufficient_sellable_qty", 0, 0.0, 0.0, cash_value, position_qty, available_qty)

    notional = qty * unit_price
    cost = calculate_transaction_cost(
        notional=notional,
        side=side,
        commission_bps=commission_bps,
        min_commission=min_commission,
        stamp_duty_bps=stamp_duty_bps,
    )
    cash_delta = notional + cost if side == "buy" else -(notional - cost)
    if side == "buy" and cash_value < cash_delta:
        return CashOrderResult(False, "insufficient_cash", 0, 0.0, 0.0, cash_value, position_qty, available_qty)

    if side == "buy":
        return CashOrderResult(True, None, qty, notional, cost, cash_value - cash_delta, position_qty + qty, available_qty)
    return CashOrderResult(True, None, qty, notional, cost, cash_value - cash_delta, position_qty - qty, available_qty - qty)


@dataclass(frozen=True)
class CapacityAllocation:
    capacity_qty: int
    orders: tuple[dict[str, Any], ...]


def allocate_session_capacity(
    *,
    orders: Iterable[Mapping[str, Any]],
    session_volume: int,
    participation_rate: float,
    lot_size: int,
) -> CapacityAllocation:
    """Allocate one shared per-symbol session capacity in deterministic order."""
    if not isinstance(session_volume, int) or session_volume < 0:
        raise ValueError("session_volume must be a non-negative integer")
    rate = _non_negative(participation_rate, "participation_rate")
    if rate > 1:
        raise ValueError("participation_rate cannot exceed one")
    if not isinstance(lot_size, int) or lot_size <= 0:
        raise ValueError("lot_size must be a positive integer")
    capacity_qty = (math.floor(session_volume * rate / lot_size)) * lot_size
    remaining = capacity_qty
    rows: list[dict[str, Any]] = []
    for position, order in enumerate(orders):
        order_id = str(order.get("order_id", position))
        qty = order.get("qty")
        validation = validate_order_quantity(qty, lot_size=lot_size, side="buy")
        row = {"order_id": order_id, "requested_qty": qty, "filled_qty": 0, "reason": None}
        if not validation.ok:
            row["reason"] = validation.reason
        elif remaining <= 0:
            row["reason"] = "capacity_exhausted"
        elif qty <= remaining:
            row["filled_qty"] = qty
            remaining -= qty
        else:
            row["reason"] = "capacity_exhausted"
        rows.append(row)
    return CapacityAllocation(capacity_qty, tuple(rows))


@dataclass(frozen=True)
class MarkToMarket:
    valuation_value: float
    executable: bool
    price_status: str


def mark_to_market(
    *, position_qty: int, price: float | None, price_status: str, tradable: bool
) -> MarkToMarket:
    """Allow stale valuation while refusing missing prices and stale execution."""
    if not isinstance(position_qty, int) or position_qty < 0:
        raise ValueError("position_qty must be a non-negative integer")
    if price_status not in {"fresh", "stale", "missing"}:
        raise ValueError("price_status must be fresh, stale or missing")
    if price_status == "missing" or price is None:
        raise MissingMarketPriceError("missing market price cannot be used for valuation")
    amount = _positive(price, "market price")
    executable = bool(tradable) and price_status == "fresh"
    return MarkToMarket(position_qty * amount, executable, price_status)


def run_validation() -> dict[str, Any]:
    sessions = ["2024-01-05", "2024-01-08", "2024-01-09"]
    opens = [100.0, 120.0, 125.0]
    closes = [100.0, 120.0, 132.0]
    cash_reject = simulate_cash_order(
        cash=10_000.0, position_qty=0, available_qty=0, side="buy", qty=100, price=120.0,
        lot_size=100, commission_bps=0.0, min_commission=0.0,
    )
    capacity = allocate_session_capacity(
        orders=[{"order_id": "a", "qty": 100}, {"order_id": "b", "qty": 100}],
        session_volume=1_000, participation_rate=0.10, lot_size=100,
    )
    result = {
        "fixture_kind": "synthetic_independent_oracle",
        "fixture": {"sessions": sessions, "opens": opens, "closes": closes},
        "labels": {
            "close_to_close_1d": forward_close_to_close_return(closes, start_index=0, horizon=1),
            "next_open_1d": forward_next_open_return(opens, closes, decision_index=0, horizon=1),
            "next_close_1d": forward_next_close_return(closes, decision_index=0, holding_sessions=1),
        },
        "calendar": {"next_after_2024_01_05": trading_session_at_offset(sessions, "2024-01-05", 1)},
        "cash_reject": asdict(cash_reject),
        "capacity": asdict(capacity),
        "fees": {
            "buy_1200": calculate_transaction_cost(notional=1_200.0, side="buy", commission_bps=10.0, min_commission=5.0),
            "sell_1200": calculate_transaction_cost(notional=1_200.0, side="sell", commission_bps=10.0, min_commission=5.0, stamp_duty_bps=10.0),
        },
        "stale_mark": asdict(mark_to_market(position_qty=100, price=10.0, price_status="stale", tradable=False)),
    }
    result["checks"] = {
        "close_to_close_gap": math.isclose(result["labels"]["close_to_close_1d"], 0.20),
        "next_open_excludes_gap": result["labels"]["next_open_1d"] == 0,
        "next_close_holds_after_entry": math.isclose(result["labels"]["next_close_1d"], 0.10),
        "calendar_skips_weekend": result["calendar"]["next_after_2024_01_05"] == "2024-01-08",
        "cash_rejected_unchanged": not cash_reject.accepted and cash_reject.cash_after == 10000,
        "capacity_shared": [r["filled_qty"] for r in capacity.orders] == [100, 0],
        "buy_minimum_fee": result["fees"]["buy_1200"] == 5,
        "sell_commission_plus_tax": math.isclose(result["fees"]["sell_1200"], 6.2),
        "stale_not_executable": not result["stale_mark"]["executable"],
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_validation()
    payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    print(payload)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(payload + "\n")
    raise SystemExit(0 if all(result["checks"].values()) else 1)


if __name__ == "__main__":
    main()
