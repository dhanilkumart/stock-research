# Frontend historical collection — Phase 4

Collection remains disabled by default. No live API request, VPS access, database
connection or actual import was used for this implementation's tests/build.

## UI flow

The stock detail modal's existing Price History tab now offers Collect historical
data for NSE RELIANCE only. Other stocks display the current support restriction.
Controls use the existing buttons, date inputs, select, checkbox, typography and
colors; chart design is unchanged.

The server returns a public capability flag, supported symbols from the existing
Python mapping, the local range limit and date defaults. The offline capabilities
command reads neither credentials nor PostgreSQL. No VITE_ secret/config copy is
introduced. LOCAL_BREEZE_COLLECTION_ENABLED remains false unless explicitly set
on the local server. Missing capability/runtime configuration disables submission.

Dates default to the latest prior completed NSE session and the first scheduled
session on/after its three-year anniversary, within 1097 inclusive calendar days.
Today in IST is always excluded, even after market close, matching the existing
collector. The maintained endpoint-calendar snapshot covers 2023 and 2026; years
outside coverage require manual selection rather than guessed dates. It includes
published holidays, the revised 2023 Bakri Id date, Muhurat sessions and the 2026
budget Sunday. Exceptional future closures/openings require calendar maintenance.
This calendar only supplies request endpoints: actual returned dates remain
authoritative, and no prices/trading rows are synthesized.

NSE references used for the snapshot:

- [2023 capital-market holidays](https://archives.nseindia.com/content/circulars/CMTR54757.pdf)
- [2023 Bakri Id revision](https://archives.nseindia.com/content/circulars/CMTR57285.pdf)
- [NSE equity holiday schedule, including 2026 special-session note](https://www.nseindia.in/resources/exchange-communication-holidays)
- [2026 budget Sunday session](https://nsearchives.nseindia.com/content/circulars/CMTR72349.pdf)

Reject is the default replacement policy. Selecting either replacement option
shows its consequences and requires a separate acknowledgement. Previous prices
are not retained on replacement; replace-any also permits replacing other providers.
Resuming an existing operation retains its original policy and cannot escalate it.

## Lifecycle and persistence

The browser saves only input selections and an operation reference in localStorage,
before submission. No URL, token, database credential or filesystem path is stored.
After a refresh/reopen, the control reads the existing operation; it does not create
another job. If submission/launch response is uncertain, Recover saved request uses
the original selection. A known operation ID is preserved even when launching its
background worker fails. Browser storage must be available before starting work.

Prepared/submitting/queued/running/downloading/verified/importing are polled every
two seconds while the panel is mounted. Completed/failed/attention_required and
waiting_retry stop polling. A read failure also stops polling until Check saved
operation is explicitly selected. The UI never shows estimated percentage progress.

Resume existing operation is offered only for prepared/waiting_retry states, which
the existing backend permits. Completed and uncertain imports are never repeated.
Attention-required states disable further submission and display a manual database
review warning. Failed pre-import attempts can be explicitly started again; no
automatic retry or policy escalation occurs.

While an operation is active, its range/policy are locked. A synchronous action
guard prevents double clicks; persisted references and storage events coordinate
tabs. A coordinator defect allowing a second active operation through a changed
replacement policy was fixed: the same stock/date range now rejects policy forks
while the earlier operation is active or uncertain. OS worker leases and existing
bridge idempotency remain the final authority.

## Completion refresh

Only completed operations publish a price-data change. The local event is deduplicated
by operation ID and propagated across tabs. Reload subscribers refresh:

- Modal historical bars and dependent price/performance summaries.
- Shared stock quotes, lists and the open stock's header snapshot.
- Historical date bounds and the selected performance query.

Stock filters and explicit performance selections survive background refreshes.
Untouched default performance ranges follow refreshed bounds. Request generations
prevent old lists, bars, analytics or performance results overwriting newer data.
No full-page reload is needed. Untouched custom chart bounds advance with imported
history; edited bounds, chart type/period controls and the existing design remain.

The completed count is labelled input rows processed, including unchanged existing
Breeze rows. It is not labelled as newly inserted rows.

## Remaining limits

- Only the existing RELIANCE mapping; no bulk support or additional providers.
- Calendar snapshot requires updates beyond its reviewed coverage and for new
  exceptional sessions. Missing source history remains missing.
- Browser recovery requires reopening the corresponding stock's details. Clearing
  browser storage removes its UI reference, though local operation metadata remains.
- Attention-required imports still need manual resolution; there is no administrative
  resolution UI. An existing completed range/policy returns the retained operation.
  A new remote request for a retained completed payload can still receive bridge 409;
  the UI does not bypass idempotency or adopt another job.
- Real TLS/VPS collection, database transactions, corporate-action handling and
  visual browser checks against live data remain outside this offline phase.

## Verification

Frontend tests mock collection/query calls, cover each state and recovery path,
exercise stale-request guards and chart period/zoom behavior with synthetic test
fixtures, and never import those fixtures into PostgreSQL. The existing live database
test stays disabled. Python regressions cover policy-fork rejection and the offline
capabilities command. Production build requires no live services.

## Changed-file inventory

All paths below are relative to the main stock-research repository. The original
Lovable repository, adapter, VPS service, importer and read-only frontend pool were
not changed in this phase.

| Area | Files |
|---|---|
| Collection UI | frontend/src/components/stocks/HistoricalCollection.tsx (new) |
| Modal/header refresh | frontend/src/components/stocks/StockDetailModal.tsx; frontend/src/components/stocks/StockModalContext.tsx |
| Chart data reconciliation | frontend/src/components/charts/StockPriceChart.tsx |
| Lifecycle/reload hooks | frontend/src/hooks/use-historical-collection.ts (new); frontend/src/hooks/use-stock-refresh.ts (new); frontend/src/hooks/use-stock-list.ts |
| UI contracts/calendar | frontend/src/lib/collection.ts (new); frontend/src/lib/collection-dates.ts (new) |
| Data/server boundary | frontend/src/data/stock-data-source.ts; frontend/src/data/stock-functions.ts; frontend/src/data/breeze-local.server.ts |
| Performance recalculation | frontend/src/routes/performance.tsx |
| Frontend tests | frontend/src/test/historical-collection.test.tsx (new); frontend/src/test/collection-refresh.test.tsx (new); frontend/src/test/chart-import-refresh.test.tsx (new); frontend/src/test/stock-refresh-boundary.test.ts (new); frontend/src/test/breeze-local.test.ts |
| Local capability/policy guard | scripts/local_breeze.py; src/stock_research/local_breeze/coordinator.py; src/stock_research/local_breeze/client.py |
| Python regressions | tests/unit/test_local_breeze.py |
| Documentation | docs/breeze-frontend.md (new) |

Verification completed: frontend 42 passed / 1 live-database test skipped; targeted
Python 46 passed; TypeScript, targeted mypy, Ruff, formatting and production build
passed. Frontend lint has zero errors and eight existing Fast Refresh warnings.
Build reports the existing large-chunk/path-plugin advisories. Public client assets
were checked for private configuration/Node subprocess identifiers; none matched.
