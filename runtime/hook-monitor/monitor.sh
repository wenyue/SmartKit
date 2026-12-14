#!/bin/sh
# Source from a Hook launcher before its Python preflight; preserve its exit status.
# Before Python is available, recognize only a literal top-level language setting.
smartkit_system_chinese() {
    case "${LC_ALL:-${LC_MESSAGES:-${LANG-}}}" in
        [zZ][hH]|[zZ][hH][-_.@]*) return 0 ;;
        *) return 1 ;;
    esac
}

smartkit_hook_chinese() {
    case "${XDG_CONFIG_HOME-}" in
        /*) smartkit_config=$XDG_CONFIG_HOME/smartkit/config.toml ;;
        *) [ -n "${HOME-}" ] || { smartkit_system_chinese; return $?; }
           smartkit_config=$HOME/.config/smartkit/config.toml ;;
    esac
    [ -f "$smartkit_config" ] || { smartkit_system_chinese; return $?; }
    [ -r "$smartkit_config" ] || return 1
    while read -r smartkit_line || [ -n "$smartkit_line" ]; do
        case "$smartkit_line" in
            ''|'#'*) continue ;;
            '['*) break ;;
            *'"""'*|*"'''"*) return 1 ;;
            language*=*)
                smartkit_key=${smartkit_line%%=*}
                smartkit_value=${smartkit_line#*=}
                smartkit_value=${smartkit_value%%#*}
                smartkit_key=${smartkit_key%"${smartkit_key##*[![:space:]]}"}
                [ "$smartkit_key" = language ] || continue
                smartkit_value=${smartkit_value#"${smartkit_value%%[![:space:]]*}"}
                smartkit_value=${smartkit_value%"${smartkit_value##*[![:space:]]}"}
                case "$smartkit_value" in
                    '"zh"'|"'zh'") return 0 ;;
                    *) return 1 ;;
                esac ;;
        esac
    done < "$smartkit_config"
    smartkit_system_chinese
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
