from __future__ import annotations

from pathlib import Path
import shutil
from uuid import uuid4

import pytest

from tools.probes.state_workspace_probe import (
    STATE_CATALOG,
    apply_state_action,
    build_state_workspace_state,
    decode_state_action,
    prepare_state_frontend,
    state_workspace_html,
)


ROOT = Path(__file__).resolve().parents[1]


def test_state_catalog_covers_four_nonblank_recovery_states():
    assert tuple(item["key"] for item in STATE_CATALOG) == (
        "empty_data",
        "failed_run",
        "low_sample",
        "missing_fields",
    )
    for item in STATE_CATALOG:
        assert item["title"]
        assert item["message"]
        assert item["impact"]
        assert item["next_action"]
        assert item["next_action_label"]


def test_state_selection_changes_context_and_returns_to_overview():
    original = build_state_workspace_state()
    selected = decode_state_action({"schema": 1, "context_id": original["context_id"], "action": "open_detail", "state_key": "failed_run"}, original)
    assert selected["selected_state"] == "failed_run"
    assert selected["view"] == "detail"
    assert selected["context_id"] != original["context_id"]
    detail = apply_state_action(
        {"schema": 1, "context_id": selected["context_id"], "action": "open_detail", "state_key": "failed_run"},
        selected,
    )
    assert detail["view"] == "detail"
    closed = apply_state_action(
        {"schema": 1, "context_id": detail["context_id"], "action": "back_overview", "state_key": "failed_run"},
        detail,
    )
    assert closed["view"] == "overview"


def test_stale_and_invalid_state_actions_are_rejected():
    state = build_state_workspace_state()
    with pytest.raises(ValueError, match="current state context"):
        decode_state_action({"schema": 1, "context_id": "old", "action": "open_detail", "state_key": "empty_data"}, state)
    with pytest.raises(ValueError, match="unknown state action"):
        decode_state_action({"schema": 1, "context_id": state["context_id"], "action": "run_private", "state_key": "empty_data"}, state)
    detail = decode_state_action({"schema": 1, "context_id": state["context_id"], "action": "open_detail", "state_key": "low_sample"}, state)
    with pytest.raises(ValueError, match="state does not match"):
        decode_state_action({"schema": 1, "context_id": detail["context_id"], "action": "close_detail", "state_key": "empty_data"}, detail)


def test_select_state_accepts_a_valid_target_but_rejects_an_unknown_target():
    state = build_state_workspace_state()
    selected = decode_state_action({"schema": 1, "context_id": state["context_id"], "action": "open_detail", "state_key": "missing_fields"}, state)
    assert selected["selected_state"] == "missing_fields"
    with pytest.raises(ValueError, match="unknown state"):
        decode_state_action(
            {"schema": 1, "context_id": state["context_id"], "action": "open_detail", "state_key": "unknown"},
            state,
        )


def test_repeated_state_action_envelope_is_safe_to_ignore():
    state = build_state_workspace_state()
    action = {"schema": 1, "context_id": state["context_id"], "action": "open_detail", "state_key": "failed_run"}
    first = decode_state_action(action, state)
    second = decode_state_action(action, state)
    assert first == second


def test_state_html_contains_accessible_detail_controls_and_all_recovery_copy():
    html = state_workspace_html(build_state_workspace_state())
    assert "window.__STATE_WORKSPACE_STATE__" in html
    assert 'role="dialog"' in html
    assert 'id="state-dialog-close"' in html
    assert 'data-action="back_overview"' in html
    for item in STATE_CATALOG:
        assert item["next_action"] in html
        assert item["key"] in html
    assert "probe:state-workspace-action" in html
    assert '<script src="http' not in html


def test_frontend_copy_is_external_and_non_overwriting():
    target = Path("D:/Python_project") / f"quant_v4_stage21_07_frontend_{uuid4().hex}" / "state"
    prepare_state_frontend(target)
    assert (target / "index.html").is_file()
    assert (target / "state.js").is_file()
    with pytest.raises(FileExistsError):
        prepare_state_frontend(target)
    with pytest.raises(ValueError):
        prepare_state_frontend(ROOT / "tools" / "probes" / "do-not-create-state")
    shutil.rmtree(target.parent, ignore_errors=True)


def test_state_probe_does_not_reference_private_runtime_or_local_data():
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            ROOT / "tools" / "probes" / "state_workspace_probe.py",
            ROOT / "tools" / "probes" / "state_workspace" / "index.html",
            ROOT / "tools" / "probes" / "state_workspace" / "state.js",
        )
    )
    assert "local_app" not in source
    assert "QMT" not in source
    assert "data/" not in source
