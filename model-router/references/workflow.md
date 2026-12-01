# Workflow and optional remote strategy

Workflow belongs to the free core of the same Model Router skill. It validates contracts, dependencies, actual client capabilities, reservations, and evidence. The deterministic router remains the authority on model, effort, and scope; tests and operations remain on `economy/low`. A remote recommendation only selects an eligible candidate, without creating tasks, commands, or permissions.

Decisions is an add-on whose code resides in a separate private service. The public distribution includes only a neutral protocol, connector, and fallback. This package neither installs nor deploys that service. Enabling the local option does not grant paid access. Agents.ai is the intended payment/distribution platform, but integration still depends on an official API/event contract; this version does not verify purchases or subscriptions.

## Configuration and activation

The default policy includes:

```toml
[strategy]
enabled = false
provider = "remote"
timeout_seconds = 8
minimum_confidence = 0.65
fail_mode = "fallback"
max_decisions_per_task = 12
max_retries_per_stage = 2
max_transitions = 24
```

The service operator provides an HTTPS origin and an opaque token. Set `MODEL_ROUTER_SERVICE_URL` to the origin, such as `https://service.example`, and `MODEL_ROUTER_SERVICE_TOKEN` in a protected environment. Do not commit tokens or paste them into contracts or shared commands. The origin does not accept a username, password, path beyond `/`, query, or fragment. The connector appends `/v1/recommendations`; it also accepts an explicit `endpoint` in the `strategy` table. The upstream provider credential remains exclusively on the server and is not needed by the free core.

`--strategy` and `--no-strategy` override only workflow activation. `--decisions` and `--no-decisions` remain aliases. Old policies containing only the three routing tables work. `[decisions]` is accepted as legacy configuration; its `model` field is an obsolete, ignored hint and never changes a worker model. Simultaneous `strategy` and `decisions` tables are rejected.

`route` and `run --task` make no strategy calls, even with configuration enabled. Disabled workflow uses deterministic selection and retains operational state. `--dry-run` makes no network calls, starts no workers, and writes neither state nor telemetry. Missing credentials or service failure result in free fallback; they do not unlock the private service.

## Contract and privacy

Copy [workflow.json](workflow.json) and adapt it only to authorized work. The objective is a summary explicitly approved for external transmission; do not include instructions, files, logs, paths, or credentials. The plan accepts up to 2,000 characters for this summary, but local sanitization transmits at most 1,000, removes secret/path patterns, and rejects unsafe content. Sanitization does not replace coordinator review.

Protocol v1 transmits only `version`, UUID `request_id`, capability `decisions.next_step`, summarized context, and up to 100 opaque indexed candidates. Context includes outcome counts, attempts, and the need for evaluation. Each candidate contains only stage, responsibility, complexity, and mechanism. Full contracts, worker prompts, criteria, real agent IDs, raw evidence, and credentials are not sent.

The response must repeat the version, UUID, and capability, select an existing candidate, and contain only confidence, evaluation, observed usage, and null cost. Invalid types, extra fields, nonfinite numbers, numeric booleans, out-of-range metrics, and inconsistent totals are rejected. Confidence is a service observation, not a calibrated probability or proof of acceptance. The connector uses TLS, blocks redirects and implicit proxies, limits bodies to 64 KiB, and makes one HTTP attempt without automatic retries.

## Selection, dispatch, and evidence

The agent catalog must reflect tools actually available, including explicit model/effort selection and context support. A role name does not prove capabilities. Candidates are step/agent pairs with accepted dependencies; the list is deterministically limited to the first 100 eligible pairs. This limit restricts the current recommendation and does not remove plan steps. A single initial option does not use the network. Evidenced failure/rejection of a non-operational step may justify evaluating the next attempt, within limits.

For preview or native selection:

```sh
rtk proxy python3 model-router/scripts/router.py decide --workflow workflow.json --state workflow.sqlite3 --strategy --dry-run
rtk proxy python3 model-router/scripts/router.py decide --workflow workflow.json --state workflow.sqlite3 --strategy
```

`ready` contains the resolved contract and `dispatch.worker_prompt` with `MODEL_ROUTER_WORKER` and scope. The coordinator dispatches **once** with the declared mechanism, model, effort, and `fork_turns`. `requested` records the request; `verified` remains null and `model_verified=false` until independent evidence exists. Context `all` requires native support compatible with explicit model/effort. Never execute a native task in the parent or silently fall back to CLI.

For an authorized CLI alternative, with demonstrated equivalence of access and permissions:

```sh
rtk proxy python3 model-router/scripts/router.py run --workflow workflow.json --state workflow.sqlite3 --cwd . --strategy --dry-run
```

Removing `--dry-run` permits real execution and may consume paid resources. Selection restricts candidates to CLI before reservation. The result remains `pending`, with the execution result in `execution`; exit code zero neither accepts criteria nor starts the next step. If no CLI agent is eligible, it returns a blocker. An existing native reservation is not converted to CLI.

The reservation and HTTP budget are persisted before the external call. Repeating `decide` or `run` with a pending reservation returns `pending`, without a new dispatch or consultation. Interruption during selection leaves the reservation pending: the coordinator must reconcile evidence without assuming nothing ran. Do not delete state to bypass budgets.

After evaluating output against all criteria, record the outcome in a local file:

```json
{
  "step_id": "inspect",
  "reservation": "UUID returned by selection",
  "status": "accepted",
  "criteria_met": [true],
  "evidence": true,
  "tests_passed": null
}
```

```sh
rtk proxy python3 model-router/scripts/router.py outcome --workflow workflow.json --state workflow.sqlite3 --result outcome.json
```

`accepted` requires evidence and all criteria to be true. For `test_execution`, `tests_passed=true` means **the result expected by the contract** was demonstrated, including expected RED; it does not necessarily mean the tests passed. A reservation still in selection cannot be accepted as dispatched work. `failed` and `rejected` require evidence, retain the contract/agent, and permit only bounded attempts. `authorization_blocked` persists a local block; service authorization failure, in contrast, permits only free deterministic fallback.

Each step has one initial attempt and up to `max_retries_per_stage` additional attempts. `max_transitions` limits all reservations; `max_decisions_per_task` limits calls across the workflow. Exhausting calls preserves fallback without removing execution limits. `finish` requires all outcomes to be accepted. SQLite binds the plan and effective policy by digest; changing contracts, catalog, dependencies, or limits requires a new authorized plan and evaluation of prior state. Only activation may vary within the same state. The parent directory must exist. Do not commit SQLite or logs.

## Diagnostics and telemetry

| Code | Interpretation |
| --- | --- |
| `disabled`, `dry_run`, `unique_candidate` | Expected local selection, without consultation |
| `missing_endpoint`, `missing_service_token` | Service unconfigured; free core available |
| `authentication_failed`, `entitlement_denied` | Server rejected token or entitlement; local activation does not fix access |
| `quota_exceeded`, `request_conflict` | Quota exhausted or remote reservation pending/conflicting; no automatic retry |
| `provider_timeout`, `transport_error`, `http_error` | Remote result unavailable; budget may have been consumed |
| `invalid_response`, `low_confidence`, `continuation_not_recommended` | Recommendation rejected locally |
| `decision_limit` | Consultation budget exhausted; local limits remain |
| `retry_limit`, `transition_limit`, `authorization_blocked` | Workflow blocked; do not escalate the model or bypass authorization |

Telemetry remains opt-in and uses an allowlist of identifiers, stages, recommendation outcomes, stable codes, generic provider, latency, counter, and observed usage. It excludes authentication tokens, payloads, prompts, raw responses, and exception text. The historical `decisions` table and summary field remain for compatibility; they represent strategy observations separate from workers. Unverified costs and remote model remain null. Do not add strategy usage to worker totals. Interrupted calls may be absent from local observations.

`status` and `summary` query snapshots without synchronizing sources or proving a process is alive. Use `sync`/`watch` only when authorized to update publication. Session-filtered summaries keep strategy null when no association is demonstrated. Activation does not change global collection.

## Distribution

`public-manifest.json` lists permitted files and the status bar subset. Both installers use `public_package.py`, reject invalid paths and selected symlinks, and include the existing public license. Unknown files are not copied. The explicit list is the artifact boundary; `.gitignore` does not control distribution. The service is not another skill, is not included in these artifacts, and requires separate private operation.
