"""Export the standalone public synthetic-data workbench by fixed allowlist."""
from __future__ import annotations

import argparse
import ast
import re
import sys
import hashlib
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "portfolio_app/research_help.py": "portfolio_app/research_help.py",
    "portfolio_app/research_charts.py": "portfolio_app/research_charts.py",
    "portfolio_app/workbench_theme.py": "portfolio_app/workbench_theme.py",
    "portfolio_app/workbench_theme.css": "portfolio_app/workbench_theme.css",
    ".streamlit/config.toml": ".streamlit/config.toml",
    "portfolio_app/__init__.py": "portfolio_app/__init__.py",
    "portfolio_app/strategies.py": "portfolio_app/strategies.py",
    "portfolio_app/indicator_math.py": "portfolio_app/indicator_math.py",
    "portfolio_app/indicators.py": "portfolio_app/indicators.py",
    "portfolio_app/backtest.py": "portfolio_app/backtest.py",
    "portfolio_app/contracts.py": "portfolio_app/contracts.py",
    "portfolio_app/chart_payload.py": "portfolio_app/chart_payload.py",
    "portfolio_app/chart_bridge.py": "portfolio_app/chart_bridge.py",
    "portfolio_app/market_periods.py": "portfolio_app/market_periods.py",
    "portfolio_app/factor_contracts.py": "portfolio_app/factor_contracts.py",
    "portfolio_app/factor_compute.py": "portfolio_app/factor_compute.py",
    "portfolio_app/factor_labels.py": "portfolio_app/factor_labels.py",
    "portfolio_app/factor_analysis.py": "portfolio_app/factor_analysis.py",
    "portfolio_app/factor_group_analysis.py": "portfolio_app/factor_group_analysis.py",
    "portfolio_app/chart_assets/lightweight-charts.standalone.production.js": "portfolio_app/chart_assets/lightweight-charts.standalone.production.js",
    "portfolio_app/chart_assets/workbench.js": "portfolio_app/chart_assets/workbench.js",
    "portfolio_app/chart_assets/workbench.css": "portfolio_app/chart_assets/workbench.css",
    "portfolio_app/chart_assets/LICENSE.txt": "portfolio_app/chart_assets/LICENSE.txt",
    "portfolio_app/chart_assets/NOTICE.txt": "portfolio_app/chart_assets/NOTICE.txt",
    "portfolio_app/chart_assets/METADATA.json": "portfolio_app/chart_assets/METADATA.json",
    "public_workbench/test_public_runtime.py": "tests/test_public_runtime.py",
    "streamlit_public_workbench.py": "streamlit_app.py",
    "public_workbench/__init__.py": "public_workbench/__init__.py",
    "public_workbench/app.py": "public_workbench/app.py",
    "public_workbench/data.py": "public_workbench/data.py",
    "public_workbench/strategies.py": "public_workbench/strategies.py",
    "public_workbench/factors.py": "public_workbench/factors.py",
    "public_workbench/chart.py": "public_workbench/chart.py",
    "public_workbench/sample_data/README.md": "public_workbench/sample_data/README.md",
    "public_workbench/PUBLIC_ARTIFACTS.md": "PUBLIC_ARTIFACTS.md",
    "portfolio_app/release_assets/requirements.txt": "requirements.txt",
    "portfolio_app/release_assets/requirements-dev.txt": "requirements-dev.txt",
    "portfolio_app/release_assets/gitignore": ".gitignore",
    "portfolio_app/release_assets/gitattributes": ".gitattributes",
    "portfolio_app/release_assets/pytest.ini": "pytest.ini",
    "public_workbench/README.md": "README.md",
}


def source_for_target(target: str) -> str:
    return next(source for source, destination in FILES.items() if destination == target)



PUBLIC_PACKAGES = {"public_workbench", "portfolio_app"}
EXTERNAL_PACKAGES = {"numpy", "pandas", "streamlit", "pytest", "pyarrow", "plotly"}
FORBIDDEN_MODULES = {"os", "subprocess", "runpy", "importlib", "pickle", "shelve", "socket", "requests", "urllib", "xtquant"}
FORBIDDEN_CALLS = {"eval", "exec", "__import__", "compile", "load_local_symbol", "list_local_symbols", "read_market_file"}


def scan_sources() -> dict[str, object]:
    """Preflight the fixed list, including nested imports, before creating output."""
    allowed = set(FILES.values())
    if len(allowed) != len(FILES):
        raise ValueError("duplicate public destination")
    python_count = 0
    total_bytes = 0
    for source, target in FILES.items():
        path = ROOT / source
        if Path(target).is_absolute() or ".." in Path(target).parts:
            raise ValueError("invalid public destination")
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("invalid public source")
        content = path.read_bytes()
        total_bytes += len(content)
        if len(content) > 2_000_000:
            raise ValueError("public source exceeds size limit")
        text = content.decode("utf-8")
        if re.search(r"(?:AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----)", text):
            raise ValueError("credential material is not public")
        if not target.endswith(".py"):
            continue
        python_count += 1
        tree = ast.parse(text)
        package = target.split("/")[0]
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.match(r"^(?:[A-Za-z]:[\\/]|/Users/|/home/|\\\\)", node.value):
                    raise ValueError("absolute local path is not public")
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in FORBIDDEN_CALLS:
                raise ValueError("private loader is not public")
            if isinstance(node, ast.Call):
                call = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
                if call in FORBIDDEN_CALLS and (call != "compile" or isinstance(node.func, ast.Name)):
                    raise ValueError("dynamic execution or private loader is not public")
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.ImportFrom) and node.level:
                if node.level != 1:
                    raise ValueError("public imports cannot escape their package")
                names = [package + "." + (node.module or alias.name) for alias in node.names]
            else:
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                root = name.split(".")[0]
                if root in FORBIDDEN_MODULES:
                    raise ValueError("private or external runtime dependency is not public")
                if root in PUBLIC_PACKAGES:
                    module = name.replace(".", "/")
                    if module + ".py" not in allowed and module + "/__init__.py" not in allowed:
                        raise ValueError("public import is outside the allowlist")
                elif root not in EXTERNAL_PACKAGES and root not in sys.stdlib_module_names:
                    raise ValueError("unlisted public dependency")
    if total_bytes > 4_000_000:
        raise ValueError("public package exceeds size limit")
    return {"status": "passed", "files": len(FILES), "python_files": python_count,
            "bytes": total_bytes, "import_graph": "closed", "private_loaders": 0,
            "absolute_local_paths": 0, "credential_findings": 0}


def export(destination: Path) -> dict[str, str]:
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError("choose a new export path")
    if destination == ROOT or destination.is_relative_to(ROOT) or ROOT.is_relative_to(destination):
        raise ValueError("export must be outside the private workspace")
    for source in FILES:
        path = ROOT / source
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"invalid public source: {source}")
    scan = scan_sources()
    destination.mkdir(parents=True)
    hashes = {}
    for source, target in FILES.items():
        target_path = destination / target
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, target_path)
        hashes[target] = hashlib.sha256(target_path.read_bytes()).hexdigest()
    (destination / "PUBLIC_MANIFEST.json").write_text(
        json.dumps({"schema": 2, "files": hashes, "scan": scan}, indent=2) + "\n", encoding="utf-8")
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(f"Exported {len(export(args.destination))} allowlisted files plus manifest.")
