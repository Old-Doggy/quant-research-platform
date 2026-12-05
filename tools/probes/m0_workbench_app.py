"""Stage 21.08 isolated M0 workbench Streamlit page."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import streamlit as st
import streamlit.components.v1 as components

from tools.probes.m0_workbench_probe import build_m0_state, m0_html, prepare_m0_frontend, switch_m0_page


st.set_page_config(page_title="21.08 M0 Workbench", layout="wide")


@st.cache_resource
def frontend() -> Path:
    root = Path(os.environ["QUANT_M0_PROBE_ROOT"]) if os.environ.get("QUANT_M0_PROBE_ROOT") else Path(tempfile.mkdtemp(prefix="quant-m0-probe-")) / "frontend"
    return prepare_m0_frontend(root)


st.session_state.setdefault("m0_state", build_m0_state())
state = st.session_state["m0_state"]
component = components.declare_component("stage21_08_m0", path=str(frontend()))
st.title("21.08 M0 Workbench")
st.caption("隔离原型 · 看盘 / 因子研究 / 策略与组合 / 作品 · 离线研究模拟 · 不支持QMT或实盘")
selected_page = st.selectbox("M0页面 / Page", tuple(item["id"] for item in state["pages"]), index=tuple(item["id"] for item in state["pages"]).index(state["active_page"]), key="m0-page")
if selected_page != state["active_page"]:
    state = switch_m0_page(state, selected_page)
    st.session_state["m0_state"] = state
component(html=m0_html(state), default=None, key=f"m0-component-{state['context_id']}")
st.metric("Execution mode", state["execution_mode"])
st.metric("Live trading", "disabled")
st.json({"active_page": state["active_page"], "boundary": state["boundary"], "context_id": state["context_id"]})
