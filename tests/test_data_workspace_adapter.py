from types import SimpleNamespace

import pytest

from portfolio_app.data_workspace import render_data_workspace


def test_data_workspace_adapter_passes_the_current_route_to_implementation():
    route = SimpleNamespace(active_workspace="data")
    seen = []

    result = render_data_workspace(route, render_body=lambda current: seen.append(current) or "rendered")

    assert result == "rendered"
    assert seen == [route]


def test_data_workspace_adapter_rejects_a_non_data_route():
    route = SimpleNamespace(active_workspace="watch")

    with pytest.raises(ValueError, match="data workspace requires the data route"):
        render_data_workspace(route, render_body=lambda current: None)
