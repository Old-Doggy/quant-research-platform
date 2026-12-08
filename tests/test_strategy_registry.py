import json

import pytest

from tools import validate_strategy_registry as registry


@pytest.fixture
def synthetic_strategy_registry(tmp_path, monkeypatch):
    evidence = tmp_path / "fictional-evidence.md"
    evidence.write_text("Synthetic registry fixture", encoding="utf-8")
    records = []
    for number in range(1, 8):
        evidence_summary = {"limitations": ["Synthetic data"]}
        if number == 7:
            evidence_summary["layers"] = [
                {"layer": "selection_validation", "status": "validated"},
                {"layer": "latest_local_backtest", "status": "validated"},
                {"layer": "runtime_state", "status": "runtime_only",
                 "annual_return": None, "sharpe": None, "max_drawdown": None},
            ]
        records.append({
            "model_id": f"model{number}",
            "private_model_name": f"Synthetic strategy {number}",
            "public_display_name": f"Example {number}",
            "strategy_category": "Example",
            "research_question": "Can the registry validate a synthetic record?",
            "asset_scope": "Synthetic symbols",
            "data_frequency": "Daily",
            "primary_data_inputs": ["Synthetic closing prices"],
            "factor_or_feature_types": ["Synthetic trend"],
            "signal_generation": "Example signal",
            "entry_exit_logic_abstract": "Example rules",
            "position_and_portfolio_construction": "Example allocation",
            "execution_timing": "Next session",
            "cost_and_slippage_model": "Synthetic cost",
            "risk_controls": ["Example sizing cap"],
            "validation_types": ["Example holdout"],
            "evidence_level": "Example evidence",
            "validation_status": "review_required" if number in (2, 6) else "validated",
            "evidence_summary": evidence_summary,
            "publication": {
                "initial_level": "private_only",
                "pending_manual_confirmation": True,
                "allow_result": False,
                "allow_logic_summary": False,
                "allow_code": False,
                "allow_raw_data": False,
                "allow_exact_parameters": False,
                "allow_target_positions": False,
            },
            "private_dependencies": ["synthetic/input.csv"],
            "evidence_files": [evidence.name],
            "known_limitations": ["Synthetic data"],
            "pending_manual_review_items": ["Verify example"],
        })
    path = tmp_path / "registry.json"
    path.write_text(json.dumps({
        "document_type": "private_strategy_registry",
        "publication_status": "PRIVATE ONLY",
        "owner_confirmation_required": True,
        "allowed_publication_levels": [
            "private_only", "redacted_result_allowed", "summary_and_aggregate_metrics_allowed",
            "public_demo_generic_only", "pending_review",
        ],
        "records": records,
    }), encoding="utf-8")
    monkeypatch.setattr(registry, "ROOT", tmp_path)
    return path


def test_private_strategy_registry_is_complete_and_path_safe(synthetic_strategy_registry):
    document = registry.validate_registry(synthetic_strategy_registry)
    assert document["publication_status"] == "PRIVATE ONLY"
    assert len(document["records"]) == 7


def test_registry_preserves_review_required_models_and_model7_layers(synthetic_strategy_registry):
    document = registry.validate_registry(synthetic_strategy_registry)
    records = {record["model_id"]: record for record in document["records"]}
    assert records["model2"]["validation_status"] == "review_required"
    assert records["model6"]["validation_status"] == "review_required"
    layers = records["model7"]["evidence_summary"]["layers"]
    assert [layer["layer"] for layer in layers] == ["selection_validation", "latest_local_backtest", "runtime_state"]
