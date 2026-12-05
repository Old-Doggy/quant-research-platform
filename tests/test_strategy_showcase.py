from __future__ import annotations

import re
from pathlib import Path

from portfolio_app.showcase import build_strategy_showcases


ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_KEYS = {
    "source_files",
    "private_path",
    "raw_data_path",
    "exact_parameters",
    "parameters",
    "model_weights",
    "target_positions",
    "holdings",
    "account_id",
    "broker_account",
}
PRIVATE_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:home|Users|mnt|tmp)/|data/output|模型7/output)", re.IGNORECASE)


def _walk(value: object):
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key), item
            yield from _walk(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item)
    elif isinstance(value, str):
        yield "__text__", value


def test_strategy_showcase_adapters_cover_all_seven_projects_with_shared_fields():
    cards = build_strategy_showcases(ROOT, public_only=True)
    assert [card["model_id"] for card in cards] == [f"model{number}" for number in range(1, 8)]
    required = {"model_id", "title", "category", "summary", "research_question", "work_completed", "methods", "validation", "limitations", "status", "status_label", "evidence_layers", "metrics", "artifacts", "disclosure_mode"}
    for card in cards:
        assert required.issubset(card)
        assert card["disclosure_mode"] == "public_redacted"
        assert card["work_completed"]
        assert card["methods"]
        assert card["limitations"]
        assert card["artifacts"]


def test_showcase_adapters_preserve_review_required_and_model7_layer_boundaries():
    cards = {card["model_id"]: card for card in build_strategy_showcases(ROOT, public_only=True)}
    assert cards["model2"]["status"] == "review_required"
    assert cards["model6"]["status"] == "review_required"
    model7_layers = {layer["key"] for layer in cards["model7"]["evidence_layers"]}
    assert model7_layers == {"selection_validation", "latest_local_backtest", "runtime_state"}
    runtime = next(layer for layer in cards["model7"]["evidence_layers"] if layer["key"] == "runtime_state")
    assert runtime["metrics"] == {}
    assert runtime["status"] == "runtime_only"


def test_public_showcase_adapters_do_not_expose_private_fields_paths_or_runtime_payloads():
    for card in build_strategy_showcases(ROOT, public_only=True):
        for key, value in _walk(card):
            assert key not in FORBIDDEN_KEYS
            if key == "path":
                assert str(value).startswith("public_evidence/")
            if key == "__text__":
                assert not PRIVATE_PATH.search(value), value
                assert "target_positions" not in value.lower()
                assert "holdings" not in value.lower()
                assert "account" not in value.lower()
                assert "目标仓位" not in value
                assert "目标文件" not in value
                assert "资金管理链路" not in value


def test_showcase_adapters_keep_project_cards_when_public_evidence_is_missing(tmp_path):
    cards = build_strategy_showcases(tmp_path, public_only=True)
    assert len(cards) == 7
    assert all(card["status"] == "unavailable" for card in cards)
    assert all(card["artifacts"] == [] for card in cards)


def test_evidence_views_keep_costs_missing_curves_and_actual_annual_oos():
    from portfolio_app.evidence_view import evidence_table, annual_oos_table
    cards = build_strategy_showcases(ROOT, public_only=True)
    stress = evidence_table(cards[0])
    assert len(stress) >= 2
    assert "成本口径" in stress
    assert all(card["series_status"] == "not_in_reviewed_bundle" for card in cards)
    annual = annual_oos_table(ROOT)
    assert set(annual["年度"]) >= {"2022", "2026"}
    assert "ALL_OOS" not in set(annual["年度"])
    assert annual.loc[annual["年度"].eq("2022"), "年化收益"].iloc[0] < 0
    assert annual.loc[annual["年度"].eq("2026"), "不完整年度"].iloc[0]
