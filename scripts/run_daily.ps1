[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$CliArguments
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$sourceRoot = Join-Path $projectRoot 'src'
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$python = $null

function Test-MarketWatchPython {
    param([Parameter(Mandatory = $true)][string]$Executable)
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        return $false
    }
    try {
        & $Executable -c 'import sys, market_watch.cli; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' *> $null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}

if ([string]::IsNullOrWhiteSpace($env:PYTHONPATH)) {
    $env:PYTHONPATH = $sourceRoot
} else {
    $env:PYTHONPATH = "$sourceRoot$([IO.Path]::PathSeparator)$($env:PYTHONPATH)"
}

if (Test-MarketWatchPython -Executable $venvPython) {
    $python = $venvPython
} else {
    $workspacePython = [Environment]::GetEnvironmentVariable('MARKET_WATCH_WORKSPACE_PYTHON')
    if (-not [string]::IsNullOrWhiteSpace($workspacePython) -and
        (Test-MarketWatchPython -Executable $workspacePython)) {
        $python = $workspacePython
    }
}

if ($null -eq $python) {
    Write-Error 'No healthy Python runtime found. Repair .venv or set MARKET_WATCH_WORKSPACE_PYTHON to a dependency-complete python.exe.'
    exit 1
}

$exitCode = 1
Push-Location -LiteralPath $projectRoot
try {
    & $python -m market_watch.cli run @CliArguments
    $exitCode = $LASTEXITCODE
} catch {
    Write-Error $_
} finally {
    Pop-Location
}
exit $exitCode
