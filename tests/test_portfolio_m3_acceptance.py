"""Stage 30.10: real signal -> shared fills -> independent ledger -> archive."""
from dataclasses import replace
import json
import math

import pandas as pd
import pytest

from portfolio_app.offline_execution import ExecutionSpec
from portfolio_app.portfolio_archive import create_portfolio_archive, load_portfolio_archive
from portfolio_app.portfolio_recipe import PortfolioRecipe
from portfolio_app.portfolio_workspace import portfolio_drilldown, run_portfolio_workspace


def market(*, negative=False, gap=False):
    dates = pd.bdate_range("2024-01-02", periods=45)
    frames = {}
    for symbol, offset in [("ACCEPT_A", 0), ("ACCEPT_B", 5)]:
        close = [float(10 + offset + i) for i in range(len(dates))]
        if negative:
            close[25:] = [float(8 + offset)] * (len(dates) - 25)
        opened = [value * (2 if gap else 1) for value in close]
        frames[symbol] = pd.DataFrame(dict(trade_date=dates, symbol=symbol,
            open=opened, high=[max(a, b) for a, b in zip(opened, close)],
            low=close, close=close, volume=100000))
    return frames


def recipe(weights, cash, *, policy="fail"):
    return PortfolioRecipe.from_dict(dict(recipe_id="m3-acceptance", target_weights=weights,
        cash_weight=cash, lot_size=1, missing_leg_policy=policy))


def run(frames, allocation, *, cost=10, policy="next_close", initial=10000):
    return run_portfolio_workspace(frames, recipe=allocation,
        spec=ExecutionSpec(policy, "open" if policy == "next_open" else "close",
            policy, cost, 5, "us_stock"), strategy_key="trend",
        params={"fast_window": 5, "slow_window": 30}, initial_cash=initial)


def assert_independent_replay(result, frames):
    """Recompute from actual fills; do not call the production accounting engine."""
    cash = result.config["initial_cash"]
    held = {}
    prices = {s: dict(zip(f.trade_date.dt.strftime("%Y-%m-%d"), f.close)) for s, f in frames.items()}
    orders = {row["signal_id"]: row for row in result.orders}
    for row in result.accounting.ledger.itertuples():
        for fill in result.fills:
            if fill["fill_date"] != row.trade_date:
                continue
            order = orders[fill["fill_id"]]
            assert fill["decision_date"] < fill["fill_date"]
            assert order["filled_quantity"] == fill["quantity"]
            assert order["cash_before"] == pytest.approx(cash)
            sign = 1 if fill["side"] == "BUY" else -1
            cash -= sign * fill["quantity"] * fill["price"] + fill["fee"]
            held[fill["symbol"]] = held.get(fill["symbol"], 0) + sign * fill["quantity"]
            assert cash >= -1e-7 and all(q >= 0 for q in held.values())
            assert order["cash_after"] == pytest.approx(cash)
        value = sum(q * prices[s][row.trade_date] for s, q in held.items())
        assert row.cash == pytest.approx(cash)
        assert row.positions_value == pytest.approx(value)
        assert row.nav == pytest.approx(cash + value)
        actual = portfolio_drilldown(result, date=row.trade_date)["positions"]
        assert dict(zip(actual.symbol, actual.quantity)) == {s: q for s, q in held.items() if q}
    assert result.accounting.diagnostics["contribution_status"] == "reconciled"
    for mode in ["private_local", "public_redacted"]:
        archive = create_portfolio_archive(result, mode=mode)
        assert load_portfolio_archive(json.loads(json.dumps(archive, allow_nan=False))) == archive
        assert archive["payload"]["outputs"]["metrics"]["total_return"] == result.metrics["total_return"]


@pytest.mark.parametrize("case", ["single", "multiple", "cash", "missing_preserved", "all_cash", "partial", "negative"])
def test_m3_scenario_matrix_reconciles_every_session_and_archive(case):
    frames = market(negative=case == "negative", gap=case == "partial")
    allocation = recipe({"ACCEPT_A": .4, "ACCEPT_B": .4}, .2)
    if case == "single":
        frames.pop("ACCEPT_B")
        allocation = recipe({"ACCEPT_A": .8}, .2)
    if case == "cash":
        allocation = recipe({"ACCEPT_A": .1, "ACCEPT_B": .1}, .8)
    if case == "missing_preserved":
        frames.pop("ACCEPT_B")
        allocation = replace(allocation, missing_leg_policy="preserve_cash")
    if case == "all_cash":
        allocation = recipe({"ACCEPT_A": 0, "ACCEPT_B": 0}, 1)
    result = run(frames, allocation, policy="next_open" if case == "partial" else "next_close")
    assert_independent_replay(result, frames)
    assert result.accounting.ledger.cash.min() >= 0
    if case == "all_cash":
        assert not result.orders and not result.fills
        assert result.metrics["total_return"] == 0
        assert result.accounting.risk["status"] == "unavailable"
    else:
        assert result.fills
    if case == "cash":
        assert result.accounting.ledger.cash_weight.min() > .7
    if case == "missing_preserved":
        assert result.inputs["missing_symbols"] == ["ACCEPT_B"]
        assert set(result.positions.symbol) == {"ACCEPT_A"}
        assert result.accounting.ledger.cash_weight.min() > .5
    if case == "partial":
        assert any(o["status"] == "PARTIALLY_FILLED" and o["remaining_quantity"] > 0 for o in result.orders)
    if case == "negative":
        assert result.metrics["total_return"] < 0
        assert result.metrics["max_drawdown"] < 0
        assert any(f["side"] == "SELL" for f in result.fills)


def test_missing_leg_fail_policy_blocks_before_returning_any_result():
    frames = market()
    frames.pop("ACCEPT_B")
    with pytest.raises(ValueError, match="missing portfolio legs"):
        run(frames, recipe({"ACCEPT_A": .4, "ACCEPT_B": .4}, .2))


def test_fee_inclusive_partial_fill_uses_the_affordable_quantity():
    frames = {"ACCEPT_A": market(gap=True)["ACCEPT_A"]}
    result = run(frames, recipe({"ACCEPT_A": 1}, 0), cost=1000, policy="next_open", initial=1000)
    first = result.orders[0]
    assert first["status"] == "PARTIALLY_FILLED"
    expected = math.floor(1000 / (first["price"] * 1.0005 * 1.1))
    assert first["filled_quantity"] == expected
    assert first["reason_code"] == "partial_cash"
    assert_independent_replay(result, frames)
