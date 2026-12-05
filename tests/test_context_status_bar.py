from types import SimpleNamespace

from portfolio_app.context_status_bar import (
    current_context_research_state,
    select_context_data_source,
)


def test_context_source_selection_uses_explicit_workspace_evidence():
    assert select_context_data_source(
        workspace="showcase",
        public_mode=False,
        session_state={},
        local_data_available=False,
    ) == "curated_research_summary"
    assert select_context_data_source(
        workspace="strategy",
        public_mode=False,
        session_state={},
        local_data_available=True,
    ) == "synthetic"
    assert select_context_data_source(
        workspace="watch",
        public_mode=False,
        session_state={},
        local_data_available=True,
    ) == "local_market"


def test_context_state_reads_workspace_run_before_background_task():
    state = SimpleNamespace(status=SimpleNamespace(value="succeeded"))
    assert current_context_research_state(
        SimpleNamespace(active_workspace="strategy"),
        session_state={"research_run_state_strategy": state},
    ) == "result"


def test_context_state_maps_owned_task_and_fails_closed_to_draft():
    runner = SimpleNamespace(snapshot=lambda: {"status": "queued"})
    session = {"_research_runner": runner, "_research_task_owner": ("dashboard", "run-1")}
    assert current_context_research_state(
        SimpleNamespace(active_workspace="watch"), session_state=session
    ) == "running"
    assert current_context_research_state(
        SimpleNamespace(active_workspace="portfolio"), session_state={}
    ) == "draft"
