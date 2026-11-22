# Private strategy service verification

Date: 2026-11-06.

## Result

The public skill and separate private service were verified locally. The public suite passed 128 tests. The private suite ran 21 tests: 20 passed and one explicitly gated provider live smoke was skipped. A separate named execution confirmed that `test_vendored_strategy_contract_matches_public_source_when_available` passed without skipping.

Final instrumented runners set `MODEL_ROUTER_DECISIONS_LIVE=0`, supplied an invalid canary service origin and a noncredential token, and supplied the public checkout through `MODEL_ROUTER_PUBLIC_ROOT`. They patched the default urllib HTTP transport to reject and count external attempts, collected ResourceWarnings, and forced garbage collection before checking results. Both runs recorded zero default HTTP transport calls and zero SQLite ResourceWarnings. No API key or paid model call was needed.

Earlier GREEN execution exposed ResourceWarnings from three legacy test connections. Allocation traces identified `tests/test_telemetry.py`; explicit connection closing corrected the fixtures without changing their assertions. Independent review also identified inherited service credentials in workflow tests and a missing automated public/vendor comparison. Both test-only findings were fixed, reverified and independently re-reviewed. No concrete production blocker remained in the review.

## Coverage

- Legacy routing, explicit scope/context and forced `economy/low` for test authoring, test execution and operations.
- Disabled strategy, deterministic fallback, eligible agent/step selection, malformed responses, evidence and completion, pending reservations, retry/call/transition limits and authorization blocks.
- Neutral protocol binding, numeric validation, bounded HTTPS transport, redirects and safe errors.
- Both actual installers in temporary locations, file allowlists, selected symlink rejection, exclusion of unknown files and inclusion of the existing license.
- Private authentication, expiry/revocation/capability checks, quota concurrency, idempotent replay/conflict, pending state after restart and failure accounting.
- WSGI request/response handling without a socket; mocked official typed provider answers and HTTP transport.
- Byte equality between the public protocol and the private vendored module.

## Source separation

The private development Git root is the sibling `../model-router-private`, outside this public Git root. Its original 13-artifact snapshot was compared by SHA-256 before commercial source/reference removal. Four additional bytecode caches were separately preserved, compared and removed from the public checkout. Private inventory files remain in the private root. No remote, commit or publication was created.

The public tree contains generic workflow/state/protocol/transport and packaging code. Provider-specific questions, OpenAI transport and adaptation, server authorization and billing port remain in the private tree. Both public artifacts are built from `model-router/public-manifest.json`, rather than recursive copies.

## Reproduction

Public checkout:

```sh
rtk proxy env MODEL_ROUTER_DECISIONS_LIVE=0 python3 -m unittest discover -s tests -v
```

Private checkout, setting the path of the public checkout explicitly for the optional synchronization test:

```sh
rtk proxy env MODEL_ROUTER_DECISIONS_LIVE=0 MODEL_ROUTER_PUBLIC_ROOT=/path/to/public-checkout python3 -m unittest discover -s tests -v
```

Without that public-root variable, the standalone private suite explicitly skips the comparison; the service itself never imports the public checkout at runtime. The live provider smoke requires a separate explicit opt-in and server API key and can incur cost. It was not enabled here.

## Limits

These tests establish local mocked behavior, not account availability, a paid API call, real Codex worker delegation, production load, remote deployment or payment verification. The development launcher is loopback-only; production HTTPS hosting has not been deployed. The local private repository has no automatically configured remote, so this verification does not assert the privacy of any GitHub repository or audit historical publication.

Agents.ai remains the intended future commercial integration. Its public site describes an upcoming marketplace; no official billing/webhook contract was established. The billing port is intentionally unconnected, no active entitlement is shipped, and operator-managed development rights are not purchase evidence. Payment integration remains outstanding.

Worker dispatches used explicit requested model/effort according to policy; actual backend identity was not independently verified. No global settings, plugins, authentication or permissions were changed.
