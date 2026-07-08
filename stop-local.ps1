[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSCommandPath
$PidFile = Join-Path $Root ".codex\local\local-services.json"

if (-not (Test-Path -LiteralPath $PidFile)) {
    Write-Host "No tracked Node-Agent local services were found."
    Write-Host "If you started services manually, close those terminal windows manually."
    exit 0
}

$state = Get-Content -LiteralPath $PidFile -Raw | ConvertFrom-Json

if (-not $state.services) {
    Write-Host "The tracked service file is empty or invalid: $PidFile"
    exit 1
}

foreach ($service in $state.services) {
    $pidValue = [int]$service.pid
    $name = [string]$service.name
    $process = Get-Process -Id $pidValue -ErrorAction SilentlyContinue

    if (-not $process) {
        Write-Host "$name is already stopped. PID $pidValue is not running."
        continue
    }

    Write-Host "Stopping $name from tracked PID $pidValue..."
    & taskkill.exe /PID $pidValue /T /F | Out-Host
}

Remove-Item -LiteralPath $PidFile -Force
Write-Host "Tracked Node-Agent local services stopped."
