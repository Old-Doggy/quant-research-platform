param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    [string]$Destination,
    [switch]$IncludeScreenshots,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
if (-not $Destination) {
    $Destination = Join-Path ([IO.Path]::GetTempPath()) ("workbench-backup-{0}.zip" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
}
$python = (Get-Command python).Source
$source = @'
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import zipfile

root, destination = (Path(p).resolve() for p in sys.argv[1:3])
include, dry = (value == "True" for value in sys.argv[3:])
if destination.suffix.lower() != ".zip" or destination.is_relative_to(root):
    sys.exit("Choose a ZIP destination outside the source installation.")
runs = root / "runtime_io/web_runs"
files = {}
for folder in [runs, *((root / "docs/visual/assets",) if include else ())]:
    if folder.resolve() != folder:
        sys.exit(f"Redirected backup source: {folder}")
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            if path.resolve() != path:
                sys.exit(f"Redirected backup file: {path}")
            files[path.relative_to(root).as_posix()] = path
version = (root / "VERSION").read_text(encoding="ascii").strip()
files["VERSION"] = root / "VERSION"
original = root / "MANIFEST.sha256"
if original.is_file():
    files["package-MANIFEST.sha256"] = original
if dry:
    print(f"DRY RUN backup {root} -> {destination} | version={version}, files={len(files)}")
    sys.exit(0)
if not runs.is_dir():
    sys.exit("No runtime_io/web_runs directory to back up.")
created = False
try:
    with destination.open("xb") as stream:
        created = True
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            rows = []
            size = 0
            for name, path in sorted(files.items()):
                raw = path.read_bytes()
                archive.writestr(name, raw)
                rows.append(f"{hashlib.sha256(raw).hexdigest()}  {name}\n")
                size += len(raw)
            contents = json.dumps(dict(version=version, files=len(files), bytes=size,
                                        created_at=datetime.now(timezone.utc).isoformat())).encode()
            archive.writestr("contents.json", contents)
            rows.append(f"{hashlib.sha256(contents).hexdigest()}  contents.json\n")
            archive.writestr("MANIFEST.sha256", "".join(rows).encode())
    with zipfile.ZipFile(destination) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP CRC verification failed.")
except BaseException:
    if created:
        destination.unlink()
    raise
print(f"BACKUP {destination} | version={version} | files={len(files)} | source bytes={size}")
'@
$env:PYTHONIOENCODING = 'utf-8'
$source | & $python -B - $Root $Destination "$($IncludeScreenshots.IsPresent)" "$($DryRun.IsPresent)"
exit $LASTEXITCODE
