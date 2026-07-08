[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSCommandPath
$StateDir = Join-Path $Root ".codex\local"
$PidFile = Join-Path $StateDir "local-services.json"

function Write-Step {
    param([string]$Message)
    Write-Host "[node-agent] $Message"
}

function Test-PortBusy {
    param([int]$Port)
    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    return $listeners.Count -gt 0
}

function Wait-Health {
    param(
        [string]$Name,
        [string]$Url,
        [int]$TimeoutSeconds = 60
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $lastError = $null

    while ((Get-Date) -lt $deadline) {
        try {
            Invoke-RestMethod -Uri $Url -TimeoutSec 3 | Out-Null
            Write-Step "$Name health check passed: $Url"
            return
        }
        catch {
            $lastError = $_.Exception.Message
            Start-Sleep -Seconds 1
        }
    }

    throw "$Name did not become healthy at $Url within $TimeoutSeconds seconds. Last error: $lastError"
}

function Wait-Port {
    param(
        [string]$Name,
        [int]$Port,
        [int]$TimeoutSeconds = 60
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-PortBusy -Port $Port) {
            Write-Step "$Name is listening on port $Port"
            return
        }
        Start-Sleep -Seconds 1
    }

    throw "$Name did not start listening on port $Port within $TimeoutSeconds seconds."
}

function Assert-PathExists {
    param(
        [string]$Path,
        [string]$Description
    )

    if (-not (Test-Path -LiteralPath $Path)) {
        throw "$Description was not found at: $Path"
    }
}

function Escape-SingleQuoted {
    param([string]$Value)
    return $Value.Replace("'", "''")
}

function Start-ServiceWindow {
    param(
        [string]$Name,
        [string]$Title,
        [string]$WorkingDirectory,
        [string]$Executable,
        [string[]]$Arguments
    )

    $escapedTitle = Escape-SingleQuoted $Title
    $escapedWorkingDirectory = Escape-SingleQuoted $WorkingDirectory
    $escapedExecutable = Escape-SingleQuoted $Executable
    $escapedArguments = ($Arguments | ForEach-Object { "'" + (Escape-SingleQuoted $_) + "'" }) -join " "

    $command = @"
`$Host.UI.RawUI.WindowTitle = '$escapedTitle'
Set-Location -LiteralPath '$escapedWorkingDirectory'
Write-Host 'Starting $Name...'
& '$escapedExecutable' $escapedArguments
Write-Host ''
Write-Host '$Name exited. Press Enter to close this window.'
[void][System.Console]::ReadLine()
"@

    $process = Start-Process -FilePath "powershell.exe" -ArgumentList @(
        "-NoExit",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        $command
    ) -PassThru

    Write-Step "Started $Name window with PID $($process.Id)"
    return [ordered]@{
        name = $Name
        title = $Title
        pid = $process.Id
        startedAt = (Get-Date).ToString("o")
    }
}

New-Item -ItemType Directory -Force -Path $StateDir | Out-Null

$ports = @(
    @{ name = "Embeddings"; port = 8001 },
    @{ name = "Backend"; port = 8000 },
    @{ name = "Frontend"; port = 3000 }
)

foreach ($entry in $ports) {
    if (Test-PortBusy -Port $entry.port) {
        Write-Host ""
        Write-Host "Port $($entry.port) is already busy. $($entry.name) cannot be started safely."
        Write-Host "Close the process using that port, or choose a different port in the app configuration."
        Write-Host "This script will not kill unrelated processes automatically."
        exit 1
    }
}

$embeddingsPython = Join-Path $Root "embeddings\.venv\Scripts\python.exe"
$backendPython = Join-Path $Root "backend\.venv\Scripts\python.exe"
$frontendDir = Join-Path $Root "frontend"
$npm = (Get-Command "npm.cmd" -ErrorAction SilentlyContinue)
if (-not $npm) {
    $npm = (Get-Command "npm" -ErrorAction SilentlyContinue)
}

Assert-PathExists -Path $embeddingsPython -Description "Embeddings virtualenv Python"
Assert-PathExists -Path $backendPython -Description "Backend virtualenv Python"
Assert-PathExists -Path (Join-Path $frontendDir "package.json") -Description "Frontend package.json"
if (-not $npm) {
    throw "npm was not found on PATH. Install Node.js/npm, then retry."
}

$started = @()

try {
    $started += Start-ServiceWindow `
        -Name "Embeddings" `
        -Title "Node-Agent Embeddings" `
        -WorkingDirectory (Join-Path $Root "embeddings") `
        -Executable $embeddingsPython `
        -Arguments @("-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8001")

    Wait-Health -Name "Embeddings" -Url "http://127.0.0.1:8001/health"

    $started += Start-ServiceWindow `
        -Name "Backend" `
        -Title "Node-Agent Backend" `
        -WorkingDirectory (Join-Path $Root "backend") `
        -Executable $backendPython `
        -Arguments @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")

    Wait-Health -Name "Backend" -Url "http://127.0.0.1:8000/health"

    $started += Start-ServiceWindow `
        -Name "Frontend" `
        -Title "Node-Agent Frontend" `
        -WorkingDirectory $frontendDir `
        -Executable $npm.Source `
        -Arguments @("run", "dev")

    Wait-Port -Name "Frontend" -Port 3000

    $state = [ordered]@{
        root = $Root
        createdAt = (Get-Date).ToString("o")
        services = $started
    }
    $state | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $PidFile -Encoding UTF8

    Write-Host ""
    Write-Host "Node-Agent local services are running."
    Write-Host "Embeddings: http://127.0.0.1:8001"
    Write-Host "Backend:    http://127.0.0.1:8000"
    Write-Host "Frontend:   http://localhost:3000"
    Write-Host ""
    Write-Host "Close the three service windows or run .\stop-local.ps1 from this folder to stop them."
}
catch {
    Write-Host ""
    Write-Host "Startup failed: $($_.Exception.Message)"
    if ($started.Count -gt 0) {
        $state = [ordered]@{
            root = $Root
            createdAt = (Get-Date).ToString("o")
            services = $started
        }
        $state | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $PidFile -Encoding UTF8
        Write-Host "Some service windows may still be open for debugging."
        Write-Host "After inspecting them, run .\stop-local.ps1 to stop only the tracked local services."
    }
    exit 1
}
