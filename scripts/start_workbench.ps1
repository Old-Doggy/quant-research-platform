param(
    [int]$Port = 8620,
    [ValidateSet('local', 'public')][string]$Mode = 'local',
    [switch]$Build,
    [switch]$NoBrowser,
    [switch]$Stop,
    [switch]$Status,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$package = Test-Path -LiteralPath (Join-Path $root 'MANIFEST.sha256') -PathType Leaf
$runRoot = $env:PORTFOLIO_WEB_STATE_DIR
if (-not $runRoot) { $runRoot = Join-Path $root 'runtime_io/web_runs' }
$runRoot = [IO.Path]::GetFullPath($runRoot)
if ($DryRun) {
    Write-Host "DRY RUN root=$root port=$Port mode=$Mode package=$package runs=$runRoot build=$Build stop=$Stop status=$Status"
    exit 0
}

function Get-Health([int]$Target) {
    try { return Invoke-RestMethod ("http://127.0.0.1:{0}/api/health" -f $Target) -TimeoutSec 2 } catch { return $null }
}

function Get-PortOwner([int]$Target) {
    $conn = Get-NetTCPConnection -State Listen -LocalPort $Target -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($conn) { return $conn.OwningProcess }
    return $null
}

if ($Status) {
    $health = Get-Health $Port
    if ($health) { $health | ConvertTo-Json -Compress; exit 0 }
    Write-Host ("port {0}: no workbench running" -f $Port) -ForegroundColor Yellow
    exit 1
}

if ($Stop) {
    $owner = Get-PortOwner $Port
    if (-not $owner) { Write-Host ("port {0}: nothing listening" -f $Port) -ForegroundColor Yellow; exit 1 }
    $proc = Get-Process -Id $owner -ErrorAction SilentlyContinue
    $health = Get-Health $Port
    $command = Get-CimInstance Win32_Process -Filter "ProcessId = $owner"
    if ($proc -and $proc.ProcessName -match 'python' -and $health -and
        $health.web_state_dir -eq $runRoot -and $command.CommandLine -match 'uvicorn\s+api\.main:app') {
        Stop-Process -Id $owner -Force
        Write-Host ("stopped python pid {0} on port {1}" -f $owner, $Port) -ForegroundColor Green
        exit 0
    }
    Write-Host ("port {0} is held by {1} (pid {2}); not a workbench, left untouched" -f $Port, $proc.ProcessName, $owner) -ForegroundColor Red
    exit 1
}

$health = Get-Health $Port
if ($health -and $health.web_state_dir -eq $runRoot) {
    $url = "http://127.0.0.1:$Port"
    Write-Host ("工作台已在运行：{0}（{1} 条运行，状态目录 {2}）" -f $url, $health.runs, $health.web_state_dir) -ForegroundColor Green
    if (-not $NoBrowser) { Start-Process $url }
    exit 0
}

if (Get-PortOwner $Port) {
    $free = $null
    for ($candidate = $Port + 1; $candidate -le $Port + 20; $candidate++) {
        if (-not (Get-PortOwner $candidate)) { $free = $candidate; break }
    }
    if (-not $free) { throw ("端口 {0} 到 {1} 都被占用。" -f $Port, ($Port + 20)) }
    Write-Host ("端口 {0} 被占用，改用 {1}。" -f $Port, $free) -ForegroundColor Yellow
    $Port = $free
}

$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = 'D:\Anaconda\python.exe' }
if (-not (Test-Path $py)) { throw '请先安装 Python 3.12 或更新版本，并将 python 加入 PATH。' }
$packagePython = Join-Path $root '.venv/Scripts/python.exe'
if ($package -and (Test-Path -LiteralPath $packagePython)) { $py = $packagePython }
if ($package -and -not (Test-Path -LiteralPath $packagePython)) {
    & $py -B -c 'import fastapi, uvicorn, pandas, pyarrow, plotly, python_multipart' 2>$null
    if ($LASTEXITCODE) {
        Write-Host '正在为绿色包准备 Python 环境并安装 requirements-web.txt…' -ForegroundColor Cyan
        & $py -m venv (Join-Path $root '.venv')
        if ($LASTEXITCODE) { throw '创建 Python 环境失败。' }
        $py = $packagePython
        & $py -m pip install -r (Join-Path $root 'requirements-web.txt')
        if ($LASTEXITCODE) { throw '安装依赖失败。请检查网络或按 README 使用已准备的环境。' }
    }
}

$dist = Join-Path $root 'web\dist\index.html'
if ($Build -or -not (Test-Path $dist)) {
    if (-not (Test-Path -LiteralPath (Join-Path $root 'web/package.json'))) {
        throw '绿色包使用预构建的 dist。请重新解压完整包，或在源码仓库运行构建。'
    }
    Write-Host '正在构建前端（npm run build）…' -ForegroundColor Cyan
    Push-Location (Join-Path $root 'web')
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw ("npm run build 失败，退出码 {0}" -f $LASTEXITCODE) }
    } finally { Pop-Location }
} elseif (Test-Path -LiteralPath (Join-Path $root 'web/src')) {
    $newestSrc = Get-ChildItem (Join-Path $root 'web\src') -Recurse -File |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($newestSrc -and $newestSrc.LastWriteTime -gt (Get-Item $dist).LastWriteTime) {
        Write-Host ("提示：web/src 有改动晚于 dist（{0:HH:mm} vs {1:HH:mm}），页面可能是旧版；加 -Build 重构建。" -f $newestSrc.LastWriteTime, (Get-Item $dist).LastWriteTime) -ForegroundColor Yellow
    }
}

$env:PORTFOLIO_WEB_STATE_DIR = $runRoot
if ($package -and -not $env:PORTFOLIO_STATE_DIR) { $env:PORTFOLIO_STATE_DIR = Join-Path $root 'runtime_io/state' }
$prepare = Join-Path $PSScriptRoot 'prepare_data.ps1'
$shell = (Get-Process -Id $PID).Path
$pythonPath = $env:PATH
try {
    $env:PATH = (Split-Path -Parent $py) + [IO.Path]::PathSeparator + $pythonPath
    & $shell -NoProfile -ExecutionPolicy Bypass -File $prepare -Check
    if ($LASTEXITCODE -notin 0,2) { throw '行情覆盖检查失败。' }
} finally { $env:PATH = $pythonPath }
if ($package) {
    $runtime = Join-Path $root 'web/node_modules/plotly.js-dist-min'
    $source = Join-Path $root 'web/report-runtime/plotly.min.js'
    $target = Join-Path $runtime 'plotly.min.js'
    if (-not (Test-Path -LiteralPath $target) -or
        (Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
        [IO.Directory]::CreateDirectory($runtime) | Out-Null
        Copy-Item -LiteralPath $source -Destination $target -Force
    }
    if (-not (Test-Path -LiteralPath (Join-Path $runRoot 'run-full-demo/run.json'))) {
        & $py -B tools/seed_demo.py
        if ($LASTEXITCODE) { throw '生成合成演示失败。' }
    }
}

$url = "http://127.0.0.1:$Port"
if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($target)
        for ($i = 0; $i -lt 120; $i++) {
            try {
                Invoke-RestMethod ("{0}/api/health" -f $target) -TimeoutSec 2 | Out-Null
                $mark = Join-Path $env:TEMP 'quant-workbench'
                New-Item -ItemType Directory -Force -Path $mark | Out-Null
                Set-Content -LiteralPath (Join-Path $mark 'opened.txt') -Value $target -Encoding utf8
                Start-Process $target
                break
            } catch { Start-Sleep -Milliseconds 500 }
        }
    } -ArgumentList $url | Out-Null
}

$env:PORTFOLIO_MODE = $Mode
Write-Host ''
Write-Host ("启动工作台：{0}    模式：{1}" -f $url, $Mode) -ForegroundColor Cyan
Write-Host '  /            总控台'
Write-Host '  /runs/run-full-demo        策略结果'
Write-Host '  /runs/run-portfolio-demo   组合结果'
Write-Host '  /reports/run-full-demo     报告页'
Write-Host '按 Ctrl+C 或关闭本窗口即停止服务。'
Write-Host ''
& $py -B -m uvicorn api.main:app --host 127.0.0.1 --port $Port
exit $LASTEXITCODE
