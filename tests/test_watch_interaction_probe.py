from __future__ import annotations

import copy
from pathlib import Path
import shutil
from uuid import uuid4

import pytest

from tools.probes.watch_interaction_probe import (
    build_watch_state,
    decode_watch_selection,
    prepare_watch_frontend,
    select_event,
    switch_indicator,
    switch_period,
    switch_symbol,
    watch_html,
)


ROOT = Path(__file__).resolve().parents[1]


def test_default_watch_state_is_seeded_and_has_bounded_demo_payload():
    state = build_watch_state()
    assert state["symbol"] == "DEMO_TREND"
    assert state["period"] == "1d"
    assert state["evidence_state"] == "READY"
    assert state["bars"]
    assert state["bars"][-1]["time"] == "2025-12-29"
    assert state["zoom"]["min_visible_bars"] < state["zoom"]["max_visible_bars"] <= len(state["bars"])
    assert state["research_runs"] == 0
    assert state["selected_event_id"] is None


def test_switching_symbol_changes_context_and_drops_old_events():
    original = build_watch_state()
    switched = switch_symbol(original, "DEMO_VALUE")
    assert switched["symbol"] == "DEMO_VALUE"
    assert switched["context_id"] != original["context_id"]
    assert switched["bars"] != original["bars"]
    assert switched["markers"]
    assert all(marker["id"].startswith("DEMO_VALUE:") for marker in switched["markers"])
    assert switched["selected_event_id"] is None
    with pytest.raises(ValueError, match="current chart context"):
        select_event(switched, original["markers"][0]["id"])


def test_week_and_month_are_deterministic_aggregations_of_seeded_daily_bars():
    daily = build_watch_state(symbol="DEMO_TREND", period="1d")
    weekly = switch_period(daily, "1w")
    monthly = switch_period(daily, "1m")
    assert weekly["period"] == "1w"
    assert monthly["period"] == "1m"
    assert len(weekly["bars"]) < len(daily["bars"])
    assert len(monthly["bars"]) < len(weekly["bars"])
    assert weekly["bars"][0]["time"] == "2024-01-05"
    assert monthly["bars"][0]["time"] == "2024-01-31"
    assert weekly["markers"] and monthly["markers"]
    assert all(marker["time"] in {bar["time"] for bar in weekly["bars"]} for marker in weekly["markers"])
    assert all(marker["time"] in {bar["time"] for bar in monthly["bars"]} for marker in monthly["markers"])


def test_indicator_toggle_changes_only_current_payload_and_preserves_research_count():
    state = build_watch_state()
    updated = switch_indicator(state, "RSI", enabled=True)
    assert [item["key"] for item in updated["indicator_config"]] == ["MA", "RSI"]
    assert {item["key"] for item in updated["indicators"]} == {"MA", "RSI"}
    assert updated["research_runs"] == state["research_runs"] == 0
    removed = switch_indicator(updated, "MA", enabled=False)
    assert [item["key"] for item in removed["indicator_config"]] == ["RSI"]
    assert {item["key"] for item in removed["indicators"]} == {"RSI"}


def test_only_a_current_event_selection_enters_python_state():
    state = build_watch_state()
    marker = state["markers"][0]
    selected = select_event(state, marker["id"])
    assert selected["selected_event_id"] == marker["id"]
    assert selected["selected_event"]["event_id"] == marker["id"]
    assert selected["research_runs"] == 0
    with pytest.raises(ValueError, match="current chart context"):
        select_event(selected, "missing-event")

    stale = {"schema": 1, "context_id": "old-context", "selection": {"event_id": marker["id"]}}
    with pytest.raises(ValueError, match="current chart context"):
        decode_watch_selection(stale, state)


def test_frontend_is_external_and_never_overwrites_existing_files():
    target = Path("D:/Python_project") / f"quant_v4_stage21_03_{uuid4().hex}" / "watch"
    prepare_watch_frontend(target)
    assert (target / "index.html").is_file()
    assert (target / "watch.js").is_file()
    with pytest.raises(FileExistsError):
        prepare_watch_frontend(target)
    with pytest.raises(ValueError):
        prepare_watch_frontend(ROOT / "tools" / "probes" / "do-not-create-watch")
    shutil.rmtree(target.parent, ignore_errors=True)


def test_probe_isolation_does_not_reference_production_or_private_runtime():
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            ROOT / "tools" / "probes" / "watch_interaction_probe.py",
            ROOT / "tools" / "probes" / "watch_interaction" / "index.html",
            ROOT / "tools" / "probes" / "watch_interaction" / "watch.js",
        )
    )
    assert "local_app" not in source
    assert "QMT" not in source
    assert "data/" not in source
    assert "quant_runtime" not in source


def test_watch_html_is_offline_and_contains_current_payload_and_selection_bridge():
    state = build_watch_state()
    html = watch_html(state, state["context_id"])
    assert "lightweight-charts.standalone.production.js" not in html
    assert "window.__QUANT_CHART_PAYLOAD__" in html
    assert state["markers"][0]["id"] in html
    assert "probe:selection" in html
    assert '<script src="http' not in html
    assert 'TradingView Lightweight Charts' in html


def test_watch_html_labels_the_active_period():
    state = switch_period(build_watch_state(), "1w")
    html = watch_html(state, state["context_id"], period_label="周K")
    assert "period_label" in html
    assert "period_label" in html and "watch_runtime" not in html
