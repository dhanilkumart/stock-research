"""Breeze orchestration reusing existing identity, price repository and run tracking."""

from datetime import date

from dastock.db.client import PostgresClient
from dastock.identity.resolver import IdentityResolver
from dastock.pipeline.run_tracker import RunTracker
from stock_research.ingestion.adapters.breeze import BreezeAdapter, BreezeError
from stock_research.ingestion.breeze_prices import ReplacementPolicy, write_prices


def ingest_breeze(
    client: PostgresClient,
    adapter: BreezeAdapter,
    symbol: str,
    start: date,
    end: date,
    replacement_policy: ReplacementPolicy = "reject",
) -> int:
    if symbol != "RELIANCE":
        raise BreezeError("Only RELIANCE is enabled for the first Breeze test.")
    stock_id = IdentityResolver(client).resolve_stock("nse_symbol", symbol)
    if stock_id is None:
        raise BreezeError(
            "RELIANCE is missing from stocks. Populate its identity before ingestion."
        )
    candles = adapter.fetch_history(symbol, start, end)
    if not candles:
        raise BreezeError("No Breeze candles returned; existing prices left unchanged.")
    tracker = RunTracker(client, source="breeze", mode="historical", triggered_by="manual")
    tracker.start()
    try:
        # One transaction: validation completes first; database failures roll back all price writes.
        with client.connection.transaction():
            write_prices(client, stock_id, candles, replacement_policy=replacement_policy)
    except BreezeError:
        tracker.finish(
            "failed", error_summary="Breeze price conflict; write transaction rolled back"
        )
        raise
    except Exception:
        tracker.finish("failed", error_summary="Breeze write transaction rolled back")
        raise BreezeError("Breeze database write failed; all price writes rolled back.") from None
    for candle in candles:
        tracker.mark_item_ok(candle.trade_date.isoformat())
    tracker.finish("success")
    return len(candles)
