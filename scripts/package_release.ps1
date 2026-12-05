param(
    [string]$Version = '',
    [switch]$Zip,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $Version) { $Version = [IO.File]::ReadAllText((Join-Path $root 'VERSION')).Trim() }
$python = (Get-Command python).Source
$package = @'
import hashlib
from pathlib import Path
import re
import shutil
import sys
import tempfile
import zipfile

root = Path(sys.argv[1])
version, zip_flag, dry_flag = sys.argv[2:]
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    sys.exit("Version must use X.Y.Z.")

name = f"workbench-{version}"
out = root / "release"
destination, archive = out / name, out / f"{name}.zip"
if not (root / "web/dist/index.html").is_file():
    sys.exit("Build web/dist first: cd web; npm run build")

def files(folder):
    for item in folder.rglob("*"):
        if item.is_file() and not any(part.startswith(".") or part in {
            "__pycache__", "data", "runtime_io", "output", "public_evidence",
            "tmp", "release", "node_modules", "tests", "experiments",
        } for part in item.relative_to(folder).parts):
            if not item.is_symlink() and item.resolve().is_relative_to(folder.resolve()):
                yield item

sources = {
    item.relative_to(root).as_posix(): item
    for folder in ("api", "portfolio_app", "web/dist")
    for item in files(root / folder)
}
sources.update({p.relative_to(root).as_posix(): p for p in (root / "scripts").glob("*.ps1")})
for relative in (
    "\u542f\u52a8\u5de5\u4f5c\u53f0.cmd", "\u505c\u6b62\u5de5\u4f5c\u53f0.cmd",
    "README.md", "RELEASE-NOTES.md", "requirements.txt",
    "requirements-web.txt", "requirements-portfolio.txt",
    "tools/seed_demo.py", "tools/update_market.py", "tools/run_market_update_daily.py",
    "tools/market_maintenance.py", "tools/verify_archive_drift.py",
    "docs/\u4f7f\u7528\u624b\u518c.md", "docs/\u5347\u7ea7\u624b\u518c.md",
):
    sources[relative] = root / relative

if tuple(map(int, version.split("."))) >= (1, 1, 0):
    # Local acceptance records may be available in a private release checkout.
    for relative in (
        "docs/\u9a8c\u6536\u5355_20261201.md",
        "docs/AUDIT_P0-1_\u5904\u7f6e_20261201.md",
        "docs/PIT_REPRICING_REPORT.md", "docs/PLAN_PIT\u590d\u6743\u91cd\u5b9a\u4ef7_20261201.md",
        "docs/visual/assets/step-fe-v3/pit-run-1440.png",
        "docs/visual/assets/step-fe-v3/pit-run-blocked-1440.png",
    ):
        source = root / relative
        if source.is_file():
            sources[relative] = source

if tuple(map(int, version.split("."))) >= (1, 1, 2):
    sources["docs/VISUAL_LANGUAGE.md"] = root / "docs/VISUAL_LANGUAGE.md"

# The API loads a separate Plotly bundle for offline reports.
for filename in ("plotly.min.js", "LICENSE"):
    sources[f"web/report-runtime/{filename}"] = root / "web/node_modules/plotly.js-dist-min" / filename

paths = sorted([*sources, "VERSION", "MANIFEST.sha256"])
if dry_flag == "True":
    print(f"DRY RUN {destination} | {len(paths)} files | zip={zip_flag}")
    print("\n".join(paths))
    missing = [name for name, path in sources.items() if not path.is_file()]
    if missing:
        print("Missing package inputs:", ", ".join(missing))
    sys.exit(0)
for relative, source in sources.items():
    if not source.is_file() or not source.resolve().is_relative_to(root.resolve()):
        sys.exit(f"Missing or redirected package input: {relative}")
if out.is_symlink() or out.resolve().parent != root.resolve():
    sys.exit("Invalid release directory.")
if destination.exists() or (zip_flag == "True" and archive.exists()):
    sys.exit(f"Existing release: move it aside before rebuilding {name}.")
out.mkdir(exist_ok=True)

with tempfile.TemporaryDirectory(prefix=f".{name}-", dir=out) as temp:
    staging = Path(temp) / name
    staging.mkdir()
    for relative, source in sources.items():
        target = staging / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    (staging / "VERSION").write_bytes((version + "\n").encode("ascii"))
    manifest = staging / "MANIFEST.sha256"
    rows = [f"{hashlib.sha256((staging / item).read_bytes()).hexdigest()}  {item}\n"
            for item in paths if item != manifest.name]
    manifest.write_bytes("".join(rows).encode("utf-8"))
    temp_zip = Path(temp) / archive.name
    if zip_flag == "True":
        with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as package_zip:
            for item in paths:
                package_zip.write(staging / item, f"{name}/{item}")
        with zipfile.ZipFile(temp_zip) as package_zip:
            if package_zip.testzip() is not None:
                sys.exit("Zip integrity check failed.")
    staging.rename(destination)
    if temp_zip.exists():
        temp_zip.rename(archive)
        print(f"ZIP {archive} | {archive.stat().st_size} bytes")
print(f"PACKAGE {destination} | files={len(paths)} | manifest={len(rows)} plus manifest itself")
'@
$env:PYTHONIOENCODING = 'utf-8'
$package | & $python -B - $root $Version "$($Zip.IsPresent)" "$($DryRun.IsPresent)"
exit $LASTEXITCODE
