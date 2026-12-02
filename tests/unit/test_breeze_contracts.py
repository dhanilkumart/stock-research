"""Offline contract binding and replacement safety tests; no real records are written."""

import copy
import json
from datetime import date, timedelta
from uuid import uuid4

import pytest
from click.testing import CliRunner
from pydantic import ValidationError

from stock_research.ingestion.adapters import breeze
from stock_research.ingestion.breeze_transfer import (
    CollectionRequest,
    ResultManifest,
    build_result_manifest,
    decode_csv,
    export_csv,
    import_csv,
    require_local_database,
    verify_result,
)
from tests.unit.test_breeze_transfer import END, START, STOCK, bars, memory_client, rewrite, sample


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Contract tests must not connect to APIs or databases")

    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("psycopg.connect", forbidden)


def request():
    return CollectionRequest(job_id=uuid4(), stock=STOCK, requested_from=START, requested_to=END)


def test_result_manifest_roundtrip_and_original_request_binding():
    original = request()
    raw = sample()
    result = build_result_manifest(raw, original)
    loaded = ResultManifest.model_validate_json(result.model_dump_json())
    assert loaded.file_size == len(raw)
    assert loaded.csv_version == loaded.manifest_version == 1
    assert loaded.actual_from == bars()[0].trade_date
    assert loaded.actual_to == bars()[-1].trade_date
    assert loaded.row_count == 2
    assert verify_result(raw, loaded, original).sha256 == result.sha256
    with pytest.raises(breeze.BreezeError, match="original request"):
        verify_result(raw, result, request())  # Different job, same symbol/range.


@pytest.mark.parametrize(
    "field,value",
    [
        ("sha256", "0" * 64),
        ("file_size", 1),
        ("row_count", 3),
        ("actual_from", date(2024, 1, 1)),
        ("actual_to", date(2024, 1, 4)),
    ],
)
def test_result_metadata_tampering_is_rejected(field, value):
    original = request()
    result = build_result_manifest(sample(), original).model_copy(update={field: value})
    with pytest.raises(breeze.BreezeError):
        verify_result(sample(), result, original)


def test_result_csv_tampering_and_wrong_identity_or_range_rejected():
    original = request()
    result = build_result_manifest(sample(), original)
    changed = rewrite(lambda rows: rows[0].update(close="101"))
    with pytest.raises(breeze.BreezeError):
        verify_result(changed, result, original)
    for changes in (
        {"stock": STOCK.model_copy(update={"stock_id": uuid4()})},
        {"requested_from": date(2023, 11, 29)},
        {"requested_to": date(2026, 11, 26)},
    ):
        with pytest.raises(breeze.BreezeError):
            build_result_manifest(sample(), original.model_copy(update=changes))


@pytest.mark.parametrize(
    "changes",
    [
        {"csv_version": 2},
        {"manifest_version": 2},
        {"row_count": 0},
        {"row_count": True},
        {"file_size": -1},
        {"sha256": "bad"},
        {"actual_from": "2020-01-01"},
        {"actual_to": "2099-01-01"},
    ],
)
def test_invalid_manifest_schema(changes):
    values = json.loads(build_result_manifest(sample(), request()).model_dump_json())
    with pytest.raises(ValidationError):
        ResultManifest.model_validate({**values, **changes})


def test_export_pair_completion_and_no_overwrite(tmp_path):
    from unittest.mock import MagicMock

    collector = MagicMock()
    collector.fetch_history.return_value = bars()
    original = request()
    csv_path, manifest_path = tmp_path / "prices.csv", tmp_path / "result.json"
    export_csv(
        collector, STOCK, START, END, csv_path, request=original, result_manifest=manifest_path
    )
    result = ResultManifest.model_validate_json(manifest_path.read_bytes())
    assert verify_result(csv_path.read_bytes(), result, original).stock == STOCK
    collector.reset_mock()
    with pytest.raises(breeze.BreezeError):
        export_csv(
            collector,
            STOCK,
            START,
            END,
            tmp_path / "other.csv",
            request=original,
            result_manifest=manifest_path,
        )
    collector.fetch_history.assert_not_called()


def test_request_mismatch_rejected_before_collection(tmp_path):
    from unittest.mock import MagicMock

    collector = MagicMock()
    with pytest.raises(breeze.BreezeError, match="arguments"):
        export_csv(
            collector,
            STOCK,
            date(2023, 11, 29),
            END,
            tmp_path / "prices.csv",
            request=request(),
            result_manifest=tmp_path / "result.json",
        )
    collector.fetch_history.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_manifest_publication_failure_has_no_completion_marker(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    from stock_research.ingestion import breeze_transfer

    collector = MagicMock()
    collector.fetch_history.return_value = bars()
    publish = breeze_transfer.atomic_write_new

    def fail_manifest(path, raw):
        if path.suffix == ".json":
            raise breeze.BreezeError("Simulated disk failure")
        publish(path, raw)

    monkeypatch.setattr(breeze_transfer, "atomic_write_new", fail_manifest)
    with pytest.raises(breeze.BreezeError):
        export_csv(
            collector,
            STOCK,
            START,
            END,
            tmp_path / "prices.csv",
            request=request(),
            result_manifest=tmp_path / "result.json",
        )
    assert (tmp_path / "prices.csv").exists()  # Recoverable orphan, never a completed pair.
    assert not (tmp_path / "result.json").exists()


@pytest.mark.parametrize("offset", [0, 1, 30])
def test_today_and_future_requested_dates_rejected_on_import(offset, monkeypatch):
    today = date(2026, 12, 1)
    monkeypatch.setattr(breeze, "today_ist", lambda: today)
    raw = rewrite(
        lambda rows: [
            row.update(requested_to=(today + timedelta(days=offset)).isoformat()) for row in rows
        ]
    )
    with pytest.raises(breeze.BreezeError, match="completed days"):
        decode_csv(raw)
    with pytest.raises(breeze.BreezeError, match="completed days"):
        CollectionRequest(
            job_id=uuid4(),
            stock=STOCK,
            requested_from=START,
            requested_to=today + timedelta(days=offset),
        )


def test_today_candle_rejected_even_if_ohlcv_is_valid(monkeypatch):
    monkeypatch.setattr(breeze, "today_ist", lambda: date(2024, 1, 2))
    with pytest.raises(breeze.BreezeError):
        breeze.parse_candle(
            {
                "stock_code": "RELIND",
                "exchange_code": "NSE",
                "datetime": "2024-01-02 00:00:00",
                "open": "10",
                "high": "11",
                "low": "9",
                "close": "10",
                "volume": "5",
            },
            date(2024, 1, 2),
            date(2024, 1, 2),
            "RELIND",
        )


def seed_existing(stored, source="dhan", close="101"):
    stored[(str(STOCK.stock_id), bars()[0].trade_date.isoformat())] = {
        "trade_date": bars()[0].trade_date.isoformat(),
        "open": "100.1250",
        "high": "103",
        "low": "99",
        "close": close,
        "volume": 1000,
        "source": source,
        "raw_payload": {"old_provider_secret_free_sample": True},
        "scraped_at": "2024-01-01T00:00:00+00:00",
    }


@pytest.mark.parametrize(
    "source,policy",
    [
        ("dhan", "reject"),
        ("dhan", "replace-breeze"),
        ("breeze", "reject"),
    ],
)
@pytest.mark.parametrize("dry_run", [False, True])
def test_conflicts_block_whole_import_including_dry_run(source, policy, dry_run):
    client, _, prices, stored = memory_client()
    seed_existing(stored, source)
    before = copy.deepcopy(stored)
    with pytest.raises(breeze.BreezeError, match="explicit replacement"):
        import_csv(client, decode_csv(sample()), replacement_policy=policy, dry_run=dry_run)
    assert stored == before
    prices.upsert.assert_not_called()


def test_equal_other_provider_values_still_require_explicit_replacement():
    client, _, prices, stored = memory_client()
    seed_existing(stored, "dhan", "102")
    with pytest.raises(breeze.BreezeError):
        import_csv(client, decode_csv(sample()))
    prices.upsert.assert_not_called()


def test_late_conflict_preflight_does_not_write_earlier_new_dates():
    client, _, prices, stored = memory_client()
    seed_existing(stored)
    previous = stored.pop((str(STOCK.stock_id), "2024-01-02"))
    previous["trade_date"] = "2024-01-03"
    stored[(str(STOCK.stock_id), "2024-01-03")] = previous
    before = copy.deepcopy(stored)
    with pytest.raises(breeze.BreezeError, match="2024-01-03"):
        import_csv(client, decode_csv(sample()))
    prices.upsert.assert_not_called()
    assert stored == before


def test_explicit_replacement_failure_restores_old_prices_and_metadata():
    client, _, prices, stored = memory_client()
    seed_existing(stored)
    before = copy.deepcopy(stored)
    upsert = prices.upsert.side_effect
    calls = 0

    def fail_second(row, on_conflict):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("Simulated database failure")
        return upsert(row, on_conflict)

    prices.upsert.side_effect = fail_second
    with pytest.raises(RuntimeError):
        import_csv(client, decode_csv(sample()), replacement_policy="replace-any")
    assert stored == before


@pytest.mark.parametrize("source,policy", [("dhan", "replace-any"), ("breeze", "replace-breeze")])
def test_explicit_replacement_updates_timestamp_and_provenance(source, policy):
    client, _, _, stored = memory_client()
    seed_existing(stored, source)
    transfer = decode_csv(sample())
    import_csv(client, transfer, replacement_policy=policy)
    row = stored[(str(STOCK.stock_id), "2024-01-02")]
    assert row["source"] == "breeze" and row["close"] == "102"
    assert row["scraped_at"] != "2024-01-01T00:00:00+00:00"
    assert row["raw_payload"] == {
        "provider": "breeze",
        "csv_sha256": transfer.sha256,
        "replacement_policy": policy,
    }
    before = copy.deepcopy(stored)
    import_csv(client, transfer)  # Exact repeat needs no replacement opt-in.
    assert stored == before
    client.connection.execute.assert_called_with(
        "LOCK TABLE daily_prices IN SHARE ROW EXCLUSIVE MODE"
    )


def test_local_database_query_overrides_rejected():
    with pytest.raises(breeze.BreezeError):
        require_local_database("postgresql://x@127.0.0.1:5440/stock_research?host=other")


def test_provenance_uses_exact_input_hash_even_after_canonicalization():
    raw = rewrite(lambda rows: rows.reverse())
    transfer = decode_csv(raw)
    client, _, _, stored = memory_client()
    import_csv(client, transfer)
    assert (
        stored[(str(STOCK.stock_id), "2024-01-02")]["raw_payload"]["csv_sha256"] == transfer.sha256
    )


def test_import_cli_manifest_mismatch_never_connects(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    from scripts import import_breeze

    original = request()
    csv_path, result_path, request_path = (
        tmp_path / name for name in ("p.csv", "r.json", "q.json")
    )
    csv_path.write_bytes(sample())
    result_path.write_text(build_result_manifest(sample(), original).model_dump_json())
    request_path.write_text(request().model_dump_json())
    db = MagicMock()
    monkeypatch.setattr(import_breeze, "PostgresClient", db)
    result = CliRunner().invoke(
        import_breeze.main,
        [
            "--input",
            str(csv_path),
            "--request-file",
            str(request_path),
            "--result-manifest",
            str(result_path),
        ],
    )
    assert result.exit_code != 0 and "original request" in result.output
    db.assert_not_called()


def test_manifest_cli_sample_export_and_validation_without_database(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    from scripts import export_breeze, import_breeze
    from stock_research.ingestion.breeze_transfer import ExportSettings

    original = request()
    stock_path, request_path, result_path, csv_path = (
        tmp_path / name for name in ("stock.json", "request.json", "result.json", "prices.csv")
    )
    stock_path.write_text(STOCK.model_dump_json())
    request_path.write_text(original.model_dump_json())
    config = ExportSettings(
        _env_file=None,
        breeze_api_key="sample-key",
        breeze_api_secret="sample-secret",
        breeze_session_token="sample-token",
    )
    monkeypatch.setattr(export_breeze, "ExportSettings", MagicMock(return_value=config))
    isolated = MagicMock()
    isolated.return_value.fetch_history.return_value = bars()
    monkeypatch.setattr(export_breeze, "IsolatedBreezeCollector", isolated)
    run = CliRunner().invoke(
        export_breeze.main,
        [
            "--stock-file",
            str(stock_path),
            "--from-date",
            START.isoformat(),
            "--date",
            END.isoformat(),
            "--output",
            str(csv_path),
            "--request-file",
            str(request_path),
            "--result-manifest",
            str(result_path),
        ],
    )
    assert run.exit_code == 0, run.output
    db = MagicMock()
    monkeypatch.setattr(import_breeze, "PostgresClient", db)
    run = CliRunner().invoke(
        import_breeze.main,
        [
            "--input",
            str(csv_path),
            "--request-file",
            str(request_path),
            "--result-manifest",
            str(result_path),
            "--validate-only",
        ],
    )
    assert run.exit_code == 0, run.output
    assert "Validated 2 unique candles" in run.output
    db.assert_not_called()
