. (Join-Path $PSScriptRoot '../hook-monitor/monitor.ps1')
$smartkitHookTimer = [System.Diagnostics.Stopwatch]::StartNew()
try {
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot '__main__.py'

$resolved = Get-Command python -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1
$pythonReady = $false
if ($null -ne $resolved) {
    try {
        & $resolved.Source -c 'import sys; raise SystemExit(sys.version_info < (3, 8))' *> $null
        $pythonReady = $LASTEXITCODE -eq 0
    }
    catch {
        $pythonReady = $false
    }
}
if ($pythonReady) {
    & $resolved.Source $scriptPath @args
    exit $LASTEXITCODE
}

$message = 'ERROR: Python 3.8 or newer is required; checked python.'
if ($args.Count -gt 0 -and $args[0] -eq 'hook') { $message = Get-SmartKitPythonError }
[Console]::Error.WriteLine($message)
if ($args.Count -gt 0 -and $args[0] -eq 'hook') { exit 0 }
exit 2
}
finally {
    if ($args.Count -gt 0 -and $args[0] -eq 'hook') {
        Write-SmartKitHookDuration -Name 'local-web' -Timer $smartkitHookTimer
    }
}
