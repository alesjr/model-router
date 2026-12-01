# Live status bar verification

Date: 2026-11-21.

## Corrected behavior

All 112 stale workers in the diagnosed snapshot had already completed. The previous bar summarized project history, and aging changed even terminal states to stale. The new bar queries the existing Codex runtime for current state and model metadata. It counts principal and auxiliary agents, separates approval/input waits, and labels project or explicit session scope. Missing runtime data is unavailable, not a confirmed zero.

Historical collection continues independently. Completed and failed observations retain terminal states regardless of age. Historical stale remains a qualifier for open observations, without claiming liveness.

## Tests and review

The complete public suite passed 161 tests with no failures, errors or skips. The final runner recorded zero default HTTP transport attempts and zero ResourceWarnings after garbage collection. Tests used injected RPC and WebSocket peers, not the user's control socket or paid models.

Coverage includes historical completed agents, active/idle/error/waiting states, model changes, project/session scope, children in another directory, successful and failed pagination, cursor loops, deduplication, metadata filtering, unavailable responses, masked client frames and handshake failures, bounded frames, model grouping, tmux sanitization, status-command opt-in, terminal-state preservation and existing launcher/temporary installer regressions.

Independent review identified a scope marker that could disappear after model groups consumed the width. Regressions reproduced that issue in 80 and 45 columns and for session scope. The formatter now reserves count and scope before model groups; focused review approved the correction.

This does not constitute exhaustive WebSocket conformance, load testing or execution coverage of every concurrent refresh/shutdown interleaving. Existing signal tests substitute thread workers. Review checked separation of live and historical loops and cleanup, without claiming complete concurrency coverage.

## Actual runtime verification

Read-only probes used the existing Unix socket. Its API supports `thread/list`, ancestor filtering, pagination and metadata-only `thread/read`; unsupported `thread/loaded/list` is not required. Queries did not start, resume or mutate threads or repair history.

The source client returned three active agents during one sample: one coordinator and two workers. A read took approximately 30 ms with a two-second deadline. Final installed verification used a fresh worker, which appeared active together with its root. The complete snapshot then had two active agents: one coordinator and one worker.

Installed output:

```text
80 columns: Rodando: 2 | projeto Skills | gpt-6-luna ×1 | gpt-6.1-sol ×1
45 columns: Rodando: 2 | projeto Skills | +2 modelos
```

Counts describe sampling moments, not permanent values. A resumed worker's earlier environment identifier check was inconclusive; fresh-worker membership was explicitly confirmed. Runtime model metadata does not independently verify the serving backend. Diagnostic snapshots contained whitelisted relationships, scope and model/status fields, without titles, previews, prompts, messages, logs or credentials.

## Managed installation

Only existing managed bundle code was updated. Ten manifest-selected files were verified against source hashes. A complete backup with matching hashes remains at:

```text
/home/alessandro/.local/share/model-router/statusbar.backup.20261121T221124-04522b13
```

Entrypoint, external configuration and existing permissions remained unchanged; unknown bundle files were preserved. No Bash, telemetry settings, plugin, authentication, sandbox or Codex/tmux process was changed. An initial verification wrapper omitted the installed scripts import path; corrected read-only verification then loaded the installed code successfully.

Already-running Python launchers retain imported modules. Reopen Codex through the existing launcher to load the new bar; the active task was not interrupted. No commit or push was performed for this bugfix.

## Reproduction

```sh
rtk proxy env MODEL_ROUTER_DECISIONS_LIVE=0 python3 -m unittest discover -s tests -v
```

Explicit diagnostic commands read current runtime metadata and respect existing monitoring opt-in:

```sh
codex-status status --project .
codex-status status --project . --json
```

Default scope is the project and its related worker trees. Session scope requires explicit identity. The implementation never chooses the newest historical thread or launches another server to manufacture runtime state.
