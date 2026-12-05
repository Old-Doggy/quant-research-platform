param(
    [switch]$Check,
    [switch]$Seed,
    [switch]$DryRun,
    [string]$DataRoot,
    [ValidateRange(1,10000)][int]$MinimumSymbols = 30
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $DataRoot) { $DataRoot = $env:PORTFOLIO_LOCAL_DATA_DIR }
if (-not $DataRoot) { $DataRoot = Join-Path $root 'data' }
$DataRoot = [IO.Path]::GetFullPath($DataRoot)
$runRoot = $env:PORTFOLIO_WEB_STATE_DIR
if (-not $runRoot) { $runRoot = Join-Path $root 'runtime_io/web_runs' }
if ($DryRun) {
    Write-Host "DRY RUN data=$DataRoot minimum=$MinimumSymbols seed=$($Seed.IsPresent) runs=$runRoot"
    exit 0
}
$python = (Get-Command python).Source
$env:PYTHONIOENCODING = 'utf-8'
Push-Location $root
try {
    $probe = @'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re, sys
from portfolio_app.market_update.parquet_dates import parquet_latest_date

root = Path(sys.argv[1])
minimum = int(sys.argv[2])
ready = True
def latest(path):
    try:
        return parquet_latest_date(path)
    except (OSError, ValueError, IndexError, KeyError):
        return None

for name in ("daily_qfq_merged", "daily_raw_merged"):
    folder = root / name
    candidates = [p for p in folder.glob("*.parquet")
                  if re.fullmatch(r"\d{6}\.(SZ|SH|BJ)", p.stem)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        days = [day for day in pool.map(latest, candidates) if day]
    ready &= len(days) >= minimum
    print(f"{name}: symbols={len(days)}, latest={max(days, default='-')}, unreadable_or_empty={len(candidates)-len(days)}, minimum={minimum}")
sys.exit(0 if ready else 2)
'@
    $probe | & $python -B - $DataRoot $MinimumSymbols
    $coverage = $LASTEXITCODE
    if ($coverage -notin 0,2) { exit $coverage }
    if ($coverage -eq 2) {
        Write-Host "行情目录缺失或低于阈值。合成演示仍可启动。" -ForegroundColor Yellow
        Write-Host '设置 PORTFOLIO_LOCAL_DATA_DIR 指向已有 raw/qfq 的目录。' -ForegroundColor Yellow
        Write-Host '需要取数时，先在独立行情目录运行 python tools/update_market.py --help，指定来源、标的和日期后再更新。' -ForegroundColor Yellow
    }
    if ($Seed) {
        $previous = $env:PORTFOLIO_WEB_STATE_DIR
        try {
            $env:PORTFOLIO_WEB_STATE_DIR = $runRoot
            & $python -B tools/seed_demo.py
            if ($LASTEXITCODE) { exit $LASTEXITCODE }
        } finally { $env:PORTFOLIO_WEB_STATE_DIR = $previous }
    }
    exit $coverage
} finally { Pop-Location }
