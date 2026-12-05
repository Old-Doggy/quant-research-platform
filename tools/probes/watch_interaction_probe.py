"""Stage 21.03 isolated seeded-demo watch interaction prototype."""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil

import pandas as pd

from portfolio_app.chart_payload import build_ohlcv_payload
from portfolio_app.data_catalog import BASELINE_SYMBOLS, generate_seeded_baseline
from portfolio_app.indicators import normalize_indicator_config
from portfolio_app.chart_bridge import chart_bridge_html
from portfolio_app.chart_bridge import chart_bridge_html


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "watch_interaction"
SYMBOLS = tuple(item[0] for item in BASELINE_SYMBOLS)
PERIODS = ("1d", "1w", "1m")
DEFAULT_INDICATORS = [{"key": "MA", "params": {"period": 20}}]


def _context_id(symbol: str, period: str, config: list[dict[str, object]]) -> str:
    raw = json.dumps({"symbol": symbol, "period": period, "indicators": config}, sort_keys=True)
    return "watch21-03-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _period_frame(frame: pd.DataFrame, symbol: str, period: str) -> pd.DataFrame:
    if period == "1d":
        return frame.loc[frame["symbol"].eq(symbol)].copy()
    data = frame.loc[frame["symbol"].eq(symbol)].copy()
    data["trade_date"] = pd.to_datetime(data["trade_date"])
    data = data.set_index("trade_date")
    rule = "W-FRI" if period == "1w" else "ME"
    grouped = data.resample(rule, label="right", closed="right").agg(
        symbol=("symbol", "last"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        vol=("vol", "sum"),
        amount=("amount", "sum"),
    ).dropna(subset=["open", "high", "low", "close"]).reset_index()
    return grouped


def _demo_events(frame: pd.DataFrame, symbol: str) -> list[dict[str, object]]:
    data = frame.loc[frame["symbol"].eq(symbol)].sort_values("trade_date").reset_index(drop=True)
    dates = data["trade_date"].tolist()
    return [
        {"event_id": f"{symbol}:fill:buy", "event_type": "FILL", "side": "BUY", "effective_date": dates[-80], "reason_code": "TREND_ENTRY", "reason_text_public": "Seeded trend entry"},
        {"event_id": f"{symbol}:fill:sell", "event_type": "FILL", "side": "SELL", "effective_date": dates[-32], "reason_code": "RISK_EXIT", "reason_text_public": "Seeded risk exit"},
    ]


def _period_events(events: list[dict[str, object]], bars: list[dict[str, object]]) -> list[dict[str, object]]:
    dates = pd.to_datetime([bar["time"] for bar in bars])
    output = []
    for event in events:
        effective = pd.Timestamp(event["effective_date"])
        eligible = dates[dates >= effective]
        if len(eligible) == 0:
            continue
        mapped = dict(event)
        mapped["effective_date"] = eligible[0].strftime("%Y-%m-%d")
        output.append(mapped)
    return output


def _build_state(symbol: str, period: str, indicator_config: list[dict[str, object]], research_runs: int = 0, selected_event_id: str | None = None) -> dict[str, object]:
    if symbol not in SYMBOLS:
        raise ValueError(f"unknown demo symbol: {symbol}")
    if period not in PERIODS:
        raise ValueError(f"unsupported demo period: {period}")
    config = normalize_indicator_config(indicator_config)
    frame = generate_seeded_baseline(sessions=520, seed=2026)
    period_frame = _period_frame(frame, symbol, period)
    event_source = _period_events(_demo_events(frame, symbol), [
        {"time": timestamp.strftime("%Y-%m-%d")} for timestamp in pd.to_datetime(period_frame["trade_date"])
    ])
    payload = build_ohlcv_payload(
        period_frame,
        symbol=symbol,
        events=event_source,
        initial_bars=min(120, len(period_frame)),
        min_visible_bars=min(30, len(period_frame)),
        max_visible_bars=len(period_frame),
        indicator_config=config,
    )
    selected = next((marker for marker in payload["markers"] if marker["id"] == selected_event_id), None)
    if selected is not None:
        selected = {"event_id": selected["id"], **selected}
    return {
        **payload,
        "symbol": symbol,
        "period": period,
        "indicator_config": config,
        "context_id": _context_id(symbol, period, config),
        "evidence_state": "READY",
        "data_mode": "seeded_demo",
        "research_runs": int(research_runs),
        "selected_event_id": selected_event_id if selected else None,
        "selected_event": selected,
    }


def build_watch_state(symbol: str = "DEMO_TREND", period: str = "1d", indicator_config: list[dict[str, object]] | None = None) -> dict[str, object]:
    return _build_state(symbol, period, DEFAULT_INDICATORS if indicator_config is None else indicator_config)


def switch_symbol(state: dict[str, object], symbol: str) -> dict[str, object]:
    return _build_state(symbol, str(state["period"]), list(state["indicator_config"]), int(state["research_runs"]))


def switch_period(state: dict[str, object], period: str) -> dict[str, object]:
    return _build_state(str(state["symbol"]), period, list(state["indicator_config"]), int(state["research_runs"]))


def switch_indicator(state: dict[str, object], key: str, *, enabled: bool) -> dict[str, object]:
    config = [item for item in state["indicator_config"] if item["key"] != str(key).upper()]
    if enabled:
        config.append({"key": str(key).upper(), "params": {}})
    return _build_state(str(state["symbol"]), str(state["period"]), config, int(state["research_runs"]))


def select_event(state: dict[str, object], event_id: str) -> dict[str, object]:
    marker = next((item for item in state["markers"] if item["id"] == event_id), None)
    if marker is None:
        raise ValueError("event is not in the current chart context")
    return {**state, "selected_event_id": event_id, "selected_event": {"event_id": event_id, **marker}}


def decode_watch_selection(value: object, state: dict[str, object]) -> dict[str, object] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"schema", "context_id", "selection"}:
        raise ValueError("invalid watch selection envelope")
    if value["schema"] != 1 or value["context_id"] != state["context_id"]:
        raise ValueError("selection is not in the current chart context")
    selection = value["selection"]
    if not isinstance(selection, dict) or set(selection) != {"event_id"}:
        raise ValueError("invalid watch selection")
    return select_event(state, selection["event_id"])


def watch_html(payload: dict[str, object], context_id: str, chart_id: str = "watch", period_label: str = "日K") -> str:
    """Build the offline chart page with the isolated event panel."""
    config = json.dumps({"context_id": context_id, "chart_id": chart_id, "period_label": period_label}, ensure_ascii=True)
    if "</script" in config.lower():
        raise ValueError("unsafe watch context identifier")
    html = chart_bridge_html(payload, height=680)
    html = html.replace(f"{payload['symbol']} · 日K", f"{payload['symbol']} · {period_label}")
    runtime = (FRONTEND / "watch_runtime.js").read_text(encoding="utf-8")
    return html.replace(
        '<div id="chart" data-chart-engine="lightweight-charts">',
        '<div id="watch-layout"><div id="chart" data-chart-engine="lightweight-charts">',
        1,
    ).replace(
        "</body>",
        f'<aside id="watch-panel" aria-label="event details"><h2>Events</h2><div id="watch-events"></div><div id="watch-detail">Select an event</div></aside></div><script>window.__WATCH_CONFIG__={config};</script><script>{runtime}</script></body>',
        1,
    )


def watch_html_legacy(payload: dict[str, object], context_id: str, chart_id: str = "watch") -> str:
    """Build an offline chart page with the isolated event-detail runtime."""
    config = json.dumps({"context_id": context_id, "chart_id": chart_id}, ensure_ascii=True)
    if "</script" in config.lower():
        raise ValueError("unsafe watch context identifier")
    html = chart_bridge_html(payload, height=680)
    runtime = (FRONTEND / "watch_runtime.js").read_text(encoding="utf-8")
    return html.replace(
        '<div id="chart" data-chart-engine="lightweight-charts">',
        '<div id="watch-layout"><div id="chart" data-chart-engine="lightweight-charts">',
        1,
    ).replace(
        "</body>",
        f'<aside id="watch-panel" aria-label="event details"><h2>Events</h2><div id="watch-events"></div><div id="watch-detail">Select an event</div></aside></div><script>window.__WATCH_CONFIG__={config};</script><script>{runtime}</script></body>',
        1,
    )


def prepare_watch_frontend(target: Path) -> Path:
    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("prototype frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "watch.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target
