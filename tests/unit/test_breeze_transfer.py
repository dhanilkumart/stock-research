"""Small synthetic samples only: no network, API or real database connections."""

import csv
import io
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from click.testing import CliRunner

from dastock.models.dhan import DhanCandle
from stock_research.ingestion.adapters.breeze import BreezeError
from stock_research.ingestion.breeze_transfer import (
    FIELDS,
    ExportSettings,
    StockManifest,
    decode_csv,
    encode_csv,
    export_csv,
    import_csv,
    read_manifest,
    require_local_database,
    write_manifest,
)

START, END = date(2023, 11, 28), date(2026, 11, 27)
STOCK = StockManifest(
    stock_id=UUID("00000000-0000-4000-8000-000000000001"),
    nse_symbol="RELIANCE",
    isin="SAMPLE-ISIN",
    bse_code="SAMPLE-BSE",
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No network or database connections allowed")

    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("psycopg.connect", forbidden)


def bars():
    return [
        DhanCandle(
            trade_date=date(2024, 1, 2),
            open="100.1250",
            high="103",
            low="99",
            close="102",
            volume=1000,
        ),
        DhanCandle(
            trade_date=date(2024, 1, 3), open="102", high="106", low="101", close="105", volume=2000
        ),
    ]


def sample():
    return encode_csv(STOCK, START, END, bars())


def rewrite(change):
    rows = list(csv.DictReader(io.StringIO(sample().decode())))
    change(rows)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def memory_client():
    client, stocks, prices = MagicMock(), MagicMock(), MagicMock()
    stored = {}
    stocks.select.return_value = stocks
    stocks.eq.return_value = stocks
    stocks.limit.return_value = stocks
    stocks.execute.return_value = SimpleNamespace(
        data=[
            {
                "id": str(STOCK.stock_id),
                "nse_symbol": STOCK.nse_symbol,
                "isin": STOCK.isin,
                "bse_code": STOCK.bse_code,
            }
        ]
    )
    client.table.side_effect = lambda name: stocks if name == "stocks" else prices
    prices.select.return_value = prices
    prices.eq.return_value = prices
    prices.in_.return_value = prices
    prices.execute.side_effect = lambda: SimpleNamespace(
        data=[row for (stock, _), row in stored.items() if stock == str(STOCK.stock_id)]
    )

    def upsert(row, on_conflict):
        assert on_conflict == "stock_id,trade_date"
        stored[(row["stock_id"], row["trade_date"])] = dict(row)
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=[{"id": str(STOCK.stock_id)}]))

    prices.upsert.side_effect = upsert

    @contextmanager
    def transaction():
        snapshot = dict(stored)
        try:
            yield
        except Exception:
            stored.clear()
            stored.update(snapshot)
            raise

    client.connection.transaction.side_effect = transaction
    return client, stocks, prices, stored


def test_small_sample_roundtrip_and_repeat_import(tmp_path):
    adapter = MagicMock()
    adapter.fetch_history.return_value = bars()
    path = tmp_path / "sample.csv"
    exported = export_csv(adapter, STOCK, START, END, path)
    loaded = decode_csv(path.read_bytes(), exported.sha256)
    assert loaded.stock == STOCK and list(loaded.candles) == bars()
    db, _, prices, stored = memory_client()
    assert import_csv(db, loaded) == 2
    assert import_csv(db, loaded) == 2
    assert len(stored) == 2 and prices.upsert.call_count == 2
    assert {r["source"] for r in stored.values()} == {"breeze"}
    assert stored[(str(STOCK.stock_id), "2024-01-02")]["open"] == "100.1250"


def test_duplicate_handling_and_sorting():
    loaded = decode_csv(rewrite(lambda r: r.append(r[0].copy())))
    assert loaded.duplicate_rows == 1 and len(loaded.candles) == 2
    assert list(decode_csv(rewrite(lambda r: r.reverse())).candles) == bars()
    with pytest.raises(BreezeError, match="Conflicting duplicate"):
        decode_csv(rewrite(lambda r: r.append({**r[0], "close": "101"})))


@pytest.mark.parametrize(
    "patch",
    [
        {"volume": ""},
        {"volume": "-1"},
        {"volume": "1.5"},
        {"close": "NaN"},
        {"open": "0"},
        {"high": "90"},
        {"low": "101"},
        {"source": "dhan"},
        {"exchange": "BSE"},
        {"broker_code": "WRONG"},
        {"nse_symbol": "TCS"},
        {"format_version": "2"},
        {"stock_id": "invalid"},
        {"trade_date": "2024-02-30"},
        {"trade_date": "20240102"},
        {"trade_date": "2020-01-01"},
        {"requested_from": "2026-11-28"},
    ],
)
def test_invalid_sample_rejected(patch):
    with pytest.raises(BreezeError):
        decode_csv(rewrite(lambda r: r[0].update(patch)))


@pytest.mark.parametrize(
    "field,value",
    [
        ("stock_id", "00000000-0000-4000-8000-000000000002"),
        ("isin", "OTHER"),
        ("bse_code", "OTHER"),
        ("requested_to", "2026-11-26"),
    ],
)
def test_mixed_identity_or_ranges_rejected(field, value):
    with pytest.raises(BreezeError, match="Mixed"):
        decode_csv(rewrite(lambda r: r[1].update({field: value})))


def test_checksum_and_malformed_files():
    with pytest.raises(BreezeError, match="SHA256"):
        decode_csv(sample(), "0" * 64)
    for raw in [
        b"",
        b"invalid\n",
        sample().splitlines()[0] + b"\n",
        b"\xff",
        sample() + b"broken,row\n",
    ]:
        with pytest.raises(BreezeError):
            decode_csv(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "00000000-0000-4000-8000-000000000002"),
        ("nse_symbol", "OTHER"),
        ("isin", "OTHER"),
        ("bse_code", "OTHER"),
    ],
)
def test_database_identity_mismatch_blocks_writes(field, value):
    db, stocks, prices, _ = memory_client()
    stocks.execute.return_value.data[0][field] = value
    with pytest.raises(BreezeError, match="does not match"):
        import_csv(db, decode_csv(sample()))
    prices.upsert.assert_not_called()


def test_write_failure_rolls_back_all_changes():
    db, _, prices, stored = memory_client()
    stored[("existing", "date")] = {"close": "42"}
    original = prices.upsert.side_effect
    count = 0

    def fail_second(row, on_conflict):
        nonlocal count
        count += 1
        if count == 2:
            raise RuntimeError("simulated failure")
        return original(row, on_conflict)

    prices.upsert.side_effect = fail_second
    with pytest.raises(RuntimeError):
        import_csv(db, decode_csv(sample()))
    assert stored == {("existing", "date"): {"close": "42"}}


def test_dry_run_and_missing_mapping_never_write():
    db, stocks, prices, _ = memory_client()
    assert import_csv(db, decode_csv(sample()), dry_run=True) == 2
    stocks.execute.return_value.data = []
    with pytest.raises(BreezeError, match="does not match"):
        import_csv(db, decode_csv(sample()))
    prices.upsert.assert_not_called()


def test_manifest_roundtrip_and_existing_output(tmp_path):
    db, _, prices, _ = memory_client()
    output = tmp_path / "stock.json"
    assert write_manifest(db, "RELIANCE", output) == STOCK
    assert read_manifest(output) == STOCK
    with pytest.raises(BreezeError, match="already exists"):
        write_manifest(db, "RELIANCE", output)
    assert read_manifest(output) == STOCK
    prices.upsert.assert_not_called()


def test_empty_export_or_existing_output_do_not_publish(tmp_path):
    output = tmp_path / "sample.csv"
    adapter = MagicMock()
    adapter.fetch_history.return_value = []
    with pytest.raises(BreezeError, match="no validated candles"):
        export_csv(adapter, STOCK, START, END, output)
    assert not output.exists()
    output.write_bytes(b"existing")
    adapter.reset_mock()
    with pytest.raises(BreezeError, match="already exists"):
        export_csv(adapter, STOCK, START, END, output)
    adapter.fetch_history.assert_not_called()


def test_validate_only_cli_opens_no_database(tmp_path, monkeypatch):
    from scripts import import_breeze

    db = MagicMock()
    monkeypatch.setattr(import_breeze, "PostgresClient", db)
    path = tmp_path / "sample.csv"
    path.write_bytes(sample())
    result = CliRunner().invoke(import_breeze.main, ["--input", str(path), "--validate-only"])
    assert result.exit_code == 0, result.output
    assert "2 unique candles" in result.output
    db.assert_not_called()


def test_vps_settings_need_no_database():
    settings = ExportSettings(
        _env_file=None,
        breeze_api_key="sample",
        breeze_api_secret="sample",
        breeze_session_token="sample",
    )
    assert not hasattr(settings, "database_url")


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://x@other:5440/stock_research",
        "postgresql://x@localhost:5432/stock_research",
        "postgresql://x@localhost:5440/other",
        "postgresql://x@localhost:5440/stock_research_test",
    ],
)
def test_other_databases_blocked(url):
    with pytest.raises(BreezeError, match="approved local"):
        require_local_database(url)


def test_export_cli_offline_config_and_mocked_collection(tmp_path, monkeypatch):
    from scripts import export_breeze

    manifest = tmp_path / "stock.json"
    manifest.write_text(STOCK.model_dump_json())
    output = tmp_path / "export.csv"
    settings = ExportSettings(
        _env_file=None,
        breeze_api_key="sample",
        breeze_api_secret="sample",
        breeze_session_token="sample",
    )
    monkeypatch.setattr(export_breeze, "ExportSettings", MagicMock(return_value=settings))
    factory = MagicMock()
    factory.return_value.fetch_history.return_value = bars()
    monkeypatch.setattr(export_breeze, "IsolatedBreezeCollector", factory)
    args = [
        "--stock-file",
        str(manifest),
        "--from-date",
        str(START),
        "--date",
        str(END),
        "--output",
        str(output),
    ]
    result = CliRunner().invoke(export_breeze.main, [*args, "--check-config"])
    assert result.exit_code == 0, result.output
    factory.assert_not_called()
    assert not output.exists()
    result = CliRunner().invoke(export_breeze.main, args)
    assert result.exit_code == 0, result.output
    assert "Exported 2 validated candles" in result.output and "SHA256" in result.output
    assert len(decode_csv(output.read_bytes()).candles) == 2


def test_bad_checksum_cli_never_opens_database(tmp_path, monkeypatch):
    from scripts import import_breeze

    db = MagicMock()
    monkeypatch.setattr(import_breeze, "PostgresClient", db)
    path = tmp_path / "sample.csv"
    path.write_bytes(sample())
    result = CliRunner().invoke(import_breeze.main, ["--input", str(path), "--sha256", "0" * 64])
    assert result.exit_code != 0 and "SHA256 mismatch" in result.output
    db.assert_not_called()


def test_atomic_publication_failure_leaves_no_partial_export(tmp_path, monkeypatch):
    from stock_research.ingestion import breeze_transfer

    def fail(*args):
        raise OSError("simulated storage failure")

    monkeypatch.setattr(breeze_transfer.os, "link", fail)
    adapter = MagicMock()
    adapter.fetch_history.return_value = bars()
    with pytest.raises(BreezeError, match="publish"):
        export_csv(adapter, STOCK, START, END, tmp_path / "export.csv")
    assert list(tmp_path.iterdir()) == []
