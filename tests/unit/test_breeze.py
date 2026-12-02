"""Offline-only Breeze verification. All SDK and database operations are mocked."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from click.testing import CliRunner

from dastock.config import Settings
from stock_research.ingestion import breeze as service
from stock_research.ingestion.adapters import breeze

DAY = date(2026, 11, 27)
STOCK_ID = UUID("00000000-0000-4000-8000-000000000001")


@pytest.fixture
def settings():
    return Settings(
        _env_file=None,
        database_url="postgresql://unused/unused",
        breeze_api_key="fake-key",
        breeze_api_secret="fake-secret",
        breeze_session_token="fake-session",
    )


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Breeze unit tests must not make network requests")

    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr(breeze.platform, "system", lambda: "Linux")


def row(**patch):
    return {
        "datetime": "2026-11-27 00:00:00",
        "stock_code": "RELIND",
        "exchange_code": "NSE",
        "open": "100.25",
        "high": "103.5",
        "low": "99",
        "close": "102",
        "volume": "1000",
        **patch,
    }


def adapter(settings, rows=None):
    sdk = MagicMock()
    sdk.get_historical_data_v2.return_value = {
        "Status": 200,
        "Error": None,
        "Success": [row()] if rows is None else rows,
    }
    factory = MagicMock(return_value=sdk)
    return (
        breeze.BreezeAdapter(settings, factory, clock=lambda: 10.0, sleep=MagicMock()),
        sdk,
        factory,
    )


def test_authentication_and_equity_request(settings):
    client, sdk, factory = adapter(settings)
    factory.assert_not_called()  # Construction must be offline.
    candles = client.fetch_history("RELIANCE", DAY, DAY)
    factory.assert_called_once_with("fake-key")
    sdk.generate_session.assert_called_once_with(
        api_secret="fake-secret", session_token="fake-session"
    )
    sdk.get_historical_data_v2.assert_called_once_with(
        interval="1day",
        from_date="2026-11-27T00:00:00.000Z",
        to_date="2026-11-27T23:59:59.000Z",
        stock_code="RELIND",
        exchange_code="NSE",
        product_type="cash",
    )
    assert candles[0].open == Decimal("100.25")
    assert candles[0].volume == 1000


@pytest.mark.parametrize("field", ["breeze_api_key", "breeze_api_secret", "breeze_session_token"])
def test_missing_credentials(settings, field):
    settings = settings.model_copy(update={field: None})
    with pytest.raises(breeze.BreezeError, match=field.upper()):
        breeze.BreezeAdapter(settings, MagicMock())


def test_windows_guard_before_factory(settings, monkeypatch):
    monkeypatch.setattr(breeze.platform, "system", lambda: "Windows")
    client, sdk, factory = adapter(settings)
    with pytest.raises(breeze.BreezeError, match="disabled on Windows"):
        client.fetch_history("RELIANCE", DAY, DAY)
    factory.assert_not_called()
    sdk.generate_session.assert_not_called()


def test_sdk_output_and_exception_are_sanitized(settings, capsys):
    client, sdk, _ = adapter(settings)

    def fail(**kwargs):
        print("fake-key fake-secret fake-session")
        raise RuntimeError("fake-secret fake-session")

    sdk.generate_session.side_effect = fail
    with pytest.raises(breeze.BreezeError) as caught:
        client.authenticate()
    assert "fake-secret" not in str(caught.value)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "patch",
    [
        {"open": None},
        {"high": "NaN"},
        {"close": "Infinity"},
        {"low": "0"},
        {"high": "90"},
        {"low": "101"},
        {"open": True},
        {"open": "1.00001"},
        {"close": "10000000000"},
        {"volume": "-1"},
        {"volume": "1.2"},
        {"volume": None},
        {"volume": "NaN"},
        {"volume": str(2**63)},
        {"datetime": "2026-02-30 00:00:00"},
        {"datetime": "2026-11-26 00:00:00"},
        {"stock_code": "OTHER"},
        {"exchange_code": "NFO"},
        {"product_type": "futures"},
    ],
)
def test_rejects_invalid_candles(patch):
    with pytest.raises(breeze.BreezeError, match="Invalid/incomplete"):
        breeze.parse_candle(row(**patch), DAY, DAY, "RELIND")


def test_missing_field_rejected():
    payload = row()
    del payload["volume"]
    with pytest.raises(breeze.BreezeError):
        breeze.parse_candle(payload, DAY, DAY, "RELIND")


def test_aware_timestamp_uses_indian_trading_date():
    candle = breeze.parse_candle(row(datetime="2026-11-26T18:30:00+00:00"), DAY, DAY, "RELIND")
    assert candle.trade_date == DAY


def test_daily_windows_and_pacing(settings):
    client, sdk, _ = adapter(settings)
    windows = list(breeze.date_windows(date(2020, 1, 1), date(2026, 11, 28)))
    assert len(windows) == 7
    assert windows[0][0] == date(2020, 1, 1) and windows[-1][1] == date(2026, 11, 28)
    assert all((last - first).days <= 364 for first, last in windows)
    sdk.get_historical_data_v2.side_effect = lambda **kwargs: {
        "Status": 200,
        "Error": None,
        "Success": [row(datetime=kwargs["from_date"][:10] + " 00:00:00")],
    }
    assert len(client.fetch_history("RELIANCE", date(2020, 1, 1), date(2026, 11, 28))) == 7
    assert sdk.get_historical_data_v2.call_count == 7
    assert client.sleep.call_count == 6
    client.sleep.assert_called_with(1.0)


def test_duplicate_dates_deduplicated_and_conflicts_rejected(settings):
    client, _, _ = adapter(settings, [row(), row()])
    assert len(client.fetch_history("RELIANCE", DAY, DAY)) == 1
    client, _, _ = adapter(settings, [row(), row(close="101")])
    with pytest.raises(breeze.BreezeError, match="Conflicting duplicate"):
        client.fetch_history("RELIANCE", DAY, DAY)


def test_empty_window_after_valid_data_rejects_entire_collection(settings):
    client, sdk, _ = adapter(settings)
    sdk.get_historical_data_v2.side_effect = [
        {"Status": 200, "Error": None, "Success": [row(datetime="2024-01-02 00:00:00")]},
        {"Status": 200, "Error": None, "Success": []},
    ]
    with pytest.raises(breeze.BreezeError, match="Empty Breeze historical window"):
        client.fetch_history("RELIANCE", date(2024, 1, 1), DAY)


def test_today_request_rejected_before_sdk_creation(settings, monkeypatch):
    monkeypatch.setattr(breeze, "today_ist", lambda: DAY)
    client, _, factory = adapter(settings)
    with pytest.raises(breeze.BreezeError, match="completed days"):
        client.fetch_history("RELIANCE", DAY, DAY)
    factory.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        None,
        {"Status": 401, "Error": "fake-session"},
        {"Status": 200, "Error": None, "Success": None},
        {"Status": 200, "Error": None, "Success": [row()] * 1000},
    ],
)
def test_bad_response_is_not_empty_success(settings, response):
    client, sdk, _ = adapter(settings)
    sdk.get_historical_data_v2.return_value = response
    with pytest.raises(breeze.BreezeError) as caught:
        client.fetch_history("RELIANCE", DAY, DAY)
    assert "fake-session" not in str(caught.value)


def test_range_and_symbol_validation_before_auth(settings):
    client, _, factory = adapter(settings)
    for symbol, start, end in [
        ("TCS", DAY, DAY),
        ("RELIANCE", DAY, date(2020, 1, 1)),
        ("RELIANCE", DAY, date(2099, 1, 1)),
    ]:
        with pytest.raises(breeze.BreezeError):
            client.fetch_history(symbol, start, end)
    factory.assert_not_called()


def db_client():
    db = MagicMock()
    table = db.table.return_value
    table.select.return_value = table
    table.eq.return_value = table
    table.limit.return_value = table
    table.upsert.return_value = table
    table.execute.return_value = SimpleNamespace(data=[{"id": str(STOCK_ID)}])
    prices = MagicMock()
    prices.select.return_value = prices
    prices.eq.return_value = prices
    prices.in_.return_value = prices
    prices.execute.return_value = SimpleNamespace(data=[])
    prices.upsert.return_value.execute.return_value = SimpleNamespace(data=[{"id": str(STOCK_ID)}])
    db.table.side_effect = lambda name: prices if name == "daily_prices" else table
    db.prices = prices
    return db, table


def test_maps_existing_stock_and_reuses_upsert(settings, monkeypatch):
    db, table = db_client()
    tracker = MagicMock()
    monkeypatch.setattr(service, "RunTracker", tracker)
    client, _, _ = adapter(settings, [row(), row()])
    assert service.ingest_breeze(db, client, "RELIANCE", DAY, DAY) == 1
    table.eq.assert_called_with("nse_symbol", "RELIANCE")
    payload = db.prices.upsert.call_args.args[0]
    assert payload["stock_id"] == str(STOCK_ID)
    assert payload["source"] == "breeze"
    assert payload["trade_date"] == "2026-11-27"
    assert db.prices.upsert.call_args.kwargs == {"on_conflict": "stock_id,trade_date"}
    assert db.connection.transaction.call_count == 1


def test_unknown_identity_never_authenticates(settings):
    db, table = db_client()
    table.execute.return_value = SimpleNamespace(data=[])
    client, _, factory = adapter(settings)
    with pytest.raises(breeze.BreezeError, match="missing from stocks"):
        service.ingest_breeze(db, client, "RELIANCE", DAY, DAY)
    factory.assert_not_called()
    table.upsert.assert_not_called()


def test_invalid_download_never_writes(settings):
    db, table = db_client()
    client, _, _ = adapter(settings, [row(), row(volume=None)])
    with pytest.raises(breeze.BreezeError):
        service.ingest_breeze(db, client, "RELIANCE", DAY, DAY)
    table.upsert.assert_not_called()
    db.connection.transaction.assert_not_called()


def test_write_failure_rolls_back_transaction(settings, monkeypatch):
    db, table = db_client()
    monkeypatch.setattr(service, "RunTracker", MagicMock())
    db.prices.upsert.return_value.execute.side_effect = RuntimeError("db-secret")
    client, _, _ = adapter(settings)
    with pytest.raises(breeze.BreezeError, match="rolled back"):
        service.ingest_breeze(db, client, "RELIANCE", DAY, DAY)
    assert db.connection.transaction.return_value.__exit__.call_args.args[0] is RuntimeError


def test_cli_config_is_offline(settings, monkeypatch):
    from scripts import run_breeze

    monkeypatch.setattr(run_breeze, "Settings", MagicMock(return_value=settings))
    db = MagicMock()
    monkeypatch.setattr(run_breeze, "PostgresClient", db)
    result = CliRunner().invoke(
        run_breeze.main,
        [
            "--only-symbol",
            "RELIANCE",
            "--from-date",
            "2020-01-01",
            "--date",
            "2026-11-28",
            "--check-config",
        ],
    )
    assert result.exit_code == 0, result.output
    db.assert_not_called()


def test_cli_missing_credentials_has_clear_error(settings, monkeypatch):
    from scripts import run_breeze

    monkeypatch.setattr(
        run_breeze,
        "Settings",
        MagicMock(return_value=settings.model_copy(update={"breeze_api_key": None})),
    )
    result = CliRunner().invoke(
        run_breeze.main,
        [
            "--only-symbol",
            "RELIANCE",
            "--from-date",
            "2020-01-01",
            "--date",
            "2026-11-28",
            "--check-config",
        ],
    )
    assert result.exit_code != 0 and "BREEZE_API_KEY" in result.output
