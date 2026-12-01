#!/bin/sh
# Install the local skill without overwriting an existing destination.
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

exec python3 - "$0" "$@" <<'PY'
import sys
import os

message_locale = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(key, "")), "").lower()
portuguese = message_locale == "pt" or message_locale.startswith(("pt_", "pt-", "pt.", "pt@"))

if sys.version_info < (3, 11):
    print("Erro: Python 3.11+ é necessário para instalar e usar model-router." if portuguese else "Error: Python 3.11+ is required to install and use model-router.", file=sys.stderr)
    raise SystemExit(1)

import argparse
from pathlib import Path
import shutil
import tempfile

source = (Path(sys.argv[1]).resolve().parent / "model-router").resolve()
sys.path.insert(0, str(source / "scripts"))
from localization import configure_parser, display_message, tr
configure_parser()

parser = argparse.ArgumentParser(
    description=tr("Install the local model-router skill without overwriting existing files."),
    epilog=tr("Examples: sh install.sh | sh install.sh --dest '/path with spaces/model-router'"),
)
parser.add_argument(
    "--dest", metavar="PATH", type=Path,
    help=tr("Final skill path (default: ~/.agents/skills/model-router). Must not exist."),
)
args = parser.parse_args(sys.argv[2:])

try:
    source = (Path(sys.argv[1]).resolve().parent / "model-router").resolve()
    destination = args.dest.expanduser() if args.dest is not None else Path.home() / ".agents/skills/model-router"
    destination = Path(os.path.abspath(destination))
    sys.path.insert(0, str(source / "scripts"))
    from public_package import copy_public_package
    if os.path.lexists(destination):
        raise ValueError(
            tr("Destination already exists: {path}. No files were replaced. Choose another --dest or back up and move the existing installation manually.", path=destination)
        )
    resolved_destination = destination.resolve()
    if resolved_destination == source or source in resolved_destination.parents:
        raise ValueError(tr("Destination must be outside the model-router source directory."))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".model-router-install-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "model-router"
        copy_public_package(source, staged)
        # Exclusive creation also refuses a destination created while staging, including symlinks.
        destination.mkdir()
        try:
            for child in staged.iterdir():
                child.rename(destination / child.name)
        except BaseException:
            shutil.rmtree(destination)
            raise
    print(tr("Skill installed at: {path}", path=destination))
    print(tr("Open a new session and invoke $model-router. See references/integration.md for recurring activation."))
except (OSError, ValueError) as exc:
    print(tr("Installation error: {error}", error=display_message(exc)), file=sys.stderr)
    raise SystemExit(1)
PY
