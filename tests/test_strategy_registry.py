from pathlib import Path

from tools.validate_strategy_registry import validate_registry


ROOT = Path(__file__).resolve().parents[1]


def test_private_strategy_registry_is_complete_and_path_safe():
    document = validate_registry(ROOT / "docs" / "STRATEGY_REGISTRY_PRIVATE.json")
    assert document["publication_status"] == "PRIVATE ONLY"
    assert len(document["records"]) == 7


def test_registry_preserves_review_required_models_and_model7_layers():
    document = validate_registry(ROOT / "docs" / "STRATEGY_REGISTRY_PRIVATE.json")
    records = {record["model_id"]: record for record in document["records"]}
    assert records["model2"]["validation_status"] == "review_required"
    assert records["model6"]["validation_status"] == "review_required"
    layers = records["model7"]["evidence_summary"]["layers"]
    assert [layer["layer"] for layer in layers] == ["selection_validation", "latest_local_backtest", "runtime_state"]
