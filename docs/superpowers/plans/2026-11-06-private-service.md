# Private strategy service implementation plan

**Specification:** `docs/superpowers/specs/2026-11-06-premium-boundary-design.md`, with the user's explicit choice of a private service and Agents.ai as the intended future payment/distribution platform.

**Goal:** Keep the free skill independent of proprietary code while integrating a separately developed private Decisions service. Deliver local source, tests and operational documentation; do not publish, deploy, configure global tools or claim that payment integration exists.

**Architecture:** The public workflow owns eligibility, deterministic routing, state, evidence and fallback. A versioned neutral strategy protocol connects it to a private service. The service owns OpenAI questions/transport/adaptation, server-side access rights, quota and idempotency. A separate billing port can later consume verified marketplace events; unknown webhook/payment contracts must not be invented.

**Stack:** Python 3.11+ standard library, SQLite, unittest. One existing skill; no SDK, framework or independent orchestrator.

## Boundaries and preservation

Private development root is the sibling `../model-router-private`, outside this public Git tree. A completed operations contract preserved 13 existing artifacts under `legacy_snapshot/`, with equal source/copy SHA-256 values recorded in `migration-inventory.json`. A local Git repository was initialized without commits or remotes. No claim of GitHub privacy, deployment or past publication audit follows from that.

Only after checking the preservation inventory may implementation remove the old commercial source files from the public tree. Test authoring migrates old Decisions-specific tests, already preserved, into separate public and private suites. Preserve the existing user changes in router/telemetry/policy while adapting them. Public LICENSE remains unchanged. Do not rely on .gitignore to enforce artifact boundaries.

## Public interfaces

- `scripts/workflow.py`: `load_config(policy)`, `validate_plan(plan, policy)`, `select_next(plan, policy, state_path, *, strategy=None, dry_run=False, telemetry_project=None, execution_mechanism=None)`, `record_outcome(plan, state_path, outcome)`.
- `scripts/workflow_state.py`: existing operational State/digest mechanics, with concurrency and read-only dry-run guarantees preserved.
- `scripts/strategy_contract.py`: `Strategy` Protocol with `recommend(request) -> dict`; `ContractError`, `StrategyError`; `validate_request(request) -> dict`, `validate_response(response, request) -> dict`, `number`, `parse_usage`, generic stage/error constants for telemetry. This module is self-contained and vendor-neutral.
- `scripts/remote_strategy.py`: `RemoteStrategy(timeout_seconds=8, *, endpoint=None, opener=None).recommend(request) -> dict`. Read endpoint from argument or `MODEL_ROUTER_SERVICE_URL`, token only from `MODEL_ROUTER_SERVICE_TOKEN`. HTTPS only; reject userinfo/query/fragment, redirects, oversized bodies and malformed JSON. Disable implicit proxy inheritance. One HTTP attempt, stable error codes, no token in errors/state/telemetry. URL is an explicit service base origin; append `/v1/recommendations` once.
- `scripts/public_package.py`: `copy_public_package(source, destination, *, bundle=False)`. Explicit `public-manifest.json` lists allowed relative files and statusbar subset. Reject absolute/traversal paths, duplicates, missing required files and symlinks in selected paths. Unknown files and external symlinks must never be copied. Include the existing root LICENSE in both installed artifacts. Both installers use this helper rather than copytree/globs.

`workflow.py` reuses existing engine and CLI behavior, replacing OpenAI-aware payloads with neutral requests. `router.py` and telemetry must not import commercial modules, contain provider questions or depend on OpenAI response schema. Remove public `decisions.py`, `decisions_adapter.py`, `decisions_provider.py`, `decisions_state.py` after preservation. Rename public reference/examples to generic strategy/workflow usage. Old commercial implementation plan is preserved privately; replace its public content with a short historical pointer to the new approved architecture, so it no longer publishes premium implementation details.

New default public config is `[strategy]`: `enabled=false`, `provider="remote"`, `timeout_seconds=8`, `minimum_confidence=0.65`, `fail_mode="fallback"`, `max_decisions_per_task=12`, `max_retries_per_stage=2`, `max_transitions=24`; endpoint comes from environment or explicit optional config. Continue accepting old three-table policies and legacy `[decisions]` settings without importing a premium implementation; legacy model is a deprecated ignored provider hint, never an execution model override. Reject ambiguous simultaneous strategy/decisions tables. Missing remote credentials/endpoint produces safe deterministic fallback. Existing `route` / `run --task` remain network-free. Preserve `--decisions` and `--no-decisions` as workflow activation aliases, add generic aliases if useful. Activation never grants server access.

## Wire contract, version 1

Request has exact fields: `version` (integer 1), `request_id` (UUID string from persisted reservation), `capability` (`decisions.next_step`), `context`, `candidates`.

Context has exact fields: `objective` (approved sanitized summary, maximum 1000 chars), `outcomes` (integer counts for accepted, failed, rejected, authorization_blocked), `attempts` (nonnegative integer), `assessment_requested` (boolean). Never include instructions, task contracts, acceptance text, worker prompts, filesystem paths, credentials or raw test output.

Candidates are 1..100 objects with exact fields `id` (opaque indexed ID), `stage`, `task_type`, `complexity`, `mechanism`. They are already filtered against dependencies, authorization and real tool capabilities. Candidate count/body size must be bounded safely; do not send an unbounded Cartesian product.

Response has exact fields: `version`, `request_id`, `capability`, `selected_candidate`, `confidence`, `assessment`, `usage`, `cost`. Bind version/request/capability and chosen candidate to the exact request. Reject unknown fields, fake numeric booleans, nonfinite values, invalid ranges and a remote model/command/permission field. `confidence` is null or official provider confidence in [0,1]. Assessment exact keys are `proceed_probability`, `quality_score`, `quality_confidence`, each null or [0,1]. Private adapter normalizes score to [0,1] based on its rubric; do not claim calibrated confidence. Usage is null or exact nonnegative integer input_tokens/output_tokens/total_tokens with consistent total. Cost stays null; no invented prices. Remote result never implies worker completion or model verification.

Initial unique candidates avoid remote calls unless a significant outcome needs assessment. Failed retries remain on the same contract and selected agent within caps. Preserve reservation-before-request, request-budget-before-network, DAG eligibility, explicit outcome acknowledgement and expected-RED evidence semantics. Auth failure of the premium service permits only the normal free fallback; a project authorization block stays blocked. Never dispatch pending reservations again, finish prematurely or execute a native task in the parent/CLI silently.

## Private interfaces

Private code lives only at `../model-router-private/service/`, with tests at its `tests/`.

- `service/app.py`: `Service(config_path, store, strategy, *, clock=None)`; `handle(method, path, headers, body) -> (status:int, headers:dict, body:bytes)`; `create_app(service)` returns a WSGI app.
- `service/config.py`: `load_config(path) -> dict`, strict external configuration parsed on each request so revocation/expiry applies before replay. Missing/invalid config fails closed.
- `service/store.py`: `Store(path)` with atomic reservation, completion/failure and per-client/per-entitlement counters. Idempotency binds client + request ID + canonical body digest. No payload or secret logging. An unresolved pending attempt cannot trigger another upstream call after restart.
- `service/decisions_strategy.py`: `DecisionsStrategy(provider=None).recommend(request) -> dict`; build official typed questions from neutral candidates and context, call provider, validate official response, map to neutral protocol.
- `service/openai_provider.py` and `service/openai_adapter.py`: preserve/migrate official transport and typed answer validation privately. Endpoint is fixed `POST https://api.openai.com/v1/decisions`, model `gpt-6-luna`, OPENAI_API_KEY only in server environment. No HTTP retries. Choice, predicate and score retain distinct documented meanings. Provider refusal or malformed answers cannot become successful recommendations.
- `service/billing.py`: vendor-neutral future billing port only. Do not implement Agents.ai webhooks, checkout or payment validation without an official documented contract. No public grant endpoint or environment-based production authorization bypass.
- Vendor the self-contained public `strategy_contract.py` under `service/vendor/`, preserving origin/license and exact content. Service has no runtime dependency on a sibling source checkout. Tests compare the shared contract semantics/version; updates must deliberately synchronize the vendored public module.
- `service/__main__.py`: explicit local stdlib WSGI launcher bound to loopback, behind an operator-managed HTTPS reverse proxy for production. No service is started by this implementation task. Local code is not a deployed commercial service.

External JSON configuration schema:

```json
{"clients":[{"client_id":"customer-1","token_sha256":"<64 lowercase hex chars>","revoked":false,"entitlements":{"decisions.next_step":{"id":"grant-1","valid_from":"2026-11-06T00:00:00Z","expires_at":"2026-12-06T00:00:00Z","max_attempts":100,"revoked":false}}}]}
```

Only a cryptographic hash of a high-entropy bearer token is stored. Use constant-time comparison, reject duplicate client IDs/token hashes and validate timestamps/limits strictly. Credentials must never be accepted from request body or query params. Server rights are administered in development until the future verified purchase adapter exists; that is not proof of payment. No active credential/grant is shipped by default.

Service ordering: enforce method/path/body bounds -> authenticate -> validate neutral request -> verify active capability/validity/revocation -> look up idempotent reservation -> check and reserve quota atomically -> commit before upstream -> recommend once -> validate response -> persist response/failure. Replay requires current authorization and identical digest, does not consume quota again. Quota is per client and explicit entitlement ID; failed upstream attempts consume quota because cost may have occurred. Concurrent/pending calls return stable conflict; never retry silently. Bound client-facing response and error bodies and do not expose exception text.

HTTP error codes: 400 invalid_request, 401 unauthorized, 403 entitlement_denied, 409 idempotency_conflict/request_in_progress, 413 request_too_large, 429 quota_exceeded, 502 provider_failed, 504 provider_timeout. Unknown paths/methods return 404/405 without invoking the strategy. No production debug routes or self-service grant creation.

## Sequential contracts and acceptance

1. `private-source-preservation`: operations/low/economy/gpt-6-luna/low. **Completed:** 13 hashes verified, originals unchanged, local private Git initialized without remote.
2. `private-boundary-test-authoring`: test_authoring/high/economy/gpt-6-luna/low. Write public generic workflow/protocol/remote/package tests and private service/provider/adapter tests; replace previously preserved public Decisions-specific tests. Do not execute tests or modify production. Cover all original Decisions requirements plus source separation, both installers, no premium imports, authorization/expiry/revocation/capability/quota, idempotency/conflicting request/pending-after-crash, fake response/secret sanitization and shared protocol. Optional live test requires explicit environment flag and key in private suite only.
3. `private-boundary-red`: test_execution/low/economy/gpt-6-luna/low. Execute both new suites and legacy baseline without edits or paid calls. Separate missing-feature failures from existing regressions.
4. `private-boundary-implementation`: implementation/high/strong/gpt-6-astra/high. Implement public extraction, private service, generic telemetry, manifests, docs and physical source separation. Read but do not author/execute tests or operations. Remove only preservation-verified old commercial artifacts; preserve all unrelated changes. No remote publication/deployment/global configuration changes.
5. `private-boundary-green`: test_execution/low/economy/gpt-6-luna/low. Run full public/private suites with API network mocked; installed-bundle tests use temporary destinations. No actual API/paid worker calls.
6. `private-boundary-review`: review/high/strong/gpt-6-astra/high. Read-only whole diff and private service review. Check hidden source leaks, policy bypass, concurrency and docs accuracy. Fix confirmed findings through scoped contracts and reverify.

For every contract, dispatch records include instructions and acceptance criteria; requested parameters do not verify actual backend. Do not automatically escalate models.

## Review focus

- Private source outside public tree and absent in both actual installed bundles, not merely ignored by Git.
- Free code can run with no OpenAI library, credentials or premium module on sys.path.
- Payment flags in modified local code cannot grant server rights; revocation/expiry applies even to cached results.
- Quota and pending idempotency survive concurrency/restarts; no unsafe retry on ambiguous upstream results.
- Legacy policy/CLI, native context, scope and statusbar behavior preserved; no new global installation or configuration side effects.

## Progress

- [x] Service architecture chosen explicitly; current source preserved and inventory checked.
- [x] Public/private tests authored and RED recorded: 94 legacy tests passed; four new public modules and three private test modules fail to import their missing implementations. No paid calls.
- [x] Public protocol/workflow and private service implemented locally.
- [x] Both installers constrained by manifest; preservation-verified commercial source removed from public tree.
- [x] Full suites GREEN and independent review complete: 128 public tests passed; private suite ran 21 tests with 20 passed and one explicitly gated live smoke skipped. Instrumented runs recorded zero default HTTP transport calls and zero SQLite ResourceWarnings. The shared-protocol test was also confirmed by name with no skip.
- [ ] Agents.ai payment integration — blocked on an official platform contract; not part of a claimed completed integration.

References verified: https://developers.openai.com/api/docs/guides/decisions and https://developers.openai.com/api/reference/resources/decisions/methods/create . Agents.ai publicly describes its marketplace as upcoming at https://agents.ai/ ; no webhook/payment contract was established.

### Implementation review notes

Implementation completed with requested gpt-6-astra/high (backend unverified). Two test-authoring defects detected statically were corrected in a separate test-only contract: opaque candidate IDs are distinct from local selected-agent IDs, and private score fixtures now agree with their weighted distributions. The raw fixture score is 2.78; the synthetic evenly split extrema report half the maximum index. Production validation was preserved.

Implementation worker notes: requested `gpt-6-astra/high`; backend not independently verified. Production, packaging and documentation were edited without executing tests, builds, services or paid calls. Subsequent test-only corrections, execution and independent review were separate contracts. Agents.ai remains an unimplemented billing port, without speculative provider endpoints.

Static file inspection also found four pre-existing commercial bytecode caches. A separate economy/low operations contract preserved all four with matching hashes in the private snapshot, recorded `premium-cache-inventory.json`, and removed only the verified public originals.

Independent production review found no concrete production blockers. Its two test-only findings were corrected and re-reviewed: inherited service credentials are isolated in workflow tests, and a private optional test compares the vendored protocol with the public source. Three legacy SQLite test connections were also explicitly closed after allocation traces identified their ResourceWarnings. Final instrumented execution used inherited service canaries, blocked default HTTP transport, forced live tests off, and supplied the public root for the protocol check. See `docs/verification/private-service.md` for evidence and limitations.
