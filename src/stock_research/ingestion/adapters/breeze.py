"""NSE cash daily candles via the official ICICI Breeze SDK.

Importing/constructing this adapter does not authenticate or make requests.
All SDK output is suppressed: upstream exceptions/prints can include tokens.
"""

from __future__ import annotations

import logging
import os
import platform
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

from pydantic import SecretStr, ValidationError

from dastock.models.dhan import DhanCandle

IST = timezone(timedelta(hours=5, minutes=30))
# Intentionally one verified mapping; never guess broker codes from NSE symbols.
BREEZE_CODES = {"RELIANCE": "RELIND"}


class BreezeError(RuntimeError):
    """Safe diagnostic containing no upstream response or credentials."""

    def __init__(self, message: str, *, code: str = "breeze_error"):
        super().__init__(message)
        self.code = code


def today_ist() -> date:
    return datetime.now(IST).date()


def validate_requested_range(start: date, end: date) -> None:
    # Conservatively exclude today even after market close: provider finality is unknown.
    if start > end or end >= today_ist():
        raise BreezeError(
            "Invalid date range: use completed days before today (IST), never future dates."
        )


class BreezeCredentials(Protocol):
    """Allows the file collector to run without any database configuration."""

    @property
    def breeze_api_key(self) -> SecretStr | None: ...

    @property
    def breeze_api_secret(self) -> SecretStr | None: ...

    @property
    def breeze_session_token(self) -> SecretStr | None: ...


def validate_credentials(settings: BreezeCredentials) -> None:
    missing = [
        name.upper()
        for name in ("breeze_api_key", "breeze_api_secret", "breeze_session_token")
        if not (value := getattr(settings, name)) or not value.get_secret_value().strip()
    ]
    if missing:
        raise BreezeError("Missing credentials in root .env: " + ", ".join(missing))


def require_vps() -> None:
    if platform.system() == "Windows":
        raise BreezeError(
            "Breeze requests are disabled on Windows. Run only on the approved VPS (189.72.146.40)."
        )


@contextmanager
def quiet_sdk() -> Iterator[None]:
    # Process-global suppression: production collection runs in the isolated worker.
    # Never call SDK methods concurrently in an application/HTTP process.
    previous = logging.root.manager.disable
    with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
        logging.disable(logging.CRITICAL)
        try:
            yield
        finally:
            logging.disable(previous)


def sdk_factory(api_key: str) -> Any:
    from breeze_connect import BreezeConnect  # type: ignore[import-untyped]

    return BreezeConnect(api_key=api_key)


def date_windows(start: date, end: date) -> Iterator[tuple[date, date]]:
    """At most 365 calendar days (<1000 daily candles) per request."""
    while start <= end:
        stop = min(start + timedelta(days=364), end)
        yield start, stop
        start = stop + timedelta(days=1)


def parse_candle(row: Any, start: date, end: date, code: str) -> DhanCandle:
    """Reject missing, wrong-instrument, out-of-window or invalid SQL values."""
    try:
        if (
            not isinstance(row, dict)
            or row.get("stock_code") != code
            or row.get("exchange_code") != "NSE"
        ):
            raise ValueError
        if row.get("product_type") not in (None, "", "cash", "Cash"):
            raise ValueError
        stamp = row["datetime"]
        if not isinstance(stamp, str) or len(stamp) < 19:
            raise ValueError
        timestamp = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        day = timestamp.astimezone(IST).date() if timestamp.tzinfo else timestamp.date()
        if not start <= day <= end or day >= today_ist():
            raise ValueError
        prices = {}
        for field in ("open", "high", "low", "close"):
            if isinstance(row[field], bool):
                raise ValueError
            value = Decimal(str(row[field]))
            if not value.is_finite() or not 0 < value < Decimal("10000000000"):
                raise ValueError
            if value != value.quantize(Decimal("0.0001")):
                raise ValueError
            prices[field] = value
        volume = Decimal(str(row["volume"]))
        if (
            not volume.is_finite()
            or volume != volume.to_integral_value()
            or not 0 <= volume <= 2**63 - 1
        ):
            raise ValueError
        return DhanCandle(trade_date=day, volume=int(volume), **prices)
    except (KeyError, TypeError, ValueError, InvalidOperation, ValidationError):
        raise BreezeError(
            "Invalid/incomplete Breeze daily candle; no prices written.", code="invalid_candle"
        ) from None


class BreezeAdapter:
    def __init__(
        self,
        settings: BreezeCredentials,
        factory: Callable[[str], Any] = sdk_factory,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        validate_credentials(settings)
        self.settings, self.factory = settings, factory
        self.clock, self.sleep = clock, sleep
        self.sdk: Any = None
        self.last_request: float | None = None

    def authenticate(self) -> None:
        require_vps()  # Before even constructing the SDK, which can itself do I/O.
        try:
            assert self.settings.breeze_api_key is not None
            assert self.settings.breeze_api_secret is not None
            assert self.settings.breeze_session_token is not None
            with quiet_sdk():
                self.sdk = self.factory(self.settings.breeze_api_key.get_secret_value())
                self.sdk.generate_session(
                    api_secret=self.settings.breeze_api_secret.get_secret_value(),
                    session_token=self.settings.breeze_session_token.get_secret_value(),
                )
        except Exception:
            self.sdk = None
            raise BreezeError(
                "Breeze authentication failed. Check the VPS IP and refresh the session token.",
                code="authentication_failed",
            ) from None

    def fetch_history(self, symbol: str, start: date, end: date) -> list[DhanCandle]:
        if symbol not in BREEZE_CODES:
            raise BreezeError("Only RELIANCE is enabled for the first Breeze test.")
        validate_requested_range(start, end)
        require_vps()
        if self.sdk is None:
            self.authenticate()
        code = BREEZE_CODES[symbol]
        candles: dict[date, DhanCandle] = {}
        for first, last in date_windows(start, end):
            if self.last_request is not None:
                self.sleep(max(0, 1.0 - (self.clock() - self.last_request)))
            try:
                with quiet_sdk():
                    response = self.sdk.get_historical_data_v2(
                        interval="1day",
                        from_date=f"{first.isoformat()}T00:00:00.000Z",
                        to_date=f"{last.isoformat()}T23:59:59.000Z",
                        stock_code=code,
                        exchange_code="NSE",
                        product_type="cash",
                    )
            except Exception:
                raise BreezeError(
                    "Breeze historical request failed; check session validity and API availability.",
                    code="request_failed",
                ) from None
            finally:
                self.last_request = self.clock()
            if (
                not isinstance(response, dict)
                or response.get("Status") != 200
                or response.get("Error") not in (None, "")
            ):
                raise BreezeError(
                    "Breeze rejected the historical request; no prices written. Check session, IP, and rate limits.",
                    code="request_rejected",
                )
            rows = response.get("Success")
            if not isinstance(rows, list) or len(rows) >= 1000:
                raise BreezeError(
                    "Malformed or possibly truncated Breeze response; no prices written."
                )
            if not rows:
                raise BreezeError(
                    f"Empty Breeze historical window {first} through {last}; "
                    "collection rejected, no completed export. Check source coverage.",
                    code="empty_window",
                )
            for row in rows:
                candle = parse_candle(row, first, last, code)
                previous = candles.get(candle.trade_date)
                if previous is not None and previous != candle:
                    raise BreezeError(
                        "Conflicting duplicate daily candles; no prices written.",
                        code="conflicting_candles",
                    )
                candles[candle.trade_date] = candle
        return [candles[day] for day in sorted(candles)]
