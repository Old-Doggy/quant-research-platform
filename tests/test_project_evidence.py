from copy import deepcopy
import json
from pathlib import Path
import re

import pytest

from portfolio_app.project_evidence import build_project_evidence
from portfolio_app.showcase import build_strategy_showcases

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("language", ["zh", "en"])
def test_navigation_preserves_sources_status_cost_and_missing_curves(language):
    for card in build_strategy_showcases(ROOT):
        view = build_project_evidence(ROOT, card, language=language)
        assert [row["key"] for row in view["layers"]] == [row["key"] for row in card["evidence_layers"]]
        assert view["curve"] == {"status": "not_in_reviewed_bundle", "points": []}
        for row in view["layers"]:
            assert all(row[key] for key in ["label", "status_label", "period", "cost_assumption", "limitations", "source"])
        if card["model_id"] in {"model2", "model6"}:
            assert all(row["status"] == "review_required" for row in view["layers"])
        if language == "en":
            assert not re.search(r"[\u4e00-\u9fff]", json.dumps(view, ensure_ascii=False))


def test_model7_runtime_never_inherits_metrics_and_is_not_a_cost_comparison():
    card = deepcopy(build_strategy_showcases(ROOT)[-1])
    card["evidence_layers"][-1]["metrics"] = {"annual_return": 99, "sharpe": 42}
    view = build_project_evidence(ROOT, card, language="en")
    runtime = view["layers"][-1]
    assert runtime["key"] == "runtime_state" and runtime["metrics"] == {}
    assert runtime["status"] == "runtime_only"
    assert len(view["layers"]) == 3 and not view["cost_comparable"]
    assert view["layers"][0]["period"].startswith("Backtest date range not disclosed")


def test_only_same_period_cost_pairs_are_comparable_and_never_sorted_by_return():
    cards = build_strategy_showcases(ROOT)
    for card in cards:
        view = build_project_evidence(ROOT, card)
        assert view["cost_comparable"] == (card["model_id"] in {"model1", "model5", "model6"})
    changed = deepcopy(cards[0])
    changed["evidence_layers"][1]["period"] = "2024-01-01至2024-12-31"
    assert not build_project_evidence(ROOT, changed)["cost_comparable"]
    changed = deepcopy(cards[0])
    for row in changed["evidence_layers"]:
        row["period"] = "未披露"
    assert not build_project_evidence(ROOT, changed)["cost_comparable"]
    changed = deepcopy(cards[0])
    changed["evidence_layers"][1]["metrics"]["annual_return"] = float("nan")
    assert not build_project_evidence(ROOT, changed)["cost_comparable"]


@pytest.mark.parametrize("language", ["zh", "en"])
def test_annual_records_keep_negative_and_incomplete_year_without_all_oos(language):
    cards = build_strategy_showcases(ROOT)
    annual = build_project_evidence(ROOT, cards[2], language=language)["annual"]
    assert [row["year"] for row in annual] == ["2022", "2023", "2024", "2025", "2026"]
    assert annual[0]["metrics"]["annual_return"] < 0
    assert annual[-1]["incomplete"] and not any(row["incomplete"] for row in annual[:-1])
    assert annual[-1]["end"] == "2026-04-30"
    assert all(row["source"] and row["cost_assumption"] for row in annual)
    assert all(not build_project_evidence(ROOT, card)["annual"] for card in cards if card["model_id"] != "model3")


def test_missing_bundle_never_falls_back_to_private_results(tmp_path):
    for card in build_strategy_showcases(tmp_path):
        view = build_project_evidence(tmp_path, card)
        assert view["layers"] == [] and view["annual"] == []
        assert not view["cost_comparable"] and not view["curve"]["points"]


def test_public_navigation_has_no_private_fields_or_paths():
    for card in build_strategy_showcases(ROOT):
        serialized = json.dumps(build_project_evidence(ROOT, card), ensure_ascii=False)
        assert not re.search(r"[A-Za-z]:[\\/]|data/output|source_files|exact_parameters|target_positions|account_id", serialized)
