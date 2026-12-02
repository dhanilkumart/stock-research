"""Validated, versioned single-stock CSV transfer; no API or DB I/O on import."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from dastock.models.dhan import DhanCandle
from stock_research.ingestion.adapters.breeze import (
    BREEZE_CODES,
    BreezeError,
    parse_candle,
    validate_requested_range,
)
from stock_research.ingestion.breeze_prices import ReplacementPolicy, write_prices

if TYPE_CHECKING:
    from dastock.db.client import PostgresClient

FIELDS = [
    "format_version",
    "stock_id",
    "nse_symbol",
    "isin",
    "bse_code",
    "exchange",
    "broker_code",
    "source",
    "requested_from",
    "requested_to",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "volume",
]


class ExportSettings(BaseSettings):
    """The VPS collector needs no DATABASE_URL and never opens PostgreSQL."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    breeze_api_key: SecretStr | None = None
    breeze_api_secret: SecretStr | None = None
    breeze_session_token: SecretStr | None = None


class StockManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    stock_id: UUID
    nse_symbol: str
    isin: str | None = None
    bse_code: str | None = None

    def require_supported(self) -> None:
        if self.nse_symbol not in BREEZE_CODES:
            raise BreezeError("Only RELIANCE/NSE is enabled for this transfer workflow.")


class CollectionRequest(BaseModel):
    """Save locally before collection; never trust a downloaded manifest as the request."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    job_id: UUID
    stock: StockManifest
    requested_from: date
    requested_to: date

    @model_validator(mode="after")
    def valid_request(self) -> CollectionRequest:
        self.stock.require_supported()
        validate_requested_range(self.requested_from, self.requested_to)
        return self


class ResultManifest(CollectionRequest):
    manifest_version: Literal[1] = 1
    csv_version: Literal[1] = 1
    actual_from: date
    actual_to: date
    row_count: int = Field(gt=0, strict=True)
    file_size: int = Field(gt=0, strict=True)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def valid_coverage(self) -> ResultManifest:
        if not self.requested_from <= self.actual_from <= self.actual_to <= self.requested_to:
            raise ValueError("Actual coverage must lie within the requested range")
        return self


class HistoryCollector(Protocol):
    def fetch_history(self, symbol: str, start: date, end: date) -> list[DhanCandle]: ...


def read_request(path: Path) -> CollectionRequest:
    try:
        return CollectionRequest.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise BreezeError("Invalid original collection request.") from None


def build_result_manifest(raw: bytes, request: CollectionRequest) -> ResultManifest:
    transfer = decode_csv(raw)
    if (
        transfer.stock != request.stock
        or transfer.start != request.requested_from
        or transfer.end != request.requested_to
    ):
        raise BreezeError("CSV does not match the original collection request.")
    return ResultManifest(
        **request.model_dump(),
        actual_from=transfer.candles[0].trade_date,
        actual_to=transfer.candles[-1].trade_date,
        row_count=len(transfer.candles),
        file_size=len(raw),
        sha256=transfer.sha256,
    )


def verify_result(raw: bytes, manifest: ResultManifest, request: CollectionRequest) -> Transfer:
    """Bind every result field to local intent and to the exact downloaded bytes."""
    expected = build_result_manifest(raw, request)
    if manifest != expected:
        raise BreezeError("Result manifest/CSV does not match the original request or file.")
    return decode_csv(raw, manifest.sha256)


@dataclass(frozen=True)
class Transfer:
    stock: StockManifest
    start: date
    end: date
    candles: tuple[DhanCandle, ...]
    duplicate_rows: int
    sha256: str


def canonical_date(value: str) -> date:
    try:
        result = date.fromisoformat(value)
        if result.isoformat() != value:
            raise ValueError
        return result
    except (TypeError, ValueError):
        raise BreezeError("Invalid ISO trading/request date in transfer file.") from None


def read_manifest(path: Path) -> StockManifest:
    try:
        result = StockManifest.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise BreezeError(
            "Invalid stock manifest; generate it from the existing local stocks table."
        ) from None
    result.require_supported()
    return result


def atomic_write_new(path: Path, data: bytes) -> None:
    """Publish a fully-written file atomically, refusing existing destinations."""
    path.parent.mkdir(parents=True, exist_ok=True)
    name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            name = temp.name
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        os.link(name, path)  # Same filesystem; atomic and never replaces an existing file.
    except FileExistsError:
        raise BreezeError("Output already exists; use a new filename.") from None
    except OSError:
        raise BreezeError(
            "Could not publish export file; check destination permissions/filesystem."
        ) from None
    finally:
        if name is not None:
            Path(name).unlink(missing_ok=True)


def encode_csv(stock: StockManifest, start: date, end: date, candles: list[DhanCandle]) -> bytes:
    stock.require_supported()
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    for bar in candles:
        writer.writerow(
            {
                "format_version": "1",
                "stock_id": str(stock.stock_id),
                "nse_symbol": stock.nse_symbol,
                "isin": stock.isin or "",
                "bse_code": stock.bse_code or "",
                "exchange": "NSE",
                "broker_code": BREEZE_CODES[stock.nse_symbol],
                "source": "breeze",
                "requested_from": start.isoformat(),
                "requested_to": end.isoformat(),
                "trade_date": bar.trade_date.isoformat(),
                "open": str(bar.open),
                "high": str(bar.high),
                "low": str(bar.low),
                "close": str(bar.close),
                "volume": str(bar.volume),
            }
        )
    raw = stream.getvalue().encode("utf-8")
    # Revalidate even injected/mock adapters before publishing any output.
    transfer = decode_csv(raw)
    return encode_canonical(transfer) if transfer.duplicate_rows else raw


def encode_canonical(transfer: Transfer) -> bytes:
    return encode_csv(transfer.stock, transfer.start, transfer.end, list(transfer.candles))


def decode_csv(raw: bytes, expected_sha256: str | None = None) -> Transfer:
    checksum = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and checksum != expected_sha256.lower():
        raise BreezeError("SHA256 mismatch; transfer rejected before database access.")
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if reader.fieldnames != FIELDS:
            raise BreezeError("Unexpected CSV schema; version 1 exact columns are required.")
        stock = None
        start = end = None
        bars: dict[date, DhanCandle] = {}
        duplicate_rows = 0
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise BreezeError(f"Incomplete CSV row at line {line}.")
            if (
                row["format_version"] != "1"
                or row["source"] != "breeze"
                or row["exchange"] != "NSE"
            ):
                raise BreezeError(f"Unsupported version/source/exchange at line {line}.")
            current = StockManifest(
                stock_id=UUID(row["stock_id"]),
                nse_symbol=row["nse_symbol"],
                isin=row["isin"] or None,
                bse_code=row["bse_code"] or None,
            )
            current.require_supported()
            if row["broker_code"] != BREEZE_CODES[current.nse_symbol]:
                raise BreezeError(f"Incorrect Breeze stock mapping at line {line}.")
            first, last = canonical_date(row["requested_from"]), canonical_date(row["requested_to"])
            day = canonical_date(row["trade_date"])
            validate_requested_range(first, last)
            if stock is not None and (current != stock or first != start or last != end):
                raise BreezeError("Mixed stock identities or requested date ranges in one file.")
            stock, start, end = current, first, last
            bar = parse_candle(
                {
                    **row,
                    "datetime": f"{day.isoformat()}T00:00:00",
                    "stock_code": row["broker_code"],
                    "exchange_code": row["exchange"],
                },
                first,
                last,
                row["broker_code"],
            )
            if day in bars:
                if bars[day] != bar:
                    raise BreezeError("Conflicting duplicate trading date; entire file rejected.")
                duplicate_rows += 1
            bars[day] = bar
        if stock is None or start is None or end is None or not bars:
            raise BreezeError("CSV contains no validated candles; nothing to import.")
        return Transfer(
            stock, start, end, tuple(bars[d] for d in sorted(bars)), duplicate_rows, checksum
        )
    except (UnicodeError, csv.Error, ValidationError, KeyError, TypeError, ValueError):
        raise BreezeError("Malformed CSV transfer; no prices written.") from None


def export_csv(
    adapter: HistoryCollector,
    stock: StockManifest,
    start: date,
    end: date,
    output: Path,
    *,
    request: CollectionRequest | None = None,
    result_manifest: Path | None = None,
) -> Transfer:
    stock.require_supported()
    validate_requested_range(start, end)
    if (request is None) != (result_manifest is None):
        raise BreezeError("Original request and result-manifest path must be supplied together.")
    if request is not None and (
        request.stock != stock or request.requested_from != start or request.requested_to != end
    ):
        raise BreezeError("Export arguments do not match the original collection request.")
    if result_manifest is not None and (
        result_manifest.resolve() == output.resolve() or result_manifest.exists()
    ):
        raise BreezeError("Result manifest must be a new, separate output file.")
    if output.exists():
        raise BreezeError("Output already exists; use a new filename.")
    raw = encode_csv(stock, start, end, adapter.fetch_history(stock.nse_symbol, start, end))
    manifest = build_result_manifest(raw, request) if request is not None else None
    atomic_write_new(output, raw)
    if result_manifest is not None and manifest is not None:
        # Completion marker last. A crash may leave an orphan CSV, never a complete pair.
        atomic_write_new(result_manifest, (manifest.model_dump_json(indent=2) + "\n").encode())
    return decode_csv(raw)


def require_local_database(url: str) -> None:
    try:
        parsed = urlsplit(url)
        valid = (
            parsed.scheme in ("postgres", "postgresql")
            and parsed.hostname in ("127.0.0.1", "localhost")
            and parsed.port == 5440
            and parsed.path == "/stock_research"
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        valid = False
    if not valid:
        raise BreezeError(
            "Import requires the approved local stock_research database on port 5440."
        )


def verify_stock(client: PostgresClient, stock: StockManifest) -> None:
    rows = (
        client.table("stocks")
        .select("id,nse_symbol,isin,bse_code")
        .eq("id", str(stock.stock_id))
        .limit(1)
        .execute()
        .data
    )
    if (
        len(rows) != 1
        or StockManifest(
            stock_id=rows[0]["id"],
            nse_symbol=rows[0]["nse_symbol"],
            isin=rows[0]["isin"],
            bse_code=rows[0]["bse_code"],
        )
        != stock
    ):
        raise BreezeError(
            "CSV stock ID/symbol/ISIN/BSE code does not match the existing local stock."
        )


def import_csv(
    client: PostgresClient,
    transfer: Transfer,
    dry_run: bool = False,
    replacement_policy: ReplacementPolicy = "reject",
) -> int:
    # Revalidate public service inputs too, then verify identity inside the same transaction.
    verified = decode_csv(encode_canonical(transfer))
    with client.connection.transaction():
        verify_stock(client, verified.stock)
        write_prices(
            client,
            verified.stock.stock_id,
            verified.candles,
            replacement_policy=replacement_policy,
            dry_run=dry_run,
            csv_sha256=transfer.sha256,
        )
    return len(verified.candles)


def write_manifest(client: PostgresClient, symbol: str, output: Path) -> StockManifest:
    if symbol not in BREEZE_CODES:
        raise BreezeError("Only RELIANCE/NSE is enabled for this transfer workflow.")
    rows = (
        client.table("stocks")
        .select("id,nse_symbol,isin,bse_code")
        .eq("nse_symbol", symbol)
        .limit(2)
        .execute()
        .data
    )
    if len(rows) != 1:
        raise BreezeError("Expected exactly one existing stock identity; manifest not written.")
    row = rows[0]
    stock = StockManifest(
        stock_id=row["id"], nse_symbol=row["nse_symbol"], isin=row["isin"], bse_code=row["bse_code"]
    )
    atomic_write_new(output, (json.dumps(stock.model_dump(mode="json"), indent=2) + "\n").encode())
    return stock
