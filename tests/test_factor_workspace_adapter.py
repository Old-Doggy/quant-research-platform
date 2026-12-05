from types import SimpleNamespace

import pytest

from portfolio_app.factor_workspace_view import render_factor_workspace


def test_factor_workspace_adapter_passes_the_current_route_to_implementation():
    route = SimpleNamespace(active_workspace="factors")
    seen = []

    result = render_factor_workspace(
        route,
        frame="demo-frame",
        public_mode=True,
        render_body=lambda current, frame, public_mode: seen.append(
            (current, frame, public_mode)
        ) or "rendered",
    )

    assert result == "rendered"
    assert seen == [(route, "demo-frame", True)]


def test_factor_workspace_adapter_rejects_an_unrelated_route():
    route = SimpleNamespace(active_workspace="strategy")

    with pytest.raises(ValueError, match="factor workspace requires the factors route"):
        render_factor_workspace(
            route,
            frame="demo-frame",
            public_mode=True,
            render_body=lambda current, frame, public_mode: None,
        )
