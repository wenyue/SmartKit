$ErrorActionPreference = 'Stop'
$python = Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1
& $python.Source -B (Join-Path $PSScriptRoot 'dispatch.py') @args
exit $LASTEXITCODE
