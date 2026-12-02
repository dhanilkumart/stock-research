# Stock Research â€” local development

Existing Python data pipeline and the preserved Lovable TanStack Start UI share
one PostgreSQL database at `127.0.0.1:5440/stock_research`.
No hosted Supabase account, REST gateway, or separate Python HTTP API is needed.

The application target is **NSE-listed stocks only**, with three calendar years of
daily OHLCV. ICICI Breeze is the primary historical source. BSE providers, BSE
symbol mapping, BSE ingestion, and real-time collection are outside scope. Existing
stock identities and historical data are retained unchanged.

## Run

1. Keep `POSTGRES_PASSWORD` and `DATABASE_URL` in the ignored root `.env`.
   The existing local environment is already configured. Do not replace its password.
2. `docker compose up -d --wait` starts the existing approved local service.
3. `uv sync --extra dev` installs the pipeline and development tools.
4. From `frontend/`, run `bun install --frozen-lockfile`, then `bun run dev`.
   Keep the same server-only `DATABASE_URL` in ignored `frontend/.env`.
5. Production: `bun run build` then `bun run start` from `frontend/`.

The database volume persists across container restarts. Do not use `docker compose down -v`.
The original five schema migrations are used unchanged. Initialization scripts run
only on a fresh volume; existing approved tables are already present.
`stock_research_test` is reserved and is not used or modified by this workflow.

## Populate actual data

Run from the project root:

```sh
uv run python scripts/bootstrap_identity.py --skip-funds
uv run python scripts/run_scan360.py
uv run python scripts/run_trendlyne.py --mode qvt --only-symbol RELIANCE
uv run python scripts/run_trendlyne.py --mode swot --only-symbol RELIANCE
```

Stock identity, industries, and public analysis require no source credentials.
Trendlyne may return unavailable analysis or reject requests; missing fields stay empty.
The frontend does not substitute generated data.

Historical OHLCV uses the existing Breeze CSV export/import workflow. See
[manual transfer commands](docs/breeze-vps.md) and the
[RELIANCE end-to-end validation checklist](docs/reliance-validation.md).
Only RELIANCE/NSE is enabled for the initial test. Current development and validation
are offline and local; the documented VPS collection is for a later manual step.
No bulk collection is authorized.

The existing Dhan adapter is retained for compatibility, but no additional provider
or exchange integration is planned. Do not run historical screens until real price
history has been collected and imported.

## UI data

TanStack Start server functions use parameterized, read-only PostgreSQL queries.
Credentials never use a `VITE_` prefix. Latest quotes use each stock's latest date;
trailing returns use the last available close on or before the calendar-year cutoff.
Historical screens resolve the first and last trading days **inside** the selected
range per stock, filter by latest price, and calculate returns in PostgreSQL.
Prices/returns are unadjusted for splits and bonuses. Incomplete OHLCV rows are
omitted from the chart; missing prices and analysis show placeholders/empty states.

All live data enters components through `frontend/src/data/stock-data-source.ts`.
Mock generators are retained as fixtures only and are not imported by live data code.
The original `../stock-research-ui` repository remains the untouched reference.

## Verify

```sh
uv run --extra dev pytest tests/unit
# Frontend directory:
bun run typecheck
bun run test
bun run build
```

Legacy GitHub scrape workflows are not part of the local development workflow;
they do not provide access to this local database.
