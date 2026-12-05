from types import SimpleNamespace

from portfolio_app.watch_workspace import render_watch_workspace


def test_watch_workspace_adapter_passes_the_current_route_to_implementation():
    route = SimpleNamespace(active_workspace="watch")
    seen = []

    result = render_watch_workspace(route, render_body=lambda current: seen.append(current) or "rendered")

    assert result == "rendered"
    assert seen == [route]


def test_watch_workspace_adapter_rejects_a_non_watch_route():
    route = SimpleNamespace(active_workspace="strategy")

    try:
        render_watch_workspace(route, render_body=lambda current: None)
    except ValueError as exc:
        assert str(exc) == "watch workspace requires the watch route"
    else:
        raise AssertionError("non-watch route was accepted")
