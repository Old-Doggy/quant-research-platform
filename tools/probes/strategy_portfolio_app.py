"""Stage 21.05 isolated Streamlit strategy and portfolio page."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import streamlit as st
import streamlit.components.v1 as components

from tools.probes.strategy_portfolio_probe import (
    STRATEGY_CATALOG,
    build_strategy_state,
    configure_strategy,
    decode_strategy_action,
    prepare_strategy_frontend,
    run_demo_backtest,
    strategy_html,
)


st.set_page_config(page_title="21.05 Strategy and Portfolio", layout="wide")


@st.cache_resource
def frontend() -> Path:
    root = Path(os.environ["QUANT_STRATEGY_PROBE_ROOT"]) if os.environ.get("QUANT_STRATEGY_PROBE_ROOT") else Path(tempfile.mkdtemp(prefix="quant-strategy-probe-")) / "frontend"
    return prepare_strategy_frontend(root)


st.session_state.setdefault("strategy_state", build_strategy_state())
st.session_state.setdefault("accepted_action", None)
state = st.session_state["strategy_state"]

st.title("21.05 Seeded Strategy and Portfolio")
st.caption("隔离原型 · seeded demo · 草案与结果分开 · 不读取本地数据 · 不运行真实策略")
left, middle, right = st.columns([1.5, 1.1, 1])
with left:
    strategy_key = st.selectbox("策略 / Strategy", tuple(item["key"] for item in STRATEGY_CATALOG), index=tuple(item["key"] for item in STRATEGY_CATALOG).index(state["strategy_key"]), key="strategy-key")
with middle:
    initial_cash = st.number_input("初始资金 / Initial cash", min_value=10_000.0, max_value=100_000_000.0, value=float(state["initial_cash"]), step=10_000.0, key="strategy-cash")
with right:
    fee_bps = st.number_input("费用 / Fee bps", min_value=0.0, max_value=1_000.0, value=float(state["fee_bps"]), step=0.5, key="strategy-fee")

if strategy_key != state["strategy_key"] or initial_cash != state["initial_cash"] or fee_bps != state["fee_bps"]:
    state = configure_strategy(state, strategy_key, initial_cash, fee_bps)
    st.session_state["accepted_action"] = None
st.session_state["strategy_state"] = state

component = components.declare_component("stage21_05_strategy", path=str(frontend()))
value = component(html=strategy_html(state), default=None, key=f"strategy-component-{state['context_id']}")
if value is not None:
    try:
        accepted = decode_strategy_action(value, state)
        if accepted:
            action = accepted["action"]
            st.session_state["accepted_action"] = action
            if action == "run_demo" and state["result"] is None:
                st.session_state["strategy_state"] = run_demo_backtest(state)
                st.rerun()
    except ValueError as exc:
        st.error(str(exc))

state = st.session_state["strategy_state"]
st.metric("Research runs", state["research_runs"])
st.metric("Evidence", state["evidence_state"])
st.json({"selected_action": st.session_state["accepted_action"], "context_id": state["context_id"], "status": state["status"]})
