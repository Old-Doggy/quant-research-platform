from types import SimpleNamespace

import pytest

from portfolio_app.archive_workspace import (
    render_experiments_workspace,
    render_showcase_workspace,
)


def test_experiments_workspace_adapter_passes_route_and_mode():
    route = SimpleNamespace(active_workspace="experiments")
    seen = []

    result = render_experiments_workspace(
        route,
        public_mode=False,
        render_body=lambda current, public_mode: seen.append((current, public_mode)) or "rendered",
    )

    assert result == "rendered"
    assert seen == [(route, False)]


def test_showcase_workspace_adapter_passes_route_and_context():
    route = SimpleNamespace(active_workspace="showcase")
    seen = []

    result = render_showcase_workspace(
        route,
        root="repo-root",
        language="zh",
        mode="local",
        render_body=lambda current, root, language, mode: seen.append(
            (current, root, language, mode)
        ) or "rendered",
    )

    assert result == "rendered"
    assert seen == [(route, "repo-root", "zh", "local")]


@pytest.mark.parametrize("workspace", ["watch", "strategy", "portfolio"])
def test_archive_workspace_adapters_reject_non_archive_routes(workspace):
    route = SimpleNamespace(active_workspace=workspace)

    with pytest.raises(ValueError):
        render_experiments_workspace(route, public_mode=False, render_body=lambda *args: None)
    with pytest.raises(ValueError):
        render_showcase_workspace(
            route,
            root="repo-root",
            language="zh",
            mode="local",
            render_body=lambda *args: None,
        )
