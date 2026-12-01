#!/bin/sh
# Install the personal launcher; dependencies and Codex installation stay separate.
set -eu
message_locale=${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}
case "$message_locale" in
    [pP][tT]|[pP][tT]_*|[pP][tT]-*|[pP][tT].*|[pP][tT]@*)
        python_missing='Erro: instale Python 3.11+ e disponibilize python3 no PATH.' ;;
    *) python_missing='Error: install Python 3.11+ and make python3 available on PATH.' ;;
esac
if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' "$python_missing" >&2
    exit 1
fi
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 - "$script_dir/model-router/scripts/statusbar_install.py" "$@" <<'PY'
import os
import sys

if sys.version_info < (3, 11):
    message_locale = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG")
                           if os.environ.get(key)), "").lower()
    portuguese = message_locale == "pt" or message_locale.startswith(("pt_", "pt-", "pt.", "pt@"))
    print("A barra exige Python 3.11 ou mais recente" if portuguese else
          "Statusbar requires Python 3.11 or newer", file=sys.stderr)
    raise SystemExit(1)

from pathlib import Path
import runpy

sys.argv = sys.argv[1:]
sys.path.insert(0, str(Path(sys.argv[0]).parent))
runpy.run_path(sys.argv[0], run_name="__main__")
PY
