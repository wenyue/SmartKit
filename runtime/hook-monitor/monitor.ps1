# Python may be unavailable at preflight. Keep this in sync with hook_language.py.
function Test-SmartKitHookChinese {
    foreach ($value in @($env:SMARTKIT_LANGUAGE, $env:LC_ALL, $env:LC_MESSAGES, $env:LANG, $env:LANGUAGE)) {
        foreach ($locale in ($value -split ':')) {
            if ($locale -match '^(zh|en)(?:[-_.@]|$)') { return $Matches[1] -eq 'zh' }
        }
    }
    return $false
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
