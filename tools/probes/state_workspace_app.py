"""Stage 21.07 isolated recovery-state Streamlit page."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import streamlit as st
import streamlit.components.v1 as components

from tools.probes.state_workspace_probe import (
    build_state_workspace_state,
    decode_state_action,
    prepare_state_frontend,
    state_workspace_html,
)


st.set_page_config(page_title="21.07 Research States", layout="wide")


@st.cache_resource
def frontend() -> Path:
    root = Path(os.environ["QUANT_STATE_PROBE_ROOT"]) if os.environ.get("QUANT_STATE_PROBE_ROOT") else Path(tempfile.mkdtemp(prefix="quant-state-probe-")) / "frontend"
    return prepare_state_frontend(root)


st.session_state.setdefault("state_workspace_state", build_state_workspace_state())
st.session_state.setdefault("accepted_action", None)
state = st.session_state["state_workspace_state"]
st.title("21.07 Research States")
st.caption("隔离原型 · 空数据/失败/低样本/缺字段 · 每个状态提供下一步 · 不读取本地数据")
component = components.declare_component("stage21_07_state", path=str(frontend()))
value = component(html=state_workspace_html(state), default=None, key=f"state-component-{state['context_id']}")
if value is not None:
    try:
        accepted = decode_state_action(value, state)
        if accepted:
            st.session_state["accepted_action"] = accepted["view"]
            st.session_state["state_workspace_state"] = accepted
    except ValueError as exc:
        st.error(str(exc))
state = st.session_state["state_workspace_state"]
st.metric("States", len(state["catalog"]))
st.metric("Mode", state["data_mode"])
st.json({"selected_action": st.session_state["accepted_action"], "selected_state": state["selected_state"], "view": state["view"]})
