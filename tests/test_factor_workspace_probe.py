from __future__ import annotations

from pathlib import Path
import shutil
from uuid import uuid4

import pytest

from tools.probes.factor_workspace_probe import (
    build_factor_state,
    decode_factor_action,
    prepare_factor_frontend,
    factor_html,
    switch_factor,
    switch_horizon,
    toggle_preflight,
)


ROOT = Path(__file__).resolve().parents[1]


def test_default_factor_workspace_is_seeded_and_descriptive():
    state = build_factor_state()
    assert state["factor_key"] == "momentum_20d"
    assert state["data_mode"] == "seeded_demo"
    assert state["evidence_state"] == "READY"
    assert state["status"] == "draft"
    assert state["factor_dates"]
    assert state["assets"]
    assert state["metrics"]["ic"] is not None
    assert state["quantile_returns"]
    assert state["limitations"]
    assert "statistical significance" in " ".join(state["limitations"]).lower()


def test_factor_catalog_switch_rebuilds_context_and_results():
    original = build_factor_state()
    switched = switch_factor(original, "reversal_5d")
    assert switched["factor_key"] == "reversal_5d"
    assert switched["context_id"] != original["context_id"]
    assert switched["metrics"] != original["metrics"]
    assert switched["selected_action"] is None
    with pytest.raises(ValueError, match="current factor context"):
        decode_factor_action({"schema": 1, "context_id": original["context_id"], "action": "open_result"}, switched)


def test_horizon_changes_forward_return_contract_without_private_data():
    state = build_factor_state()
    changed = switch_horizon(state, 5)
    assert changed["horizon"] == 5
    assert changed["context_id"] != state["context_id"]
    assert changed["metrics"]["horizon"] == 5
    assert changed["forward_return_label"] == "5D forward return"
    assert changed["status"] == "draft"


def test_preflight_is_explicit_and_draft_navigation_does_not_run_factor_job():
    state = build_factor_state()
    checked = toggle_preflight(state, True)
    assert checked["preflight"]["requested"] is True
    assert checked["preflight"]["passed"] is True
    assert checked["selected_action"] is None
    assert checked["research_runs"] == 0
    action = decode_factor_action({"schema": 1, "context_id": checked["context_id"], "action": "open_result"}, checked)
    assert action["selected_action"] == "open_result"
    assert action["research_runs"] == 0


def test_invalid_action_and_stale_context_are_rejected():
    state = build_factor_state()
    with pytest.raises(ValueError, match="unknown factor action"):
        decode_factor_action({"schema": 1, "context_id": state["context_id"], "action": "run_private"}, state)
    with pytest.raises(ValueError, match="current factor context"):
        decode_factor_action({"schema": 1, "context_id": "old", "action": "open_result"}, state)


def test_frontend_copy_is_external_and_non_overwriting():
    target = Path("D:/Python_project") / f"quant_v4_stage21_04_frontend_{uuid4().hex}" / "factor"
    prepare_factor_frontend(target)
    assert (target / "index.html").is_file()
    assert (target / "factor.js").is_file()
    with pytest.raises(FileExistsError):
        prepare_factor_frontend(target)
    with pytest.raises(ValueError):
        prepare_factor_frontend(ROOT / "tools" / "probes" / "do-not-create-factor")
    shutil.rmtree(target.parent, ignore_errors=True)


def test_factor_probe_does_not_reference_private_runtime_or_local_data():
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            ROOT / "tools" / "probes" / "factor_workspace_probe.py",
            ROOT / "tools" / "probes" / "factor_workspace" / "index.html",
            ROOT / "tools" / "probes" / "factor_workspace" / "factor.js",
        )
    )
    assert "local_app" not in source
    assert "QMT" not in source
    assert "data/" not in source
    assert "模型" not in source


def test_factor_html_contains_current_results_and_local_action_bridge():
    state = build_factor_state()
    html = factor_html(state)
    assert "window.__FACTOR_STATE__" in html
    assert state["factor_key"] in html
    assert "Rank IC" in html
    assert "probe:factor-action" in html
    assert '<script src="http' not in html
