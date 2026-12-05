from __future__ import annotations

from pathlib import Path
import shutil
from uuid import uuid4

import pytest

from tools.probes.showcase_workspace_probe import (
    build_showcase_state,
    decode_showcase_action,
    prepare_showcase_frontend,
    showcase_html,
    switch_project,
)


ROOT = Path(__file__).resolve().parents[1]


def _walk(value: object):
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key), item
            yield from _walk(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item)
    elif isinstance(value, str):
        yield "__text__", value


def test_showcase_state_has_seven_public_redacted_projects_and_workload_sections():
    state = build_showcase_state(ROOT)
    assert [item["model_id"] for item in state["projects"]] == [f"model{i}" for i in range(1, 8)]
    assert state["status"] == "ready"
    assert state["disclosure_mode"] == "public_redacted"
    for project in state["projects"]:
        assert project["work_completed"]
        assert project["methods"]
        assert project["limitations"]
        assert project["evidence_layers"]
    assert next(item for item in state["projects"] if item["model_id"] == "model2")["status"] == "review_required"
    assert next(item for item in state["projects"] if item["model_id"] == "model6")["status"] == "review_required"


def test_model7_keeps_three_evidence_layers_and_runtime_has_no_metrics():
    state = build_showcase_state(ROOT)
    model7 = next(item for item in state["projects"] if item["model_id"] == "model7")
    assert {layer["key"] for layer in model7["evidence_layers"]} == {"selection_validation", "latest_local_backtest", "runtime_state"}
    runtime = next(layer for layer in model7["evidence_layers"] if layer["key"] == "runtime_state")
    assert runtime["status"] == "runtime_only"
    assert runtime["metrics"] == {}


def test_showcase_state_does_not_expose_private_fields_paths_or_target_payloads():
    forbidden = {"source_files", "private_path", "raw_data_path", "exact_parameters", "parameters", "model_weights", "target_positions", "holdings", "account_id", "broker_account"}
    for key, value in _walk(build_showcase_state(ROOT)):
        assert key not in forbidden
        if key == "path":
            assert str(value).startswith("public_evidence/")
        if key == "__text__":
            text = str(value).lower()
            assert "data/output" not in text
            assert "模型7/output" not in text
            assert "target_positions" not in text
            assert "holdings" not in text
            assert "account" not in text


def test_project_switch_rebuilds_context_and_stale_action_is_rejected():
    original = build_showcase_state(ROOT)
    switched = switch_project(original, "model7")
    assert switched["selected_project"] == "model7"
    assert switched["context_id"] != original["context_id"]
    assert switched["selected_action"] is None
    accepted = decode_showcase_action({"schema": 1, "context_id": switched["context_id"], "action": "open_detail"}, switched)
    assert accepted["selected_action"] == "open_detail"
    with pytest.raises(ValueError, match="current showcase context"):
        decode_showcase_action({"schema": 1, "context_id": original["context_id"], "action": "open_detail"}, switched)


def test_frontend_copy_is_external_and_html_is_offline():
    target = Path("D:/Python_project") / f"quant_v4_stage21_06_frontend_{uuid4().hex}" / "showcase"
    prepare_showcase_frontend(target)
    assert (target / "index.html").is_file()
    assert (target / "showcase.js").is_file()
    with pytest.raises(FileExistsError):
        prepare_showcase_frontend(target)
    with pytest.raises(ValueError):
        prepare_showcase_frontend(ROOT / "tools" / "probes" / "do-not-create-showcase")
    shutil.rmtree(target.parent)
    html = showcase_html(build_showcase_state(ROOT))
    assert "window.__SHOWCASE_STATE__" in html
    assert "PUBLIC REDACTED" in html
    assert '<script src="http' not in html
