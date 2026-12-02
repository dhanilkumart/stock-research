# Breeze HTTP bridge — Phase 2

See [Phase 5 operations and pending live gates](breeze-operations.md) for current
setup and recovery instructions. Earlier scope descriptions below refer to their original phase.

Implemented locally; no VPS deployment, live Breeze request or database import has
been performed. Windows client integration and frontend changes are not part of
this phase. The original manual CSV commands and direct ingestion entry point remain.

## Runtime boundary

The bridge is Python-only (Starlette/Uvicorn). It imports no PostgreSQL client,
application database settings or frontend code. It reuses `IsolatedBreezeCollector`,
`export_csv`, `CollectionRequest`, `ResultManifest` and `verify_result`. SDK work
executes in a child process, never a request thread. No database, Redis or Docker
service is introduced.

The existing project has a `bridge` extra for HTTP dependencies. Local verification:

```powershell
uv sync --extra dev --extra bridge --frozen
uv run --no-sync python -m pytest tests/unit/test_breeze_bridge.py tests/unit/test_breeze_collector.py -q
```

The extra adds the HTTP stack to the existing Python package. The base package still
declares other providers and psycopg; those packages are not bridge runtime imports
and no PostgreSQL server is installed/started by this service. The reduced `breeze-bridge` dependency group and manual release steps are in
[breeze-operations.md](breeze-operations.md).

## Configuration and manual startup

Use `docs/breeze-bridge.env.example` as a sanitized template. Set its variables in
the private service environment; the bridge does **not** load the application root
`.env`. Do not configure DATABASE_URL or any other provider credentials for it.
Tokens and Breeze keys must not be passed on the command line or in HTTP requests.

Required:

- `BREEZE_BRIDGE_TOKEN`: cryptographically random ASCII token, 32–256 characters,
  without whitespace. This is independent of all three Breeze credentials.
- `BREEZE_BRIDGE_STORAGE_DIR`: absolute path to a dedicated private directory.
- `BREEZE_API_KEY`, `BREEZE_API_SECRET`, `BREEZE_SESSION_TOKEN`: collector credentials.
  Their presence is checked at collection time; health is not a credential test.

Once manually configured **on the approved VPS**, the future startup command is:

```sh
uv run --extra bridge --frozen python scripts/run_breeze_bridge.py --host 127.0.0.1 --port 8765
```

This document is not authorization to run it or deploy. The adapter still blocks
Windows collection. Verify the VPS's registered egress IP manually before live use.

The launcher uses one server process, disables access logs and forwarded-header
trust, limits HTTP concurrency to 32, and caps incomplete HTTP headers at 16 KiB.
Bind loopback behind an administrator-configured HTTPS reverse proxy before remote
use. TLS/proxy/service deployment is not included here. Do not transmit bearer
tokens over public plaintext HTTP. Run under a dedicated OS account; environment
files need mode 0600. Linux storage must be mode 0700. Windows offline testing uses
inherited filesystem ACLs; do not interpret chmod as an ACL security guarantee.

## API contract

All routes except `GET /health` require exactly one:

```text
Authorization: Bearer <BRIDGE_TOKEN>
```

The configured token represents one service principal, not multiple users. Jobs are
bound to its hash. Token rotation intentionally prevents the new token reading old
jobs; download needed results before rotation. Every authorized holder of the same
token can access that principal's jobs. No tokens or key values enter metadata.

### GET /health

`200 {"status":"ok"}` if the store and worker are available; otherwise a safe 503.
Does not call Breeze, authenticate a session, or connect to any database.

### POST /v1/history-jobs

Requires `Content-Type: application/json` and one `Idempotency-Key` header matching
`[A-Za-z0-9_.:-]{8,128}`. Body is the existing Phase 1 CollectionRequest:

```json
{
  "job_id": "00000000-0000-4000-8000-000000000001",
  "stock": {
    "stock_id": "00000000-0000-4000-8000-000000000002",
    "nse_symbol": "RELIANCE",
    "isin": null,
    "bse_code": null
  },
  "requested_from": "2023-11-28",
  "requested_to": "2026-11-27"
}
```

UUIDs above illustrate shape only. Use the real existing local stock manifest,
retain the request locally before submission and generate a fresh job UUID. The
bridge validates identity structure, non-nil stock UUID, supported mapping, bounded
metadata, dates and range. It cannot establish database identity: authoritative
identity verification remains the local importer's responsibility. Only
RELIANCE/NSE (`RELIND`) is enabled. No current-day/future range is accepted.

Response: immediate `202` after atomic metadata acceptance, with `Location` and:

```json
{
  "job_id": "00000000-0000-4000-8000-000000000001",
  "status": "queued",
  "request": {},
  "created_at": "UTC timestamp",
  "updated_at": "UTC timestamp",
  "attempts": 0,
  "error": null,
  "result_manifest": null
}
```

`request` is the complete accepted request (omitted in this illustration).
The caller-supplied UUID is preserved for Phase 1 request/result binding and cannot
be reused for another job. Same idempotency key plus identical request returns the
existing job with 202, including completed/failed jobs. A changed request with the
same key returns 409. A matching stock/date payload under another key/UUID returns
409 while its earlier job is queued, running or completed. A failed payload can be
resubmitted with a new UUID and new key after review. Idempotency lasts for the
record retention period; an expired request may be collected again.

### GET /v1/history-jobs/{job_id}

Returns the same public envelope, with status `queued`, `running`, `completed` or
`failed`. Only completed jobs contain the full Phase 1 result manifest. Save that
manifest locally and verify it with the original request and downloaded CSV.
No extra manifest endpoint or archive format is necessary.

### GET /v1/history-jobs/{job_id}/result

Returns only a completed, revalidated CSV as `text/csv`. Headers include
`Content-Length`, `Content-Disposition`, `ETag`, `X-Checksum-SHA256` and
`X-CSV-Version`. Downloads accept no query parameters, paths or filenames.
UUID path parsing prevents traversal. Incomplete/failed jobs return 409; unknown or
other-owner jobs return 404. Revalidation failure changes the job to failed and
prevents download. Responses are bounded immutable byte snapshots, so retention
cannot invalidate an already-started response.

Protected responses use `Cache-Control: no-store` and `nosniff`. No browser CORS
access or frontend/client integration is implemented.

### Errors

```json
{"error":{"code":"queue_full","message":"Safe diagnostic"}}
```

401 authentication; 400 invalid headers/parameters; 408 body timeout; 413 body
limit; 415 media/encoding; 422 identity/date/schema; 409 duplicate/conflict/not-ready;
503 queue/retention/unavailable; generic sanitized 500 storage/internal failure.
No raw SDK, Pydantic input, database configuration or filesystem exception is
returned. Job failures likewise use allowlisted codes/messages only.

## Worker, persistence and recovery

1. Authenticate and validate before admission; atomically persist queued metadata.
2. One thread owns collection. A process-level filesystem lease prevents a second
   service using the same store; do not configure separate stores for parallel
   instances using the same Breeze account.
3. Wait for the shared persisted pacing deadline, set running and persist attempt.
4. Invoke the existing isolated collector, passing credentials via private stdin.
   The child's environment excludes database and unrelated provider settings.
5. Existing SDK authentication, request windows, pacing and validation run in that
   child. Export/CSV logic is reused, not duplicated. Graceful shutdown cancels,
   kills and reaps the child. Linux additionally uses a parent-death signal before
   SDK initialization so a killed server cannot leave an orphan collector running.
6. Publish CSV then result manifest using Phase 1 atomic helpers. Enforce size,
   checksum, request binding and manifest validation before atomically marking
   completed. Only that state permits download.
7. Persist a gap of at least one second after every attempt. Intra-job historical
   pacing remains in the adapter; across-job/retry pacing is shared by the manager
   and survives restarts. SDK authentication's internal requests are not controlled
   individually, and account usage by other programs is outside this limiter.

Default attempts: 2 total. Only `request_failed` and `collection_timeout` retry,
after the configured delay. Authentication/session failures, rejected requests,
invalid/conflicting candles and empty windows do not retry. Refresh expired session
credentials privately, restart the service, then submit a new request/key after
review. No automated login, token refresh, provider fallback or fabricated bars.

On startup all persisted queued/running jobs become failed/interrupted; they are
not automatically resumed. Completed artifacts are revalidated. Missing/corrupt
artifacts become failed. Unknown/corrupt job metadata or invalid storage markers
fail startup rather than being silently discarded. Startup adds a pacing gap.

Storage has a format marker and exclusive service lease. An existing nonempty
directory without the marker is refused. UUID subdirectories hold atomic metadata
and fixed per-attempt filenames; HTTP requests never supply filesystem paths.
Files are private and symlinks/junctions are refused on access. Failed attempt
artifacts are removed; terminal metadata/results expire after retention. Cleanup
also removes aged pre-acceptance orphan job directories, verifies containment and
never removes active jobs, the store root, or unrelated root filenames. Cleanup
runs periodically and during admission/status reads. Idempotency expires with the
record. A filesystem storage failure stops new acceptance and requires recovery.

## Default limits

All use the `BREEZE_BRIDGE_` prefix; see the template for exact environment names.

| Setting | Default |
|---|---:|
| Queued jobs (plus one running job) | 8 |
| Retained job records/orphans | 1000 |
| Request body | 8192 bytes |
| Request body deadline | 10 seconds |
| CSV result | 2,000,000 bytes |
| Inclusive date range | 1097 calendar days |
| Collector deadline per attempt | 300 seconds |
| Attempts | 2 |
| Gap between attempts/jobs | 1 second |
| Retry delay | 2 seconds |
| Terminal retention | 86400 seconds |

No daily account quota management, distributed workers or multi-user authentication
is implemented. Keep the manual workflow and RELIANCE live-validation gates. Real
VPS behavior, TLS, ICICI availability and actual history coverage remain unverified.
