"""Stage 21.04 isolated Streamlit factor workspace page."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import streamlit as st
import streamlit.components.v1 as components

from tools.probes.factor_workspace_probe import (
    FACTOR_CATALOG,
    HORIZONS,
    build_factor_state,
    decode_factor_action,
    factor_html,
    prepare_factor_frontend,
    switch_factor,
    switch_horizon,
    toggle_preflight,
)


st.set_page_config(page_title="21.04 Factor Workspace", layout="wide")


@st.cache_resource
def frontend() -> Path:
    root = Path(os.environ["QUANT_FACTOR_PROBE_ROOT"]) if os.environ.get("QUANT_FACTOR_PROBE_ROOT") else Path(tempfile.mkdtemp(prefix="quant-factor-probe-")) / "frontend"
    return prepare_factor_frontend(root)


st.session_state.setdefault("factor_state", build_factor_state())
st.session_state.setdefault("accepted_action", None)
state = st.session_state["factor_state"]
st.title("21.04 Seeded Factor Workspace")
st.caption("隔离原型 · seeded demo · 描述性统计 · 不读取本地因子文件 · 不发布生产因子")
left, middle, right = st.columns([1.4, 1, 1.1])
with left:
    factor_key = st.selectbox("因子 / Factor", tuple(item["key"] for item in FACTOR_CATALOG), index=tuple(item["key"] for item in FACTOR_CATALOG).index(state["factor_key"]), key="factor-key")
with middle:
    horizon = st.selectbox("预测周期 / Horizon", HORIZONS, index=HORIZONS.index(state["horizon"]), format_func=lambda value: f"{value}D", key="factor-horizon")
with right:
    preflight_requested = st.checkbox("请求预检 / Request preflight", value=bool(state["preflight"]["requested"]), key="factor-preflight")

if factor_key != state["factor_key"]:
    state = switch_factor(state, factor_key)
if horizon != state["horizon"]:
    state = switch_horizon(state, horizon)
if preflight_requested != state["preflight"]["requested"]:
    state = toggle_preflight(state, preflight_requested)
st.session_state["factor_state"] = state

component = components.declare_component("stage21_04_factor", path=str(frontend()))
value = component(html=factor_html(state), default=None, key=f"factor-component-{state['context_id']}")
if value is not None:
    try:
        accepted = decode_factor_action(value, state)
        if accepted:
            st.session_state["accepted_action"] = accepted["selected_action"]
    except ValueError as exc:
        st.error(str(exc))

st.metric("Research runs", state["research_runs"])
st.metric("Evidence", state["evidence_state"])
st.json({"selected_action": st.session_state["accepted_action"], "context_id": state["context_id"]})
