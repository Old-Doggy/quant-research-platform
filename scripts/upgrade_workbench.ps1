param(
    [Parameter(Mandatory)][string]$Current,
    [Parameter(Mandatory)][string]$NewPackage,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$Current = (Resolve-Path -LiteralPath $Current).Path
$NewPackage = (Resolve-Path -LiteralPath $NewPackage).Path
if ($Current -eq $NewPackage -or $Current.StartsWith("$NewPackage\", [StringComparison]::OrdinalIgnoreCase) -or
    $NewPackage.StartsWith("$Current\", [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Use two separate, unpacked package directories.'
}
foreach ($path in $Current,$NewPackage) {
    if (-not (Test-Path -LiteralPath (Join-Path $path 'MANIFEST.sha256') -PathType Leaf) -or
        (Test-Path -LiteralPath (Join-Path $path '.git'))) { throw "Not a release directory: $path" }
}
$versionFrom = [IO.File]::ReadAllText((Join-Path $Current 'VERSION')).Trim()
$versionTo = [IO.File]::ReadAllText((Join-Path $NewPackage 'VERSION')).Trim()
if ([version]$versionTo -lt [version]$versionFrom) { throw 'Use the rollback procedure for older versions.' }
if (Test-Path -LiteralPath (Join-Path $NewPackage 'runtime_io')) { throw 'Unpack the new release into a clean directory.' }
Write-Host "$(if ($DryRun) {'DRY RUN'} else {'UPGRADE'}) $versionFrom -> $versionTo | $Current -> $NewPackage"
if ($DryRun) { exit 0 }
$shell = (Get-Process -Id $PID).Path
& $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'release_check.ps1') -PackageRoot $NewPackage -ManifestOnly
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$backup = Join-Path ([IO.Path]::GetTempPath()) ("workbench-upgrade-{0}.zip" -f [guid]::NewGuid().ToString('N'))
& $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'backup_workbench.ps1') -Root $Current -Destination $backup
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'restore_workbench.ps1') -Archive $backup -Destination $NewPackage
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Write-Host "Start the new package at $NewPackage. Previous installation: $Current. Backup: $backup."
