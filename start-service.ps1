<#
.SYNOPSIS
    Start the Agentic Platform Service (FastAPI HTTP server or MCP stdio server).
.EXAMPLE
    .\start-service.ps1
    .\start-service.ps1 -Port 8080 -Reload
    .\start-service.ps1 -Mcp
#>
[CmdletBinding()]
param(
    [string]$HostAddress = '127.0.0.1',
    [int]$Port = 8000,
    [switch]$Reload,
    [switch]$Mcp
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$srcPath = Join-Path $projectRoot 'src'

if (-not (Test-Path -LiteralPath $venvPython)) {
    throw "Virtual environment not found at '$venvPython'. Run: python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt"
}

$env:PYTHONPATH = $srcPath

if ($Mcp) {
    Write-Host 'Starting Agentic Platform MCP Server (stdio)...' -ForegroundColor Cyan
    & $venvPython -m agentic_platform.mcp.server
    exit $LASTEXITCODE
}

$uvicornArgs = @('-m', 'uvicorn', 'agentic_platform.main:app', '--host', $HostAddress, '--port', "$Port")
if ($Reload) {
    $uvicornArgs += '--reload'
}

Write-Host "Starting Agentic Platform Service at http://${HostAddress}:${Port} (docs: /docs)..." -ForegroundColor Cyan
& $venvPython @uvicornArgs
exit $LASTEXITCODE
