# Local Windows bridge workflow — Phase 3

See [Phase 5 operations and pending live gates](breeze-operations.md) for current
setup and recovery instructions. Earlier scope descriptions below refer to their original phase.

Implemented with mock verification only. No VPS access, live API/database request,
actual import, deployment, UI change or commit is part of this phase.

## Runtime boundary

The server-only Python client reuses Phase 1 CollectionRequest, ResultManifest and
verify_result. It uses httpx with certificate verification enabled, a fixed HTTPS
origin, redirects disabled and proxy-environment settings ignored. HTTP status and
exception text are converted to safe errors rather than forwarded.

The coordinator reads authoritative stock identity through a local read-only
PostgreSQL session. All price writes are performed exclusively by the existing
scripts/import_breeze.py subprocess. The frontend's PostgreSQL pool is unchanged
and remains read-only. Phase 2 VPS code is unchanged.

TanStack gets three server functions, without UI changes:

- startHistoricalCollection({stock_id, from_date, to_date, replacement_policy?})
- readHistoricalCollection(operation_id)
- resumeHistoricalCollection(operation_id)

Start/resume use POST and the existing CSRF middleware. Keep this development
application local-only; these actions are not a public multi-user authorization
system. All UI data access still belongs behind the existing data-source boundary
when collection controls are added in a later phase.

## Private configuration

Root ignored .env (or server environment) supplies DATABASE_URL for the approved
127.0.0.1:5440/stock_research database, BREEZE_BRIDGE_URL and BREEZE_BRIDGE_TOKEN.
The URL must be an HTTPS origin without userinfo, path, query or fragment. No URL
is accepted from the browser. The local client does not require Breeze API keys
or session tokens, and those fields are ignored by its settings model.

Optional LOCAL_BREEZE_STORAGE_DIR defaults to ignored data/breeze-local inside this
repository. It must be a dedicated absolute private directory. Apply a private
Windows ACL; POSIX mode 0700 is enforced elsewhere. The store refuses to adopt an
unmarked nonempty directory. It retains original requests and operation metadata
but no credential values. A hash binds operations to the bridge origin/principal.

The frontend environment example adds LOCAL_BREEZE_COLLECTION_ENABLED=false and
STOCK_RESEARCH_PROJECT_ROOT. Leave collection disabled until private configuration
and HTTPS are ready for separately authorized use. Never prefix credentials with
VITE_. The frontend's DATABASE_URL is deliberately not inherited by the Python
pipeline; root .env supplies its approved database connection.

The launcher derives fixed .venv/Scripts/python.exe and scripts/local_breeze.py
paths from the server-configured project root (venv bin/python on POSIX). Commands
are fixed argument arrays; payloads use JSON stdin. Preparation/status have a 15s
deadline and 64 KiB output cap. Background workers run hidden with shell disabled;
they can finish across frontend restarts. No browser-controlled path or shell
argument is used. Raw child output/errors are not returned to the browser.

## Operation lifecycle

1. Validate one UUID and a completed-day range of at most 1097 calendar days. Read
   UUID/NSE/ISIN/legacy BSE metadata locally using a read-only connection and a 5s
   query deadline. Only the existing RELIANCE mapping is supported.
2. Generate separate operation/job UUIDs and a random idempotency key. Save the
   original CollectionRequest and metadata before remote submission. Repeated
   preparations reuse an existing nonfailed operation for the same stock/range/policy.
3. GET the original remote job before every POST. Submit only the saved request/key.
   A lost POST response triggers reconciliation using that same UUID. Resume may
   resubmit the identical request/key after a 404 only within 30s of the initial
   attempt. Older uncertainty requires review because remote idempotency can expire.
   A known accepted job returning 404 is never automatically resubmitted.
4. Poll queued/running status with a finite deadline. Remote failures/interruption
   never import. Transient network/503/polling errors retain waiting_retry state.
   Resume continues the same job instead of inventing new IDs or keys.
5. Bind completed status and result manifest to the saved job, stock and range.
   Stream CSV to a private temporary file, count bytes and compute SHA256. Ignore
   remote filenames, Content-Disposition and Location. Reject compressed, oversized,
   incomplete or mismatched data. After bounded file parsing, Phase 1 verify_result
   checks the complete contract, exchange/source, OHLCV, dates and duplicates.
6. Publish only verified data under a fixed work/history.csv name, alongside the
   result manifest. Persist importing before invoking the existing importer with
   original request, result manifest and explicit replacement policy.
7. Importer timeout/failure or a crash at the importing boundary becomes
   attention_required. Commit outcome requires local review; no automatic repeat
   import or policy escalation occurs. Completed operations are not rerun.
8. Clean up only that checked operation's generated work directory. Retain original
   request, job ID/key, verified result manifest and safe operation result. Downloads
   interrupted by a crash restart from byte zero with the same job. OS leases prevent
   duplicate local workers; separate state locks avoid Windows read/replace races.

Local states: prepared, submitting, queued, running, downloading, verified,
importing, completed, waiting_retry, failed, attention_required. Status detects a
released worker lease and marks unfinished work retryable, or importing work uncertain.
Browser results contain IDs, states, policy, timestamp, rows processed and safe error;
they omit paths, keys and the Python-only result manifest.

## Importer policy

Default reject is always passed explicitly. replace-breeze or replace-any is used
only when selected in the original request; resume cannot change policy. The
existing importer retains conflict checks, transaction rollback, upserts, metadata
and timestamp handling. There is no second importer or frontend database write.

The fixed importer subprocess receives only its database setting and basic OS
environment, not bridge/Breeze credentials. Credentials never appear in argv.
rows_processed means validated input count, including identical Breeze rows skipped
by the importer, rather than newly inserted row count.

## Timeouts, recovery and limits

Defaults: connect 5s; HTTP request/read 15s; overall download 120s; poll interval 2s;
polling window 1800s; importer 120s; CSV cap 2,000,000 bytes. Exact configuration
names are in root .env.example. A network read can consume its idle timeout before
an elapsed overall deadline is observed.

Operation metadata is retained for review with a 1000-record admission limit.
Automatic metadata expiry and an administrative resolution UI are not implemented.
Attention-required imports need manual database review. Do not bypass them by
creating another operation or changing policy. Bridge origin/token changes block
recovery against a different principal. Remote 409 conflicts are reported rather
than adopting some other job. Corrupt/orphaned preparation metadata fails safely
and needs review; it is not silently deleted or assigned a new identity.

Phase 4 includes frontend collection controls and automatic data refresh. Bulk
support, additional mappings and live validation remain outside this scope. TLS,
actual imports and charts require separately authorized live validation.

## Offline checks

```powershell
uv run --no-sync python -m pytest tests/unit/test_local_breeze.py -q
uv run --no-sync ruff check src tests scripts
$env:RUN_LOCAL_READ_TESTS = '0'
Set-Location frontend
bun run test
bun run typecheck
```
