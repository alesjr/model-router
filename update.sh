#!/bin/sh
# Update an existing local model-router skill installation.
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
import argparse
import os
from pathlib import Path
import shutil
import sys

message_locale = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(key, "")), "").lower()
portuguese = message_locale == "pt" or message_locale.startswith(("pt_", "pt-", "pt.", "pt@"))
import tempfile

if sys.version_info < (3, 11):
    print("Erro: Python 3.11+ é necessário para atualizar model-router." if portuguese else "Error: Python 3.11+ is required to update model-router.", file=sys.stderr)
    raise SystemExit(1)

source = (Path(sys.argv[1]).resolve().parent / "model-router").resolve()
sys.path.insert(0, str(source / "scripts"))
from localization import configure_parser, display_message, tr
configure_parser()

parser = argparse.ArgumentParser(
    description=tr("Update an existing model-router skill installation."),
    epilog=tr("Example: sh update.sh --dest '/path with spaces/model-router'"),
)
parser.add_argument(
    "--dest", metavar="PATH", type=Path,
    help=tr("Existing installation (default: ~/.agents/skills/model-router)."),
)
args = parser.parse_args(sys.argv[2:])

backup = None
destination = None
try:
    source = (Path(sys.argv[1]).resolve().parent / "model-router").resolve()
    destination = args.dest.expanduser() if args.dest is not None else Path.home() / ".agents/skills/model-router"
    destination = Path(os.path.abspath(destination))
    required = (
        "SKILL.md", "routing.toml", "scripts/router.py", "scripts/telemetry.py",
        "scripts/telemetry_core.py", "scripts/telemetry_records.py", "scripts/router_telemetry.py",
        "scripts/telemetry_settings.py", "scripts/localization.py",
        "references/integration.md", "agents/openai.yaml",
    )
    for relative in required:
        if not (source / relative).is_file():
            raise ValueError(tr("Incomplete package: missing file {path}", path=source / relative))
    if not os.path.lexists(destination) or not destination.is_dir():
        raise ValueError(tr("Missing or invalid installation: {path}", path=destination))
    resolved_destination = destination.resolve()
    if resolved_destination == source or source in resolved_destination.parents:
        raise ValueError(tr("Destination must be outside the model-router source directory."))

    # Stage beside the destination so final renames stay on the same filesystem.
    with tempfile.TemporaryDirectory(prefix=".model-router-update-", dir=destination.parent) as temporary:
        temporary = Path(temporary)
        staged = temporary / "staged"
        shutil.copytree(source, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))

        # Keep site-specific routing policy from the installed copy.
        installed_routing = destination / "routing.toml"
        if installed_routing.is_file():
            shutil.copy2(installed_routing, staged / "routing.toml")

        # Rename old installation aside, then put staged copy in place. Restore on failure.
        backup = temporary / "backup"
        destination.rename(backup)
        try:
            staged.rename(destination)
        except BaseException:
            backup.rename(destination)
            backup = None
            raise
        shutil.rmtree(backup)
        backup = None
    print(tr("Skill updated at: {path}", path=destination))
except (OSError, ValueError) as exc:
    if backup is not None and destination is not None and not os.path.lexists(destination):
        try:
            backup.rename(destination)
        except OSError as restore_error:
            print(tr("Error restoring backup {path}: {error}", path=backup, error=display_message(restore_error)), file=sys.stderr)
    print(tr("Update error: {error}", error=display_message(exc)), file=sys.stderr)
    raise SystemExit(1)
PY
