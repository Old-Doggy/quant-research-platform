from __future__ import annotations

from pathlib import Path
import tempfile

import pytest

from tools.probes.m0_workbench_probe import (
    M0_PAGES,
    build_m0_state,
    prepare_m0_frontend,
    switch_m0_page,
    m0_html,
)


ROOT = Path(__file__).resolve().parents[1]


def test_m0_state_exposes_three_workspaces_plus_showcase_and_offline_boundary():
    state = build_m0_state()
    assert tuple(item["id"] for item in M0_PAGES) == ("watch", "research", "strategy", "showcase")
    assert state["active_page"] == "watch"
    assert len(state["pages"]) == 4
    assert state["execution_mode"] == "offline_research_simulation"
    assert state["live_trading"] is False
    assert "QMT" in state["boundary"]
    assert "broker" in state["boundary"].lower()


def test_m0_page_switch_preserves_boundary_and_uses_known_pages_only():
    state = build_m0_state()
    for page in ("research", "strategy", "showcase", "watch"):
        state = switch_m0_page(state, page)
        assert state["active_page"] == page
        assert state["execution_mode"] == "offline_research_simulation"
        assert state["live_trading"] is False
    with pytest.raises(ValueError, match="unknown M0 page"):
        switch_m0_page(state, "broker")


def test_m0_html_contains_page_navigation_and_boundary_copy():
    html = m0_html(build_m0_state())
    assert "window.__M0_STATE__" in html
    assert all(f'data-page="{item["id"]}"' in html for item in M0_PAGES)
    assert "离线研究模拟" in html
    assert "QMT" in html and "xtquant" in html and "券商账户" in html
    assert "看盘" in html and "因子研究" in html and "策略与组合" in html and "作品" in html
    assert 'aria-label="页面导航"' in html
    assert '<script src="http' not in html


def test_m0_frontend_copy_is_external_and_non_overwriting():
    with tempfile.TemporaryDirectory(prefix="quant-m0-workbench-") as external_root:
        target = Path(external_root) / "m0"
        prepare_m0_frontend(target)
        assert (target / "index.html").is_file()
        assert (target / "m0.css").is_file()
        assert (target / "m0.js").is_file()
        with pytest.raises(FileExistsError):
            prepare_m0_frontend(target)
    with pytest.raises(ValueError):
        prepare_m0_frontend(ROOT / "tools" / "probes" / "do-not-create-m0")


def test_m0_source_has_no_private_runtime_or_live_submission_hook():
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            ROOT / "tools" / "probes" / "m0_workbench_probe.py",
            ROOT / "tools" / "probes" / "m0_workbench" / "index.html",
            ROOT / "tools" / "probes" / "m0_workbench" / "m0.js",
        )
    )
    assert "local_app" not in source
    assert "account_id" not in source
    assert "submit_order" not in source
    assert "qmt_connect" not in source.lower()
