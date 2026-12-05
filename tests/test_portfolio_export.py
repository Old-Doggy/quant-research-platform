import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("portfolio_export", ROOT / "tools" / "export_portfolio.py")
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)


def test_export_has_only_the_minimal_allowlist():
    with TemporaryDirectory(prefix="portfolio_export_test_", dir=ROOT.parent) as temporary:
        destination = Path(temporary) / "release"
        hashes = exporter.export(destination)
        actual = {path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()}
        assert actual == set(exporter.FILES.values()) | {"PUBLIC_MANIFEST.json"}
        assert not any("evidence" in path or "local_app" in path or "projects.py" in path for path in actual)
        assert len(hashes) == 20


def test_export_manifest_matches_all_exported_files_and_public_entrypoint():
    with TemporaryDirectory(prefix="portfolio_export_test_", dir=ROOT.parent) as temporary:
        destination = Path(temporary) / "release"
        hashes = exporter.export(destination)
        manifest = __import__("json").loads((destination / "PUBLIC_MANIFEST.json").read_text(encoding="utf-8"))
        assert manifest["schema"] == 1
        assert manifest["files"] == hashes
        assert "streamlit_app.py" in manifest["files"]
        assert "portfolio_app/local_app.py" not in manifest["files"]
        assert not any(path.startswith("public_evidence/") for path in manifest["files"])


def test_export_never_overwrites_existing_directory():
    with TemporaryDirectory(prefix="portfolio_export_test_", dir=ROOT.parent) as temporary:
        with pytest.raises(FileExistsError):
            exporter.export(Path(temporary))


def test_export_refuses_private_workspace_subdirectories():
    with pytest.raises(ValueError):
        exporter.export(ROOT / ".never_create_public_export")
