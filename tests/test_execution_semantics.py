from __future__ import annotations

import math

import pytest

from tools.validate_execution_semantics import (
    MissingMarketPriceError,
    allocate_session_capacity,
    calculate_transaction_cost,
    forward_close_to_close_return,
    forward_next_close_return,
    forward_next_open_return,
    mark_to_market,
    run_validation,
    simulate_cash_order,
    trading_session_at_offset,
    validate_order_quantity,
)


def test_forward_return_labels_use_observed_sessions_and_distinct_entry_times():
    sessions = ["2024-01-05", "2024-01-08", "2024-01-09"]
    opens = [100.0, 120.0, 125.0]
    closes = [100.0, 120.0, 132.0]

    assert forward_close_to_close_return(closes, start_index=0, horizon=1) == pytest.approx(0.20)
    assert forward_next_open_return(opens, closes, decision_index=0, horizon=1) == pytest.approx(0.0)
    assert forward_next_close_return(closes, decision_index=0, holding_sessions=1) == pytest.approx(0.10)
    assert trading_session_at_offset(sessions, "2024-01-05", 1) == "2024-01-08"
    assert trading_session_at_offset(sessions, "2024-01-08", 1) == "2024-01-09"


def test_next_open_does_not_credit_overnight_gap_before_entry():
    opens = [100.0, 120.0]
    closes = [100.0, 132.0]
    assert forward_next_open_return(opens, closes, decision_index=0, horizon=1) == pytest.approx(0.10)


def test_cash_order_rejects_insufficient_cash_and_accepts_affordable_lot():
    rejected = simulate_cash_order(
        cash=10_000.0,
        position_qty=0,
        available_qty=0,
        side="buy",
        qty=100,
        price=120.0,
        lot_size=100,
        commission_bps=0.0,
        min_commission=0.0,
    )
    accepted = simulate_cash_order(
        cash=10_000.0,
        position_qty=0,
        available_qty=0,
        side="buy",
        qty=10,
        price=120.0,
        lot_size=1,
        commission_bps=0.0,
        min_commission=0.0,
    )

    assert rejected.accepted is False
    assert rejected.reason == "insufficient_cash"
    assert rejected.cash_after == pytest.approx(10_000.0)
    assert accepted.accepted is True
    assert accepted.cash_after == pytest.approx(8_800.0)
    assert accepted.position_qty_after == 10
    assert accepted.available_qty_after == 0


def test_order_quantity_requires_explicit_lot_policy():
    assert validate_order_quantity(80, lot_size=100, side="buy").ok is False
    assert validate_order_quantity(100, lot_size=100, side="buy").ok is True
    assert validate_order_quantity(80, lot_size=100, side="sell", allow_odd_lot_sell=True).ok is True


def test_two_orders_share_one_session_capacity_and_invalid_lots_do_not_get_silently_floored():
    result = allocate_session_capacity(
        orders=[
            {"order_id": "a", "qty": 100},
            {"order_id": "b", "qty": 100},
            {"order_id": "c", "qty": 80},
        ],
        session_volume=1_000,
        participation_rate=0.10,
        lot_size=100,
    )

    by_id = {row["order_id"]: row for row in result.orders}
    assert result.capacity_qty == 100
    assert by_id["a"]["filled_qty"] == 100
    assert by_id["b"]["filled_qty"] == 0
    assert by_id["b"]["reason"] == "capacity_exhausted"
    assert by_id["c"]["filled_qty"] == 0
    assert by_id["c"]["reason"] == "invalid_lot"
    assert sum(row["filled_qty"] for row in result.orders) <= result.capacity_qty


def test_fees_apply_minimum_commission_and_sell_stamp_duty():
    assert calculate_transaction_cost(
        notional=1_200.0,
        side="buy",
        commission_bps=10.0,
        min_commission=5.0,
    ) == pytest.approx(5.0)
    assert calculate_transaction_cost(
        notional=1_200.0,
        side="sell",
        commission_bps=10.0,
        min_commission=5.0,
        stamp_duty_bps=10.0,
    ) == pytest.approx(6.2)


def test_stale_price_can_mark_value_but_cannot_be_used_for_execution():
    mark = mark_to_market(position_qty=100, price=10.0, price_status="stale", tradable=False)
    assert mark.valuation_value == pytest.approx(1_000.0)
    assert mark.executable is False

    with pytest.raises(MissingMarketPriceError):
        mark_to_market(position_qty=100, price=None, price_status="missing", tradable=False)


def test_t_plus_one_sellable_quantity_is_separate_from_total_position():
    blocked = simulate_cash_order(
        cash=0.0,
        position_qty=100,
        available_qty=0,
        side="sell",
        qty=100,
        price=12.0,
        lot_size=100,
        commission_bps=0.0,
        min_commission=0.0,
    )
    allowed = simulate_cash_order(
        cash=0.0,
        position_qty=100,
        available_qty=100,
        side="sell",
        qty=100,
        price=12.0,
        lot_size=100,
        commission_bps=0.0,
        min_commission=0.0,
    )

    assert blocked.accepted is False
    assert blocked.reason == "insufficient_sellable_qty"
    assert allowed.accepted is True
    assert allowed.cash_after == pytest.approx(1_200.0)
    assert allowed.position_qty_after == 0
    assert allowed.available_qty_after == 0


def test_invalid_numeric_inputs_are_rejected_instead_of_coerced():
    with pytest.raises(ValueError):
        forward_close_to_close_return([100.0, math.nan], start_index=0, horizon=1)


@pytest.mark.parametrize("decision_index", [-1, True, 0.5])
def test_decision_index_cannot_wrap_or_coerce_to_a_session(decision_index):
    with pytest.raises((IndexError, TypeError)):
        forward_next_open_return([100, 120, 125], [100, 120, 132], decision_index=decision_index, horizon=1)
    with pytest.raises((IndexError, TypeError)):
        forward_next_close_return([100, 120, 132], decision_index=decision_index, holding_sessions=1)


@pytest.mark.parametrize("horizon", [True, 1.5])
def test_holding_period_requires_integer_sessions(horizon):
    with pytest.raises(TypeError):
        forward_close_to_close_return([100, 120, 132], start_index=0, horizon=horizon)
    with pytest.raises(TypeError):
        forward_next_open_return([100, 120, 125], [100, 120, 132], decision_index=0, horizon=horizon)
    with pytest.raises(TypeError):
        forward_next_close_return([100, 120, 132], decision_index=0, holding_sessions=horizon)


def test_independent_report_has_explicit_machine_checked_outcome():
    result = run_validation()
    assert result["fixture_kind"] == "synthetic_independent_oracle"
    assert all(result["checks"].values())
