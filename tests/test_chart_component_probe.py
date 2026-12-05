from __future__ import annotations

import copy
import tempfile
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tools.probes.chart_component_probe import decode_selection, prepare_frontend


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def external_frontend_root():
    # This probe explicitly requires a directory outside the repository,
    # regardless of the project's chosen pytest --basetemp.
    with tempfile.TemporaryDirectory(prefix='quant_chart_probe_') as folder:
        yield Path(folder)
PAYLOAD = {
    "bars": [{"time": "2024-02-08"}, {"time": "2024-02-19"}],
    "markers": [{"time": "2024-02-19", "id": "demo-buy"}],
}
MESSAGE = {
    "schema": 1, "context_id": "synthetic-v1", "sequence": 1,
    "selection": {"time": "2024-02-19", "event_id": "demo-buy"},
    "visible_range": {"from": 0, "to": 1},
}


def test_selection_roundtrip_validates_against_current_bars_and_events():
    assert decode_selection(MESSAGE, PAYLOAD, "synthetic-v1") == MESSAGE
    message = copy.deepcopy(MESSAGE)
    message["selection"]["event_id"] = None
    assert decode_selection(message, PAYLOAD, "synthetic-v1")["selection"]["time"] == "2024-02-19"
    assert decode_selection(None, PAYLOAD, "synthetic-v1") is None


@pytest.mark.parametrize("field,value", [
    ("context_id", "other-context"), ("schema", True), ("schema", 2),
    ("sequence", -1), ("sequence", True), ("selection", {"time": "2099-01-01", "event_id": None}),
    ("selection", {"time": "2024-02-08", "event_id": "demo-buy"}),
    ("selection", {"time": "2024-02-19", "event_id": "<script>"}),
    ("visible_range", {"from": -1, "to": 1}), ("visible_range", {"from": 0, "to": 99}),
    ("visible_range", {"from": float("nan"), "to": 1}), ("visible_range", {"from": True, "to": 1}),
])
def test_invalid_or_stale_messages_cannot_enter_python_state(field, value):
    message = copy.deepcopy(MESSAGE)
    message[field] = value
    with pytest.raises(ValueError):
        decode_selection(message, PAYLOAD, "synthetic-v1")


def test_frontend_is_external_local_only_and_never_overwrites_existing_files(external_frontend_root):
    target = external_frontend_root / "component"
    prepare_frontend(target)
    assert (target / "index.html").is_file()
    assert (target / "probe.js").is_file()
    with pytest.raises(FileExistsError):
        prepare_frontend(target)
    with pytest.raises(ValueError):
        prepare_frontend(ROOT / "tools" / "probes" / "do-not-create")


def test_chart_bridge_contains_bounded_density_and_local_layout_recovery_contract():
    from portfolio_app.chart_bridge import chart_bridge_html

    html = chart_bridge_html({
        "symbol": "DEMO",
        "bars": [{"time": "2024-01-01", "open": 1, "high": 2, "low": 0.5, "close": 1.5}],
        "volume": [], "markers": [], "indicators": [],
        "bounds": {"start": "2024-01-01", "end": "2024-01-01"},
        "initial_range": {"from": "2024-01-01", "to": "2024-01-01"},
        "zoom": {"min_visible_bars": 1, "max_visible_bars": 1, "initial_visible_bars": 1},
        "chart_state": {"version": 1, "period": "1d", "storage_key": "quant-chart-state-v1:test", "bounds": {"start": "2024-01-01", "end": "2024-01-01"}},
        "density": {"min_bar_spacing": 2.5, "max_bar_spacing": 12},
    })
    assert "localStorage" in html
    assert "quant-chart-state-v1:test" in html
    assert 'data-bars="all"' in html
    assert "devicePixelRatio" in html
    assert "min_bar_spacing" in html


def test_explicit_research_run_and_remount_are_independent(external_frontend_root, monkeypatch):
    monkeypatch.setenv("QUANT_CHART_PROBE_ROOT", str(external_frontend_root / "frontend"))
    app = AppTest.from_file(str(ROOT / "tools/probes/chart_probe_app.py"), default_timeout=30).run()
    assert not app.exception
    assert app.session_state["research_runs"] == 0
    app.button(key="research").click().run()
    assert not app.exception
    assert app.session_state["research_runs"] == 1
    app.button(key="remount").click().run()
    assert not app.exception
    assert app.session_state["research_runs"] == 1
    assert app.session_state["mount"] == 1
    app.run()
    assert app.session_state["research_runs"] == 1
