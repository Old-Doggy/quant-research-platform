"""Public templates share the existing engine; private strategy code is excluded."""
from __future__ import annotations

import pandas as pd
from portfolio_app.backtest import run_backtest
from portfolio_app.strategies import STRATEGIES as DEFINITIONS, generate_signal
from .data import single_symbol

STRATEGIES = {item.key: item.name for item in DEFINITIONS}
EVENT_FIELDS = ("event_id", "event_type", "symbol", "side", "decision_date", "effective_date", "reason_code", "reason_text_public", "status")


def run_strategy_demo(frame: pd.DataFrame, strategy: str = "trend", *, symbol: str | None = None,
                      transaction_cost: float = 0.001, slippage_bps: float = 0.0,
                      execution_policy: str = "next_day_close") -> dict[str, object]:
    if strategy not in STRATEGIES:
        raise ValueError("unknown public template")
    data = single_symbol(frame, symbol)
    if strategy == "quality_momentum" and not {"roe", "pb"}.issubset(data.columns):
        raise ValueError("quality momentum requires ROE and PB; missing fundamentals are not invented")
    data["return"] = data["close"].pct_change().fillna(0.0)
    signal = generate_signal(data, strategy)
    result, _ = run_backtest(signal, transaction_cost=transaction_cost, slippage_bps=slippage_bps,
                             execution_policy=execution_policy)
    events = [{key: event[key] for key in EVENT_FIELDS if key in event}
              for event in result.attrs.get("trade_events", [])]
    return {
        "mode": data.attrs["public_mode"],
        "strategy": {"id": strategy, "name": STRATEGIES[strategy], "execution": execution_policy},
        "metrics": {"total_return": float(result["equity"].iloc[-1] - 1),
                    "max_drawdown": float(result["drawdown"].min()), "observations": len(result),
                    "events": len(events), "cost_drag_sum": float(result["total_cost_amount"].sum())},
        "series": result[["trade_date", "close", "equity", "benchmark_equity", "drawdown", "position"]].to_dict("records"),
        "events": events,
    }
