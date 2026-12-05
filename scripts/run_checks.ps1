param([switch]$Fixture)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$work = Join-Path ([IO.Path]::GetTempPath()) ('quant-checks-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($work) | Out-Null
$steps = [ordered]@{}
$python = (Get-Command python).Source
$api = $null
$vite = $null
$startOptions = if ($IsWindows -or $PSVersionTable.PSEdition -eq 'Desktop') { @{WindowStyle = 'Hidden'} } else { @{} }

function Read-ServerLog($path) {
    $stream = [IO.File]::Open($path, 'Open', 'Read', 'ReadWrite')
    try {
        $reader = [IO.StreamReader]::new($stream)
        try { $reader.ReadToEnd() } finally { $reader.Dispose() }
    } finally { $stream.Dispose() }
}

function Check($name, [scriptblock]$command) {
    Write-Host "`n[$name]"
    try {
        $global:LASTEXITCODE = 0
        & $command
        $steps[$name] = $LASTEXITCODE
    } catch {
        Write-Host $_
        $steps[$name] = 1
    }
    Write-Host "[$name] exit $($steps[$name])"
}

function Test-VitePortListening {
    $listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    return [bool]($listeners | Where-Object Port -eq 5173 | Select-Object -First 1)
}

function Get-VitePortOwners {
    if ($IsWindows -or $PSVersionTable.PSEdition -eq 'Desktop') {
        Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique
    } elseif (Get-Command ss -ErrorAction SilentlyContinue) {
        $listeners = & ss -H -ltnp 'sport = :5173'
        [regex]::Matches(($listeners -join "`n"), 'pid=(\d+)') |
            ForEach-Object { [int]$_.Groups[1].Value } | Sort-Object -Unique
    }
}

function Clear-VitePort {
    $wait = [Diagnostics.Stopwatch]::StartNew()
    if (-not (Test-VitePortListening)) {
        Write-Host '[Port preflight] 5173 initially free; wait 0.0s.'
        return
    }

    $owners = @(Get-VitePortOwners)
    Write-Host "[Port preflight] 5173 initial PID(s): $($owners -join ', '); waiting 2s."
    Start-Sleep -Seconds 2
    if (Test-VitePortListening) {
        $remaining = @(Get-VitePortOwners)
        if (!$remaining.Count) { throw 'Port 5173 is occupied and its listener PID cannot be identified.' }
        foreach ($owner in $remaining) {
            $process = Get-Process -Id $owner -ErrorAction SilentlyContinue
            if (!$process) { continue }
            if ($owner -notin $owners -or $process.ProcessName -notin @('node', 'npm')) {
                throw "Port 5173 is occupied by PID $owner ($($process.ProcessName)). Release it and retry."
            }
            if ($owner -in @(Get-VitePortOwners) -and !$process.HasExited) {
                Stop-Process -InputObject $process -Force
                Write-Host "[Port preflight] Stopped 5173 listener PID $owner ($($process.ProcessName))."
            }
        }
    }

    while (Test-VitePortListening) {
        if ($wait.Elapsed.TotalSeconds -ge 20) { throw 'Port 5173 did not become free within 20s.' }
        Start-Sleep -Milliseconds 200
    }
    Write-Host ("[Port preflight] 5173 released; initial PID(s): {0}; wait {1:F1}s." -f ($owners -join ', '), $wait.Elapsed.TotalSeconds)
}

$settings = @{
    PORTFOLIO_MODE = 'local'
    PORTFOLIO_STATE_DIR = Join-Path $work 'state'
    PORTFOLIO_DATA_IMPORT_DIR = Join-Path $work 'uploads'
    PORTFOLIO_MARKET_UPDATE_DIR = Join-Path $work 'market-update'
    PORTFOLIO_WATCHLIST_PATH = Join-Path $work 'watchlist.json'
    PORTFOLIO_WEB_STATE_DIR = Join-Path $work 'runs'
    TUSHARE_TOKEN = ''
    TUSHARE_TOKEN_FILE = Join-Path $work 'no-token'
    WEB_LOCAL_SCREENSHOTS = '0'
    WEB_RELEASE_REAL = $(if ($Fixture) { '0' } else { '1' })
}
if ($Fixture) {
    $settings.PORTFOLIO_LOCAL_DATA_DIR = Join-Path $work 'empty-market'
    $settings.PORTFOLIO_EVIDENCE_ROOT = Join-Path $root 'tests/fixtures/evidence_root'
}
$previous = @{}
foreach ($entry in $settings.GetEnumerator()) {
    $previous[$entry.Key] = [Environment]::GetEnvironmentVariable($entry.Key, 'Process')
    [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
}
foreach ($name in @('WEB_API_ORIGIN', 'WEB_RELEASE_URL')) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

Push-Location $root
try {
    Check 'compileall' { & $python -m compileall -q portfolio_app api tools }
    $targets = @(
        'market_update', 'market_update_api', 'market_maintenance', 'data_api', 'data_import_api', 'watch_api',
        'factor_view', 'factor_orchestration_api', 'portfolio_view', 'experiments', 'threads',
        'report_html', 'api_view', 'api_runs', 'run_store', 'showcase_api', 'public_evidence'
    ) | ForEach-Object { "tests/test_$_.py" }
    Check 'target pytest' {
        & $python -m pytest @targets -o 'addopts=' -q -p no:cacheprovider --basetemp (Join-Path $work 'pytest')
    }
    Push-Location (Join-Path $root 'web')
    try { Check 'web build' { npm run build } } finally { Pop-Location }
    Check 'browser API' {
        if (-not $Fixture) {
            $source = if ($previous.PORTFOLIO_WEB_STATE_DIR) {
                $previous.PORTFOLIO_WEB_STATE_DIR
            } else { Join-Path $root 'runtime_io/web_runs' }
            [IO.Directory]::CreateDirectory($env:PORTFOLIO_WEB_STATE_DIR) | Out-Null
            foreach ($run in Get-ChildItem -LiteralPath $source -Directory -Filter 'run-*') {
                Copy-Item -LiteralPath $run.FullName -Destination $env:PORTFOLIO_WEB_STATE_DIR -Recurse
            }
            $audit = if ($previous.PORTFOLIO_MARKET_UPDATE_DIR) {
                Join-Path $previous.PORTFOLIO_MARKET_UPDATE_DIR 'audit'
            } else { Join-Path $root 'runtime_io/market_update/audit' }
            [IO.Directory]::CreateDirectory($env:PORTFOLIO_MARKET_UPDATE_DIR) | Out-Null
            if (Test-Path -LiteralPath $audit) {
                Copy-Item -LiteralPath $audit -Destination $env:PORTFOLIO_MARKET_UPDATE_DIR -Recurse
            }
            $updater = Split-Path -Parent $audit
            $sourceJobs = @('45e01f130aa644eba78d054d21d44ed1', 'f4299b8b4878463da09ff243387bdbb6')
            foreach ($job in $sourceJobs) {
                $manifest = Join-Path $updater "runs/$job.json"
                $backup = Join-Path $updater "backup/$job/qfq"
                $factor = Join-Path $env:PORTFOLIO_WEB_STATE_DIR 'run-real-factor-30/run.json'
                if (!(Test-Path -LiteralPath $manifest) -or !(Test-Path -LiteralPath $backup) -or !(Test-Path -LiteralPath $factor)) { continue }
                $record = [IO.File]::ReadAllText($factor) | ConvertFrom-Json
                $destination = Join-Path $env:PORTFOLIO_MARKET_UPDATE_DIR "backup/$job/qfq"
                $manifests = Join-Path $env:PORTFOLIO_MARKET_UPDATE_DIR 'runs'
                [IO.Directory]::CreateDirectory($destination) | Out-Null
                [IO.Directory]::CreateDirectory($manifests) | Out-Null
                Copy-Item -LiteralPath $manifest -Destination $manifests
                foreach ($symbol in $record.context.symbols) {
                    $file = Join-Path $backup "$symbol.parquet"
                    if (Test-Path -LiteralPath $file) { Copy-Item -LiteralPath $file -Destination $destination }
                }
            }
        }
        & $python tools/seed_demo.py
        if ($LASTEXITCODE -ne 0) { throw "Demo seed exited $LASTEXITCODE" }
        $log = Join-Path $work 'api.err'
        $apiArguments = @('-m','uvicorn','--host','127.0.0.1','--port','0')
        if ($Fixture) {
            $apiArguments += @('tests.evidence_fixture:create_fixture_app','--factory')
        } else {
            $apiArguments += 'api.main:app'
        }
        $script:api = Start-Process @startOptions -FilePath $python -WorkingDirectory $root `
            -ArgumentList $apiArguments `
            -RedirectStandardError $log -RedirectStandardOutput (Join-Path $work 'api.log') -PassThru
        $deadline = [datetime]::UtcNow.AddSeconds(30)
        do {
            $match = [regex]::Match((Read-ServerLog $log), 'Uvicorn running on (http://127\.0\.0\.1:\d+)')
            if ($match.Success) { break }
            if ($script:api.HasExited) { throw (Read-ServerLog $log) }
            Start-Sleep -Milliseconds 150
        } while ([datetime]::UtcNow -lt $deadline)
        if (-not $match.Success) { throw "API startup timed out. See $log" }
        $env:WEB_API_ORIGIN = $match.Groups[1].Value
        $env:WEB_RELEASE_URL = $env:WEB_API_ORIGIN
        $null = Invoke-RestMethod "$env:WEB_API_ORIGIN/api/health" -TimeoutSec 5
        if (-not $Fixture) {
            $null = Invoke-RestMethod "$env:WEB_API_ORIGIN/api/datasets/local-daily?version=qfq" -TimeoutSec 60
        }
    }
    Check 'Playwright' {
        if ($steps['browser API'] -ne 0) { throw 'Browser API startup failed' }
        Clear-VitePort
        Push-Location (Join-Path $root 'web')
        try {
            $viteOut = Join-Path $work 'vite.log'
            $viteErr = Join-Path $work 'vite.err'
            $script:vite = Start-Process @startOptions -FilePath (Get-Command node).Source -WorkingDirectory (Get-Location).Path `
                -ArgumentList 'node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort' `
                -RedirectStandardOutput $viteOut -RedirectStandardError $viteErr -PassThru
            $deadline = [datetime]::UtcNow.AddSeconds(120)
            $ready = $false
            do {
                if ($vite.HasExited) { throw "Vite PID $($vite.Id) exited during startup with code $($vite.ExitCode)." }
                try {
                    $health = Invoke-RestMethod 'http://127.0.0.1:5173/api/health' -TimeoutSec 2
                    $ready = $health.web_state_dir -eq $env:PORTFOLIO_WEB_STATE_DIR
                } catch { $ready = $false }
                if (!$ready) { Start-Sleep -Milliseconds 200 }
            } until ($ready -or [datetime]::UtcNow -ge $deadline)
            if (!$ready) { throw 'Vite did not proxy the gate API on port 5173 within 120s.' }
            Write-Host "[WebServer] Vite ready on 5173; PID $($vite.Id); gate API verified."
            if ($Fixture) {
                npx playwright test e2e/shell.spec.ts e2e/release.spec.ts e2e/watch.spec.ts e2e/showcase.spec.ts e2e/strategy-result.spec.ts e2e/portfolio-result.spec.ts e2e/report-html.spec.ts e2e/data-import.spec.ts e2e/data.spec.ts
            } else { npx playwright test }
            if ($vite.HasExited) { throw "Vite PID $($vite.Id) exited during Playwright with code $($vite.ExitCode)." }
        } finally {
            foreach ($file in @($viteOut, $viteErr)) {
                if (Test-Path -LiteralPath $file) {
                    (Read-ServerLog $file) -split '\r?\n' | Where-Object { $_ } |
                        ForEach-Object { Write-Host "[WebServer] $_" }
                }
            }
            Pop-Location
        }
    }
} finally {
    if ($vite -and -not $vite.HasExited) {
        try {
            Stop-Process -InputObject $vite
            if (-not $vite.WaitForExit(5000)) { throw "Vite PID $($vite.Id) did not stop within 5s." }
        } catch {
            if (!$vite.HasExited) {
                Write-Host "[WebServer] Cleanup failed: $_"
                $steps['Playwright'] = 1
            }
        }
    }
    if ($api -and -not $api.HasExited) { Stop-Process -Id $api.Id }
    foreach ($entry in $previous.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
    Pop-Location
}
$steps.GetEnumerator() | Format-Table Name, Value
Write-Host "Checks and server logs: $work"
exit [int](@($steps.Values | Where-Object { $_ -ne 0 }).Count -gt 0)
