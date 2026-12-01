"""Observe local Codex agents and conservative token subtotals."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys
import time
from zoneinfo import ZoneInfoNotFoundError

from localization import configure_parser, display_message, tr

from telemetry_core import Telemetry
from telemetry_settings import TelemetryDisabled, get_settings, require_enabled, set_telemetry


def render(payload):
    if payload.get("enabled") is False:
        return display_message(payload["reason"])
    unknown = tr("unknown")
    if "agents" in payload:
        counts = payload["counts"]
        lines = [tr("Revision {revision} | last sync {sync} | zone {zone}",
                    revision=payload["revision"], sync=payload["last_sync"], zone=payload["timezone"]),
                 tr("Agents {agents} | workers {workers} | coordinators {coordinators} | reported models {models} | requested models {models_requested}", **counts)]
        workers_running = sum(a["role"] == "worker" and a["status"] == "observed_running" for a in payload["agents"])
        coordinators_running = sum(a["role"] == "coordinator" and a["status"] == "observed_running" for a in payload["agents"])
        lines.append(tr("Workers observed running={workers} | coordinators observed running={coordinators}", workers=workers_running, coordinators=coordinators_running))
        for agent in payload["agents"]:
            lines.append(tr("{thread} session={session} {role}/{origin} {status} model={model} requested={requested} effort={effort} last={last}",
                            thread=agent["thread_id"], session=agent["session_id"], role=agent["role"],
                            origin=agent["origin"], status=agent["status"], model=agent["model_reported"] or unknown,
                            requested=agent["model_requested"] or unknown, effort=agent["reasoning_effort_reported"] or unknown,
                            last=agent["last_seen"] or unknown))
        lines.extend(tr("{model}: known token subtotal={total}", model=model, total=values["total_tokens"])
                     for model, values in sorted(payload["usage_by_model"].items()))
        lines.append(tr("Coordinator known token subtotal={total}", total=payload["coordinator_totals"]["total_tokens"]))
        lines.append(tr("Coverage notes: {coverage}; diagnostics: {diagnostics}; publication lag: {lag}",
                        coverage=len(payload["coverage"]), diagnostics=len(payload["diagnostics"]), lag=payload["publication_lag"]))
        lines.append(tr("Reported models are unverified. Observed running/stale does not establish process liveness."))
        return "\n".join(lines)
    if "totals" in payload:
        lines = [tr("{date} ({zone}) revision {revision} | total known subtotal={total} | complete={complete}",
                    date=payload["date"], zone=payload["timezone"], revision=payload["revision"],
                    total=payload["totals"]["total_tokens"], complete=payload["coverage"]["complete"])]
        lines.append(tr("Last sync={sync} | published revision={revision} | publication lag={lag} | logs={logs}",
                        sync=payload["last_sync"] or unknown, revision=payload["published_revision"],
                        lag=payload["publication_lag"], logs=payload["logs_dir"]))
        lines.extend(f"{model}: {values['total_tokens']}" for model, values in sorted(payload["by_model"].items()))
        lines.append(tr("Baseline records: {baseline}; non-additive/unallocated: {non_additive}",
                        baseline=len(payload["coverage"]["baseline"]), non_additive=len(payload["coverage"]["non_additive"])))
        return "\n".join(lines)
    return json.dumps(payload, ensure_ascii=False, indent=2)


def nonnegative(value):
    result = float(value)
    if not 0 <= result < float("inf"):
        raise argparse.ArgumentTypeError(tr("Must be a finite nonnegative number"))
    return result


def main(argv=None):
    configure_parser()
    parser = argparse.ArgumentParser(description=tr(__doc__))
    commands = parser.add_subparsers(dest="action", required=True)
    config = commands.add_parser("config", help=tr("Explicitly enable or disable local telemetry"))
    config.add_argument("--project", type=Path, required=True)
    config.add_argument("--scope", choices=("global", "project"), default="global")
    config.add_argument("--enabled", choices=("true", "false"), required=True)
    config.add_argument("--json", action="store_true")
    for action in ("sync", "status", "summary", "watch"):
        command = commands.add_parser(action)
        command.add_argument("--project", type=Path, required=True)
        command.add_argument("--source", action="append", type=Path)
        command.add_argument("--logs-dir", type=Path)
        command.add_argument("--timezone", default=None)
        command.add_argument("--session")
        command.add_argument("--json", action="store_true")
        command.add_argument("--stale-after", type=nonnegative, default=300)
        if action == "summary":
            command.add_argument("--date", required=True)
        if action == "watch":
            command.add_argument("--interval", type=nonnegative, default=2)
        if action == "sync":
            command.add_argument("--regenerate", action="store_true", help=tr("Explicitly regenerate exports when changing timezone"))
    args = parser.parse_args(argv)
    collector = None
    try:
        if args.action == "config":
            path = set_telemetry(args.enabled == "true", args.project, args.scope)
            payload = {**get_settings(args.project), "updated": str(path)}
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else display_message(payload["reason"]))
            return 0
        require_enabled(args.project)
        # Read existing zone before applying an explicitly requested change.
        collector = Telemetry(args.project, sources=args.source, logs_dir=args.logs_dir)
        if args.timezone and args.timezone != collector.timezone:
            if args.action == "sync" and args.regenerate:
                collector.regenerate_timezone(args.timezone)
            elif collector._state("last_sync") is None:
                collector.regenerate_timezone(args.timezone)
            else:
                raise ValueError("Timezone change requires sync --regenerate --timezone ZONE")
        while True:
            require_enabled(args.project)
            if args.action in {"sync", "watch"}:
                payload = collector.sync()
            if args.action in {"status", "watch"}:
                payload = collector.status(args.session, args.stale_after)
            elif args.action == "summary":
                payload = collector.summary(args.date, args.session)
            if args.action == "watch" and sys.stdout.isatty():
                print("\033[2J\033[H", end="")
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else render(payload), flush=True)
            if args.action != "watch":
                return 0
            time.sleep(max(args.interval, 0.05))
    except KeyboardInterrupt:
        return 0
    except TelemetryDisabled:
        payload = get_settings(args.project)
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else render(payload), flush=True)
        return 0
    except (OSError, ValueError, sqlite3.Error, ZoneInfoNotFoundError) as exc:
        print(tr("Telemetry error: {error}", error=display_message(exc)), file=sys.stderr)
        return 1
    finally:
        if collector:
            collector.close()


if __name__ == "__main__":
    raise SystemExit(main())
