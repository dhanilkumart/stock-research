"""Breeze-only replacement policy; other providers' repository behavior is unchanged."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from stock_research.ingestion.adapters.breeze import BreezeError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from dastock.db.client import PostgresClient
    from dastock.models.dhan import DhanCandle

ReplacementPolicy = Literal["reject", "replace-breeze", "replace-any"]


def write_prices(
    client: PostgresClient,
    stock_id: UUID,
    candles: Sequence[DhanCandle],
    *,
    replacement_policy: ReplacementPolicy = "reject",
    dry_run: bool = False,
    csv_sha256: str | None = None,
) -> None:
    """Caller owns the transaction. Preflight all conflicts before the first write.

    A table lock also protects absent keys from concurrent inserts by legacy writers.
    The initial single-stock workflow favors correctness over concurrent writes.
    """
    from dastock.db.repositories.stocks import StockRepository

    if replacement_policy not in ("reject", "replace-breeze", "replace-any"):
        raise BreezeError("Unknown price replacement policy.")
    if not dry_run:
        client.connection.execute("LOCK TABLE daily_prices IN SHARE ROW EXCLUSIVE MODE")
    rows = (
        client.table("daily_prices")
        .select("trade_date,open,high,low,close,volume,source")
        .eq("stock_id", str(stock_id))
        .in_("trade_date", [bar.trade_date.isoformat() for bar in candles])
        .execute()
        .data
    )
    existing = {date.fromisoformat(str(row["trade_date"])): row for row in rows}
    changes = []
    for bar in candles:
        previous = existing.get(bar.trade_date)
        if previous is not None:
            same = previous["source"] == "breeze" and all(
                previous[field] is not None
                and Decimal(str(previous[field])) == Decimal(str(getattr(bar, field)))
                for field in ("open", "high", "low", "close", "volume")
            )
            if same:
                continue  # True no-op, retaining scraped_at and provenance on repeat imports.
            allowed = replacement_policy == "replace-any" or (
                replacement_policy == "replace-breeze" and previous["source"] == "breeze"
            )
            if not allowed:
                raise BreezeError(
                    f"Existing price conflict on {bar.trade_date}; no prices written. "
                    "Review the data and select an explicit replacement policy."
                )
        changes.append(bar)
    if dry_run:
        return
    stamp = datetime.now(UTC)
    repository = StockRepository(client)
    for bar in changes:
        repository.upsert_daily_price(
            stock_id=stock_id,
            trade_date=bar.trade_date,
            open_=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=bar.volume,
            source="breeze",
            scraped_at=stamp,
            # Replace stale provider payload with truthful transfer provenance.
            raw_payload={
                "provider": "breeze",
                "csv_sha256": csv_sha256,
                "replacement_policy": replacement_policy,
            },
        )
