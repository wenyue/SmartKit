# Before Python is available, recognize only a literal top-level language setting.
function Test-SmartKitHookChinese {
    try {
        if ([Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT) {
            $directory = $env:LOCALAPPDATA
            if (-not $directory) { $directory = Join-Path $HOME 'AppData/Local' }
        } else {
            $directory = $env:XDG_CONFIG_HOME
            if ($directory -notlike '/*') { $directory = Join-Path $HOME '.config' }
        }
        $file = Join-Path $directory 'smartkit/config.toml'
        $lines = if ([IO.File]::Exists($file)) { [IO.File]::ReadLines($file) }
        foreach ($line in $lines) {
            if ($line -match '^\s*#') { continue }
            if ($line -match '^\s*\[|"{3}|\x27{3}') { break }
            if ($line -cmatch '^\s*language\s*=') {
                return $line -cmatch '^\s*language\s*=\s*("zh"|''zh'')\s*(#.*)?$'
            }
        }
    } catch { return $false }
    foreach ($locale in $env:LC_ALL, $env:LC_MESSAGES, $env:LANG) {
        if ($locale) { return $locale -match '^zh($|[-_.@])' }
    }
    return [Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName -eq 'zh'
}

function Get-SmartKitPythonError {
    if (Test-SmartKitHookChinese) { return '错误：需要 Python 3.8 或更高版本，请检查 python 命令。' }
    return 'ERROR: Python 3.8 or newer is required; checked python.'
}

function Write-SmartKitHookDuration {
    param([string]$Name, [System.Diagnostics.Stopwatch]$Timer)
    # Diagnostics, including a closed stderr, must not replace the Hook outcome.
    try {
        if ($Timer.Elapsed.TotalSeconds -gt 0.2) {
            $template = if (Test-SmartKitHookChinese) {
                '[smartkit] WARNING: {0} Hook 耗时 {1:F1} ms，超过 200 ms 阈值。此提示仅报告耗时。'
            } else {
                '[smartkit] WARNING: {0} Hook took {1:F1} ms (threshold 200 ms); duration warning only.'
            }
            [Console]::Error.WriteLine(($template -f $Name, $Timer.Elapsed.TotalMilliseconds))
        }
    }
    catch { }
}
