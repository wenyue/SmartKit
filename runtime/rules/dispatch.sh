#!/bin/sh

set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
smartkit_hook_name=rules
. "$script_dir/../hook-monitor/monitor.sh"

if command -v python >/dev/null 2>&1 &&
  python -c 'import sys; raise SystemExit(sys.version_info < (3, 8))' >/dev/null 2>&1
then
    python "$script_dir/dispatch.py" "$@"
    exit $?
fi

printf '%s\n' "$(smartkit_hook_python_error)" >&2
exit 2
