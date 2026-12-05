import hashlib
import json
from pathlib import Path
import re
import shutil

import pytest

from portfolio_app.project_artifact_registry import list_project_artifacts, read_project_artifact

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("language", ["zh", "en"])
def test_eight_registered_files_have_provenance_rights_and_content_versions(language):
    records = [row for i in range(1, 8) for row in list_project_artifacts(ROOT, f"model{i}", language=language)]
    assert len(records) == 8
    for row in records:
        assert row["status"] == "verified" and row["available"]
        assert row["publication_status"] == "local_only" and row["license_status"] == "pending"
        assert row["source"] and row["license_note"] and row["limitations"] and row["source_version"]
        assert row["source_version"] == "sha256:" + row["sha256"]
        content = read_project_artifact(ROOT, row["artifact_id"])
        assert hashlib.sha256(content).hexdigest() == row["sha256"]
        assert row["review_date"] == "2026-11-01" and row["upstream_version_status"] == "not_disclosed"
        if language == "en":
            assert not re.search(r"[\u4e00-\u9fff]", json.dumps(row, ensure_ascii=False))


def test_missing_changed_and_unregistered_artifacts_are_not_downloadable(tmp_path):
    rows = list_project_artifacts(tmp_path, "model1")
    assert rows[0]["status"] == "missing" and not rows[0]["available"]
    with pytest.raises(ValueError, match="unavailable"):
        read_project_artifact(tmp_path, "model1_summary")
    folder = tmp_path / "public_evidence"
    folder.mkdir()
    shutil.copyfile(ROOT / "public_evidence/model1_summary.csv", folder / "model1_summary.csv")
    assert list_project_artifacts(tmp_path, "model1")[0]["available"]
    (folder / "model1_summary.csv").write_bytes(b"changed data")
    assert list_project_artifacts(tmp_path, "model1")[0]["status"] == "changed"
    with pytest.raises(ValueError, match="unavailable"):
        read_project_artifact(tmp_path, "model1_summary")
    for identifier in ["../README", "model8_summary", "D:/secrets.csv"]:
        with pytest.raises(ValueError, match="Unknown"):
            read_project_artifact(ROOT, identifier)


def test_root_escape_is_rejected_even_for_a_known_filename(tmp_path):
    folder = tmp_path / "workspace" / "public_evidence"
    folder.mkdir(parents=True)
    outside = tmp_path / "outside.csv"
    shutil.copyfile(ROOT / "public_evidence/model1_summary.csv", outside)
    try:
        (folder / "model1_summary.csv").symlink_to(outside)
    except OSError:
        pytest.skip("Creating symbolic links is unavailable on this Windows account")
    row = list_project_artifacts(folder.parent, "model1")[0]
    assert row["status"] == "outside_root" and not row["available"]
    with pytest.raises(ValueError, match="unavailable"):
        read_project_artifact(folder.parent, "model1_summary")


def test_descriptors_never_expose_original_paths_or_claim_publication_rights():
    for i in range(1, 8):
        text = json.dumps(list_project_artifacts(ROOT, f"model{i}"), ensure_ascii=False)
        assert not re.search(r"[A-Za-z]:[\\/]|data/output|source_files|target_positions|account_id", text)
    with pytest.raises(ValueError, match="Unknown"):
        list_project_artifacts(ROOT, "model8")
    with pytest.raises(ValueError, match="language"):
        list_project_artifacts(ROOT, "model1", language="de")


def test_resolved_path_escape_is_denied_without_windows_link_privileges(monkeypatch):
    original = Path.resolve
    def redirect(path, *args, **kwargs):
        resolved = original(path, *args, **kwargs)
        return ROOT.parent / "outside.csv" if path.name == "model1_summary.csv" else resolved
    monkeypatch.setattr(Path, "resolve", redirect)
    assert list_project_artifacts(ROOT, "model1")[0]["status"] == "outside_root"
    with pytest.raises(ValueError, match="unavailable"):
        read_project_artifact(ROOT, "model1_summary")
