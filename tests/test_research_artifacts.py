from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from portfolio_app.research_artifacts import build_research_artifact_views
from tests.research_fixture import research_fixture_root


ROOT = Path(__file__).resolve().parents[1]


def test_private_artifact_adapter_covers_real_results_without_private_payloads(research_fixture_root):
    views = {item["model_id"]: item for item in build_research_artifact_views(research_fixture_root, public_only=False)}

    assert list(views) == [f"model{number}" for number in range(1, 8)]
    assert views["model1"]["curve_status"] == "available"
    assert views["model3"]["annual_oos"]
    assert len(views["model4"]["cost_cases"]) >= 3
    assert views["model4"]["blocked_trade_summary"]["blocked_buys"] >= 0
    assert views["model5"]["curve_status"] == "available"
    assert views["model6"]["research_gate"] == "review_required"
    assert views["model7"]["evidence_layers"] == [
        "selection_validation",
        "latest_local_backtest",
        "runtime_state",
    ]
    assert views["model7"]["runtime_state"]["metrics"] == {}
    assert views["model1"]["execution_explanation"]["entry"]
    assert views["model4"]["execution_explanation"]["execution_window"] == "T-1 信号 -> 下一开盘"
    assert views["model7"]["execution_explanation"]["portfolio_constraints"]
    assert views["model2"]["trade_evidence_status"] == "aggregate_only"
    assert views["model7"]["trade_evidence_status"] == "runtime_symbols_private"


def test_adapter_never_returns_paths_parameters_or_target_positions(research_fixture_root):
    forbidden = {
        "path",
        "source_path",
        "private_path",
        "parameters",
        "exact_parameters",
        "model_weights",
        "target_positions",
        "holdings",
        "account_id",
    }

    def walk(value: object):
        if isinstance(value, dict):
            for key, item in value.items():
                yield key, item
                yield from walk(item)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)

    for view in build_research_artifact_views(research_fixture_root, public_only=False):
        for key, value in walk(view):
            assert key not in forbidden
            if isinstance(value, str):
                assert "D:\\" not in value
                assert "data/output" not in value
                assert "模型7/output" not in value
                assert "targets.csv" not in value


def test_public_adapter_uses_curated_summaries_only():
    with TemporaryDirectory(prefix="research_public_", dir=ROOT) as temporary:
        views = build_research_artifact_views(Path(temporary), public_only=True)

        assert len(views) == 7
        assert all(view["disclosure_mode"] == "public_redacted" for view in views)
        assert all(view["curve_status"] == "not_in_reviewed_bundle" for view in views)
        assert all(view["artifacts"] == [] for view in views)
