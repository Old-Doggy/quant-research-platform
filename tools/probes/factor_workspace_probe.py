"""Stage 21.04 isolated seeded-demo factor workspace prototype."""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "factor_workspace"
FACTOR_CATALOG = (
    {"key": "momentum_20d", "label": "20D Momentum", "description": "过去20个交易日收益排序"},
    {"key": "reversal_5d", "label": "5D Reversal", "description": "过去5个交易日收益的反向排序"},
    {"key": "volatility_20d", "label": "20D Low Volatility", "description": "过去20个交易日波动率的反向排序"},
)
HORIZONS = (1, 3, 5)
ACTIONS = {"open_catalog", "open_config", "open_preflight", "open_result", "open_draft"}
ASSETS = ("DEMO_A", "DEMO_B", "DEMO_C", "DEMO_D", "DEMO_E", "DEMO_F", "DEMO_G", "DEMO_H")


def _context_id(factor_key: str, horizon: int, quantiles: int) -> str:
    value = json.dumps({"factor": factor_key, "horizon": horizon, "quantiles": quantiles}, sort_keys=True)
    return "factor21-04-" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _panel() -> pd.DataFrame:
    dates = pd.bdate_range("2024-01-02", periods=180)
    rows: list[dict[str, object]] = []
    for index, asset in enumerate(ASSETS):
        base = 80.0 + index * 7
        for day_index, date in enumerate(dates):
            close = base * (1 + 0.0003 * day_index + 0.006 * np.sin(day_index / (5 + index)) + 0.001 * index)
            rows.append({"date": date, "asset": asset, "close": round(close, 6)})
    data = pd.DataFrame(rows).sort_values(["asset", "date"]).reset_index(drop=True)
    grouped = data.groupby("asset", group_keys=False)
    data["return_1d"] = grouped["close"].pct_change()
    data["return_5d"] = grouped["close"].pct_change(5)
    data["return_20d"] = grouped["close"].pct_change(20)
    data["vol_20d"] = grouped["return_1d"].transform(lambda values: values.rolling(20, min_periods=20).std())
    return data


def _factor_values(data: pd.DataFrame, factor_key: str) -> pd.Series:
    if factor_key == "momentum_20d":
        return data["return_20d"]
    if factor_key == "reversal_5d":
        return -data["return_5d"]
    if factor_key == "volatility_20d":
        return -data["vol_20d"]
    raise ValueError(f"unknown factor: {factor_key}")


def _calculate_results(factor_key: str, horizon: int, quantiles: int = 4) -> dict[str, object]:
    data = _panel().copy()
    data["factor"] = _factor_values(data, factor_key)
    data["forward_return"] = data.groupby("asset")["close"].shift(-horizon) / data["close"] - 1
    data = data.dropna(subset=["factor", "forward_return"]).copy()
    data["quantile"] = data.groupby("date")["factor"].transform(lambda values: pd.qcut(values.rank(method="first"), quantiles, labels=False) + 1 if len(values) >= quantiles else np.nan)
    daily_ic = data.groupby("date").apply(lambda frame: frame["factor"].rank().corr(frame["forward_return"].rank()), include_groups=False).dropna()
    quantile = data.groupby("quantile", observed=True)["forward_return"].mean().round(8)
    top = data.loc[data["quantile"].eq(quantiles), ["date", "asset"]].sort_values("date")
    top_sets = top.groupby("date")["asset"].apply(set)
    turnover = top_sets.combine(top_sets.shift(1), lambda current, previous: np.nan if previous is None or not isinstance(previous, set) else 1 - len(current & previous) / max(len(previous), 1)).dropna()
    return {
        "ic": float(daily_ic.mean()) if len(daily_ic) else None,
        "ic_observations": int(len(daily_ic)),
        "quantile_returns": {str(int(key)): float(value) for key, value in quantile.items()},
        "top_quantile_turnover": float(turnover.mean()) if len(turnover) else None,
        "sample_rows": int(len(data)),
        "horizon": horizon,
        "quantiles": quantiles,
        "overlapping_forward_windows": horizon > 1,
    }


def _preflight(factor_key: str, horizon: int, quantiles: int) -> dict[str, object]:
    result = _calculate_results(factor_key, horizon, quantiles)
    checks = {
        "factor_values_available": result["sample_rows"] > 0,
        "forward_returns_available": result["ic_observations"] > 0,
        "quantile_count_valid": len(result["quantile_returns"]) == quantiles,
        "point_in_time_review": "pending_demo_review",
    }
    return {"requested": False, "passed": all(value is True for value in checks.values() if isinstance(value, bool)), "checks": checks}


def _build_state(factor_key: str, horizon: int, quantiles: int, preflight_requested: bool = False, research_runs: int = 0, selected_action: str | None = None) -> dict[str, object]:
    if factor_key not in {item["key"] for item in FACTOR_CATALOG}:
        raise ValueError(f"unknown factor: {factor_key}")
    if horizon not in HORIZONS:
        raise ValueError("unsupported factor horizon")
    if quantiles not in {3, 4, 5}:
        raise ValueError("quantiles must be 3, 4 or 5")
    result = _calculate_results(factor_key, horizon, quantiles)
    preflight = _preflight(factor_key, horizon, quantiles)
    preflight["requested"] = preflight_requested
    selected = selected_action if selected_action in ACTIONS else None
    factor_dates = _panel()["date"].drop_duplicates().dt.strftime("%Y-%m-%d").tolist()
    return {
        "factor_key": factor_key,
        "factor_catalog": [dict(item) for item in FACTOR_CATALOG],
        "factor_description": next(item["description"] for item in FACTOR_CATALOG if item["key"] == factor_key),
        "horizon": horizon,
        "forward_return_label": f"{horizon}D forward return",
        "quantiles": quantiles,
        "factor_dates": factor_dates,
        "assets": list(ASSETS),
        "metrics": result,
        "quantile_returns": result["quantile_returns"],
        "preflight": preflight,
        "context_id": _context_id(factor_key, horizon, quantiles),
        "data_mode": "seeded_demo",
        "evidence_state": "READY",
        "status": "draft",
        "selected_action": selected,
        "research_runs": research_runs,
        "limitations": [
            "结果为 seeded demo 描述性统计，不代表真实市场因子表现。",
            "forward returns 使用观察到的收盘序列；缺失价格和 PIT 可用性仍需正式数据门禁。",
            "多日持有窗口存在重叠观测，不据此声称 statistical significance。",
            "当前不进行参数优化、收益排名或生产因子发布。",
        ],
    }


def build_factor_state(factor_key: str = "momentum_20d", horizon: int = 1, quantiles: int = 4) -> dict[str, object]:
    return _build_state(factor_key, horizon, quantiles)


def switch_factor(state: dict[str, object], factor_key: str) -> dict[str, object]:
    return _build_state(factor_key, int(state["horizon"]), int(state["quantiles"]), research_runs=int(state["research_runs"]))


def switch_horizon(state: dict[str, object], horizon: int) -> dict[str, object]:
    return _build_state(str(state["factor_key"]), horizon, int(state["quantiles"]), research_runs=int(state["research_runs"]))


def toggle_preflight(state: dict[str, object], requested: bool) -> dict[str, object]:
    return _build_state(str(state["factor_key"]), int(state["horizon"]), int(state["quantiles"]), preflight_requested=requested, research_runs=int(state["research_runs"]))


def decode_factor_action(value: object, state: dict[str, object]) -> dict[str, object] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"schema", "context_id", "action"}:
        raise ValueError("invalid factor action envelope")
    if value["schema"] != 1 or value["context_id"] != state["context_id"]:
        raise ValueError("action is not in the current factor context")
    action = value["action"]
    if action not in ACTIONS:
        raise ValueError(f"unknown factor action: {action}")
    return {**state, "selected_action": action}


def factor_html(state: dict[str, object]) -> str:
    """Build a self-contained, offline factor workspace document."""
    serialized = json.dumps(state, ensure_ascii=False, separators=(",", ":"), default=str)
    if "</script" in serialized.lower():
        raise ValueError("factor state contains unsafe script terminator")
    runtime = (FRONTEND / "factor_runtime.js").read_text(encoding="utf-8")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{{box-sizing:border-box}}html,body{{margin:0;min-height:680px;background:#f5f7fa;color:#24343c;font:13px Arial,"Microsoft YaHei",sans-serif}}#factor-layout{{display:grid;grid-template-columns:190px minmax(0,1fr);min-height:680px}}#factor-nav{{background:#fff;border-right:1px solid #dfe5e9;padding:16px}}#factor-nav h1{{font-size:16px;margin:0 0 4px}}#factor-nav p{{color:#657781;font-size:11px;margin:0 0 18px}}#factor-nav button{{display:block;width:100%;padding:9px 8px;margin:0 0 5px;border:1px solid transparent;background:#fff;border-radius:4px;text-align:left;color:#52636c;cursor:pointer}}#factor-nav button:hover,#factor-nav button.selected{{background:#eaf4f1;color:#176b55;border-color:#b9ded2}}#factor-main{{padding:18px;min-width:0}}#factor-main header{{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;margin-bottom:16px}}#factor-main h2{{font-size:20px;margin:0 0 5px}}#factor-main .sub{{color:#657781;margin:0}}.status{{border:1px solid #b9ded2;background:#eef8f4;color:#176b55;border-radius:14px;padding:5px 9px;white-space:nowrap;font-size:11px}}.summary,.metric-grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-bottom:14px}}.card{{background:#fff;border:1px solid #dfe5e9;border-radius:5px;padding:12px;margin-bottom:10px}}.card h3{{font-size:12px;margin:0 0 8px;color:#52636c}}.metric{{font-size:22px;font-variant-numeric:tabular-nums}}.hint{{color:#657781;line-height:1.6}}.bar-row{{display:grid;grid-template-columns:42px minmax(0,1fr) 74px;gap:8px;align-items:center;margin:8px 0}}.bar{{height:10px;background:#d8e8e3;border-radius:2px}}.bar i{{display:block;height:100%;background:#3d8e78;border-radius:2px}}ul{{padding-left:20px;line-height:1.65}}@media(max-width:700px){{html,body{{min-height:760px}}#factor-layout{{display:block}}#factor-nav{{border-right:0;border-bottom:1px solid #dfe5e9;padding:10px;display:flex;gap:5px;overflow-x:auto;align-items:center}}#factor-nav h1,#factor-nav p{{display:none}}#factor-nav button{{width:auto;min-width:64px;margin:0;white-space:nowrap}}#factor-main{{padding:12px}}#factor-main header{{display:block}}.status{{display:inline-block;margin-top:8px}}.summary,.metric-grid{{grid-template-columns:1fr 1fr}}.summary .card:first-child{{grid-column:1/-1}}}}
</style></head><body><div id="factor-layout"><nav id="factor-nav"><h1>Factor Lab</h1><p>Seeded research prototype</p><button data-action="open_catalog">目录</button><button data-action="open_config">配置</button><button data-action="open_preflight">预检</button><button data-action="open_result">结果</button><button data-action="open_draft">草案</button></nav><main id="factor-main"><header><div><h2 id="factor-title">因子工作区</h2><p class="sub">{state["factor_key"]} · {state["forward_return_label"]}</p></div><span class="status">DRAFT · seeded demo</span></header><div id="factor-content"></div></main></div><script>window.__FACTOR_STATE__={serialized};</script><script>{runtime}</script></body></html>'''


def prepare_factor_frontend(target: Path) -> Path:
    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("prototype frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "factor.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target
