"""Capture local workbench acceptance without modifying application sources."""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
APP_TESTS = (
    "bilingual_portfolio", "chart_payload", "contracts", "data_center",
    "indicator_registry", "local_chart", "portfolio_app", "portfolio_export",
    "portfolio_research", "public_evidence", "public_portfolio", "redacted_results",
    "research_artifacts", "robustness_reports", "stock_workspace", "strategy_config",
    "strategy_registry", "strategy_showcase", "workbench_completion", "workbench_baseline",
)
PRIVACY_PATTERNS = {
    "absolute_windows_path": re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]"),
    "absolute_user_path": re.compile(r"/(?:home|Users)/[A-Za-z0-9_.-]+(?:/|\b)"),
    "private_evidence_enabled": re.compile(r"PORTFOLIO_RESEARCH_EVIDENCE\s*=\s*['\"]?private_raw", re.I),
    "account_assignment": re.compile(r"(?:account_id|account_number|api_key|access_token|password)\s*[:=]\s*['\"][^'\"]+['\"]", re.I),
}


def inspect_sources(root: Path) -> dict[str, dict[str, object]]:
    inventory = {}
    for source in sorted((root / "portfolio_app").rglob("*")):
        if not source.is_file() or "__pycache__" in source.parts or source.suffix == ".pyc":
            continue
        content = source.read_bytes()
        imports = set()
        if source.suffix == ".py":
            for node in ast.walk(ast.parse(content, filename=str(source))):
                if isinstance(node, ast.Import):
                    imports.update(item.name for item in node.names)
                elif isinstance(node, ast.ImportFrom):
                    if node.module == "portfolio_app":
                        imports.update(f"portfolio_app.{item.name}" for item in node.names)
                    elif node.module:
                        imports.add(node.module)
        inventory[source.relative_to(root).as_posix()] = {
            "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content), "imports": sorted(imports),
        }
    return inventory


def inspect_public_export(root: Path, expected: dict[str, str]) -> dict[str, object]:
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    wanted = set(expected) | {"PUBLIC_MANIFEST.json"}
    missing = sorted(wanted - actual)
    unexpected = sorted(actual - wanted)
    mismatches = []
    privacy_hits = []
    for name, digest in expected.items():
        source = root / name
        if not source.is_file():
            continue
        content = source.read_bytes()
        if hashlib.sha256(content).hexdigest() != digest:
            mismatches.append(name)
        if any(part in {"local_app.py", "research_artifacts.py", "public_evidence", "quant_runtime"} for part in Path(name).parts):
            privacy_hits.append({"file": name, "rule": "private_file"})
        # Tests contain negative assertions for forbidden paths; never execute them here.
        if not name.startswith("tests/"):
            text = content.decode("utf-8", errors="replace")
            for rule, pattern in PRIVACY_PATTERNS.items():
                if pattern.search(text):
                    privacy_hits.append({"file": name, "rule": rule})
    manifest = json.loads((root / "PUBLIC_MANIFEST.json").read_text(encoding="utf-8"))
    manifest_valid = manifest.get("schema") == 1 and manifest.get("files") == expected
    return {
        "passed": not (missing or unexpected or mismatches or privacy_hits) and manifest_valid,
        "file_count": len(actual), "missing_files": missing, "unexpected_files": unexpected,
        "hash_mismatches": mismatches, "manifest_valid": manifest_valid, "privacy_hits": privacy_hits,
        "scope": "allowlist, hashes and scoped pattern scan; not a guarantee of absence of all sensitive content",
    }


def run_check(command: list[str], cwd: Path, log: Path, *, timeout: int = 600) -> dict[str, object]:
    start = time.perf_counter()
    log.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    with log.open("w", encoding="utf-8") as output:
        try:
            result = subprocess.run(command, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT, timeout=timeout, check=False)
            returncode = result.returncode
        except subprocess.TimeoutExpired:
            output.write("\nCHECK TIMED OUT\n")
            returncode = 124
    return {"command": command, "returncode": returncode, "passed": returncode == 0,
            "seconds": round(time.perf_counter() - start, 3), "log": str(log)}


def capture(output: Path, export_root: Path) -> dict[str, object]:
    if output.exists() or export_root.exists():
        raise FileExistsError("Choose fresh output and export paths; existing evidence is never overwritten.")
    output.mkdir(parents=True)
    before = inspect_sources(ROOT)
    packages = {}
    for name in ("streamlit", "pandas", "numpy", "plotly", "pyarrow", "openpyxl", "xlrd", "pytest"):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    commands = {
        "application_tests": [sys.executable, "-m", "pytest", *[f"tests/test_{name}.py" for name in APP_TESTS],
                              "-q", "-p", "no:cacheprovider", f"--basetemp={output / 'pytest-tmp'}"],
        "compile": [sys.executable, "-m", "compileall", "-q", "portfolio_app"],
        "javascript_syntax": ["node", "--check", "portfolio_app/chart_assets/workbench.js"],
        "diff_check": ["git", "diff", "--check"],
        "pip_check": [sys.executable, "-m", "pip", "check"],
        "qmt_collection": [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                           "tests/test_miniqmt_script_runtime_safety.py", "tests/test_qmt_trader_compat.py"],
    }
    checks = {name: run_check(command, ROOT, output / f"{name}.log") for name, command in commands.items()}
    checks["public_export_command"] = run_check([sys.executable, "tools/export_portfolio.py", str(export_root)], ROOT, output / "public_export.log")
    if checks["public_export_command"]["passed"]:
        manifest = json.loads((export_root / "PUBLIC_MANIFEST.json").read_text(encoding="utf-8"))
        checks["public_export_integrity"] = inspect_public_export(export_root, manifest["files"])
        checks["public_export_tests"] = run_check(
            [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", f"--basetemp={output / 'public-pytest-tmp'}"],
            export_root, output / "public_tests.log",
        )
    after = inspect_sources(ROOT)
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(), "python": sys.version,
        "executable": sys.executable, "packages": packages, "sources": before,
        "application_sources_unchanged": before == after, "checks": checks,
        "browser": {"status": "PENDING", "note": "Real desktop/mobile acceptance is recorded separately."},
        "scope": "Local acceptance only; public tests use this interpreter, not a fresh installation.",
    }
    (output / "baseline.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--export", type=Path, required=True)
    arguments = parser.parse_args()
    report = capture(arguments.output.resolve(), arguments.export.resolve())
    print(json.dumps({"checks": {key: value["passed"] for key, value in report["checks"].items()},
                      "application_sources_unchanged": report["application_sources_unchanged"]}, indent=2))
