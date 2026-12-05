from __future__ import annotations

from pathlib import Path

import pytest

from tools.probes.workbench_shell_probe import (
    NAV_ITEMS,
    build_shell_state,
    prepare_shell_frontend,
)


ROOT = Path(__file__).resolve().parents[1]


def test_shell_state_defaults_to_watchlist_and_exposes_safe_status_context():
    state = build_shell_state()
    assert state["active_page"] == "watchlist"
    assert [item["id"] for item in state["navigation"]] == [item["id"] for item in NAV_ITEMS]
    assert len(state["navigation"]) == 7
    assert state["data_mode"] == "seeded_demo"
    assert state["as_of"] == "2026-02-27"
    assert state["run_state"] == "draft"
    assert state["evidence_state"] in {"READY", "PENDING", "DATA_BLOCKED"}
    assert "private" not in str(state).lower()


def test_shell_frontend_is_isolated_and_refuses_overwrite(tmp_path: Path):
    target = tmp_path / "shell"
    prepare_shell_frontend(target)
    assert (target / "index.html").is_file()
    assert (target / "shell.css").is_file()
    assert (target / "shell.js").is_file()
    with pytest.raises(FileExistsError):
        prepare_shell_frontend(target)
    with pytest.raises(ValueError):
        prepare_shell_frontend(ROOT / "tools" / "probes" / "do-not-create")


def test_shell_markup_has_no_business_engine_or_private_runtime_hooks():
    source = (ROOT / "tools" / "probes" / "workbench_shell" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "tools" / "probes" / "workbench_shell" / "shell.js").read_text(encoding="utf-8")
    assert 'data-page="watchlist"' in source
    assert all(f'data-page="{item["id"]}"' in source for item in NAV_ITEMS)
    assert "local_app" not in source + script
    assert "qlib" not in source.lower() + script.lower()
    assert "QMT" not in source + script
    assert "data/" not in source + script
