from __future__ import annotations

from pathlib import Path
import shutil

from portfolio_app.portfolio_content import build_portfolio_content, list_public_artifacts
from tests.evidence_fixture import evidence_root


ROOT = Path(__file__).resolve().parents[1]


def test_portfolio_content_has_paired_chinese_and_english_sections():
    content = build_portfolio_content("zh")
    english = build_portfolio_content("en")

    required = {"language", "title", "subtitle", "positioning", "capabilities", "workflow", "boundary", "projects_heading", "artifacts_heading"}
    assert required.issubset(content)
    assert content["language"] == "zh"
    assert english["language"] == "en"
    for key in required - {"language"}:
        assert content[key]
        assert english[key]
        assert content[key] != english[key]


def test_portfolio_content_rejects_unknown_language():
    try:
        build_portfolio_content("fr")
    except ValueError as exc:
        assert "language" in str(exc)
    else:
        raise AssertionError("unknown language must be rejected")


def test_public_artifact_index_is_allowlisted_and_local_to_public_roots(tmp_path):
    shutil.copytree(evidence_root() / "public_evidence", tmp_path / "public_evidence")
    shutil.copytree(ROOT / "portfolio_app/sample_data", tmp_path / "portfolio_app/sample_data")
    artifacts = list_public_artifacts(tmp_path)
    assert artifacts
    assert all(item["path"].startswith(("public_evidence/", "portfolio_app/sample_data/")) for item in artifacts)
    assert not any("data/output" in item["path"] or "模型7/output" in item["path"] for item in artifacts)
    assert all(item["available"] for item in artifacts)


def test_public_artifact_index_has_no_private_or_runtime_payloads():
    for item in list_public_artifacts(ROOT):
        assert "private" not in str(item).lower()
        assert "runtime" not in str(item["path"]).lower()
        assert "account" not in str(item["path"]).lower()


def test_english_portfolio_content_uses_english_metric_and_navigation_labels():
    content = build_portfolio_content("en")
    assert content["metric_labels"] == {
        "models": "Research Models",
        "validated": "Validated Artifacts",
        "review": "Review Required",
    }
    assert content["capability_columns"] == ("Capability",)
