# LoomRoute Lint (Windows PowerShell)
# Validates workspace structure, registries, agent configs, handoff memory, and tests.
# Usage: powershell.exe -NoProfile -File .\skills\lint.ps1 [-Full]

param([switch]$Full)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Resolve-Python313 {
    $candidates = @()
    if ($env:PYTHON) { $candidates += $env:PYTHON }
    foreach ($name in @('python3.13.exe', 'python.exe', 'python')) {
        $cmd = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($cmd) { $candidates += $cmd.Source }
    }
    foreach ($cand in ($candidates | Select-Object -Unique)) {
        & $cand -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 13) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { return $cand }
    }
    throw "LoomRoute requires Python 3.13 or newer. Install Python 3.13+ or set PYTHON."
}

Write-Host "=== LoomRoute Lint ==="
Write-Host "Workspace: $root"
Write-Host ""

$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $python = Resolve-Python313

    Write-Host "[1/2] Validating structure, registries, guides, agents, and handoff memory..."
    & $python -B -X utf8 (Join-Path $PSScriptRoot 'loomroute_lint.py')
    if ($LASTEXITCODE -ne 0) { exit 1 }

    Write-Host ""
    $pattern = if ($Full) { 'test_*.py' } else { 'test_routes.py' }
    Write-Host "[2/2] Running automated tests ($pattern)..."
    & $python -B -X utf8 -m unittest discover -s (Join-Path $PSScriptRoot 'tests') -p $pattern
    if ($LASTEXITCODE -ne 0) { exit 1 }

    Write-Host ""
    Write-Host "=== LoomRoute Lint: OK ==="
    exit 0
} finally {
    [Console]::OutputEncoding = $previousEncoding
}
