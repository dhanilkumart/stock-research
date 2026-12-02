# Breeze operations and pre-live gates — Phase 5

Implementation is verified locally with synthetic responses only. Deployment,
HTTPS, ICICI authentication, actual history coverage, database imports and live
chart refresh remain unverified. These are future manual instructions; keep
collection disabled until explicit review and authorization.

## Boundaries and contracts

Windows browser → TanStack server functions → local Python coordinator → HTTPS
bridge → isolated collector → CSV v1/result manifest → local verification →
existing `scripts/import_breeze.py` → local PostgreSQL → stock data refresh.
Only the existing importer writes prices in this workflow. The frontend pool
remains read-only. The bridge imports no database client and has no DATABASE_URL.
Other existing providers and the retained legacy direct service have their own
write paths; they are not invoked by the bridge.

The original request fixes stock UUID, NSE symbol, optional ISIN/BSE metadata,
RELIANCE→RELIND mapping, dates and remote job UUID. The local operation UUID is
separate. One persisted idempotency key, explicit replacement policy and hashed
bridge origin/principal are retained across recovery. CSV v1 and manifest v1 are
unchanged. Verification binds request identity, requested/actual dates, row count,
byte length and SHA256, then validates every candle. Import repeats validation
and authoritative local stock mapping checks. Remote filenames are never used.

Reject is the default: identical Breeze records are no-ops, other overlaps abort
the transaction. Replace-breeze permits only Breeze replacement; replace-any
explicitly permits other providers. Replacement updates provenance and scraped_at;
identical rows retain their timestamps. No missing prices are fabricated.

## Windows setup and startup

Use Python >=3.12, uv and the repository's existing Node/Bun toolchain. Future
setup commands, from the main repository, never the original Lovable repository:

```powershell
Set-Location 'D:\Dhanil\Git Repositeries\stock-research-aspp\stock-research'
uv sync --extra dev --extra bridge --frozen
$env:RUN_LOCAL_READ_TESTS = '0'
uv run --no-sync python -m pytest tests/unit -q
Set-Location frontend
bun install --frozen-lockfile
bun run typecheck
bun run test
bun run build
bun run start
# For development use bun run dev instead of build/start.
```

Root ignored `.env`: approved importer DATABASE_URL for
127.0.0.1:5440/stock_research, BREEZE_BRIDGE_URL (HTTPS origin only), and
BREEZE_BRIDGE_TOKEN. No Breeze SDK credentials are needed on Windows for this flow.
Frontend ignored `.env`: its existing read-only DATABASE_URL, absolute
STOCK_RESEARCH_PROJECT_ROOT, LOCAL_BREEZE_COLLECTION_ENABLED=false. See the root
and frontend `.env.example` files for names and optional limits. Never put secrets
in VITE_ variables. Do not create another database or modify other containers.
Only after live approval, explicitly enable the server-side flag and restart.

## Minimal bridge release

The cross-platform `breeze-bridge` dependency group contains Starlette, Uvicorn,
Pydantic, pydantic-settings, Click and breeze-connect plus locked transitives.
It excludes psycopg, Dhan SDK and unrelated scraping packages. The existing
`bridge` extra remains available for full local development. No Linux-only
dependency or running VPS is required for local tests.
The official SDK still brings pandas/NumPy and its HTTP/socket dependencies;
"minimal" here excludes unrelated application packages, not SDK requirements.

The future release must come from a reviewed commit containing these changes.
Record `git rev-parse HEAD` and the release checksum before deployment. The current
working tree is uncommitted: `git archive HEAD` can omit implementation files.
Phase 5 does not create a commit or a deployable committed release.
The inspected baseline HEAD is `88a7c5b1ebabe209f24f500536dea0e87b46a232`;
it is not asserted to contain this working-tree implementation.

Required files, preserving relative paths:

- pyproject.toml, uv.lock, scripts/run_breeze_bridge.py
- src/stock_research/__init__.py and bridge/*.py
- src/stock_research/ingestion/__init__.py
- src/stock_research/ingestion/adapters/__init__.py and breeze.py
- src/stock_research/ingestion/breeze_collector.py, breeze_transfer.py, breeze_prices.py
- src/dastock/__init__.py, models/__init__.py and models/dhan.py
- This guide and docs/breeze-bridge.env.example

The transfer module imports the policy module; its database imports are lazy and
unused by the bridge. DhanCandle is a shared validation model, not a provider SDK.
Do not package frontend, local coordinator state, migrations, database dumps or
environment files. After manually placing the approved release on the VPS:

```sh
cd /opt/stock-research-breeze
uv sync --only-group breeze-bridge --no-install-project --frozen
.venv/bin/python scripts/run_breeze_bridge.py --help
```

Do not run the reduced sync in the development .venv: it intentionally excludes
full application dependencies. The launcher inserts src directly. SDK credentials
are loaded only by the isolated collector; server import does not authenticate.

## Future service environment and HTTPS

Deployment remains manual and pending. Use a dedicated unprivileged account,
private state and private root-owned service environment file. Required names:
BREEZE_BRIDGE_TOKEN (independent random ASCII token, 32–256 non-whitespace
characters), BREEZE_BRIDGE_STORAGE_DIR, BREEZE_API_KEY, BREEZE_API_SECRET and
BREEZE_SESSION_TOKEN. Use docs/breeze-bridge.env.example for all limits. Only the
bridge token is shared with Windows. No DATABASE_URL on the VPS. Do not print
credentials, session-generation output or raw SDK diagnostics. Session renewal
is manual. Verify the registered VPS egress IP 189.72.146.40 before live requests.

Example future systemd unit; adjust dedicated paths/account after manual review:

```ini
[Unit]
Description=Stock Research Breeze bridge
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=stock-research-breeze
Group=stock-research-breeze
WorkingDirectory=/opt/stock-research-breeze
EnvironmentFile=/etc/stock-research-breeze-bridge/bridge.env
ExecStart=/opt/stock-research-breeze/.venv/bin/python scripts/run_breeze_bridge.py --host 127.0.0.1 --port 8765
StateDirectory=stock-research-breeze-bridge
StateDirectoryMode=0700
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/stock-research-breeze-bridge
KillMode=control-group
TimeoutStopSec=310
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Set storage to /var/lib/stock-research-breeze-bridge. Protect the environment file
with mode 0600 when systemd loads it as root. Use one process/store/worker, no
reload or multiple Uvicorn workers. Control-group termination and Linux parent-death
protection address orphan collectors; Linux deployment behavior is not live tested.

Use a dedicated HTTPS hostname and trusted certificate, proxying only to loopback
8765. Firewall that port from external access. Example location in the dedicated
TLS virtual host (certificate/DNS setup remains a separate deployment prerequisite):

```nginx
location / {
    client_max_body_size 8k;
    client_body_timeout 10s;
    proxy_pass http://127.0.0.1:8765;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Authorization $http_authorization;
    proxy_connect_timeout 5s;
    proxy_read_timeout 30s;
    proxy_send_timeout 30s;
    proxy_cache off;
    access_log off;
}
```

Do not change other applications' services or virtual hosts. No permissive CORS
is necessary: browsers call the local application, not the bridge. This is one
trusted principal; keep the local application private. Public application hosting
would require a separate authentication/security review.

Future checks, without submitting history:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now stock-research-breeze-bridge
sudo systemctl status stock-research-breeze-bridge --no-pager
curl --fail http://127.0.0.1:8765/health
sudo journalctl -u stock-research-breeze-bridge --since '1 hour ago'
# After reviewing active jobs:
sudo systemctl restart stock-research-breeze-bridge
```

Check the configured HTTPS hostname's /health separately. Health is public and
does not verify SDK login. Job endpoints require Bearer authentication. For manual
authenticated checks use a private 0600 curl config; never tokens in URLs, argv,
shell history or logs. Do not enable header/body/SDK debug logging.

## Lifecycle and recovery

Remote: queued, running, completed, failed. Admission returns immediately.
Only validated completed results are downloadable. Defaults: queue 8 plus one
running, 1000 records, body 8192 bytes, CSV 2 MB, inclusive range 1097 days,
collector 300 seconds/attempt, two attempts, pacing at least one second and
terminal retention 86400 seconds. Retention is configurable up to seven days.
Only transient request failures/timeouts retry. Authentication, empty windows,
invalid candles and conflicting duplicates fail without retries. Account activity
outside this worker and SDK login requests are outside its pacing/quota control.

Restart marks queued/running jobs failed/interrupted, never automatically resumes.
Completed files are reverified; missing/tampered files fail safely. Corrupt metadata
or unsafe storage fails closed. Expired metadata loses its idempotency record.
The local client does not resubmit an accepted job that has disappeared.

Local: prepared, submitting, queued, running, downloading, verified, importing,
completed, waiting_retry, failed, attention_required. waiting_retry permits explicit
resume with the original key/request/policy/principal. Lost submission responses
are reconciled before same-key retry. Downloads restart at byte zero. Browser
refresh retains its operation reference; server metadata remains authoritative.
Only active states poll. Completed imports invalidate history/bounds/performance
and stock-list consumers without page reload. Rows processed is validated input
count, including identical Breeze rows skipped, not newly inserted rows.

An importer timeout/crash can occur after commit. attention_required never replays
automatically. Worker leases prevent concurrent runs. Changed identity, policy,
principal or overlapping dates cannot bypass an unresolved import. Credential
rotation blocks normal recovery: reconcile outstanding work before rotating.
Final outcomes are saved before best-effort cleanup; private leftovers may remain
if cleanup fails. Local metadata has no automatic expiry and caps at 1000 records.

For uncertain imports: disable collection, establish whether the importer still
runs, preserve request/operation/manifest evidence, and back up local PostgreSQL.
Obtain authorization for a read-only comparison of UUID, dates, OHLCV, source,
CSV SHA provenance and scraped_at. Determine whether the entire transaction
committed or rolled back. Do not delete metadata, change policy or rerun blindly.
Agree manual reconciliation only after evidence and a backup plan. There is no
automatic/admin resolution command yet; this audit does not inspect/write the DB.

## Logs, backups and protection

SDK output and bridge access logs are suppressed. Safe lifecycle errors are in
the systemd journal; job metadata contains safe errors/attempts/times. Windows
operation.json contains safe state/error information. Detached workers discard
stdout/stderr; no dedicated worker log file is created. Inspect private metadata
without enabling raw HTTP, environment, SDK or database diagnostic dumps.

Stop the bridge before backing up/restoring the complete store: ownership marker,
pacing file, UUID metadata, CSVs and manifests together. Encrypt backups and
preserve ownership/private modes. Never merge stores or restore while running.
Retention can remove evidence; snapshot before expiry when needed. Back up
credentials separately in encrypted secret storage. Token loss/rotation affects
ownership/recovery. Back up local operation metadata and PostgreSQL consistently.
A stale restored importing marker remains uncertain until database review.

## Pending prerequisites before first live collection

1. Review changes; explicitly authorize deployment and one RELIANCE live test.
2. Select a reviewed commit/release, record exact commit/checksum, install only
   the lightweight Python release, and verify source/dependency import closure.
3. Configure private service/storage/backups, HTTPS certificate, isolated reverse
   proxy/firewall; verify health and unauthorized-request rejection.
4. Configure secrets privately and verify ICICI session, permissions and registered
   egress IP. None has been tested in this audit.
5. Confirm approved local database, authoritative RELIANCE UUID, read-only frontend
   pool and importer permissions; back up existing data and resolve uncertain work.
6. Choose three completed years within 1097 days, ending before today IST. Review
   the calendar's limited year coverage and provider overlap; keep reject policy.
7. Enable explicitly, collect RELIANCE only, verify manifest, stored OHLCV/date
   coverage/provenance/duplicates, repeat safety and actual chart refresh.
8. Review evidence before any further stocks. Full-market ingestion is unapproved;
   only the existing single RELIANCE mapping is supported.

## Legacy direct path

Retain scripts/run_breeze.py and ingestion/breeze.py. Reference inspection finds
the CLI importing ingest_breeze and dedicated test_breeze.py service/CLI coverage.
The bridge/coordinator/frontend do not invoke it; it is excluded from the minimal
release. It remains a separately invoked direct-to-DB path with its existing
execution restrictions. Consider retirement separately after accepted live
bridge/import validation and confirmation of external callers. Repository search
cannot prove that external automation does not still use it.
