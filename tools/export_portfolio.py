"""Export a fresh public directory using a fixed per-file allowlist."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "portfolio_app/release_assets/README.md": "README.md",
    "portfolio_app/release_assets/DEPLOYMENT.md": "DEPLOYMENT.md",
    "streamlit_app.py": "streamlit_app.py",
    **{f"portfolio_app/{name}": f"portfolio_app/{name}" for name in (
        "__init__.py", "app.py", "contracts.py", "data.py", "backtest.py", "strategies.py",
        "sample_data/README.md", "sample_data/generate_demo_data.py",
        "sample_data/quant_demo_single_symbol.csv", "sample_data/quant_demo_multi_symbol.csv",
    )},
    "tests/test_public_portfolio.py": "tests/test_public_portfolio.py",
    "portfolio_app/release_assets/requirements.txt": "requirements.txt",
    "portfolio_app/release_assets/requirements-dev.txt": "requirements-dev.txt",
    "portfolio_app/release_assets/gitignore": ".gitignore",
    "portfolio_app/release_assets/gitattributes": ".gitattributes",
    "portfolio_app/release_assets/pytest.ini": "pytest.ini",
    "portfolio_app/release_assets/ci.yml": ".github/workflows/tests.yml",
}


def export(destination: Path) -> dict[str, str]:
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError("Choose a new export path; existing directories are never overwritten.")
    if destination == ROOT or ROOT.is_relative_to(destination) or destination.is_relative_to(ROOT):
        raise ValueError("Export must be outside the private workspace and its ancestors.")
    for relative in FILES:
        source = ROOT / relative
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise ValueError(f"Invalid source: {relative}")
    destination.mkdir(parents=True)
    hashes = {}
    for relative, target in FILES.items():
        path = destination / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, path)
        hashes[target] = hashlib.sha256(path.read_bytes()).hexdigest()
    (destination / "PUBLIC_MANIFEST.json").write_text(json.dumps({"schema": 1, "files": hashes}, indent=2) + "\n", encoding="utf-8")
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    print(f"Exported {len(export(arguments.destination))} allowlisted files plus their checksum manifest.")
