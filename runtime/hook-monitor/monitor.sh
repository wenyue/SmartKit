#!/bin/sh
# Source from a Hook launcher before its Python preflight; preserve its exit status.
# Python may be unavailable at preflight. Keep this in sync with hook_language.py.
smartkit_hook_chinese() {
    for smartkit_locales in "${SMARTKIT_LANGUAGE-}" "${LC_ALL-}" "${LC_MESSAGES-}" "${LANG-}" "${LANGUAGE-}"; do
        while [ -n "$smartkit_locales" ]; do
            case "${smartkit_locales%%:*}" in
                [zZ][hH]|[zZ][hH][-_.@]*) return 0 ;;
                [eE][nN]|[eE][nN][-_.@]*) return 1 ;;
            esac
            case "$smartkit_locales" in
                *:*) smartkit_locales=${smartkit_locales#*:} ;;
                *) break ;;
            esac
        done
    done
    return 1
}

smartkit_hook_python_error() {
    if smartkit_hook_chinese; then
        printf '%s' '错误：需要 Python 3.8 或更高版本，请检查 python 命令。'
    else
        printf '%s' 'ERROR: Python 3.8 or newer is required; checked python.'
    fi
}

smartkit_hook_now() {
    if [ "$smartkit_hook_clock" = date ]; then
        date +%s%N 2>/dev/null
    else
        python -c 'import time; print(int(time.monotonic() * 1000000000))' 2>/dev/null
    fi
}

smartkit_hook_clock=date
smartkit_hook_started_ns=$(smartkit_hook_now) || smartkit_hook_started_ns=
case "$smartkit_hook_started_ns" in
    *[!0-9]*|'')
        # BSD date lacks nanoseconds; use the Hook's existing Python prerequisite.
        smartkit_hook_clock=python
        smartkit_hook_started_ns=$(smartkit_hook_now) || smartkit_hook_started_ns=
        ;;
esac

smartkit_hook_report_duration() {
    smartkit_hook_original_status=$1
    smartkit_hook_finished_ns=$(smartkit_hook_now) || smartkit_hook_finished_ns=
    case "$smartkit_hook_started_ns:$smartkit_hook_finished_ns" in
        *[!0-9:]*|:*|*:) return "$smartkit_hook_original_status" ;;
    esac
    smartkit_hook_elapsed_ns=$((smartkit_hook_finished_ns - smartkit_hook_started_ns))
    if [ "$smartkit_hook_elapsed_ns" -gt 200000000 ]; then
        if smartkit_hook_chinese; then
            printf '[smartkit] WARNING: %s Hook 耗时 %s ms，超过 200 ms 阈值。此提示仅报告耗时。\n' \
                "$smartkit_hook_name" "$((smartkit_hook_elapsed_ns / 1000000))" >&2 || :
        else
            printf '[smartkit] WARNING: %s Hook took %s ms (threshold 200 ms); duration warning only.\n' \
                "$smartkit_hook_name" "$((smartkit_hook_elapsed_ns / 1000000))" >&2 || :
        fi
    fi
    return "$smartkit_hook_original_status"
}

trap 'smartkit_hook_report_duration "$?"' 0
