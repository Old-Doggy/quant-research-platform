"""Stage 21.06 isolated Streamlit showcase page."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import streamlit as st
import streamlit.components.v1 as components

from tools.probes.showcase_workspace_probe import (
    build_showcase_state,
    decode_showcase_action,
    prepare_showcase_frontend,
    showcase_html,
    switch_project,
)


st.set_page_config(page_title="21.06 Research Showcase", layout="wide")


@st.cache_resource
def frontend() -> Path:
    root = Path(os.environ["QUANT_SHOWCASE_PROBE_ROOT"]) if os.environ.get("QUANT_SHOWCASE_PROBE_ROOT") else Path(tempfile.mkdtemp(prefix="quant-showcase-probe-")) / "frontend"
    return prepare_showcase_frontend(root)


st.session_state.setdefault("showcase_state", build_showcase_state())
st.session_state.setdefault("accepted_action", None)
state = st.session_state["showcase_state"]
projects = state["projects"]
selected_index = next(index for index, item in enumerate(projects) if item["model_id"] == state["selected_project"])

st.title("21.06 Research Showcase")
st.caption("隔离原型 · public redacted · 工作量/证据/限制优先 · 不展示私有参数、持仓或账户")
selected_project = st.selectbox("项目 / Project", tuple(item["model_id"] for item in projects), index=selected_index, key="showcase-project")
if selected_project != state["selected_project"]:
    state = switch_project(state, selected_project)
    st.session_state["accepted_action"] = None
    st.session_state["showcase_state"] = state

component = components.declare_component("stage21_06_showcase", path=str(frontend()))
value = component(html=showcase_html(state), default=None, key=f"showcase-component-{state['context_id']}")
if value is not None:
    try:
        accepted = decode_showcase_action(value, state)
        if accepted:
            st.session_state["accepted_action"] = accepted["selected_action"]
            st.session_state["showcase_state"] = accepted
    except ValueError as exc:
        st.error(str(exc))

state = st.session_state["showcase_state"]
st.metric("Projects", state["project_count"])
st.metric("Disclosure", state["disclosure_mode"])
st.json({"selected_action": st.session_state["accepted_action"], "context_id": state["context_id"], "status": state["status"]})
