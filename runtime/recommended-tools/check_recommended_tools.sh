#!/bin/sh

set -u

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
smartkit_hook_name=readiness
if [ "${1:-}" = hook ]; then
    . "$script_dir/../hook-monitor/monitor.sh"
fi

if command -v python >/dev/null 2>&1 &&
  python -c 'import sys; raise SystemExit(sys.version_info < (3, 8))' >/dev/null 2>&1
then
    python "$script_dir/check_recommended_tools.py" "$@"
    status=$?
    if [ "${1:-}" = "hook" ]; then
      exit 0
    fi
    exit "$status"
fi

message='ERROR: Python 3.8 or newer is required; checked python.'
if [ "${1:-}" = hook ]; then
    message=$(smartkit_hook_python_error)
fi
printf '%s\n' "$message" >&2
if [ "${1:-}" = "hook" ]; then
  harness=
  delivery=native
  previous=
  for argument in "$@"; do
    if [ "$previous" = "--harness" ]; then
      harness=$argument
    elif [ "$previous" = "--delivery" ]; then
      delivery=$argument
    fi
    previous=$argument
  done
  case "$harness:$delivery" in
    codex:*)
      printf '{"continue":true,"systemMessage":"%s"}\n' "$message"
      ;;
    cursor:context)
      printf '{"additional_context":"%s"}\n' "$message"
      ;;
    cursor:*)
      printf '{"continue":false,"user_message":"%s"}\n' "$message"
      ;;
    *)
      printf '{"additionalContext":"%s"}\n' "$message"
      ;;
  esac
  exit 0
fi
exit 2
