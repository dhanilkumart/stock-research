# Phase 5 local integration audit

## Scope and evidence

Audited the existing Windows frontend/server functions, local coordinator/client,
bridge job manager, isolated collector, CSV/manifest validation, importer and
refresh boundary. All verification uses mocks, synthetic candles and temporary
storage. No live API, real database import/write, VPS access, deployment, commit
or push occurred. Collection remains disabled by default. Frontend database
permissions, schema, source mapping and UI design are unchanged. The original
Lovable repository remains clean and untouched.

Baseline HEAD: `88a7c5b1ebabe209f24f500536dea0e87b46a232`. Implementation includes
pre-existing uncommitted work; HEAD is not a deployable Phase 5 release identifier.
A 215-file starting fingerprint inventory distinguishes the changes below from
earlier phases. No baseline source/configuration files were deleted.

## Confirmed defects and fixes

1. An unresolved import could be bypassed by preparing another operation after
   stock metadata, bridge principal, policy or overlapping requested dates changed.
   Admission now blocks these alternatives for importing/attention-required work,
   and blocks active same-range identity changes. It scans every record before
   returning an earlier matching completed operation, so that record cannot hide
   a newer uncertain overlap. Exact safe recovery retains its original identity.
2. Client-close or work-directory cleanup failures could prevent saving the final
   outcome, including after a successful import. Final state is persisted first;
   cleanup is independent and best-effort. A final persistence failure retains the
   durable importing marker and therefore requires review instead of replay.
3. The server-side Python result boundary did not bind status/resume replies to
   the requested operation UUID or prepare replies to stock/policy. The browser
   also did not check resumed operation UUID or returned replacement policy.
   These mismatches now fail closed, do not launch a worker/adopt a different
   reference, and cannot publish a misleading successful refresh.
4. An unknown error code loaded from private bridge metadata could be echoed in
   the public response. It is now clamped to the existing safe failure vocabulary.

CSV/request/manifest formats and provider replacement contracts remain unchanged.
The reduced deployment dependency group addresses a packaging gap without changing
the architecture or installing a separate runtime on the development machine.

## Files changed in Phase 5

Runtime fixes:

- src/stock_research/local_breeze/coordinator.py
- src/stock_research/bridge/jobs.py
- frontend/src/data/breeze-local.server.ts
- frontend/src/hooks/use-historical-collection.ts

Tests:

- tests/unit/test_local_breeze.py
- tests/unit/test_breeze_bridge.py
- tests/unit/test_breeze_runtime.py (new source-only release smoke test)
- frontend/src/test/breeze-local.test.ts
- frontend/src/test/historical-collection.test.tsx

Configuration and documentation:

- pyproject.toml and uv.lock (isolated cross-platform breeze-bridge dependency group)
- docs/breeze-operations.md (new operational runbook)
- docs/breeze-phase5-review.md (this report)
- docs/breeze-bridge.md
- docs/breeze-local.md
- docs/breeze-vps.md
- docs/reliance-validation.md

Build/test caches are generated locally and ignored. Environment files/templates,
database pool, adapters, importer, other providers and original Lovable source
were not changed by Phase 5.

## Verification

The new in-process HTTP integration tests run the real bridge/job manager,
BridgeClient, coordinator and CSV verification together. Collection and import
are mocked; lost POST, polling and download responses each recover with one
remote submission and one importer invocation. Regression tests cover admission
bypasses, older completed matches concealing uncertain work, cleanup failures,
unexpected importer crashes, IPC identity/policy mismatch and browser recovery.

Existing suites cover authentication, idempotency conflicts, queue/worker leases,
restart recovery, expired/missing artifacts, manifest/CSV tampering, importer
timeout, safe errors and transactional replacement policies using fake storage
or database objects. The source-only release smoke test copies the documented
files to temporary storage and blocks database/provider SDK imports and network
connections during server construction. The exported locked dependency group
contains no psycopg, dhanhq or unrelated application scraping packages.

Production build passed with collection explicitly false. Eight public JavaScript
assets contained zero occurrences of the private credential/configuration markers
BREEZE_API_KEY, BREEZE_API_SECRET, BREEZE_SESSION_TOKEN, BREEZE_BRIDGE_TOKEN,
DATABASE_URL and node:child_process. This supplements server-only import boundaries;
it does not claim a live penetration test or inspect real secret values.

Final verification results:

| Check | Result |
|---|---|
| Python unit suite | 380 passed, 1 skipped (Windows user lacks symlink creation permission) |
| Frontend suite | 45 passed, 1 skipped (database-dependent test deliberately disabled) |
| mypy src/stock_research | Passed, 17 modules |
| Ruff src/tests/scripts | Passed |
| Ruff formatting, all five changed Python files | Passed |
| TypeScript typecheck | Passed |
| Prettier, all four changed frontend files | Passed |
| ESLint | 0 errors, 8 existing Fast Refresh warnings |
| Production build, collection disabled | Passed |
| uv lock --check / minimal group export | Passed |
| git diff --check | Passed; Git reports normal LF/CRLF notices for TOML/lock |

Build advisories remain for an existing ~684 KB client chunk and the existing
vite-tsconfig-paths plugin now overlapping Vite's built-in support. These were
not changed because they are unrelated to the collection integrity fixes.
Frontend checks used Node v25.7.0 and Bun 1.4.0. Tests use synthetic credentials
only; neither skipped test was bypassed to perform live I/O.

## Remaining limitations and live prerequisites

See [the operational runbook](breeze-operations.md) for exact configuration,
startup, future systemd/proxy examples, retention, backup and manual recovery.
No live deployment or data-readiness claim is made. Only NSE RELIANCE is mapped.
Local metadata cleanup and uncertain-import reconciliation remain manual. The
official SDK has its own transitive dependencies; account/session limits and
actual history completeness remain untested. Linux process/service behavior and
Windows symlink enforcement still need deployment/appropriate-host validation.
The existing holiday calendar has limited year coverage; review dates explicitly.

Before live collection: review this phase, authorize deployment and RELIANCE test,
select a reviewed commit/release with checksum, configure dedicated private service
storage/secrets/backups, establish trusted HTTPS/firewall/proxy and verify health
and authentication. Confirm registered VPS egress IP/session permissions, approved
local database/stock UUID and backups, resolve uncertain operations, review three
completed years and reject-policy conflicts, then enable collection explicitly.
Verify actual stored coverage/OHLCV/provenance/duplicates and chart refresh before
authorizing additional work. No full-market ingestion is authorized.

The legacy direct CLI/service remains: source references show its CLI and dedicated
tests still use it, while the new flow does not. External callers cannot be ruled
out by repository inspection; retirement requires separate evidence and review.
