from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from portfolio_app.factor_catalog import (
    FactorCatalogError,
    FactorStatus,
    load_factor_catalog,
)


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def synthetic_factor_registry(tmp_path_factory):
    folder = tmp_path_factory.mktemp("factor-registry")
    rows = [
        {
            "factor_id": f"DEMO-{index:03d}",
            "design_family": "price_momentum",
            "framework_key": "synthetic_return",
            "fields_used": "close",
            "expression": "synthetic expression",
            "source_files": "historical conversation",
        }
        for index in range(1, 367)
    ]
    (folder / "worldquant_factor_registry.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    with (folder / "worldquant_factor_registry.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return folder


def test_read_only_registry_contains_366_designs_without_private_fields_in_summary(synthetic_factor_registry) -> None:
    catalog = load_factor_catalog(synthetic_factor_registry / "worldquant_factor_registry.jsonl")

    assert catalog.total_count == 366
    assert catalog.status_counts[FactorStatus.DESIGN_ONLY.value] == 366
    serialized = json.dumps(catalog.to_dict(), ensure_ascii=False)
    for forbidden in ("expression", "source_files", "C:\\", "/Users/", "account"):
        assert forbidden not in serialized


def test_csv_registry_has_same_count_and_safe_output(synthetic_factor_registry) -> None:
    catalog = load_factor_catalog(synthetic_factor_registry / "worldquant_factor_registry.csv")

    assert catalog.total_count == 366
    serialized = json.dumps(catalog.to_dict(), ensure_ascii=False)
    assert "expression" not in serialized
    assert "historical conversation" not in serialized


def test_available_fields_change_status_but_do_not_expose_dependencies() -> None:
    path = ROOT / "tests" / "fixtures" / "factor_catalog_small.jsonl"
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "factor_id": "DEMO-001",
                "status": "used_or_tested",
                "design_family": "price_momentum",
                "framework_key": "momentum_demo",
                "expression": "close / delay(close, 5) - 1",
                "fields_used": "close|volume",
                "source_files": "private_notes.txt",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        catalog = load_factor_catalog(path, available_fields={"close"})
        assert catalog.entries[0].compute_status is FactorStatus.DATA_UNAVAILABLE

        catalog = load_factor_catalog(path, available_fields={"close", "volume"})
        assert catalog.entries[0].compute_status is FactorStatus.COMPUTABLE
        summary = catalog.entries[0].to_dict()
        assert summary["data_dependency_count"] == 2
        assert "fields_used" not in summary
        assert "expression" not in summary
    finally:
        path.unlink(missing_ok=True)


def test_validated_status_requires_explicit_reviewed_ids() -> None:
    path = ROOT / "tests" / "fixtures" / "factor_catalog_reviewed.jsonl"
    path.write_text(
        json.dumps(
            {
                "factor_id": "DEMO-002",
                "design_family": "quality",
                "framework_key": "quality_demo",
                "fields_used": "close",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        catalog = load_factor_catalog(path, available_fields={"close"})
        assert catalog.entries[0].compute_status is FactorStatus.COMPUTABLE

        catalog = load_factor_catalog(
            path,
            available_fields={"close"},
            validated_ids={"DEMO-002"},
        )
        assert catalog.entries[0].compute_status is FactorStatus.VALIDATED
    finally:
        path.unlink(missing_ok=True)


def test_archived_source_status_is_preserved_and_unsafe_labels_are_redacted() -> None:
    path = ROOT / "tests" / "fixtures" / "factor_catalog_archived.jsonl"
    path.write_text(
        json.dumps(
            {
                "factor_id": "DEMO-003",
                "status": "archived",
                "design_family": "C:\\private\\family",
                "framework_key": "private_notes.py",
                "fields_used": "close",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        catalog = load_factor_catalog(path, available_fields={"close"})
        entry = catalog.entries[0]
        assert entry.compute_status is FactorStatus.ARCHIVED
        summary = json.dumps(entry.to_dict(), ensure_ascii=False).lower()
        assert "private_notes" not in summary
        assert "c:\\private" not in summary
    finally:
        path.unlink(missing_ok=True)


def test_registry_reader_is_read_only_and_rejects_duplicate_or_malformed_rows() -> None:
    fixture_dir = ROOT / "tests" / "fixtures"
    fixture_dir.mkdir(exist_ok=True)
    duplicate = fixture_dir / "factor_catalog_duplicate.jsonl"
    row = {"factor_id": "DUP", "design_family": "x", "framework_key": "x", "fields_used": "close"}
    duplicate.write_text(json.dumps(row) + "\n" + json.dumps(row) + "\n", encoding="utf-8")
    malformed = fixture_dir / "factor_catalog_malformed.jsonl"
    malformed.write_text("not-json\n", encoding="utf-8")
    try:
        with pytest.raises(FactorCatalogError, match="duplicate"):
            load_factor_catalog(duplicate)
        with pytest.raises(FactorCatalogError):
            load_factor_catalog(malformed)
    finally:
        duplicate.unlink(missing_ok=True)
        malformed.unlink(missing_ok=True)

