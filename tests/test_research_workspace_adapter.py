from types import SimpleNamespace

import pytest

from portfolio_app.research_workspace import render_research_workspace


@pytest.mark.parametrize("workspace", ["strategy", "portfolio"])
def test_research_workspace_adapter_passes_supported_route_to_implementation(workspace):
    route = SimpleNamespace(active_workspace=workspace)
    seen = []

    result = render_research_workspace(route, render_body=lambda current: seen.append(current) or "rendered")

    assert result == "rendered"
    assert seen == [route]


def test_research_workspace_adapter_rejects_unrelated_route():
    route = SimpleNamespace(active_workspace="factors")

    with pytest.raises(ValueError, match="research workspace requires strategy or portfolio route"):
        render_research_workspace(route, render_body=lambda current: None)
