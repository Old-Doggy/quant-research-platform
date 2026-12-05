from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tools.capture_workbench_baseline import (
    inspect_sources,
    inspect_public_export,
    run_check,
)


def test_source_inventory_is_stable_and_never_imports_application(tmp_path):
    package = tmp_path / "portfolio_app"
    package.mkdir()
    source = package / "sample.py"
    contents = b"from portfolio_app import data\nimport pandas as pd\nraise RuntimeError('do not import')\n"
    source.write_bytes(contents)
    (package / "__pycache__").mkdir()
    (package / "__pycache__" / "ignored.pyc").write_bytes(b"cache")

    inventory = inspect_sources(tmp_path)

    assert inventory == inspect_sources(tmp_path)
    assert list(inventory) == ["portfolio_app/sample.py"]
    assert inventory["portfolio_app/sample.py"]["sha256"] == hashlib.sha256(contents).hexdigest()
    assert inventory["portfolio_app/sample.py"]["imports"] == ["pandas", "portfolio_app.data"]
    assert source.read_bytes() == contents


def make_export(root: Path, contents: bytes = b"# safe demo\n"):
    source = root / "streamlit_app.py"
    source.write_bytes(contents)
    hashes = {source.name: hashlib.sha256(contents).hexdigest()}
    (root / "PUBLIC_MANIFEST.json").write_text(json.dumps({"schema": 1, "files": hashes}), encoding="utf-8")
    return hashes


def test_export_verification_checks_exact_manifest_and_forbidden_payloads(tmp_path):
    hashes = make_export(tmp_path)
    assert inspect_public_export(tmp_path, hashes)["passed"]
    (tmp_path / "streamlit_app.py").write_text("# changed", encoding="utf-8")
    assert not inspect_public_export(tmp_path, hashes)["passed"]
    (tmp_path / "private.py").write_text("# extra", encoding="utf-8")
    assert "unexpected_files" in inspect_public_export(tmp_path, hashes)


@pytest.mark.parametrize("payload", [b"# D:\\private\\data\n", b"account_id = '123'\n", b"PORTFOLIO_RESEARCH_EVIDENCE=private_raw\n"])
def test_export_privacy_gate_rejects_even_hash_valid_sensitive_payloads(tmp_path, payload):
    hashes = make_export(tmp_path, payload)
    report = inspect_public_export(tmp_path, hashes)
    assert not report["passed"]
    assert report["privacy_hits"]
    assert all("123" not in json.dumps(hit) for hit in report["privacy_hits"])


def test_run_check_records_failure_without_claiming_pass(tmp_path):
    import sys

    report = run_check([sys.executable, "-c", "print('known-failure'); raise SystemExit(7)"], tmp_path, tmp_path / "check.log")
    assert report["returncode"] == 7
    assert not report["passed"]
    assert "known-failure" in (tmp_path / "check.log").read_text(encoding="utf-8")


def test_privacy_scanner_distinguishes_urls_and_rejection_regex_from_real_paths(tmp_path):
    contents = b'# https://example.com\nregex = r"/home/|/Users/|\\\\\\\\"\n'
    hashes = make_export(tmp_path, contents)
    assert inspect_public_export(tmp_path, hashes)["passed"]
    hashes = make_export(tmp_path, b'# /Users/owner/private/data\n')
    assert not inspect_public_export(tmp_path, hashes)["passed"]
