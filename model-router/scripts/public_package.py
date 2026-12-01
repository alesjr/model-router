"""Copy only the declared public package, never an unfiltered source directory."""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
import shutil

REQUIRED = {"LICENSE", "SKILL.md", "routing.toml", "public-manifest.json", "agents/openai.yaml",
            "scripts/router.py", "scripts/workflow.py", "scripts/workflow_state.py",
            "scripts/strategy_contract.py", "scripts/remote_strategy.py", "scripts/public_package.py",
            "scripts/telemetry.py", "scripts/telemetry_core.py", "scripts/telemetry_records.py",
            "scripts/telemetry_settings.py", "scripts/router_telemetry.py",
            "scripts/statusbar_install.py", "scripts/codex_status.py", "scripts/runtime_status.py", "scripts/usage_dashboard.py",
            "assets/usage.html", "references/integration.md", "references/workflow.md",
            "references/workflow.json"}
BUNDLE_REQUIRED = {"LICENSE", "scripts/codex_status.py", "scripts/runtime_status.py", "scripts/telemetry.py",
                   "scripts/telemetry_core.py", "scripts/telemetry_records.py",
                   "scripts/telemetry_settings.py", "scripts/strategy_contract.py",
                   "scripts/usage_dashboard.py", "assets/usage.html"}


def _paths(value):
    if not isinstance(value, list) or not value:
        raise ValueError("invalid_public_manifest")
    seen = set()
    for item in value:
        if (not isinstance(item, str) or not item or "\\" in item or ":" in item
                or PurePosixPath(item).is_absolute() or ".." in PurePosixPath(item).parts
                or str(PurePosixPath(item)) != item or item in seen):
            raise ValueError("invalid_public_manifest_path")
        seen.add(item)
    return seen


def _no_links(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("public_package_symlink")


def copy_public_package(source, destination, *, bundle=False):
    """Source contains its own LICENSE; destination must be absent or empty staging."""
    source, destination = Path(source).absolute(), Path(destination).absolute()
    _no_links(source)
    _no_links(destination)
    if destination == source or source in destination.parents:
        raise ValueError("public_package_destination_inside_source")
    manifest_path = source / "public-manifest.json"
    _no_links(manifest_path)
    if manifest_path.stat().st_size > 65536:
        raise ValueError("invalid_public_manifest")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or set(manifest) != {"version", "files", "statusbar"}
            or type(manifest["version"]) is not int or manifest["version"] != 1):
        raise ValueError("invalid_public_manifest")
    files, subset = _paths(manifest["files"]), _paths(manifest["statusbar"])
    if not REQUIRED <= files or not BUNDLE_REQUIRED <= subset or not subset <= files:
        raise ValueError("incomplete_public_manifest")
    # Validate the entire source allowlist before creating any destination files.
    for item in files:
        path = source / item
        _no_links(path)
        if not path.is_file():
            raise ValueError("missing_public_package_file")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ValueError("public_package_destination_not_empty")
    selected = subset if bundle else files
    destination.mkdir(parents=True, exist_ok=True)
    for item in sorted(selected):
        target = destination / item
        target.parent.mkdir(parents=True, exist_ok=True)
        _no_links(target)
        _no_links(source / item)
        shutil.copy2(source / item, target, follow_symlinks=False)
