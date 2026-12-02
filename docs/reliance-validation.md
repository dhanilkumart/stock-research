# RELIANCE three-year daily OHLCV validation

See [Phase 5 operations and pending live gates](breeze-operations.md) for current
setup and recovery instructions. Earlier scope descriptions below refer to their original phase.

## Scope and execution state

- NSE-listed stocks only. Breeze is the primary historical source.
- Initial symbol: NSE RELIANCE; verified Breeze code: RELIND.
- Dated preparation window: 2023-11-28 through 2026-11-27, inclusive.
- Existing local PostgreSQL: 127.0.0.1:5440/stock_research.
- Offline sample export/import tests are implemented. Live collection, actual
  PostgreSQL import, and charts backed by Breeze history remain unverified.
- No live API calls, VPS access, bulk ingestion, frontend changes, new databases,
  deployment, or commits are part of this preparation.

The database's full stock count is not the NSE coverage count. A stock is eligible
only when its existing nse_symbol is non-null and nonblank. Preserve existing stock
rows; do not delete or reidentify stocks to narrow the collection universe. BSE-only
rows are excluded from future collection, with no BSE mapping/provider work.

## Gate 1: offline tests — runnable now

From the Windows project root:

```powershell
uv run --extra dev pytest tests/unit/test_breeze.py tests/unit/test_breeze_transfer.py -q
```

These tests block real network/database connections and use temporary sample CSVs.
They verify parsing, NSE identity, source attribution, decimal precision, SHA256,
duplicate handling, repeated upserts and transaction rollback. Sample values are
test fixtures only; never import them into the application or claim real coverage.

## Gate 2: collect and transfer actual data — later manual action

Follow [the manual CSV workflow](breeze-vps.md):

1. Generate the manifest by reading the existing RELIANCE identity locally.
2. Transfer that manifest to the approved VPS using verified SSH/SCP.
3. Configure Breeze credentials in the ignored VPS environment file.
4. Run export --check-config, then the actual export only when ready and authorized.
5. Record SHA256, requested dates, returned count, and actual first/last dates.
6. Transfer CSV back, compare hashes, run local --validate-only and --dry-run.

Missing credentials or SSH access must not trigger a fallback provider, mock data,
guessed symbol, local Breeze request, or an attempt to set up another database.

## Gate 3: local database validation — after the real CSV exists

Before writing prices, record the existing RELIANCE count, dates, and provider counts.
Import the validated file, record them again, then repeat the same import and confirm
that row count, OHLCV, scraped_at and provenance are unchanged. Identical Breeze
rows are skipped. Other overlaps reject the entire import by default; an explicit
reviewed replacement policy is required. Actual replacements refresh scraped_at
and replace old provider payloads with Breeze transfer provenance.

The importer must match CSV UUID + NSE symbol + ISIN to the existing stock, retain
source='breeze', and use UNIQUE(stock_id, trade_date). Existing CSV identity metadata
is retained for compatibility; no other exchange data is requested. There must be no
duplicate daily keys, null OHLCV, nonpositive prices, negative/fractional volume,
or high/low inconsistencies. Invalid input must leave existing prices unchanged.

The manual workflow includes read-only SQL for coverage and invalid rows. Record
the actual returned dates, not just the requested range. Do not fill gaps or infer
missing sessions from weekdays alone: exchange holidays, listing history and provider
availability must be distinguished. A short series is not full three-year coverage.

## Gate 4: historical performance reconciliation — actual stored prices

Use a local SQL client against the approved database only. This read-only reference
selects the first/last available closes inside the same requested range as the UI:

```sql
WITH prices AS (
  SELECT trade_date, close
  FROM daily_prices
  WHERE stock_id = (SELECT id FROM stocks WHERE nse_symbol = 'RELIANCE')
    AND trade_date BETWEEN DATE '2023-11-28' AND DATE '2026-11-27'
), first_price AS (
  SELECT * FROM prices ORDER BY trade_date ASC LIMIT 1
), last_price AS (
  SELECT * FROM prices ORDER BY trade_date DESC LIMIT 1
)
SELECT f.trade_date AS start_date, f.close AS start_close,
       l.trade_date AS end_date, l.close AS end_close,
       (l.close-f.close)/f.close*100 AS return_pct
FROM first_price f CROSS JOIN last_price l
WHERE f.trade_date < l.trade_date;
```

Compare actual dates/prices/return to the Historical Performance screen, allowing
only display rounding. Check greater-than, less-than and between thresholds around
the observed return, plus industry/status/latest-price filters. Also select dates
on a nontrading session and verify that both SQL and UI choose records inside the
range. Empty or single-day history must not yield invented multi-day returns.

Prices and returns are unadjusted for splits/bonuses. A large discontinuity must be
reported; it must not be silently repaired or presented as ordinary market return.

## Gate 5: existing chart and UI — after actual import

Open the locally running application. Keep the existing design and implementation.

- Find RELIANCE from Dashboard, All Stocks, and global search; open the same stock.
- Compare chart first/last dates and latest OHLCV against actual stored records.
- Test 1Y, 3Y, All, and Custom ranges. With only three years, 5Y must display the
  available subset without synthesizing earlier prices or claiming five-year coverage.
- Test cursor-centered wheel zoom, drag/pan, arrow keys, +/- zoom and reset.
- Switch line/candlestick views and volume; verify tooltip O/H/L/C/V values.
- Verify hovered summaries, responsive layout and modal close/reopen behavior.
- Confirm missing QVT/SWOT stays an empty state; do not generate substitute analysis.

Record observed results and any browser errors. Prior mock-chart checks do not
substitute for these real-history checks.

## Exit criteria before requesting a wider batch

Report requested vs actual dates, rows, missing coverage, checksums, duplicate count,
repeat-import results, SQL/UI performance reconciliation and chart interaction results.
Only then propose an NSE-only batch of 20 existing stocks. Do not run that batch or
full-market ingestion during preparation. No BSE coverage work is required.
