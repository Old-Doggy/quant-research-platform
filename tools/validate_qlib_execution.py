"""Stage 20.04b: native Qlib 0.9.7 provider and execution micro-probe.

Run only in the external candidate environment. All data are synthetic; this
is a behavior characterization, not an application engine or market simulator.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import platform


SESSIONS = ["2024-02-08", "2024-02-19", "2024-02-20", "2024-02-21", "2024-02-22", "2024-02-23"]
ASSETS = ["SYNTH", "LIMITUP", "LIMITDOWN", "HALTED", "MISSING", "ZEROVOL", "NOOPEN"]
FIELDS = ["$open", "$close", "$volume", "$factor", "$change", "$buy_block", "$sell_block"]


def build_native_provider(root: Path):
    import numpy as np
    import pandas as pd
    import qlib
    from qlib.data import D
    from qlib.data.storage.file_storage import FileCalendarStorage, FileFeatureStorage

    root = root.resolve()
    repo = Path(__file__).resolve().parents[1]
    if root.is_relative_to(repo):
        raise ValueError("candidate provider must be outside the repository")
    root.mkdir(parents=True, exist_ok=False)
    for name in ("calendars", "instruments", "features"):
        (root / name).mkdir()
    provider = {"day": str(root)}
    qlib.init(provider_uri=provider, kernels=1, expression_cache=None, dataset_cache=None,
              region="cn", joblib_backend="threading")
    FileCalendarStorage("day", False, provider_uri=provider).extend(SESSIONS)
    # The documented tabular instrument layout uses symbol/start/end columns.
    pd.DataFrame([[a, SESSIONS[0], SESSIONS[-1]] for a in ASSETS]).to_csv(
        root / "instruments" / "all.txt", sep="\t", header=False, index=False,
    )
    frames = []
    for asset in ASSETS:
        frame = pd.DataFrame({
            "$open": [100, 120, 125, 132, 132, 132],
            "$close": [100, 120, 132, 132, 132, 132],
            "$volume": 1000.0, "$factor": 1.0, "$change": 0.0,
            "$buy_block": 0.0, "$sell_block": 0.0,
        }, index=pd.to_datetime(SESSIONS)).astype(float)
        if asset == "LIMITUP":
            frame["$buy_block"] = 1.0
        elif asset == "LIMITDOWN":
            frame["$sell_block"] = 1.0
        elif asset == "HALTED":
            frame[["$open", "$close"]] = 10.0
            frame[["$buy_block", "$sell_block"]] = 1.0
        elif asset == "MISSING":
            frame[["$open", "$close"]] = np.nan
        elif asset == "ZEROVOL":
            frame["$volume"] = 0.0
        elif asset == "NOOPEN":
            frame["$open"] = np.nan
        (root / "features" / asset.lower()).mkdir()
        for field in FIELDS:
            FileFeatureStorage(asset, field[1:], "day", provider_uri=provider).write(
                frame[field].to_numpy(), index=0,
            )
        frame.index.name = "datetime"
        frame["instrument"] = asset
        frames.append(frame.reset_index().set_index(["instrument", "datetime"]))
    expected = pd.concat(frames)[FIELDS].sort_index()
    actual = D.features(ASSETS, FIELDS, SESSIONS[0], SESSIONS[-1], freq="day").sort_index()
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False, check_freq=False)
    calendar = [str(pd.Timestamp(d).date()) for d in D.calendar(freq="day")]
    instruments = sorted(D.list_instruments(D.instruments("all"), as_list=True))
    if calendar != SESSIONS or instruments != sorted(ASSETS):
        raise AssertionError("native provider calendar/instrument roundtrip mismatch")
    manifest = {
        "matches": True, "rows": len(actual), "calendar": calendar, "assets": instruments,
        "fields": FIELDS, "feature_writer": "Qlib FileFeatureStorage.write (not hand-packed binary)",
        "files_sha256": {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in sorted(root.rglob("*")) if p.is_file()},
    }
    return manifest


def run_validation(provider_root: Path) -> dict:
    import numpy as np
    import pandas as pd
    import qlib
    from qlib.backtest.account import Account
    from qlib.backtest.decision import Order, TradeDecisionWO
    from qlib.backtest.exchange import Exchange
    from qlib.backtest.executor import SimulatorExecutor
    from qlib.backtest.position import Position
    from qlib.backtest.utils import CommonInfrastructure
    from qlib.strategy.base import BaseStrategy

    if qlib.__version__ != "0.9.7":
        raise RuntimeError("this probe characterizes pinned Qlib 0.9.7 only")
    native = build_native_provider(provider_root)
    day, later = map(pd.Timestamp, SESSIONS[1:3])

    def exchange(**overrides):
        config = dict(freq="day", start_time=SESSIONS[0], end_time=SESSIONS[-1],
                      codes=ASSETS, deal_price="$open", trade_unit=1,
                      limit_threshold=("$buy_block", "$sell_block"),
                      open_cost=0.0, close_cost=0.0, min_cost=0.0)
        config.update(overrides)
        return Exchange(**config)

    def deal(engine, position, qty, side=Order.BUY, asset="SYNTH", when=day, usage=None):
        order = Order(asset, qty, side, when, when)
        value, cost, price = engine.deal_order(
            order, position=position, dealt_order_amount=defaultdict(float) if usage is None else usage,
        )
        if usage is not None:
            usage[asset] += order.deal_amount
        return {"filled_qty": float(order.deal_amount), "value": float(value),
                "cost": float(cost), "price": float(price) if np.isfinite(price) else None}

    result = {"qlib_version": qlib.__version__, "python": platform.python_version(),
              "provider_root": str(provider_root.resolve()),
              "native_provider": native, "fixture_kind": "synthetic_only"}
    for mode, price_field in (("next_open", "$open"), ("next_close", "$close")):
        engine = exchange(deal_price=price_field)
        account = Account(init_cash=10000, port_metr_enabled=False)
        fill = deal(engine, account.current_position, 10)
        account.update_current_position(day, day, engine)
        row = {**fill, "cash": account.get_cash(), "entry_nav": account.current_position.calculate_value()}
        account.update_current_position(later, later, engine)
        row["later_nav"] = account.current_position.calculate_value()
        result[mode] = row
    price_selection = {}
    for mode, price_field in (("open", "$open"), ("close", "$close")):
        engine = exchange(deal_price=price_field)
        account = Account(init_cash=10000, port_metr_enabled=False)
        fill = deal(engine, account.current_position, 10, when=later)
        account.update_current_position(later, later, engine)
        price_selection[mode] = {**fill, "cash": account.get_cash(),
                                 "nav": account.current_position.calculate_value()}
    result["price_selection"] = price_selection
    engine = exchange()
    position = Position(cash=10000)
    result["insufficient_cash"] = {**deal(exchange(trade_unit=100), position, 100), "cash": position.get_cash()}
    clipped_position = Position(cash=10000)
    result["cash_clipping"] = deal(engine, clipped_position, 100)
    fees = exchange(open_cost=0.001, close_cost=0.005, min_cost=5)
    position = Position(cash=10000)
    buy = deal(fees, position, 10)
    cash_after_buy = position.get_cash()
    sell = deal(fees, position, 10, Order.SELL)
    result["fees"] = {"buy_cost": buy["cost"], "sell_cost": sell["cost"],
                      "cash_after_buy": cash_after_buy, "cash_after_sell": position.get_cash()}
    capacity = {}
    for key, kind, shared, lot in (("cum_shared", "cum", True, 1), ("cum_no_shared", "cum", False, 1),
                                   ("current_shared", "current", True, 1), ("lot_100", "cum", True, 100)):
        capped = exchange(volume_threshold=(kind, "$volume * 0.1"), trade_unit=lot)
        usage = defaultdict(float) if shared else None
        position = Position(cash=100000)
        capacity[key] = [deal(capped, position, 80, usage=usage)["filled_qty"] for _ in range(2)]
    capped = exchange(volume_threshold=("cum", "$volume * 0.1"))
    account = Account(init_cash=100000, port_metr_enabled=False)
    infra = CommonInfrastructure(trade_account=account, trade_exchange=capped)
    executor = SimulatorExecutor(time_per_step="day", start_time=day, end_time=later,
                                 common_infra=infra, generate_portfolio_metrics=False)
    strategy = BaseStrategy(level_infra=executor.get_level_infra(), common_infra=infra)
    orders = [Order("SYNTH", 80, Order.BUY, day, day) for _ in range(2)]
    executor.execute(TradeDecisionWO(orders, strategy))
    capacity["executor_shared"] = [float(order.deal_amount) for order in orders]
    next_order = Order("SYNTH", 80, Order.BUY, later, later)
    executor.execute(TradeDecisionWO([next_order], strategy))
    capacity["executor_next_session"] = float(next_order.deal_amount)
    result["capacity"] = capacity
    calendar_account = Account(init_cash=100000, port_metr_enabled=False)
    calendar_infra = CommonInfrastructure(trade_account=calendar_account, trade_exchange=engine)
    calendar_executor = SimulatorExecutor(
        time_per_step="day", start_time=SESSIONS[0], end_time=day,
        common_infra=calendar_infra, generate_portfolio_metrics=False,
    )
    calendar_strategy = BaseStrategy(level_infra=calendar_executor.get_level_infra(), common_infra=calendar_infra)
    calendar_steps = []
    for _ in range(2):
        calendar_steps.append(str(calendar_executor.trade_calendar.get_step_time()[0].date()))
        calendar_executor.execute(TradeDecisionWO([], calendar_strategy))
    result["executor_calendar"] = calendar_steps
    restrictions = {}
    for key, asset, side in (("limitup_buy", "LIMITUP", Order.BUY), ("limitup_sell", "LIMITUP", Order.SELL),
                             ("limitdown_buy", "LIMITDOWN", Order.BUY), ("limitdown_sell", "LIMITDOWN", Order.SELL),
                             ("halted_buy", "HALTED", Order.BUY), ("halted_sell", "HALTED", Order.SELL),
                             ("missing_buy", "MISSING", Order.BUY), ("missing_sell", "MISSING", Order.SELL),
                             ("zero_volume_buy", "ZEROVOL", Order.BUY)):
        position = Position(cash=100000, position_dict={asset: {"amount": 100, "price": 120}})
        restrictions[key] = deal(engine, position, 100, side, asset)["filled_qty"]
    stale = Account(init_cash=0, position_dict={"HALTED": {"amount": 100, "price": 10}}, port_metr_enabled=False)
    stale.update_current_position(day, day, engine)
    restrictions["stale_valuation"] = stale.current_position.calculate_value()
    missing = Account(init_cash=0, position_dict={"MISSING": {"amount": 100, "price": 10}}, port_metr_enabled=False)
    missing.update_current_position(day, day, engine)
    restrictions["missing_close_retains_old_valuation"] = missing.current_position.calculate_value()
    restrictions["zero_volume_with_capacity"] = deal(capped, Position(cash=100000), 100, asset="ZEROVOL")["filled_qty"]
    restrictions["missing_open_falls_back_to_close"] = deal(engine, Position(cash=100000), 100, asset="NOOPEN")["price"]
    result["restrictions"] = restrictions
    position = Position(cash=12000)
    position.settle_start(Position.ST_CASH)
    deal(engine, position, 100)
    same_day_sell = deal(engine, position, 100, Order.SELL)
    settlement = {"same_session_sell_qty": same_day_sell["filled_qty"],
                  "available_cash_before_commit": position.get_cash(),
                  "cash_including_delayed": position.get_cash(include_settle=True)}
    position.settle_commit()
    settlement["available_cash_after_commit"] = position.get_cash()
    result["settlement"] = settlement
    result["checks"] = {
        "native_provider": native["matches"],
        "next_entry_navs": all(result[k]["entry_nav"] == 10000 and result[k]["later_nav"] == 10120
                               and result[k]["cash"] == 8800 and result[k]["filled_qty"] == 10
                               for k in ("next_open", "next_close")),
        "open_close_price_selection": [price_selection[k]["price"] for k in ("open", "close")] == [125, 132],
        "open_close_cash_and_nav": [(price_selection[k]["cash"], price_selection[k]["nav"])
                                     for k in ("open", "close")] == [(8750, 10070), (8680, 10000)],
        "holiday_calendar": calendar_steps == SESSIONS[:2],
        "insufficient_cash_100_share_lot": result["insufficient_cash"]["filled_qty"] == 0 and result["insufficient_cash"]["cash"] == 10000,
        "cash_clipping_characterized": result["cash_clipping"]["filled_qty"] == 83,
        "cost_reconciliation": result["fees"] == {"buy_cost": 5, "sell_cost": 6, "cash_after_buy": 8795, "cash_after_sell": 9989},
        "capacity_shared": capacity["cum_shared"] == capacity["executor_shared"] == [80, 20],
        "capacity_non_shared_characterized": capacity["cum_no_shared"] == capacity["current_shared"] == [80, 80],
        "capacity_resets": capacity["executor_next_session"] == 80,
        "invalid_80_share_lot_not_filled": capacity["lot_100"] == [0, 0],
        "cash_settlement_is_not_sellable_lock": settlement["same_session_sell_qty"] == 100,
        "cash_settlement_values": [settlement[k] for k in ("available_cash_before_commit", "cash_including_delayed", "available_cash_after_commit")] == [0, 12000, 12000],
        "directional_limits": [restrictions[k] for k in ("limitup_buy", "limitup_sell", "limitdown_buy", "limitdown_sell")] == [0, 100, 100, 0],
        "blocked_and_missing_not_executable": all(restrictions[k] == 0 for k in ("halted_buy", "halted_sell", "missing_buy", "missing_sell")),
        "stale_and_missing_valuation_characterized": restrictions["stale_valuation"] == restrictions["missing_close_retains_old_valuation"] == 1000,
        "zero_volume_requires_capacity_policy": [restrictions[k] for k in ("zero_volume_buy", "zero_volume_with_capacity")] == [100, 0],
        "missing_open_fallback_characterized": restrictions["missing_open_falls_back_to_close"] == 120,
    }
    result["checks"] = {name: bool(passed) for name, passed in result["checks"].items()}
    package = Path(qlib.__file__).parent
    result["source_sha256"] = {name: hashlib.sha256((package / name).read_bytes()).hexdigest()
                               for name in ("backtest/exchange.py", "backtest/account.py", "backtest/position.py",
                                            "backtest/executor.py", "data/storage/file_storage.py")}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-root", type=Path, required=True, help="new external directory; never overwritten")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    if args.output.is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("candidate report must be outside the repository")
    if args.output.exists():
        parser.error("report already exists; use a new output path")
    result = run_validation(args.provider_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        output.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if all(result["checks"].values()) else 1)


if __name__ == "__main__":
    main()
