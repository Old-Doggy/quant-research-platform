param(
    [string]$Python = (Get-Command python -ErrorAction Stop).Source,
    [string]$At = '18:00',
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$taskName = 'Quant Market Update'
$runtime = Join-Path $repoRoot 'runtime_io/market_update'
$status = Join-Path $runtime 'schedule-status.json'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$state = [ordered]@{ registered = $false; task_name = $taskName; at = $At; state = 'unregistered' }
if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    }
} else {
    $runner = Join-Path $repoRoot 'tools/run_market_update_daily.py'
    $action = New-ScheduledTaskAction -Execute $Python -Argument ('"{0}"' -f $runner) -WorkingDirectory $repoRoot
    $trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::ParseExact($At, 'HH:mm', [cultureinfo]::InvariantCulture))
    $principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
        -Description 'Daily Tushare refresh (14-day window), local logs retained for 30 days.' -Force | Out-Null
    $registered = Get-ScheduledTask -TaskName $taskName
    $state.registered = $true
    $state.state = [string]$registered.State
}
[IO.Directory]::CreateDirectory($runtime) | Out-Null
$temp = Join-Path $runtime ([guid]::NewGuid().ToString('N') + '.json.tmp')
[IO.File]::WriteAllText($temp, ($state | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
if ([IO.File]::Exists($status)) { [IO.File]::Replace($temp, $status, $null) } else { [IO.File]::Move($temp, $status) }
[pscustomobject]$state
