: << 'CMDBLOCK'
@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0dispatch.ps1" %*
exit /b %ERRORLEVEL%
CMDBLOCK
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec sh "$script_dir/dispatch.sh" "$@"
