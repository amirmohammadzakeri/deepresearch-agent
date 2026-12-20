#Requires -Version 5.1
<#
.SYNOPSIS
    Start the Deep Research Agent (FastAPI backend + React/assistant-ui frontend).

.DESCRIPTION
    By default this builds the frontend and runs the backend, which serves the
    built UI at http://127.0.0.1:8000 (single process).

    With -Dev it instead runs the backend AND the Vite dev server so you get hot
    reload at http://localhost:5173 (the dev server proxies /api to the backend).

.PARAMETER Port
    Backend port. Default 8000.

.PARAMETER BindHost
    Backend bind address. Default 127.0.0.1.

.PARAMETER Dev
    Run the Vite dev server for the frontend alongside the backend.

.PARAMETER NoBuild
    Skip `npm run build` in single-process mode.

.PARAMETER NoBrowser
    Do not open a browser window.

.EXAMPLE
    .\start.ps1
    # Build the frontend and serve everything at http://127.0.0.1:8000

.EXAMPLE
    .\start.ps1 -Dev
    # Backend on :8000 + Vite hot-reload on http://localhost:5173

.EXAMPLE
    .\start.ps1 -NoBuild -Port 9000
    # Reuse the existing frontend build, backend on :9000
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1",
    [switch]$Dev,
    [switch]$NoBuild,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$Root       = $PSScriptRoot
$Python     = Join-Path $Root ".venv\Scripts\python.exe"
$Frontend   = Join-Path $Root "frontend"
$EnvFile    = Join-Path $Root ".env"
$DevUrl     = "http://localhost:5173"
$AppUrl     = "http://${BindHost}:${Port}"

function Write-Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Warn($msg) { Write-Host "!!  $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "xx  $msg" -ForegroundColor Red }

function Stop-Script([string]$msg) {
    Write-Err $msg
    exit 1
}

# --- prerequisites ---------------------------------------------------------
if (-not (Test-Path $Python)) {
    Stop-Script "Python venv not found at '$Python'. Create it with: py -3 -m venv .venv; .venv\Scripts\python.exe -m pip install -r requirements.txt"
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Stop-Script "npm was not found on PATH. Install Node.js (https://nodejs.org)."
}

if (-not (Test-Path (Join-Path $Frontend "node_modules"))) {
    Stop-Script "frontend dependencies are missing. Run: cd frontend; npm install"
}

# --- LLM key check (non-fatal: the app runs, but research needs the key) ----
function Get-LlmKey {
    foreach ($name in @("LLM_KEY", "LLM_API_KEY")) {
        $value = [Environment]::GetEnvironmentVariable($name)
        if ($value) { return $value }
    }
    if (Test-Path $EnvFile) {
        foreach ($line in Get-Content $EnvFile) {
            if ($line -match '^\s*(LLM_KEY|LLM_API_KEY)\s*=\s*(.+?)\s*$') {
                $value = $matches[2].Trim().Trim('"').Trim("'")
                if ($value) { return $value }
            }
        }
    }
    return $null
}

$llmKey = Get-LlmKey
if (-not $llmKey -or $llmKey -eq "your-api-key-here") {
    Write-Warn "No LLM key found. Copy .env.example to .env and set LLM_KEY, otherwise research runs will fail."
}

# --- open a browser once the server is reachable ---------------------------
function Open-BrowserWhenReady([string]$url) {
    if ($NoBrowser) { return }
    $null = Start-Job -ScriptBlock {
        param($u)
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            try {
                $null = Invoke-WebRequest -Uri "$u/api/health" -UseBasicParsing -TimeoutSec 2
                Start-Process $u
                return
            } catch { }
        }
    } -ArgumentList $url
}

$uvicornArgs = @(
    "-m", "uvicorn", "backend.app.main:app",
    "--host", $BindHost,
    "--port", "$Port"
)

# --- dev mode: backend in its own window + Vite in the foreground ----------
if ($Dev) {
    Write-Step "Starting backend on $AppUrl (separate window)"
    $backend = Start-Process -FilePath $Python -ArgumentList $uvicornArgs `
        -WorkingDirectory $Root -PassThru

    try {
        if (-not $NoBrowser) {
            $null = Start-Job -ScriptBlock {
                param($u)
                for ($i = 0; $i -lt 40; $i++) {
                    Start-Sleep -Milliseconds 500
                    try {
                        $null = Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 2
                        Start-Process $u
                        return
                    } catch { }
                }
            } -ArgumentList $DevUrl
        }

        Write-Step "Starting frontend dev server at $DevUrl (Ctrl+C to stop)"
        Push-Location $Frontend
        try {
            & npm run dev -- --host --port 5173 --strictPort
        } finally {
            Pop-Location
        }
    } finally {
        if ($backend -and -not $backend.HasExited) {
            Write-Step "Stopping backend (PID $($backend.Id))"
            Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
        }
    }
    exit 0
}

# --- single-process mode: build the frontend, then serve everything --------
if (-not $NoBuild) {
    Write-Step "Building frontend"
    Push-Location $Frontend
    try {
        & npm run build
        if ($LASTEXITCODE -ne 0) { Stop-Script "frontend build failed." }
    } finally {
        Pop-Location
    }
} elseif (-not (Test-Path (Join-Path $Frontend "dist\index.html"))) {
    Write-Warn "No frontend build found and -NoBuild was set; the backend will only expose the API."
}

Write-Step "Starting backend at $AppUrl (Ctrl+C to stop)"
Open-BrowserWhenReady $AppUrl

& $Python @uvicornArgs
