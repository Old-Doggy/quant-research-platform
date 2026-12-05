"""Isolated 20.05 feasibility page, not the formal workbench UI."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
import streamlit.components.v1 as components

from portfolio_app.chart_payload import build_ohlcv_payload
from portfolio_app.data_catalog import generate_seeded_baseline
from tools.probes.chart_component_probe import decode_selection, prepare_frontend, probe_html


st.set_page_config(page_title="20.05 Chart Probe", layout="wide")


@st.cache_resource
def frontend():
    root = Path(os.environ["QUANT_CHART_PROBE_ROOT"]) if os.environ.get("QUANT_CHART_PROBE_ROOT") else Path(tempfile.mkdtemp(prefix="quant-chart-probe-")) / "frontend"
    return prepare_frontend(root)


@st.cache_data
def fixture():
    frame = generate_seeded_baseline(sessions=260, seed=2005)
    dates = sorted(frame["trade_date"].unique())
    events = [{"event_id": "demo-buy", "event_type": "FILL", "side": "BUY", "effective_date": str(dates[-18])},
              {"event_id": "demo-sell", "event_type": "FILL", "side": "SELL", "effective_date": str(dates[-8])}]
    return build_ohlcv_payload(frame, symbol="DEMO_TREND", events=events,
                              initial_bars=40, min_visible_bars=15, max_visible_bars=180,
                              indicator_config=[{"key": "MA", "params": {"period": 20}}, {"key": "RSI"}])


st.session_state.setdefault("research_runs", 0)
st.session_state.setdefault("mount", 0)
st.session_state.setdefault("accepted", None)
st.session_state.setdefault("last_sequence", 0)
st.session_state.setdefault("script_runs", 0)
st.session_state["script_runs"] += 1
st.title("20.05 图表交互试验")
st.caption("隔离原型 · 合成数据 · 不代表正式回测或新版工作台")
left, right = st.columns(2)
if left.button("运行研究样本", key="research"):
    # Explicit stand-in task proves interaction scheduling, not strategy validity.
    st.session_state["research_runs"] += 1
if right.button("重新挂载图表", key="remount"):
    st.session_state["mount"] += 1
payload = fixture()
component = components.declare_component("stage20_05_probe", path=str(frontend()))
value = component(html=probe_html(payload, "synthetic-seed2005-v1", "main"), default=None,
                  key=f"chart-probe-{st.session_state['mount']}")
if value is not None:
    try:
        accepted = decode_selection(value, payload, "synthetic-seed2005-v1")
        if accepted["sequence"] > st.session_state["last_sequence"]:
            st.session_state["accepted"] = accepted
            st.session_state["last_sequence"] = accepted["sequence"]
    except ValueError as exc:
        st.error(str(exc))
st.metric("研究运行次数", st.session_state["research_runs"])
st.metric("页面运行次数", st.session_state["script_runs"])
st.metric("已接收选择次数", st.session_state["last_sequence"])
st.json(st.session_state["accepted"] or {"selection": None})
