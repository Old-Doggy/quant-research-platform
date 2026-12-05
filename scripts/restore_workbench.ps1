param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][string]$Destination,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$python = (Get-Command python).Source
$source = @'
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import uuid
import zipfile

archive = Path(sys.argv[1]).resolve(strict=True)
target = Path(sys.argv[2]).resolve(strict=True)
dry = sys.argv[3] == "True"
protected = ("data", "output", "public_evidence", ".local_state", "tmp")
if any(part.lower() in protected for part in target.parts):
    sys.exit("Restore destination is in a protected directory.")
if not (target / "VERSION").is_file():
    sys.exit("Restore destination must contain an unpacked workbench.")
source_repo = Path(sys.argv[4]).resolve()
if (target / ".git").exists() or ((source_repo / ".git").exists() and target == source_repo):
    sys.exit("Restore into an installed package, outside the source checkout.")
def allowed(name):
    return name in {"VERSION", "contents.json", "package-MANIFEST.sha256"} or (
        name.startswith(("runtime_io/web_runs/", "docs/visual/assets/"))
    )
def safe(name):
    p = PurePosixPath(name)
    return (p.as_posix() == name and not p.is_absolute()
            and all(part not in ("..", ".") and not re.search(r'[\\:<>|?*"]|[ .]$', part)
                    for part in p.parts))

with zipfile.ZipFile(archive) as bundle:
    names = bundle.namelist()
    if len(names) != len(set(n.casefold() for n in names)):
        sys.exit("Duplicate backup entries.")
    manifest = {}
    for line in bundle.read("MANIFEST.sha256").decode("utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            sys.exit("Malformed backup manifest.")
        digest, name = match.groups()
        if name in manifest or not allowed(name) or not safe(name):
            sys.exit(f"Invalid backup entry: {name}")
        manifest[name] = digest
    if set(names) != manifest.keys() | {"MANIFEST.sha256"}:
        sys.exit("Backup inventory differs from its manifest.")
    for name, digest in manifest.items():
        if hashlib.sha256(bundle.read(name)).hexdigest() != digest:
            sys.exit(f"Backup hash mismatch: {name}")
    metadata = json.loads(bundle.read("contents.json"))
    files = [n for n in manifest if n != "contents.json"]
    saved = bundle.read("VERSION").decode("ascii").strip()
    if metadata != {**metadata, "files": len(files),
                    "bytes": sum(bundle.getinfo(n).file_size for n in files), "version": saved}:
        sys.exit("Backup metadata mismatch.")
    current = (target / "VERSION").read_text(encoding="ascii").strip()
    roots = [name for name in ("runtime_io/web_runs", "docs/visual/assets")
             if any(n.startswith(name + "/") for n in manifest)]
    if "runtime_io/web_runs" not in roots:
        sys.exit("Backup has no run archives to restore.")
    print(f"{'DRY RUN' if dry else 'VERIFIED'} restore {saved} -> {current} | {len(manifest)} hashes | {', '.join(roots)}")
    if dry:
        sys.exit(0)
    for relative in roots:
        path = target / relative
        if path.resolve() != path:
            sys.exit(f"Redirected restore destination: {path}")
    rollback = target.parent / (target.name + "-pre-restore-" + uuid.uuid4().hex[:12])
    rollback.mkdir()
    moved = []
    installed = []
    with tempfile.TemporaryDirectory(prefix=".workbench-restore-", dir=target.parent) as temp:
        stage = Path(temp)
        for name in manifest:
            if any(name.startswith(relative + "/") for relative in roots):
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(bundle.read(name))
        try:
            for relative in roots:
                path = target / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists():
                    previous = rollback / relative
                    previous.parent.mkdir(parents=True, exist_ok=True)
                    path.rename(previous)
                    moved.append((previous, path))
                (stage / relative).rename(path)
                installed.append((path, stage / relative))
        except BaseException:
            for path, previous in reversed(installed):
                path.rename(previous)
            for previous, path in reversed(moved):
                previous.rename(path)
            raise
print(f"RESTORE {target} | original paths retained in {rollback}")
'@
$env:PYTHONIOENCODING = 'utf-8'
$source | & $python -B - $Archive $Destination "$($DryRun.IsPresent)" (Split-Path -Parent $PSScriptRoot)
exit $LASTEXITCODE
