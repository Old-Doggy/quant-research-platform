from pathlib import Path
import json
import re

import pytest

from portfolio_app.project_dossiers import build_project_dossiers, SECTION_IDS


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("language", ["zh", "en"])
def test_seven_dossiers_have_one_ordered_template_and_grounded_work(language):
    records = build_project_dossiers(ROOT, language=language)
    assert [r["model_id"] for r in records] == [f"model{i}" for i in range(1, 8)]
    assert SECTION_IDS == ("data", "methods", "validation", "results", "limitations", "artifacts")
    for record in records:
        assert record["question"] and record["data_summary"] and record["work_completed"]
        assert len(record["work_completed"]) == 3
        assert [s["id"] for s in record["sections"]] == list(SECTION_IDS)
        assert all(s["title"] and s["items"] for s in record["sections"])
        assert record["evidence_status"] in {"validated", "validated_with_limitations", "review_required", "unavailable"}
        assert record["work_scope_note"] and record["limitations"]
        assert record["artifacts"]


def test_language_pairs_preserve_semantics_ids_status_metrics_and_artifacts():
    zh, en = (build_project_dossiers(ROOT, language=lang) for lang in ["zh", "en"])
    for left, right in zip(zh, en):
        for key in ["model_id", "evidence_status", "metrics", "artifact_paths"]:
            assert left[key] == right[key]
        assert left["title"] != right["title"] and left["question"] != right["question"]
        assert len(left["work_completed"]) == len(right["work_completed"])
        public = json.dumps(right, ensure_ascii=False)
        assert not re.search(r"[\u4e00-\u9fff]", public)
    assert zh[1]["evidence_status"] == zh[5]["evidence_status"] == "review_required"
    assert zh[3]["evidence_status"] == "validated_with_limitations"


def test_missing_evidence_keeps_work_but_never_claims_available_results(tmp_path):
    records = build_project_dossiers(tmp_path, language="en")
    assert len(records) == 7
    for record in records:
        assert record["evidence_status"] == "unavailable"
        assert not record["metrics"] and not record["artifacts"]
        results = next(s for s in record["sections"] if s["id"] == "results")
        assert results["items"] == ["No reviewed result is available in this copy."]
        assert record["work_completed"]


@pytest.mark.parametrize("language", ["zh", "en"])
def test_dossiers_exclude_private_paths_parameters_and_runtime_performance(language):
    records = build_project_dossiers(ROOT, language=language)
    serialized = json.dumps(records, ensure_ascii=False)
    assert not re.search(r"[A-Za-z]:[\\/]|data/output|模型7/output|source_files|exact_parameters|target_positions|account_id", serialized)
    for record in records:
        assert all(path.startswith("public_evidence/") for path in record["artifact_paths"])
        assert "hours" not in record and "lines_of_code" not in record
    last = records[-1]
    assert "runtime_state" not in last["metrics"]


def test_unknown_language_is_rejected():
    with pytest.raises(ValueError, match="language"):
        build_project_dossiers(ROOT, language="fr")


@pytest.mark.parametrize("language", ["zh", "en"])
def test_result_snapshot_keeps_source_period_cost_and_selection_scope(language):
    records = build_project_dossiers(ROOT, language=language)
    for record in records:
        items = next(s["items"] for s in record["sections"] if s["id"] == "results")
        assert len(items) >= 7
        assert ("成本口径" if language == "zh" else "Cost assumption") in items[2]
    last = next(s["items"] for s in records[-1]["sections"] if s["id"] == "results")
    assert any(("仅为选型" if language == "zh" else "selection validation only") in item for item in last)
