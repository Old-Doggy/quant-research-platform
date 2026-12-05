"""Stage 21.05 isolated seeded-demo strategy and portfolio prototype."""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "strategy_portfolio"
STRATEGY_CATALOG = (
    {"key": "trend_follow_demo", "label": "趋势跟随模板", "description": "短均线向上穿越长均线后持有"},
    {"key": "reversal_demo", "label": "短期反转模板", "description": "短期回撤后进行等权再平衡"},
)
ASSETS = ("DEMO_A", "DEMO_B", "DEMO_C", "DEMO_D")
ACTIONS = {"open_strategy", "run_demo", "open_result", "open_portfolio", "open_trades"}


def _context_id(strategy_key: str, initial_cash: float, fee_bps: float) -> str:
    raw = json.dumps({"strategy": strategy_key, "cash": initial_cash, "fee_bps": fee_bps}, sort_keys=True)
    return "strategy21-05-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _prices() -> pd.DataFrame:
    dates = pd.bdate_range("2024-01-02", periods=96)
    rows: list[dict[str, object]] = []
    for index, asset in enumerate(ASSETS):
        base = 80.0 + index * 13
        for day, date in enumerate(dates):
            trend = 0.0008 * day * (1 + index * 0.08)
            cycle = 0.018 * np.sin((day + index * 3) / (5.5 + index))
            pullback = -0.012 if 48 <= day <= 55 else 0.0
            rows.append({"date": date, "asset": asset, "close": round(base * (1 + trend + cycle + pullback), 6)})
    return pd.DataFrame(rows)


def _weights() -> list[dict[str, object]]:
    values = (0.35, 0.30, 0.20, 0.15)
    return [{"asset": asset, "target_weight": weight} for asset, weight in zip(ASSETS, values)]


def _fill_record(date: pd.Timestamp, asset: str, side: str, quantity: float, price: float, fee_bps: float, reason: str) -> dict[str, object]:
    notional = quantity * price
    fee = notional * fee_bps / 10000.0
    return {
        "event_id": f"DEMO_RUN:{date:%Y-%m-%d}:{side}:{asset}",
        "date": date.strftime("%Y-%m-%d"),
        "asset": asset,
        "side": side,
        "quantity": round(quantity, 6),
        "price": round(price, 6),
        "notional": round(notional, 6),
        "fee": round(fee, 6),
        "reason": reason,
        "status": "FILLED",
    }


def _execute_rebalance(date: pd.Timestamp, prices: dict[str, float], positions: dict[str, float], cash: float, weights: list[dict[str, object]], fee_bps: float, fills: list[dict[str, object]], reason: str) -> float:
    for asset, quantity in list(positions.items()):
        if quantity <= 0:
            continue
        fill = _fill_record(date, asset, "SELL", quantity, prices[asset], fee_bps, reason + " exit")
        cash += fill["notional"] - fill["fee"]
        fills.append(fill)
        positions[asset] = 0.0
    nav = cash
    for item in weights:
        asset = str(item["asset"])
        quantity = nav * float(item["target_weight"]) / prices[asset]
        fill = _fill_record(date, asset, "BUY", quantity, prices[asset], fee_bps, reason + " entry")
        cash -= fill["notional"] + fill["fee"]
        positions[asset] = quantity
        fills.append(fill)
    return cash


def _calculate_result(state: dict[str, object]) -> dict[str, object]:
    initial_cash = float(state["initial_cash"])
    fee_bps = float(state["fee_bps"])
    prices = _prices()
    dates = list(prices["date"].drop_duplicates())
    weights = list(state["portfolio_weights"])
    positions = {asset: 0.0 for asset in ASSETS}
    fills: list[dict[str, object]] = []
    cash = initial_cash
    equity: list[dict[str, object]] = []
    for index, date in enumerate(dates):
        day = prices[prices["date"].eq(date)]
        price_map = {str(row.asset): float(row.close) for row in day.itertuples()}
        if index == 8:
            cash = _execute_rebalance(date, price_map, positions, cash, weights, fee_bps, fills, "initial allocation")
        elif index == 40:
            cash = _execute_rebalance(date, price_map, positions, cash, weights, fee_bps, fills, "scheduled rebalance")
        elif index == 75:
            for asset, quantity in list(positions.items()):
                if quantity <= 0:
                    continue
                fill = _fill_record(date, asset, "SELL", quantity, price_map[asset], fee_bps, "risk exit")
                cash += fill["notional"] - fill["fee"]
                fills.append(fill)
                positions[asset] = 0.0
        holdings = sum(quantity * price_map[asset] for asset, quantity in positions.items())
        equity.append({"date": date.strftime("%Y-%m-%d"), "cash": round(cash, 6), "holdings": round(holdings, 6), "nav": round(cash + holdings, 6)})
    total_fees = sum(float(fill["fee"]) for fill in fills)
    return {
        "run_id": "run21-05-" + hashlib.sha256(json.dumps(fills, sort_keys=True).encode()).hexdigest()[:12],
        "engine_label": "seeded demo accounting",
        "equity_curve": equity,
        "fills": fills,
        "final_cash": round(cash, 6),
        "ending_nav": equity[-1]["nav"],
        "gross_return": round(equity[-1]["nav"] / initial_cash - 1, 6),
        "fees": round(total_fees, 6),
        "diagnostics": {"cash_reconciled": abs(equity[-1]["nav"] - cash) < 1e-5, "seeded_demo_only": True, "orders": len(fills)},
    }


def _build_state(strategy_key: str, initial_cash: float, fee_bps: float, research_runs: int = 0, result: dict[str, object] | None = None, selected_action: str | None = None) -> dict[str, object]:
    if strategy_key not in {item["key"] for item in STRATEGY_CATALOG}:
        raise ValueError(f"unknown strategy: {strategy_key}")
    if initial_cash <= 0 or initial_cash > 100_000_000:
        raise ValueError("initial cash must be within the supported range")
    if fee_bps < 0 or fee_bps > 1000:
        raise ValueError("fee bps must be within the supported range")
    strategy = next(item for item in STRATEGY_CATALOG if item["key"] == strategy_key)
    return {
        "strategy_key": strategy_key,
        "strategy_label": strategy["label"],
        "strategy_description": strategy["description"],
        "strategy_catalog": [dict(item) for item in STRATEGY_CATALOG],
        "initial_cash": float(initial_cash),
        "fee_bps": float(fee_bps),
        "portfolio_weights": _weights(),
        "assets": list(ASSETS),
        "context_id": _context_id(strategy_key, float(initial_cash), float(fee_bps)),
        "data_mode": "seeded_demo",
        "evidence_state": "READY",
        "status": "result" if result else "draft",
        "result": result,
        "research_runs": int(research_runs),
        "selected_action": selected_action if selected_action in ACTIONS else None,
        "limitations": [
            "结果为 seeded demo 资金账本演示，不代表真实市场回测或可交易绩效。",
            "成交、费用和持仓仅用于说明事件链；真实会话、PIT、公司行为和可交易性仍需正式数据门禁。",
            "组合权重为等策略模板配置，未接入用户账户、私有策略或真实资金。",
        ],
    }


def build_strategy_state(strategy_key: str = "trend_follow_demo", initial_cash: float = 1_000_000.0, fee_bps: float = 5.0) -> dict[str, object]:
    return _build_state(strategy_key, initial_cash, fee_bps)


def configure_strategy(state: dict[str, object], strategy_key: str, initial_cash: float, fee_bps: float) -> dict[str, object]:
    return _build_state(strategy_key, initial_cash, fee_bps, research_runs=int(state["research_runs"]))


def run_demo_backtest(state: dict[str, object]) -> dict[str, object]:
    result = _calculate_result(state)
    return _build_state(str(state["strategy_key"]), float(state["initial_cash"]), float(state["fee_bps"]), int(state["research_runs"]) + 1, result, "open_result")


def decode_strategy_action(value: object, state: dict[str, object]) -> dict[str, object]:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"schema", "context_id", "action"}:
        raise ValueError("invalid strategy action envelope")
    if value["schema"] != 1 or value["context_id"] != state["context_id"]:
        raise ValueError("action is not in the current strategy context")
    if value["action"] not in ACTIONS:
        raise ValueError(f"unknown strategy action: {value['action']}")
    return {**state, "action": value["action"], "selected_action": value["action"]}


def strategy_html(state: dict[str, object]) -> str:
    serialized = json.dumps(state, ensure_ascii=False, separators=(",", ":"), default=str)
    if "</script" in serialized.lower():
        raise ValueError("strategy state contains unsafe script terminator")
    runtime = (FRONTEND / "strategy_runtime.js").read_text(encoding="utf-8")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{{box-sizing:border-box}}html,body{{margin:0;min-height:700px;background:#f5f7fa;color:#24343c;font:13px Arial,"Microsoft YaHei",sans-serif}}#strategy-layout{{display:grid;grid-template-columns:190px minmax(0,1fr);min-height:700px}}#strategy-nav{{background:#fff;border-right:1px solid #dfe5e9;padding:16px}}#strategy-nav h1{{font-size:16px;margin:0 0 4px}}#strategy-nav p{{color:#657781;font-size:11px;margin:0 0 18px}}#strategy-nav button{{display:block;width:100%;padding:9px 8px;margin:0 0 5px;border:1px solid transparent;background:#fff;border-radius:4px;text-align:left;color:#52636c;cursor:pointer}}#strategy-nav button:hover,#strategy-nav button.selected{{background:#eaf4f1;color:#176b55;border-color:#b9ded2}}#strategy-main{{padding:18px;min-width:0}}#strategy-main header{{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;margin-bottom:16px}}#strategy-main h2{{font-size:20px;margin:0 0 5px}}#strategy-main .sub{{color:#657781;margin:0}}.status{{border:1px solid #b9ded2;background:#eef8f4;color:#176b55;border-radius:14px;padding:5px 9px;white-space:nowrap;font-size:11px}}.summary,.metric-grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-bottom:14px}}.card{{background:#fff;border:1px solid #dfe5e9;border-radius:5px;padding:12px;margin-bottom:10px}}.card h3{{font-size:12px;margin:0 0 8px;color:#52636c}}.metric{{font-size:22px;font-variant-numeric:tabular-nums}}.hint{{color:#657781;line-height:1.6}}.weights{{width:100%;border-collapse:collapse}}.weights th,.weights td{{padding:8px;border-bottom:1px solid #edf0f2;text-align:right}}.weights th:first-child,.weights td:first-child{{text-align:left}}.weights tfoot td{{font-weight:700}}.table-wrap{{overflow:auto}}.tag{{display:inline-block;border:1px solid #dfe5e9;border-radius:12px;padding:3px 7px;margin-right:5px;color:#52636c}}.trade{{border-left:3px solid #3d8e78;padding:8px 10px;margin:8px 0;background:#f8fbfa}}ul{{padding-left:20px;line-height:1.65}}@media(max-width:700px){{html,body{{min-height:760px}}#strategy-layout{{display:block}}#strategy-nav{{border-right:0;border-bottom:1px solid #dfe5e9;padding:10px;display:flex;gap:5px;overflow-x:auto;align-items:center}}#strategy-nav h1,#strategy-nav p{{display:none}}#strategy-nav button{{width:auto;min-width:76px;margin:0;white-space:nowrap}}#strategy-main{{padding:12px}}#strategy-main header{{display:block}}.status{{display:inline-block;margin-top:8px}}.summary,.metric-grid{{grid-template-columns:1fr 1fr}}.summary .card:first-child{{grid-column:1/-1}}}}
</style></head><body><div id="strategy-layout"><nav id="strategy-nav"><h1>Strategy Lab</h1><p>Seeded research prototype</p><button data-action="open_strategy">策略配置</button><button data-action="run_demo">运行样例</button><button data-action="open_result">绩效结果</button><button data-action="open_portfolio">组合权重</button><button data-action="open_trades">成交 / 资金</button></nav><main id="strategy-main"><header><div><h2 id="strategy-title">策略配置</h2><p class="sub">{state["strategy_label"]} · {state["strategy_description"]}</p></div><span class="status">{state["status"].upper()} · seeded demo</span></header><div id="strategy-content"></div></main></div><script>window.__STRATEGY_STATE__={serialized};</script><script>{runtime}</script></body></html>'''


def prepare_strategy_frontend(target: Path) -> Path:
    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("prototype frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "strategy.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target
