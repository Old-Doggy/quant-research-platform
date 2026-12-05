from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "public_workbench_export", ROOT / "tools" / "export_public_workbench.py"
)
exporter = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(exporter)


def export_to(parent: Path) -> Path:
    destination = parent / "public_workbench_release"
    exporter.export(destination)
    return destination


def test_v4_allowlist_is_explicit_and_excludes_private_surface():
    assert exporter.FILES
    paths = set(exporter.FILES.values())
    assert "streamlit_app.py" in paths
    assert "public_workbench/app.py" in paths
    forbidden = {"portfolio_app/data.py", "portfolio_app/app.py", "portfolio_app/local_app.py",
                 "portfolio_app/research_manifest.py", "portfolio_app/capability_mode.py"}
    assert not paths & forbidden
    assert not any(path.startswith(("public_evidence/", "data/", "quant_runtime/")) for path in paths)
    scan = exporter.scan_sources()
    assert scan["import_graph"] == "closed"
    assert scan["private_loaders"] == scan["absolute_local_paths"] == scan["credential_findings"] == 0


def test_public_artifact_record_covers_every_allowlisted_destination():
    record = (ROOT / "public_workbench" / "PUBLIC_ARTIFACTS.md").read_text(encoding="utf-8")
    assert "数据权利" in record and "Data rights" in record
    assert "owner has not selected a project license" in record
    assert "owner has not selected a project license" in record
    assert set(exporter.FILES.values()).issubset(set(re.findall(r"`([^`]+)`", record)))
    assert "portfolio_app/chart_assets/LICENSE.txt" in record
    assert "portfolio_app/chart_assets/NOTICE.txt" in record
    assert "portfolio_app/chart_assets/METADATA.json" in record



def test_export_is_fresh_checksumed_and_outside_private_workspace():
    with TemporaryDirectory(prefix="public_workbench_export_", dir=ROOT.parent) as temp:
        destination = export_to(Path(temp))
        actual = {path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()}
        assert actual == set(exporter.FILES.values()) | {"PUBLIC_MANIFEST.json"}
        manifest = json.loads((destination / "PUBLIC_MANIFEST.json").read_text(encoding="utf-8"))
        assert manifest["schema"] == 2
        assert manifest["files"] == {
            name: hashlib.sha256((destination / name).read_bytes()).hexdigest()
            for name in exporter.FILES.values()
        }
        with pytest.raises(FileExistsError):
            exporter.export(destination)
    with pytest.raises(ValueError):
        exporter.export(ROOT / ".public_workbench_forbidden")


def test_public_import_graph_stays_inside_allowlisted_package():
    # The same preflight is invoked before export, including function-local imports.
    assert exporter.scan_sources()["python_files"] >= 20



def test_public_runtime_rejects_paths_and_returns_synthetic_strategy_factor_and_chart():
    source = ROOT / "public_workbench"
    sys.path.insert(0, str(ROOT))
    try:
        from public_workbench.chart import build_chart_payload
        from public_workbench.data import generate_demo_frame, read_uploaded_frame
        from public_workbench.factors import run_factor_demo
        from public_workbench.strategies import run_strategy_demo
    finally:
        sys.path.pop(0)

    frame = generate_demo_frame(rows=90)
    strategy = run_strategy_demo(frame, "trend")
    factor = run_factor_demo(frame, "return_20d")
    chart = build_chart_payload(frame, max_bars=60)
    assert strategy["mode"] == "synthetic_demo" and strategy["metrics"]["observations"] == 90
    assert factor["mode"] == "synthetic_demo" and factor["rows"] == 90
    assert len(chart["bars"]) == 60 and chart["zoom"]["max_visible_bars"] == 60
    assert set(strategy) <= {"mode", "strategy", "metrics", "series", "events"}
    assert set(factor) <= {"mode", "factor", "rows", "ic", "groups", "limitations", "ic_series"}
    with pytest.raises(ValueError, match="upload"):
        read_uploaded_frame(ROOT / "portfolio_app" / "sample_data" / "quant_demo_single_symbol.csv")


def test_exported_package_runs_public_smoke_without_private_imports():
    with TemporaryDirectory(prefix="public_workbench_smoke_", dir=ROOT.parent) as temp:
        destination = export_to(Path(temp))
        script = """
from public_workbench.data import generate_demo_frame
from public_workbench.factors import run_factor_demo
from public_workbench.strategies import run_strategy_demo
frame = generate_demo_frame(rows=60)
assert run_strategy_demo(frame, 'mean_reversion')['mode'] == 'synthetic_demo'
assert run_factor_demo(frame, 'return_5d')['mode'] == 'synthetic_demo'
print('public-smoke-ok')
"""
        result = subprocess.run([sys.executable, "-c", script], cwd=destination,
                                capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
        assert "public-smoke-ok" in result.stdout


@pytest.mark.parametrize("attack", [
    "from portfolio_app.data import load_local_symbol",
    "def f():\n    import quant_runtime",
    "def load_local_symbol(): pass",
    "eval('1+1')",
    "value = 'D:' + chr(92) + 'secret'",  # separate case below checks real literal
    "credential = 'ghp_' + 'a' * 36",
])
def test_preflight_negative_sources_do_not_create_output(tmp_path, monkeypatch, attack):
    root = tmp_path / "source"
    root.mkdir()
    if "chr(92)" in attack:
        attack = "value = " + repr("D:" + chr(92) + "private" + chr(92) + "holdings.csv")
    if "credential" in attack:
        attack = "credential = " + repr("ghp_" + "a" * 36)
    (root / "bad.py").write_text(attack, encoding="utf-8")
    monkeypatch.setattr(exporter, "ROOT", root)
    monkeypatch.setattr(exporter, "FILES", {"bad.py": "public_workbench/bad.py"})
    destination = tmp_path / "output"
    with pytest.raises(ValueError):
        exporter.export(destination)
    assert not destination.exists()


def test_destinations_cannot_escape_allowlist(tmp_path, monkeypatch):
    root = tmp_path / "source"
    root.mkdir()
    (root / "safe.py").write_text("x = 1", encoding="utf-8")
    monkeypatch.setattr(exporter, "ROOT", root)
    monkeypatch.setattr(exporter, "FILES", {"safe.py": "../escape.py"})
    with pytest.raises(ValueError):
        exporter.export(tmp_path / "output")
    assert not (tmp_path / "output").exists()
