"""Local bridge workflow tests: mock HTTPS, mock database reads, mock importer writes."""

import hashlib
import json
import os
import subprocess
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from stock_research.ingestion.breeze_transfer import (
    CollectionRequest,
    build_result_manifest,
    decode_csv,
)
from stock_research.local_breeze.client import BridgeClient, LocalError, RemoteStatus
from stock_research.local_breeze.config import ROOT, LocalSettings
from stock_research.local_breeze.coordinator import (
    CollectionInput,
    Coordinator,
    importer,
    read_stock,
)
from stock_research.local_breeze.store import Lease
from tests.unit.test_breeze_transfer import END, START, STOCK, sample

TOKEN = "offline-token-" + "x" * 32


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Local bridge tests must not contact networks or databases")

    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("psycopg.connect", forbidden)


def config(tmp_path, **overrides):
    return LocalSettings(
        _env_file=None,
        BREEZE_BRIDGE_URL="https://bridge.test",
        BREEZE_BRIDGE_TOKEN=TOKEN,
        DATABASE_URL="postgresql://sample:sample@127.0.0.1:5440/stock_research",
        storage_dir=tmp_path / "operations",
        poll_seconds=0.1,
        **overrides,
    )


def original():
    return CollectionRequest(job_id=uuid4(), stock=STOCK, requested_from=START, requested_to=END)


def status(request, state="completed", **overrides):
    result = {
        "job_id": str(request.job_id),
        "request": request.model_dump(mode="json"),
        "status": state,
        "error": None,
        "result_manifest": build_result_manifest(sample(), request).model_dump(mode="json")
        if state == "completed"
        else None,
    }
    result.update(overrides)
    return result


def test_client_reuses_contract_and_authentication(tmp_path):
    request, seen = original(), []

    def handler(message):
        seen.append(message)
        assert message.headers["authorization"] == "Bearer " + TOKEN
        if message.method == "GET":
            return httpx.Response(404)
        assert json.loads(message.content) == request.model_dump(mode="json")
        assert message.headers["idempotency-key"] == "retained-key"
        return httpx.Response(202, json=status(request, "queued"))

    client = BridgeClient(config(tmp_path), transport=httpx.MockTransport(handler))
    try:
        assert client.ensure_submitted(request, "retained-key").status == "queued"
        assert [r.method for r in seen] == ["GET", "POST"]
    finally:
        client.close()


def test_uncertain_submission_is_reconciled_before_same_key_resubmission(tmp_path):
    request, methods, keys = original(), [], []
    accepted = False

    def handler(message):
        nonlocal accepted
        methods.append(message.method)
        if message.method == "GET":
            return (
                httpx.Response(200, json=status(request, "running"))
                if accepted
                else httpx.Response(404)
            )
        keys.append(message.headers["idempotency-key"])
        if len(keys) == 1:
            raise httpx.ReadTimeout("DO_NOT_EXPOSE", request=message)
        accepted = True
        return httpx.Response(202, json=status(request, "queued"))

    client = BridgeClient(config(tmp_path), transport=httpx.MockTransport(handler))
    try:
        with pytest.raises(LocalError, match="uncertain"):
            client.ensure_submitted(request, "unchanged-key")
        result = client.ensure_submitted(
            request, "unchanged-key", attempted=True, allow_resubmit=True
        )
        assert result.status == "queued"
        assert keys == ["unchanged-key", "unchanged-key"]
        assert methods == ["GET", "POST", "GET", "GET", "POST"]
    finally:
        client.close()


def test_lost_post_response_finds_accepted_job_without_second_post(tmp_path):
    request, accepted, posts = original(), False, []

    def handler(message):
        nonlocal accepted
        if message.method == "GET":
            return (
                httpx.Response(200, json=status(request, "queued"))
                if accepted
                else httpx.Response(404)
            )
        accepted = True
        posts.append(message)
        raise httpx.ReadTimeout("private detail", request=message)

    client = BridgeClient(config(tmp_path), transport=httpx.MockTransport(handler))
    try:
        assert client.ensure_submitted(request, "original-key").status == "queued"
        assert len(posts) == 1
    finally:
        client.close()


def test_expired_or_old_uncertain_jobs_are_not_resubmitted(tmp_path):
    calls = []
    client = BridgeClient(
        config(tmp_path),
        transport=httpx.MockTransport(
            lambda message: calls.append(message.method) or httpx.Response(404)
        ),
    )
    try:
        for flags in ({"accepted": True}, {"attempted": True, "allow_resubmit": False}):
            with pytest.raises(LocalError):
                client.ensure_submitted(original(), "original-key", **flags)
        assert calls == ["GET", "GET"]
    finally:
        client.close()


@pytest.mark.parametrize(
    "http_status,code",
    [(401, "unauthorized"), (409, "conflict"), (422, "invalid_request"), (503, "unavailable")],
)
def test_http_errors_are_safe(tmp_path, http_status, code):
    client = BridgeClient(
        config(tmp_path),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(http_status, json={"error": "DO_NOT_EXPOSE_sample-secret"})
        ),
    )
    try:
        with pytest.raises(LocalError) as caught:
            client.status(original())
        assert caught.value.code == code and "DO_NOT_EXPOSE" not in str(caught.value)
    finally:
        client.close()


@pytest.mark.parametrize(
    "url",
    [
        "http://bridge.test",
        "https://user:pass@bridge.test",
        "https://bridge.test/path",
        "https://bridge.test?token=x",
    ],
)
def test_https_origin_is_fixed_and_cannot_contain_secrets_or_redirect_paths(tmp_path, url):
    with pytest.raises(ValidationError):
        config(tmp_path).model_validate({**config(tmp_path).model_dump(), "bridge_url": url})


def test_client_enforces_tls_and_disables_redirects_and_proxy_environment(tmp_path, monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(httpx, "Client", mock)
    BridgeClient(config(tmp_path))
    args = mock.call_args.kwargs
    assert (
        args["verify"] is True and args["trust_env"] is False and args["follow_redirects"] is False
    )
    assert args["timeout"].connect == 5


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data.update(job_id=str(uuid4())),
        lambda data: data["request"]["stock"].update(stock_id=str(uuid4())),
        lambda data: data["request"].update(requested_from="2023-11-29"),
        lambda data: data["result_manifest"]["stock"].update(isin="OTHER"),
    ],
)
def test_remote_status_must_match_original_job_and_stock(tmp_path, change):
    request = original()
    data = status(request)
    change(data)
    client = BridgeClient(
        config(tmp_path), transport=httpx.MockTransport(lambda _: httpx.Response(200, json=data))
    )
    try:
        with pytest.raises(LocalError):
            client.status(request)
    finally:
        client.close()


def test_download_streams_verifies_and_ignores_remote_filename(tmp_path):
    request = original()
    raw = sample()
    manifest = build_result_manifest(raw, request)
    calls = []

    def handler(message):
        calls.append(message)
        assert message.headers["authorization"] == "Bearer " + TOKEN
        return httpx.Response(
            200,
            content=raw,
            headers={
                "content-type": "text/csv",
                "content-disposition": 'attachment; filename="../../danger.csv"',
            },
        )

    client = BridgeClient(config(tmp_path), transport=httpx.MockTransport(handler))
    try:
        path = client.download(request, manifest, tmp_path / "work")
        assert path == tmp_path / "work" / "history.csv"
        assert path.read_bytes() == raw
        assert decode_csv(path.read_bytes()).stock == STOCK
        assert client.download(request, manifest, tmp_path / "work") == path
        assert len(calls) == 1 and not (tmp_path / "danger.csv").exists()
    finally:
        client.close()


@pytest.mark.parametrize(
    "case", ["checksum", "invalid_csv", "oversized", "incomplete", "job", "stock", "range"]
)
def test_bad_downloads_never_publish(tmp_path, case):
    request, raw = original(), sample()
    manifest = build_result_manifest(raw, request)
    if case == "checksum":
        manifest = manifest.model_copy(update={"sha256": "0" * 64})
    elif case == "invalid_csv":
        raw = b"bad CSV\n"
        manifest = manifest.model_copy(
            update={"file_size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        )
    elif case == "oversized":
        raw = raw + b"X" * 9000
    elif case == "incomplete":
        raw = raw[:20]
    elif case == "job":
        manifest = manifest.model_copy(update={"job_id": uuid4()})
    elif case == "stock":
        manifest = manifest.model_copy(
            update={"stock": STOCK.model_copy(update={"stock_id": uuid4()})}
        )
    elif case == "range":
        manifest = manifest.model_copy(update={"requested_from": date(2023, 11, 29)})
    client = BridgeClient(
        config(tmp_path),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, content=raw, headers={"content-type": "text/csv"})
        ),
    )
    try:
        with pytest.raises(LocalError):
            client.download(request, manifest, tmp_path / "work")
        assert not (tmp_path / "work" / "history.csv").exists()
        assert not list((tmp_path / "work").glob(".download-*"))
    finally:
        client.close()


def test_interrupted_download_can_restart_with_same_job(tmp_path):
    request = original()
    calls = []

    class Interrupted(httpx.SyncByteStream):
        def __iter__(self):
            yield sample()[:30]
            raise httpx.ReadError("DO_NOT_EXPOSE")

    def handler(message):
        calls.append(message.url.path)
        return (
            httpx.Response(200, stream=Interrupted(), headers={"content-type": "text/csv"})
            if len(calls) == 1
            else httpx.Response(200, content=sample(), headers={"content-type": "text/csv"})
        )

    client = BridgeClient(config(tmp_path), transport=httpx.MockTransport(handler))
    try:
        manifest = build_result_manifest(sample(), request)
        with pytest.raises(LocalError):
            client.download(request, manifest, tmp_path / "work")
        assert list((tmp_path / "work").iterdir()) == []
        assert client.download(request, manifest, tmp_path / "work").exists()
        assert calls[0] == calls[1]
    finally:
        client.close()


def coordinator(tmp_path, *, import_runner=None, handler=None):
    def default_handler(message):
        request = CollectionRequest.model_validate_json(saved["request"])
        if message.url.path.endswith("/result"):
            return httpx.Response(200, content=sample(), headers={"content-type": "text/csv"})
        return httpx.Response(200, json=status(request))

    saved = {}

    def client_factory(settings):
        return BridgeClient(settings, transport=httpx.MockTransport(handler or default_handler))

    runner = import_runner or MagicMock()
    instance = Coordinator(
        config(tmp_path),
        client_factory=client_factory,
        stock_reader=lambda *args: STOCK,
        import_runner=runner,
    )
    operation = instance.prepare(
        CollectionInput(stock_id=STOCK.stock_id, from_date=START, to_date=END)
    )
    saved["request"] = operation.request.model_dump_json()
    return instance, operation, runner


def test_coordinator_success_retains_request_cleans_transfer_and_deduplicates(tmp_path):
    instance, operation, runner = coordinator(tmp_path)
    result = instance.run(operation.operation_id)
    assert result.status == "completed" and result.public()["rows_processed"] == 2
    assert runner.call_count == 1 and runner.call_args.args[1].replacement_policy == "reject"
    assert not instance.store.path(operation.operation_id, "work").exists()
    assert instance.store.path(operation.operation_id, "request.json").exists()
    assert instance.run(operation.operation_id).status == "completed" and runner.call_count == 1
    repeated = instance.prepare(
        CollectionInput(stock_id=STOCK.stock_id, from_date=START, to_date=END)
    )
    assert repeated.operation_id == operation.operation_id
    text = instance.store.path(operation.operation_id, "operation.json").read_text()
    assert TOKEN not in text and "postgresql" not in text


@pytest.mark.parametrize("code", ["import_failed", "import_timeout"])
def test_importer_uncertainty_requires_review_and_never_repeats(tmp_path, code):
    runner = MagicMock(side_effect=LocalError(code))
    instance, operation, _ = coordinator(tmp_path, import_runner=runner)
    result = instance.run(operation.operation_id)
    assert result.status == "attention_required" and result.error_code == code
    assert not instance.store.path(operation.operation_id, "work").exists()
    instance.run(operation.operation_id)
    assert runner.call_count == 1


@pytest.mark.parametrize(
    "state,error", [("failed", "remote_failed"), ("interrupted", "remote_interrupted")]
)
def test_failed_remote_jobs_never_import(tmp_path, state, error):
    instance, operation, runner = coordinator(tmp_path)
    fake = MagicMock()
    fake.ensure_submitted.return_value = RemoteStatus("failed", interrupted=state == "interrupted")
    instance.client_factory = lambda _: fake
    result = instance.run(operation.operation_id)
    assert result.status == "failed" and result.error_code == error
    runner.assert_not_called()


def test_polling_and_resume_after_worker_interruption_preserve_ids(tmp_path):
    instance, operation, runner = coordinator(tmp_path)
    fake = MagicMock()
    fake.ensure_submitted.return_value = RemoteStatus("queued")
    fake.status.side_effect = [
        RemoteStatus("running"),
        RemoteStatus("completed", build_result_manifest(sample(), operation.request)),
    ]

    def download(request, manifest, work):
        work.mkdir()
        (work / "history.csv").write_bytes(sample())

    fake.download.side_effect = download
    instance.client_factory = lambda _: fake
    before = operation.request, operation.idempotency_key
    assert instance.run(operation.operation_id).status == "completed"
    assert fake.status.call_count == 2 and runner.call_count == 1
    assert (
        instance.store.load(operation.operation_id).request,
        operation.idempotency_key,
    ) == before


def test_recovering_importing_operation_never_runs_importer_again(tmp_path):
    instance, operation, runner = coordinator(tmp_path)
    operation.status = "importing"
    instance.store.save(operation)
    assert instance.status(operation.operation_id).status == "attention_required"
    instance.run(operation.operation_id)
    runner.assert_not_called()


@pytest.mark.parametrize("policy", ["reject", "replace-breeze", "replace-any"])
def test_importer_fixed_command_and_explicit_policy_without_secret_arguments(
    tmp_path, monkeypatch, policy
):
    instance, operation, _ = coordinator(tmp_path)
    operation.replacement_policy = policy
    run = MagicMock(return_value=SimpleNamespace(returncode=0, stdout=b"", stderr=b""))
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setenv("BREEZE_API_SECRET", "must-not-reach-importer-environment")
    importer(instance.settings, operation, tmp_path, tmp_path / "request.json")
    command = run.call_args.args[0]
    assert command[0] == str(
        ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    assert command[1] == str(ROOT / "scripts" / "import_breeze.py")
    assert command[-2:] == ["--replacement-policy", policy]
    assert TOKEN not in str(command) and "BREEZE_API_SECRET" not in run.call_args.kwargs["env"]
    assert run.call_args.kwargs["timeout"] == 120 and "shell" not in run.call_args.kwargs


@pytest.mark.parametrize(
    "failure,expected",
    [
        (subprocess.TimeoutExpired("x", 1), "import_timeout"),
        (OSError("DO_NOT_EXPOSE"), "import_failed"),
        (None, "import_failed"),
    ],
)
def test_importer_errors_are_safe(tmp_path, monkeypatch, failure, expected):
    instance, operation, _ = coordinator(tmp_path)
    monkeypatch.setattr(
        subprocess,
        "run",
        MagicMock(
            side_effect=failure, return_value=SimpleNamespace(returncode=1, stderr=b"DO_NOT_EXPOSE")
        ),
    )
    with pytest.raises(LocalError) as caught:
        importer(instance.settings, operation, tmp_path, tmp_path / "request.json")
    assert caught.value.code == expected and "DO_NOT_EXPOSE" not in str(caught.value)


def test_authoritative_identity_read_uses_read_only_connection(tmp_path, monkeypatch):
    client = MagicMock()
    table = client.table.return_value
    table.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [
        {
            "id": str(STOCK.stock_id),
            "nse_symbol": STOCK.nse_symbol,
            "isin": STOCK.isin,
            "bse_code": STOCK.bse_code,
        }
    ]
    factory = MagicMock(return_value=client)
    monkeypatch.setattr("dastock.db.client.PostgresClient", factory)
    assert read_stock(config(tmp_path), STOCK.stock_id) == STOCK
    assert client.connection.execute.call_args_list[0].args == (
        "SET default_transaction_read_only = on",
    )
    table.upsert.assert_not_called()
    table.insert.assert_not_called()
    client.connection.close.assert_called_once()


def test_single_operation_lease_blocks_duplicate_worker(tmp_path):
    instance, operation, runner = coordinator(tmp_path)
    with (
        Lease(instance.store.path(operation.operation_id, ".worker.lock")),
        pytest.raises(LocalError, match="already running"),
    ):
        instance.run(operation.operation_id)
    runner.assert_not_called()


@pytest.mark.parametrize("state", ["prepared", "running", "waiting_retry", "attention_required"])
def test_same_range_cannot_fork_an_operation_by_changing_policy(tmp_path, state):
    instance, operation, _ = coordinator(tmp_path)
    operation.status = state
    instance.store.save(operation)
    with pytest.raises(LocalError) as caught:
        instance.prepare(
            CollectionInput(
                stock_id=STOCK.stock_id,
                from_date=START,
                to_date=END,
                replacement_policy="replace-any",
            )
        )
    assert caught.value.code == "operation_conflict"


def test_ui_capabilities_are_offline_and_require_no_configuration(monkeypatch):
    from click.testing import CliRunner

    from scripts import local_breeze

    factory = MagicMock(side_effect=AssertionError("Must not read settings or connect"))
    monkeypatch.setattr(local_breeze, "LocalSettings", factory)
    output = CliRunner().invoke(local_breeze.main, ["capabilities"], input="{}")
    assert output.exit_code == 0
    assert json.loads(output.output)["capabilities"] == {
        "supported_symbols": ["RELIANCE"],
        "max_range_days": 1097,
    }
    factory.assert_not_called()


@pytest.mark.parametrize("state", ["importing", "attention_required"])
@pytest.mark.parametrize("change", ["identity", "principal", "overlap", "policy"])
def test_uncertain_import_cannot_be_bypassed(tmp_path, state, change):
    instance, operation, runner = coordinator(tmp_path)
    operation.status = state
    instance.store.save(operation)
    data = dict(stock_id=STOCK.stock_id, from_date=START, to_date=END)
    if change == "identity":
        instance.stock_reader = lambda *args: STOCK.model_copy(
            update={"isin": "INE002A01018" if STOCK.isin != "INE002A01018" else None}
        )
    elif change == "principal":
        instance.origin_hash = "0" * 64
    elif change == "overlap":
        data["from_date"] = date(2024, 1, 1)
    else:
        data["replacement_policy"] = "replace-any"
    with pytest.raises(LocalError) as caught:
        instance.prepare(CollectionInput(**data))
    assert caught.value.code == "operation_conflict"
    runner.assert_not_called()


@pytest.mark.parametrize("cleanup", ["close", "files"])
def test_cleanup_failure_does_not_hide_successful_import(tmp_path, monkeypatch, cleanup):
    instance, operation, runner = coordinator(tmp_path)
    if cleanup == "close":
        factory = instance.client_factory

        def create(settings):
            client = factory(settings)
            client.close = MagicMock(side_effect=OSError("PRIVATE_DETAIL"))
            return client

        instance.client_factory = create
    else:
        monkeypatch.setattr(
            "stock_research.local_breeze.coordinator.shutil.rmtree",
            MagicMock(side_effect=OSError("PRIVATE_DETAIL")),
        )
    assert instance.run(operation.operation_id).status == "completed"
    assert instance.status(operation.operation_id).status == "completed"
    assert instance.run(operation.operation_id).status == "completed"
    assert runner.call_count == 1


def test_completed_match_does_not_hide_a_later_uncertain_overlap(tmp_path):
    instance, original_operation, _ = coordinator(tmp_path)
    original_operation.status = "completed"
    instance.store.save(original_operation)
    later = instance.prepare(
        CollectionInput(stock_id=STOCK.stock_id, from_date=date(2024, 1, 1), to_date=END)
    )
    later.status = "attention_required"
    instance.store.save(later)
    with pytest.raises(LocalError) as caught:
        instance.prepare(CollectionInput(stock_id=STOCK.stock_id, from_date=START, to_date=END))
    assert caught.value.code == "operation_conflict"


def test_unexpected_importer_crash_requires_review_and_is_not_replayed(tmp_path):
    runner = MagicMock(side_effect=RuntimeError("PRIVATE_IMPORT_DIAGNOSTIC"))
    instance, operation, _ = coordinator(tmp_path, import_runner=runner)
    result = instance.run(operation.operation_id)
    assert result.status == "attention_required" and result.error_code == "local_error"
    assert "PRIVATE_IMPORT_DIAGNOSTIC" not in json.dumps(result.public())
    assert instance.run(operation.operation_id).status == "attention_required"
    assert runner.call_count == 1
