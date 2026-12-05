from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_milestone_plan_keeps_130_internal_checks_and_64_delivery_milestones():
    plan = ROOT / "docs" / "WORKBENCH_V4_MILESTONE_PLAN.md"
    assert plan.is_file()
    text = plan.read_text(encoding="utf-8")
    assert "64" in text
    assert "130" in text
    assert "20.01" in text and "33.10" in text
    assert "22.08" in text


def test_stage22_08_has_a_reproducible_browser_acceptance_entrypoint():
    script = ROOT / "tools" / "check_stage22_08_browser.js"
    assert script.is_file()
    text = script.read_text(encoding="utf-8")
    for marker in ("workspace", "reload", "scrollWidth", "pageerror"):
        assert marker in text


def test_backlog_exposes_new_delivery_count_and_current_milestone():
    backlog = (ROOT / "docs" / "WORKBENCH_V4_EXECUTION_BACKLOG.md").read_text(encoding="utf-8")
    assert "64 个交付里程碑" in backlog
    assert "22.08" in backlog
