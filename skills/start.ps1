# Launch any configured CLI agent from the LoomRoute root or any registered project folder.
# Configure built-in agents in skills/agents.json and personal overrides in skills/agents.local.json.
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Agent,
    [switch]$List,
    [switch]$Print,
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$router = Join-Path $PSScriptRoot 'loomroute.py'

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

$python = Resolve-Python313
$previous = [Console]::OutputEncoding

try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

    if ($List -and ($Print -or $Agent -or $Check)) {
        throw "Conflicting parameters: -List cannot be combined with -Print, -Check, or an agent name."
    }
    if ($Print -and $Agent) {
        throw "Conflicting parameters: -Print cannot be combined with an agent name."
    }

    if ($List) {
        $raw = & $python -B -X utf8 $router agents
        if ($LASTEXITCODE -ne 0) { throw ($raw -join "`n") }
        $items = ($raw -join "`n") | ConvertFrom-Json
        Write-Host "Configured LoomRoute CLI agents (skills/agents.json + skills/agents.local.json):"
        foreach ($item in $items) {
            $status = if ($item.installed) { "[OK]" } else { "[not found]" }
            $src = if ($item.source -eq 'local') { " (local)" } else { "" }
            Write-Host ("  {0,-11} {1,-12} {2}{3}" -f $status, $item.name, $item.label, $src)
        }
        exit 0
    }

    if ($Print) {
        $raw = & $python -B -X utf8 $router launch --print
        if ($LASTEXITCODE -ne 0) { throw ($raw -join "`n") }
        $plan = ($raw -join "`n") | ConvertFrom-Json
        if ($Check) {
            $plan | ConvertTo-Json -Depth 4
            exit 0
        }
        Write-Host "LoomRoute | $($plan.owner) | revision $($plan.revision)"
        Write-Host ""
        Write-Host "Paste this into any AI agent chat (requires local folder and terminal access):"
        Write-Host $plan.prompt
        exit 0
    }

    if (-not $Agent) {
        Write-Host "Usage:"
        Write-Host "  & <root>\skills\start.ps1 <agent>        Launch a configured CLI agent"
        Write-Host "  & <root>\skills\start.ps1 <agent> -Check Inspect launch plan without running"
        Write-Host "  & <root>\skills\start.ps1 -List          Show installed and configured agents"
        Write-Host "  & <root>\skills\start.ps1 -Print         Print universal prompt for any agent"
        exit 1
    }

    $raw = & $python -B -X utf8 $router launch $Agent
    if ($LASTEXITCODE -ne 0) { throw ($raw -join "`n") }
    $plan = ($raw -join "`n") | ConvertFrom-Json

    if ($Check) {
        $plan | ConvertTo-Json -Depth 4
        exit 0
    }

    if (-not $plan.installed) {
        throw "CLI '$($plan.command)' for agent '$($plan.agent)' was not found in PATH. Run start.ps1 -List to see available agents, or start.ps1 -Print for a universal prompt."
    }

    Write-Host "LoomRoute | $($plan.owner) | revision $($plan.revision)"
    if ($plan.changed -and $plan.changed.Count -gt 0) {
        Write-Host "Changed since last checkpoint: $($plan.changed.Count) file(s)"
    }
    if ($plan.mode -eq 'manual') {
        Write-Host "$($plan.label) -- paste this prompt if LoomRoute rules are not loaded automatically:"
        Write-Host $plan.prompt
    }

    $execArgs = @($plan.arguments)
    & $plan.executable @execArgs
    exit $LASTEXITCODE
} finally {
    [Console]::OutputEncoding = $previous
}
