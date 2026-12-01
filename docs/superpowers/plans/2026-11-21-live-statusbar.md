# Accurate live agent status bar

**Goal:** Replace the confusing historical agent counters with a persistent, readable view of currently executing agents and their models.

**Architecture:** Query the existing local Codex control socket read-only. Keep runtime monitoring independent of historical token collection. Count only runtime-active work in a clearly defined project or explicitly identified session, with coordinator and worker roles retained as metadata. Never substitute historical activity or a new server instance for live state.

**Stack:** Python standard library, existing private tmux launcher, unittest. No new paid calls, global settings, permissions, authentication changes or servers.

## Verified diagnosis

The installed launcher calls `Telemetry.status()` without a session filter. The collector labels even completed/failed historical threads stale after five minutes. All 112 stale workers in the observed snapshot were previously completed, spread over nine roots. The watcher was synchronizing; its history-based count was the problem.

The existing local socket is `$CODEX_HOME/app-server-control/app-server-control.sock` (default home `~/.codex`). A bounded WebSocket probe confirmed `initialize`/`initialized`, `thread/list` and `thread/read` with `includeTurns:false`. `thread/loaded/list` is unsupported in the installed version (`-32600`), so the implementation must not depend on it.

`thread/list` with cwd and sourceKinds returned nine project roots with pagination complete. `ancestorThreadId` returned descendants, including active workers. Summaries may use string sources; `thread/read` returns `result.thread` with actual `id`, `status` dictionary, `model`, `parentThreadId`, `source` and `cwd`. Do not treat provider name as model. Runtime model metadata does not independently verify backend identity.

No reliable implicit launcher-to-current-thread binding exists: launcher/pane/CLI processes lack CODEX_THREAD_ID and CODEX_SESSION_ID; the shared app-server holds rollouts from multiple projects. Do not pick the newest thread or an arbitrary open file. Default to project scope. A validated explicit session ID from environment or unambiguous `resume UUID` may select a session tree.

Official protocol reference: https://learn.chatgpt.com/docs/app-server . Only read-only RPC methods may be used. `thread/list` must set `useStateDbOnly:true` to avoid metadata repair scans; no thread start/resume/subscribe/turn or configuration methods.

## Interfaces

- New `scripts/runtime_status.py`: `RuntimeStatusClient(socket_path=None, timeout=2.0, *, rpc=None)` with `snapshot(project, session_id=None) -> dict`; an injected `rpc(method, params)` returns a JSON-RPC result dictionary for tests. The real transport connects only to an existing Unix socket, performs the standard WebSocket handshake, sends masked client frames, and implements bounded JSON messages/timeouts/ping/close handling. Never start or create a server/socket when absent.
- `resolve_status_scope(argv, env) -> str | None` resolves only a validated session UUID (`CODEX_SESSION_ID`, or an unambiguous resume UUID). Omitted/ambiguous IDs produce project scope, not guessed session state. No model/config changes.
- Snapshot shape: `available:bool`, `source:"codex_runtime"`, `scope:{kind:"project"|"session",id:str|None,project:str}`, `agents:[{thread_id,parent_thread_id,role,status,active_flags,model_reported,model_verified:false}]`, optional stable `reason` on failure. Do not return previews, titles, messages, prompts or raw server errors.
- `codex_status.format_status(payload, width=239) -> str` formats only an available live snapshot as a numeric count. `active` agents without `waitingOnApproval`/`waitingOnUserInput` flags count as running; those flags produce a separate waiting count. Loaded idle/notLoaded/completed agents do not count. Count coordinators and auxiliaries in the total, keeping role totals accessible in JSON. Group only active/running models; show `modelo não informado` if missing. Keep full model/version when space permits; drop only the redundant `gpt-` prefix in compact layout, never merge different versions. Historical `stale/unknown` never appears in the main bar. Unavailable runtime displays `Agentes: dados indisponíveis`, not numeric zero. A confirmed idle snapshot shows zero.
- Add `codex-status status [--project PATH] [--session UUID] [--json]` for read-only diagnostic/current-state output, without launching a worker or collecting historical logs. This is not a new skill or daemon.

## Runtime collection and safety

Project scope: list all roots matching the resolved project cwd with explicit supported interactive root sourceKinds and complete pagination. For each root, query `ancestorThreadId` with all subagent sourceKinds and pagination, so children working in another cwd remain part of their root's project. Read the metadata of active candidates where necessary to get runtime model and exact status. Deduplicate by thread ID. Session scope reads the specified root and queries only its descendants. Do not use the unsupported loaded-list endpoint as authority. Do not silently truncate results or claim a complete zero when pagination, ancestry, protocol or connection fails.

Handle string and structured sources, nested children, reused workers, root idle with active children, conflicting/missing fields, malformed statuses and socket disconnection. Bound pages, frames, metadata size, ancestry and total time. Timeout or unsupported required query yields unavailable. Capture only typed metadata in memory; never persist full RPC replies. No raw model strings may inject tmux/shell control sequences.

The live bar runs on its own short refresh loop (about one second), independently of existing historical telemetry sync. Preserve historical collection, opt-in/veto behavior, passthrough, signals, exit codes and private tmux isolation. An unavailable collector must not overwrite a valid live runtime count; disabled monitoring must not trigger socket reads. Existing token summaries/status CLI fields remain compatible.

Use a neutral dark status style inside this launcher's private tmux instance, and put the count first. Respect available terminal width and indicate omitted model groups instead of silently hiding counts. No changes to user's tmux config, Bash, plugins or authentication.

Fix historical `Telemetry.status()` so completed and failed remain terminal regardless of age; only open/nonterminal observations can become stale. This does not claim log-based liveness. Do not broaden this task into token accounting, pricing, premium service or unrelated effort parsing.

Both manifest and installer must include the new runtime module wherever the launcher is installed, including the statusbar bundle. No new dependency. Update README/integration references with scope, role/count meaning, refresh and the distinction between missing data and zero. Existing running Python launchers do not hot-reload modules; never kill a user's active Codex task to apply an update.

## Sequential routed contracts

1. `statusbar-diagnosis`: analysis/high/strong/gpt-6-astra/high, read-only. Completed.
2. `statusbar-runtime-probe`: operations/low/economy/gpt-6-luna/low, read-only queries to existing socket only. Completed; API compatibility above verified.
3. `statusbar-test-authoring`: test_authoring/high/economy/gpt-6-luna/low. Write only requested regression/protocol/launcher tests, without execution. Existing formatting tests must be updated for the intentional new live semantics; preserve injection/signal/installer assertions.
4. `statusbar-red`: test_execution/low/economy/gpt-6-luna/low. Run tests to observe missing behavior and baseline, no edits or real socket/API calls.
5. `statusbar-implementation`: implementation/high/strong/gpt-6-astra/high. Implement runtime module, launcher and telemetry fixes, manifests and docs. Do not write/run tests or operate services/installations.
6. `statusbar-green`: test_execution/low/economy/gpt-6-luna/low. Full public suite with live API disabled and default external transport blocked; fake local runtime only.
7. `statusbar-review`: review/high/strong/gpt-6-astra/high, read-only validation of actual runtime provenance, compatibility, privacy and lifecycle.
8. `statusbar-managed-update`: operations/low/economy/gpt-6-luna/low. If existing managed installation is found, update only managed bundle code using backups and explicit manifest, preserving config, shell, permissions and active processes. No new/global installation or code changes to unrelated files. Verify installed module/version and perform one read-only runtime status query. A running launcher may require reopening to load new code; do not interrupt it.

Requested model/effort parameters are recorded per dispatch; actual backend remains unverified. No automatic model escalation. No commit/push authorized by this bugfix alone.

## Required tests

- 112 old completions plus current root/worker: no historical count or stale label, correct running/model groups.
- Active, idle, notLoaded, systemError and explicit waiting flags; no fake zero on missing socket/unsupported methods/partial pages.
- Root and nested workers, another project, multiple roots, active children in another cwd, reused worker/model changes.
- Project default without ID; explicit session isolation; ambiguous resume never chooses newest thread.
- String and structured sources; runtime metadata whitelist; model missing/conflicting, requested-only model never presented as verified.
- Complete pagination, duplicate IDs and cursor loops, total timeout, malformed/bounded WebSocket frames/handshake, disconnect and auth refusal without bypass.
- Read-only RPC allowlist, no daemon/process spawning, no real local control-socket or paid HTTP during tests.
- Narrow terminal widths, model-version distinction, tmux/control injection, neutral private-session styling.
- Historical terminal-state preservation and existing open-observation stale behavior.
- Existing launcher passthrough, signals, exit codes, opt-in and both actual temporary installers.

## Progress

- [x] Diagnose historical counter and verify existing runtime API.
- [x] Author tests and observe RED (132 cases; three failures and two errors expected before implementation).
- [x] Implement runtime client, launcher, terminal-state correction, manifests and documentation.
- [x] Observe GREEN in a separate test-execution contract: 161 public tests passed, zero HTTP transport calls and zero ResourceWarnings.
- [x] Review and resolve findings: scope reservation was corrected after regression RED; independent focused review approved it.
- [x] Update existing managed bundle without changing global configuration or interrupting active work: ten manifest-selected files verified, complete backup retained, entrypoint/configuration/existing permissions preserved. Installed runtime and fresh-worker membership verified.

Implementation requested `gpt-6-astra` / `high`; backend unverified. Implementation did not execute tests or installations; separate contracts performed verification, review and the managed update. Existing Python launchers do not hot-reload and must be reopened to load the new bar. No active task was interrupted. See `docs/verification/live-statusbar.md` for measured output and coverage limits.
