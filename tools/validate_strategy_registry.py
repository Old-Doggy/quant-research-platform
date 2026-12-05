from __future__ import annotations

import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "docs" / "STRATEGY_REGISTRY_PRIVATE.json"
EXPECTED_MODEL_IDS = {f"model{number}" for number in range(1, 8)}
ALLOWED_LEVELS = {
    "private_only",
    "redacted_result_allowed",
    "summary_and_aggregate_metrics_allowed",
    "public_demo_generic_only",
    "pending_review",
}
REQUIRED_RECORD_FIELDS = {
    "model_id", "private_model_name", "public_display_name", "strategy_category",
    "research_question", "asset_scope", "data_frequency", "primary_data_inputs",
    "factor_or_feature_types", "signal_generation", "entry_exit_logic_abstract",
    "position_and_portfolio_construction", "execution_timing", "cost_and_slippage_model",
    "risk_controls", "validation_types", "evidence_level", "validation_status",
    "evidence_summary", "publication", "private_dependencies", "evidence_files",
    "known_limitations", "pending_manual_review_items",
}
RELATIVE_PATH_PATTERN = re.compile(r"^[^/\\]+(?:[/\\][^/\\]+)*$")
ABSOLUTE_PATH_PATTERN = re.compile(r"^(?:[A-Za-z]:[\\/]|/|\\\\)")


def _require_nonempty(value: object, label: str) -> None:
    if value is None or value == "" or value == [] or value == {}:
        raise AssertionError(f"{label} must not be empty")


def _check_relative_paths(paths: list[object], label: str) -> None:
    for value in paths:
        normalized = value.rstrip("/\\") if isinstance(value, str) else value
        if not isinstance(value, str) or not normalized or ABSOLUTE_PATH_PATTERN.search(value) or not RELATIVE_PATH_PATTERN.match(normalized):
            raise AssertionError(f"{label} contains a non-relative path: {value!r}")


def validate_registry(path: Path = REGISTRY_PATH) -> dict[str, object]:
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["document_type"] == "private_strategy_registry"
    assert document["publication_status"] == "PRIVATE ONLY"
    assert document["owner_confirmation_required"] is True
    assert set(document["allowed_publication_levels"]) == ALLOWED_LEVELS

    records = document["records"]
    assert isinstance(records, list)
    assert {record["model_id"] for record in records} == EXPECTED_MODEL_IDS

    for record in records:
        assert set(record) >= REQUIRED_RECORD_FIELDS, record["model_id"]
        _require_nonempty(record["research_question"], f"{record['model_id']}.research_question")
        for field in ("primary_data_inputs", "factor_or_feature_types", "risk_controls", "validation_types", "private_dependencies", "evidence_files", "known_limitations", "pending_manual_review_items"):
            _require_nonempty(record[field], f"{record['model_id']}.{field}")
        _check_relative_paths(record["private_dependencies"], f"{record['model_id']}.private_dependencies")
        _check_relative_paths(record["evidence_files"], f"{record['model_id']}.evidence_files")
        for relative_path in record["evidence_files"]:
            assert (ROOT / relative_path).is_file(), f"missing evidence file: {relative_path}"

        publication = record["publication"]
        assert publication["initial_level"] in ALLOWED_LEVELS
        assert publication["pending_manual_confirmation"] is True
        for field in ("allow_result", "allow_logic_summary", "allow_code", "allow_raw_data", "allow_exact_parameters", "allow_target_positions"):
            assert isinstance(publication[field], bool), f"{record['model_id']}.publication.{field}"
        _require_nonempty(record["evidence_summary"], f"{record['model_id']}.evidence_summary")
        assert record["evidence_summary"].get("limitations"), f"{record['model_id']} must disclose limitations"

    status_by_model = {record["model_id"]: record["validation_status"] for record in records}
    assert status_by_model["model2"] == "review_required"
    assert status_by_model["model6"] == "review_required"

    model7 = next(record for record in records if record["model_id"] == "model7")
    layers = model7["evidence_summary"]["layers"]
    assert {layer["layer"] for layer in layers} == {"selection_validation", "latest_local_backtest", "runtime_state"}
    runtime = next(layer for layer in layers if layer["layer"] == "runtime_state")
    assert runtime["status"] == "runtime_only"
    assert runtime["annual_return"] is None
    assert runtime["sharpe"] is None
    assert runtime["max_drawdown"] is None
    return document


def main() -> int:
    try:
        document = validate_registry()
    except (AssertionError, KeyError, OSError, json.JSONDecodeError) as exc:
        print(f"STRATEGY_REGISTRY_INVALID: {exc}")
        return 1
    print(f"STRATEGY_REGISTRY_VALID: {len(document['records'])} model records checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
