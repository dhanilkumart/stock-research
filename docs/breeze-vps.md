# Manual Breeze CSV collection and local PostgreSQL import

See [Phase 5 operations and pending live gates](breeze-operations.md) for current
setup and recovery instructions. Earlier scope descriptions below refer to their original phase.

The optional [Phase 2 HTTP bridge](breeze-bridge.md) reuses this collector/contract.
The manual commands below remain supported; the Windows bridge client is not yet
implemented and no deployment/live requests are authorized by these instructions.

## Scope and current state

The agreed target is **NSE-listed stocks only**, with three calendar years of
historical daily OHLCV and ICICI Breeze as the primary source. No BSE provider,
BSE symbol mapping, BSE ingestion, or real-time collection is in scope.
For the dated example below, request 2023-11-28 through 2026-11-27 (the most recent
completed weekday before 2026-11-28). Actual available trading dates must be checked
after export; missing dates are never interpolated. Adjust both dates together for
a later collection date.

This first workflow deliberately enables only RELIANCE on NSE (Breeze RELIND).
The existing CSV version 1 retains its legacy bse_code identity column for backwards
compatibility; that column does not enable any BSE collection. Existing database
rows are preserved. No full-market or 20-stock ingestion is enabled by these commands.

Use the [RELIANCE validation checklist](reliance-validation.md) before widening
collection. All commands involving the VPS or live collection below are manual
instructions for later; they are not authorization to execute during local preparation.

Development and tests are local only. No live Breeze requests, VPS access,
deployment, database writes, schema changes, or frontend edits were performed
for the transfer implementation. The sample tests use temporary files and a
transactional database fake, not stock_research or stock_research_test.

## Commands and files

- `scripts/prepare_breeze_manifest.py`: reads the existing local stock UUID,
  NSE symbol, ISIN and BSE code into a small JSON file. No database writes.
- `scripts/export_breeze.py`: VPS-only SDK collection to a validated CSV. It
  needs only the three Breeze credentials, not DATABASE_URL or DB connectivity.
- `scripts/import_breeze.py`: local file validation and transactional import.
  It never authenticates to Breeze, and needs no Breeze credentials.
- `src/stock_research/ingestion/breeze_transfer.py`: shared CSV validation,
  atomic file publishing, manifest handling, identity verification and import.
- Existing `scripts/run_breeze.py` remains available as the older direct-to-DB
  ingestion path. It is not used in this transfer workflow.

The existing `pyproject.toml` and `uv.lock` provide all dependencies: standard-library
CSV avoids adding pandas/Parquet dependencies. Use Python >=3.12 and uv. The collector
reuses the existing Breeze adapter, which loads the SDK only when making explicit
VPS requests. The importer reuses StockRepository and its existing conflict key.

## 1. Prepare the real stock identity on Windows

These are manual instructions; do not run them against another project's database.
The ignored root `.env` must retain the approved local connection:

```dotenv
DATABASE_URL=postgresql://stock_research:<existing-password>@127.0.0.1:5440/stock_research
```

In PowerShell:

```powershell
Set-Location -LiteralPath 'D:\Dhanil\Git Repositeries\stock-research-aspp\stock-research'
uv sync --extra dev --frozen
uv run python scripts/prepare_breeze_manifest.py --only-symbol RELIANCE --output data/breeze/reliance-stock.json
```

This fails instead of inventing an identity if no unique RELIANCE row exists.
The output file is not a credential. Keep data files beneath ignored `data/`.
Existing outputs are never overwritten; use a new filename for a fresh manifest.

## 2. Transfer the manifest manually

Manually place the reviewed Python project and lockfile on the approved VPS.
No frontend or PostgreSQL deployment is needed. On the VPS, create `data/breeze`
under that project directory. Then, from Windows, use your existing SSH configuration:

```powershell
# Replace VPS_USER and /path/to/stock-research with your actual configured values.
scp .\data\breeze\reliance-stock.json VPS_USER@189.72.146.40:/path/to/stock-research/data/breeze/reliance-stock.json
```

Use a previously verified SSH host key; do not disable host-key checking. No public
PostgreSQL port or SSH database tunnel is required for this file-based workflow.

## 3. Configure and export on the VPS (manual, not executed here)

Confirm the VPS has the registered public egress IP 189.72.146.40. The adapter
blocks requests on Windows, but cannot prove a Linux machine's egress IP.
Put only these collector credentials in the VPS project's ignored root `.env`:

```dotenv
BREEZE_API_KEY=
BREEZE_API_SECRET=
BREEZE_SESSION_TOKEN=
```

The session token is the API_Session obtained through the official ICICI login
flow, passed to `generate_session`. Refresh it when expired. Do not put secrets in
CLI arguments, print SDK objects/responses, or transfer your Windows database password
to the collector. The CSV exporter does not need it.

```sh
cd /path/to/stock-research
chmod 600 .env
uv sync --frozen
# Entirely offline: verifies settings, manifest and output path, not authentication.
uv run python scripts/export_breeze.py --stock-file data/breeze/reliance-stock.json --from-date 2023-11-28 --date 2026-11-27 --output data/breeze/reliance-3y.csv --check-config
# Actual requests: run manually only when ready, from the approved VPS.
uv run python scripts/export_breeze.py --stock-file data/breeze/reliance-stock.json --from-date 2023-11-28 --date 2026-11-27 --output data/breeze/reliance-3y.csv
sha256sum data/breeze/reliance-3y.csv
```

The exporter prints the actual first/last trading dates, row count, and SHA256.
Record the hash via the authenticated SSH session. All returned candles are validated
before publishing the CSV. A temporary file is flushed and atomically published;
existing destination files are refused, including concurrent creation. Use a local
filesystem supporting hard links (NTFS/ext4); unsupported filesystems fail safely.
A failed download or invalid/empty response does not publish a completed CSV.
No database connection occurs on the VPS, even if DATABASE_URL happens to be set.

## 4. Transfer the CSV and validate on Windows

```powershell
Set-Location -LiteralPath 'D:\Dhanil\Git Repositeries\stock-research-aspp\stock-research'
scp VPS_USER@189.72.146.40:/path/to/stock-research/data/breeze/reliance-3y.csv .\data\breeze\reliance-3y.csv
Get-FileHash -Algorithm SHA256 -LiteralPath .\data\breeze\reliance-3y.csv
$ExportHash = 'PASTE_THE_SHA256_REPORTED_BY_THE_VPS_EXPORT'
# File validation only: no database or API access.
uv run python scripts/import_breeze.py --input data/breeze/reliance-3y.csv --sha256 $ExportHash --validate-only
# Read-only local stock-identity verification; no price writes.
uv run python scripts/import_breeze.py --input data/breeze/reliance-3y.csv --sha256 $ExportHash --dry-run
```

SHA256 checks transfer integrity, not the financial accuracy or authenticity of a
file from an untrusted source. SCP plus the independently recorded remote hash is
recommended. Do not overwrite an earlier downloaded file unintentionally.

## 5. Import locally and verify idempotence

Only after the file/hash and dry-run pass:

```powershell
uv run python scripts/import_breeze.py --input data/breeze/reliance-3y.csv --sha256 $ExportHash
# Repeating the exact command safely exercises the existing upsert key.
uv run python scripts/import_breeze.py --input data/breeze/reliance-3y.csv --sha256 $ExportHash
```

Both manifest preparation and import reject database targets other than loopback
port 5440, database `stock_research`. Neither creates a database, container, stock
identity, or schema object. `stock_research_test` and other project databases are
not used. The importer validates the entire file before connecting, then verifies
stock UUID + NSE symbol + ISIN + BSE code inside the write transaction. A mismatch
aborts before upserts. A database error rolls back all price writes in that import.

The existing UNIQUE(stock_id, trade_date) key prevents duplicate rows across
imports. The default replacement policy is now `reject`: new dates are inserted;
identical existing Breeze OHLCV rows are untouched; any other overlap rejects the
entire transaction before writes. Even equal prices attributed to another provider
require explicit replacement. The schema stores one bar per stock/day, not per provider.

After reviewing conflicts, `--replacement-policy replace-breeze` permits corrections
only to existing Breeze rows. `--replacement-policy replace-any` explicitly permits
replacement of another provider's rows as well. Run `--dry-run` with the same policy
first. Replacement does not retain the former OHLCV version; archive/review it before
opting in. No live replacement is authorized by these instructions.

Inserts and actual replacements set `scraped_at` to the import's UTC timestamp and
replace `raw_payload` with Breeze provenance (provider, exact input CSV SHA256 and
replacement policy). This removes stale payloads from the previous provider. Exact
repeat imports do not update any fields, including timestamp/provenance. Invalid
input never overwrites valid data. Rows outside the file remain unchanged. There is
no delete/truncate step and no schema change. The Breeze-only writer takes a table
write lock inside the transaction to prevent a concurrent writer inserting a key
between conflict checking and upsert; keep imports to one stock per file.

After a live manual import, use your normal local SQL client to verify:

```sql
SELECT count(*) AS rows, min(trade_date) AS first_date, max(trade_date) AS last_date
FROM daily_prices WHERE stock_id = (SELECT id FROM stocks WHERE nse_symbol='RELIANCE')
  AND source='breeze';
SELECT stock_id, trade_date, count(*) FROM daily_prices
GROUP BY stock_id, trade_date HAVING count(*) > 1;
SELECT count(*) AS invalid FROM daily_prices
WHERE stock_id = (SELECT id FROM stocks WHERE nse_symbol='RELIANCE')
  AND (open IS NULL OR high IS NULL OR low IS NULL OR volume IS NULL
    OR open <= 0 OR high <= 0 OR low <= 0 OR close <= 0 OR volume < 0
    OR high < greatest(open,close) OR low > least(open,close));
```

Compare count/date coverage before and after the repeated import. Gaps remain gaps;
listing dates, holidays and unavailable provider history can shorten coverage. The
unchanged frontend already reads these rows. Manually verify RELIANCE's chart and
OHLCV tooltip after importing actual data; this task did not simulate live chart data.

## CSV contract and validation

Format version 1 has exact columns:

```text
format_version,stock_id,nse_symbol,isin,bse_code,exchange,broker_code,source,requested_from,requested_to,trade_date,open,high,low,close,volume
```

One stock/request range per file. Prices are decimal strings preserving precision;
volume must be a nonnegative integer within BIGINT bounds. Prices must be finite,
positive, fit NUMERIC(14,4), and satisfy low <= open/close <= high. Required fields,
canonical ISO dates, requested bounds, future dates, broker mapping and source are
checked on export and import. Wrong/extra/duplicate headers and malformed rows fail.
Identical repeated dates are deduplicated and reported; conflicting daily values
reject the entire file. No fabricated prices, inferred OHLC, or currency conversions.
BSE metadata is preserved solely to cross-check the existing stock identity.

### Optional request and result manifest contract

CSV v1 and the original stock JSON manifest are unchanged. Old manual commands
still work without a sidecar. For a verifiable job, save a `CollectionRequest`
locally **before** collection; do not reconstruct local intent from a downloaded
result. It contains exactly:

```json
{
  "job_id": "00000000-0000-4000-8000-000000000001",
  "stock": {
    "stock_id": "EXISTING_LOCAL_STOCK_UUID",
    "nse_symbol": "RELIANCE",
    "isin": "EXISTING_LOCAL_ISIN_OR_NULL",
    "bse_code": "EXISTING_LOCAL_METADATA_OR_NULL"
  },
  "requested_from": "2023-11-28",
  "requested_to": "2026-11-27"
}
```

The identity placeholders above must come from the real stock manifest. For example,
after creating that manifest, prepare a new request on Windows without DB writes:

```powershell
$StockIdentity = Get-Content -Raw -LiteralPath .\data\breeze\reliance-stock.json | ConvertFrom-Json
$Request = [ordered]@{
  job_id = [guid]::NewGuid().ToString()
  stock = $StockIdentity
  requested_from = '2023-11-28'
  requested_to = '2026-11-27'
}
$RequestPath = Join-Path (Get-Location) 'data\breeze\reliance-request.json'
# CreateNew refuses to replace a previous request; retain it for local verification.
$RequestStream = [System.IO.File]::Open($RequestPath, [System.IO.FileMode]::CreateNew)
try {
  $RequestBytes = [System.Text.UTF8Encoding]::new($false).GetBytes(($Request | ConvertTo-Json -Depth 5))
  $RequestStream.Write($RequestBytes, 0, $RequestBytes.Length)
} finally { $RequestStream.Dispose() }
```

Transfer the request alongside the stock manifest using the same verified SSH/SCP
workflow. The VPS export adds these optional paired arguments to the existing command:

```sh
uv run python scripts/export_breeze.py --stock-file data/breeze/reliance-stock.json --from-date 2023-11-28 --date 2026-11-27 --output data/breeze/reliance-3y.csv --request-file data/breeze/reliance-request.json --result-manifest data/breeze/reliance-3y.result.json --timeout-seconds 300
```

The result JSON contains `manifest_version=1`, `csv_version=1`, `job_id`, `stock`,
`requested_from`, `requested_to`, `actual_from`, `actual_to`, `row_count`,
`file_size` (exact bytes), and lowercase `sha256`. Row count means unique validated
candles. Actual date bounds describe availability, not proof of complete sessions.
All export arguments must agree with the saved request before collection starts.

The CSV is published first and the result manifest last as the completion marker.
Two files cannot be atomically published together: an interruption can leave an
orphan CSV without a result manifest. Such a pair is incomplete; inspect it and use
new output names for a retry. Neither existing output is automatically overwritten
or deleted. A completed pair must pass verification before any import.

Transfer both result files back. Keep using the **original Windows request file**:

```powershell
uv run python scripts/import_breeze.py --input data/breeze/reliance-3y.csv --request-file data/breeze/reliance-request.json --result-manifest data/breeze/reliance-3y.result.json --validate-only
uv run python scripts/import_breeze.py --input data/breeze/reliance-3y.csv --request-file data/breeze/reliance-request.json --result-manifest data/breeze/reliance-3y.result.json --dry-run
# Later, after review, the same command without --dry-run imports under policy=reject.
```

`--sha256` remains supported independently and can be supplied in addition to the
sidecar pair. Result verification compares every manifest field with the original
request and decoded CSV, including job ID, full identity, range, actual bounds,
row count, exact byte size and checksum, before a database connection. SHA256 alone
is not authentication; keep SSH verification until an authenticated bridge exists.

### Completed-day and window policy

Both collection and CSV validation reject requested end dates on or after today
in IST. Current-day candles are rejected even after market close because finality
is not established. Use a prior completed trading session, never silently clamp a
requested range. A downloaded older CSV remains valid as time advances.

Any empty historical API window aborts the whole collection, including an empty
window following valid data. No output is published. This is deliberately strict:
a holiday-only tail or a pre-listing interval may legitimately be empty, but must
be reviewed rather than silently treated as full coverage. Nonempty windows can
still contain gaps; exchange-calendar completeness remains a later validation task.
Identical candles are deduplicated; conflicting dates always reject collection/import,
regardless of the database replacement policy.

### Isolated collector execution

The exporter now starts `stock_research.ingestion.breeze_collector` using the same
Python interpreter. Credentials pass through private stdin, not command arguments.
The child receives a restricted environment without DATABASE_URL or unrelated
provider credentials and never reads an environment file. SDK imports/authentication
and process-wide output suppression occur in that child. The parent emits only
allowlisted error diagnostics and never forwards child stdout/stderr on failure.

`--timeout-seconds` defaults to 300 (range 1–3600). Timeout kills and waits for the
collector before reporting failure; collection finishes before publishing any CSV.
`--check-config` remains offline and starts no child. The adapter retains its Windows
guard and pacing. Linux egress IP still needs manual verification. Do not invoke SDK
methods inside a concurrent application/HTTP process; use the isolated collector.
This implements no HTTP endpoints, queue, deployment or live requests.

## Offline tests and source limitations

```powershell
uv run --extra dev pytest tests/unit/test_breeze_transfer.py tests/unit/test_breeze.py tests/unit/test_breeze_contracts.py tests/unit/test_breeze_collector.py -q
uv run --extra dev pytest tests/unit -q
```

The small sample dataset is clearly synthetic test input and is never ingested into
the real application. Tests block socket and PostgreSQL connections. They exercise
export/file validation/import, precision, mapping rejection, duplicates, repeated
upserts, dry runs, no-overwrite publishing, malformed files and transaction rollback.

Breeze historical v2 supports daily NSE cash and a maximum 1,000 candles/request.
The adapter uses <=365 calendar-day windows, paces history calls at <=1/second and
makes no automatic retries. The official shared limits are 100 requests/minute and
5,000/day; authentication/security-master loading makes additional requests. Prices
are unadjusted for splits/bonuses. Live credentials, provider coverage and transport
remain unverified until you perform the manual VPS collection.

Official references:
- https://github.com/Idirect-Tech/Breeze-Python-SDK
- https://api.icicidirect.com/breezeapi/documents/index.html
