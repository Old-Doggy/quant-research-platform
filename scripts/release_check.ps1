param(
    [string]$PackageRoot,
    [string]$RunRoot,
    [switch]$ManifestOnly,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Test-Path -LiteralPath (Join-Path $root 'tests/test_api_runs.py')
if (-not $PackageRoot) {
    if ($source) {
        $version = [IO.File]::ReadAllText((Join-Path $root 'VERSION')).Trim()
        $PackageRoot = Join-Path $root "release/workbench-$version"
    } else { $PackageRoot = $root }
}
if (-not $RunRoot) { $RunRoot = $env:PORTFOLIO_WEB_STATE_DIR }
if (-not $RunRoot) { $RunRoot = Join-Path $root 'runtime_io/web_runs' }
if ($DryRun) {
    Write-Host "DRY RUN manifest=$PackageRoot source-gate=$source manifest-only=$ManifestOnly runs=$RunRoot"
    Write-Host 'Manifest and version -> compile -> source regression when available -> routes -> frozen evidence -> offline report'
    exit 0
}
$python = (Get-Command python).Source
$venvPython = Join-Path $PackageRoot '.venv/Scripts/python.exe'
if (-not $source -and (Test-Path -LiteralPath $venvPython)) { $python = $venvPython }
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$verify = @'
import hashlib
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]).resolve(strict=True)
reference = Path(sys.argv[2])
version = (root / "VERSION").read_text(encoding="ascii").strip()
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    sys.exit("Invalid package version.")
if (reference / "tests/test_api_runs.py").is_file():
    expected = (reference / "VERSION").read_text(encoding="ascii").strip()
    if expected != version or root.name != f"workbench-{version}":
        sys.exit(f"Release directory, repository VERSION and package VERSION disagree: {version}, {expected}.")
notes = (root / "RELEASE-NOTES.md").read_text(encoding="utf-8")
if not re.search(rf"^## v{re.escape(version)}(?:\s|$)", notes, re.M):
    sys.exit("Package version missing from release notes.")
files = {}
for line in (root / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
    match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
    if not match:
        sys.exit("Malformed manifest.")
    digest, name = match.groups()
    path = root / name
    if name in files or path.resolve() != path or not path.is_relative_to(root):
        sys.exit(f"Invalid manifest entry: {name}")
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        sys.exit(f"Hash mismatch: {name}")
    files[name] = digest
required = {"VERSION", "RELEASE-NOTES.md", "web/dist/index.html", "web/report-runtime/plotly.min.js",
            "scripts/start_workbench.ps1", "api/main.py"}
if not required <= files.keys():
    sys.exit("Incomplete package manifest.")
allowed_state = {".venv", "runtime_io", "data", "web/node_modules", "docs/visual/assets"}
def is_state(name):
    return any(name == p or name.startswith(p + "/") for p in allowed_state)
current = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
           and "__pycache__" not in p.parts
           and (p.relative_to(root).as_posix() in files or not is_state(p.relative_to(root).as_posix()))}
if current != files.keys() | {"MANIFEST.sha256"}:
    sys.exit(f"Package inventory differs: {sorted(current - files.keys() - {'MANIFEST.sha256'})[:8]}")
print(f"VERSION {version} | {len(files)} hashes OK")
'@
$verify | & $python -B - $PackageRoot $root
if ($LASTEXITCODE) { Write-Host 'Manifest FAIL'; exit 1 }
if ($ManifestOnly) { exit 0 }

$env:npm_config_offline = 'true'
if ($source) {
    $pwsh = (Get-Command pwsh -ErrorAction Stop).Source
    $gate = @'
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root, shell = sys.argv[1:]
root = Path(root)
assets = (root / "docs/visual/assets").resolve(strict=True)
def inventory(base):
    return {p.relative_to(base): hashlib.sha256(p.read_bytes()).digest()
            for folder in base.glob("step-*") if folder.is_dir()
            for p in folder.rglob("*") if p.is_file()}
before = inventory(assets)
with tempfile.TemporaryDirectory(prefix="workbench-r1-evidence-") as tmp:
    backup = Path(tmp)
    for name in before:
        if not (assets / name).resolve().is_relative_to(assets):
            raise ValueError(f"Redirected screenshot: {name}")
        target = backup / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(assets / name, target)
    assert inventory(backup) == before
    try:
        result = subprocess.run([shell, "-NoProfile", "-File", str(root / "scripts/run_checks.ps1")],
                                cwd=root)
    finally:
        after = inventory(assets)
        for name in before.keys() | after.keys():
            target = (assets / name).resolve()
            if not target.is_relative_to(assets):
                raise ValueError(f"Redirected screenshot: {name}")
            if name not in before:
                target.unlink()
            elif before[name] != after.get(name):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup / name, target)
        assert inventory(assets) == before
        print(f"Historical screenshots restored: {len(before)}, hash differences 0.")
sys.exit(result.returncode)
'@
    $gate | & $python -B - $root $pwsh
    if ($LASTEXITCODE) { Write-Host 'Source regression FAIL'; exit 1 }
} else { Write-Host 'Source regression N/A (source tests excluded)' }

$smoke = @'
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from time import monotonic, sleep
from urllib.request import urlopen

package, source_runs, require_real = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] == "True"
results = OrderedDict([("Version and manifest", "PASS"), ("Compile", "FAIL"),
                       ("Source regression", "PASS" if require_real else "N/A")])
cn_program_files = Path(r"C:\Program Files")
browsers = [cn_program_files / "Google/Chrome/Application/chrome.exe",
            Path(r"C:\Program Files (x86)/Microsoft/Edge/Application/msedge.exe")]
browser = next((path for path in browsers if path.is_file()), None)
original = ["run-real-portfolio-30", "run-factor-strategy", "run-real-portfolio"]

def fetch(port, route):
    with urlopen(f"http://127.0.0.1:{port}{route}", timeout=15) as response:
        return response.read()

with tempfile.TemporaryDirectory(prefix="workbench-r1-smoke-") as temp:
    work = Path(temp)
    app = work / "package"
    for folder in ("api", "portfolio_app", "web/dist", "tools"):
        shutil.copytree(package / folder, app / folder, ignore=shutil.ignore_patterns("__pycache__"))
    plotly = app / "web/node_modules/plotly.js-dist-min"
    plotly.mkdir(parents=True)
    shutil.copy2(package / "web/report-runtime/plotly.min.js", plotly / "plotly.min.js")
    subprocess.run([sys.executable, "-m", "compileall", "-q", "api", "portfolio_app"], cwd=app, check=True)
    results["Compile"] = "PASS"

    runs = work / "runs"
    runs.mkdir()
    if source_runs.is_dir():
        for path in source_runs.glob("run-*"):
            if path.is_dir():
                shutil.copytree(path, runs / path.name)
    import os
    env = {**os.environ, "PORTFOLIO_WEB_STATE_DIR": str(runs), "PORTFOLIO_MODE": "local",
           "PORTFOLIO_STATE_DIR": str(work / "state"), "PORTFOLIO_LOCAL_DATA_DIR": str(work / "market"),
           "PORTFOLIO_MARKET_UPDATE_DIR": str(work / "updates"), "PORTFOLIO_DATA_IMPORT_DIR": str(work / "imports"),
           "PORTFOLIO_WATCHLIST_PATH": str(work / "watch.json"), "TUSHARE_TOKEN": "",
           "TUSHARE_TOKEN_FILE": str(work / "no-token")}
    subprocess.run([sys.executable, "-B", "tools/seed_demo.py"], cwd=app, env=env, check=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (work / "api.log").open("w", encoding="utf-8") as log:
        api = subprocess.Popen([sys.executable, "-B", "-m", "uvicorn", "api.main:app",
                                "--host", "127.0.0.1", "--port", str(port)], cwd=app, env=env,
                               stdout=log, stderr=subprocess.STDOUT)
    failure = None
    try:
        deadline = monotonic() + 30
        while monotonic() < deadline:
            if api.poll() is not None:
                raise RuntimeError("Smoke server exited.")
            try:
                health = json.loads(fetch(port, "/api/health"))
                break
            except OSError:
                sleep(.2)
        else:
            raise RuntimeError("Smoke server did not start.")
        results["8 workspace routes"] = "FAIL"
        for path in ("/overview", "/watch", "/factors", "/strategy", "/portfolio", "/data", "/experiments", "/showcase"):
            fetch(port, path)
            print(f"200 {path}")
        results["8 workspace routes"] = "PASS"
        results["Run and report routes"] = "FAIL"
        for path in ("/", "/runs/run-full-demo", "/runs/run-portfolio-demo", "/reports/run-full-demo",
                     "/api/runs/run-full-demo/view", "/api/runs/run-portfolio-demo/view", "/api/showcase"):
            fetch(port, path)
            print(f"200 {path}")
        print(f"200 /api/health | runs={health['runs']} | API protocol={health['version']}")
        if (runs / "run-real-factor-30").exists() or require_real:
            fetch(port, "/runs/run-real-factor-30")
            fetch(port, "/api/runs/run-real-factor-30/view")
            print("200 /runs/run-real-factor-30 and /view")
        results["Run and report routes"] = "PASS"
        for name in original:
            label = f"Frozen badge {name}"
            results[label] = "FAIL"
            if not (runs / name).exists() and not require_real:
                results[label] = "N/A (archive excluded)"
                continue
            view = json.loads(fetch(port, f"/api/runs/{name}/view"))
            report = fetch(port, f"/api/runs/{name}/report.html").decode()
            if not any(b["kind"] == "factor-availability" for b in view["badges"]) or "\u4e0d\u53ef\u5f15\u7528" not in report:
                raise RuntimeError(f"Frozen warning missing: {name}")
            results[label] = "PASS"
        results["Offline report"] = "FAIL"
        if not browser:
            raise RuntimeError("Chrome or Edge is needed to verify the downloaded report.")
        report = work / "report.html"
        report.write_bytes(fetch(port, "/api/runs/run-full-demo/report.html"))
        rendered = subprocess.run([str(browser), "--headless=new", "--disable-gpu", "--no-first-run",
                                   "--disable-background-networking", f"--user-data-dir={work / 'browser'}",
                                   "--dump-dom", report.as_uri()], capture_output=True, timeout=40, check=True)
        count = len(re.findall(rb'class="[^"]*\bjs-plotly-plot\b[^"]*"', rendered.stdout))
        if not count:
            raise RuntimeError("No rendered Plotly containers in the local report.")
        results["Offline report"] = "PASS"
        print(f"file:// rendered charts={count}")
    except Exception as error:
        failure = error
    finally:
        api.terminate()
        api.wait(timeout=10)
    if failure:
        print(f"FAIL {failure}")
        print((work / "api.log").read_text(encoding="utf-8", errors="replace")[-4000:])
    print("Check | Status")
    for step, status in results.items():
        print(f"{step} | {status}")
    sys.exit(1 if failure else 0)
'@
$smoke | & $python -B - $PackageRoot $RunRoot "$source"
exit $LASTEXITCODE
