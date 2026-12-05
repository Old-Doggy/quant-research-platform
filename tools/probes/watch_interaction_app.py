"""Stage 21.03 isolated Streamlit watch interaction page."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import streamlit as st
import streamlit.components.v1 as components

from tools.probes.watch_interaction_probe import (
    SYMBOLS,
    build_watch_state,
    decode_watch_selection,
    prepare_watch_frontend,
    switch_period,
    switch_symbol,
    watch_html,
)


st.set_page_config(page_title="21.03 Watch Interaction", layout="wide")


@st.cache_resource
def frontend() -> Path:
    root = Path(os.environ["QUANT_WATCH_PROBE_ROOT"]) if os.environ.get("QUANT_WATCH_PROBE_ROOT") else Path(tempfile.mkdtemp(prefix="quant-watch-probe-")) / "frontend"
    return prepare_watch_frontend(root)


st.session_state.setdefault("watch_state", build_watch_state())
st.session_state.setdefault("research_runs", 0)
st.session_state.setdefault("accepted_event", None)
state = st.session_state["watch_state"]
previous_context = st.session_state.get("watch_context_id")

st.title("21.03 Seeded Watch Interaction")
st.caption("隔离原型 · seeded demo · 不读取本地数据 · 不运行真实策略")
left, middle, right = st.columns([1.3, 1, 1.5])
with left:
    symbol = st.selectbox("标的 / Symbol", SYMBOLS, index=SYMBOLS.index(state["symbol"]), key="watch-symbol")
with middle:
    period = st.radio("周期 / Period", ("1d", "1w", "1m"), format_func={"1d": "日线", "1w": "周线", "1m": "月线"}.get, index=("1d", "1w", "1m").index(state["period"]), horizontal=True, key="watch-period")
with right:
    selected = st.multiselect("指标 / Indicators", ("MA", "EMA", "BOLL", "RSI", "MACD", "KDJ", "ATR", "OBV", "VWAP"), default=[item["key"] for item in state["indicator_config"]], key="watch-indicators")

if symbol != state["symbol"]:
    state = switch_symbol(state, symbol)
if period != state["period"]:
    state = switch_period(state, period)
current_keys = [item["key"] for item in state["indicator_config"]]
if selected != current_keys:
    state = build_watch_state(symbol=state["symbol"], period=state["period"], indicator_config=[{"key": key, "params": {}} for key in selected])
st.session_state["watch_state"] = state
context_changed = previous_context is not None and previous_context != state["context_id"]
if context_changed:
    st.session_state["accepted_event"] = None
st.session_state["watch_context_id"] = state["context_id"]

component = components.declare_component("stage21_03_watch", path=str(frontend()))
period_label = {"1d": "日K", "1w": "周K", "1m": "月K"}[state["period"]]
value = component(html=watch_html(state, state["context_id"], period_label=period_label), default=None, key=f"watch-component-{state['context_id']}")
if value is not None:
    try:
        accepted = decode_watch_selection(value, state)
        if accepted:
            st.session_state["accepted_event"] = accepted["selected_event"]
    except ValueError as exc:
        st.error(str(exc))

st.metric("Research runs", st.session_state["research_runs"])
st.metric("Current context", state["context_id"])
st.json(st.session_state["accepted_event"] or {"selected_event": None})
