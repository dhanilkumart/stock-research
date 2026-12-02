"""HTTP/job tests use private temporary storage and fake collectors only."""

import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from starlette.testclient import TestClient

from stock_research.bridge.app import create_app
from stock_research.bridge.config import BridgeSettings
from stock_research.bridge.jobs import BridgeError, JobManager
from stock_research.ingestion.adapters import breeze
from stock_research.ingestion.breeze_transfer import (
    CollectionRequest,
    ExportSettings,
    verify_result,
)
from tests.unit.test_breeze_transfer import END, START, STOCK, bars

TOKEN = "offline-bridge-token-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Bridge tests must never connect to a database or live API")

    # Windows asyncio builds its private wakeup socketpair using loopback connect.
    # Permit only that synchronous socketpair construction, never application I/O.
    constructing_pair = threading.local()
    real_pair, real_connect = socket.socketpair, socket.socket.connect

    def private_pair(*args, **kwargs):
        constructing_pair.active = True
        try:
            return real_pair(*args, **kwargs)
        finally:
            constructing_pair.active = False

    def guarded_connect(sock, *args, **kwargs):
        if getattr(constructing_pair, "active", False):
            return real_connect(sock, *args, **kwargs)
        return forbidden()

    monkeypatch.setattr(socket, "socketpair", private_pair)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr("psycopg.connect", forbidden)


def config(tmp_path, **overrides):
    return BridgeSettings(
        _env_file=None, token=TOKEN, storage_dir=tmp_path / "private-jobs", **overrides
    )


def credentials():
    return ExportSettings(
        _env_file=None,
        breeze_api_key="sample-key",
        breeze_api_secret="sample-secret",
        breeze_session_token="sample-session",
    )


class FakeCollector:
    def __init__(self, *args, **kwargs):
        pass

    def fetch_history(self, symbol, start, end):
        return bars()


def original(**overrides):
    return CollectionRequest(
        job_id=uuid4(), stock=STOCK, requested_from=START, requested_to=END, **overrides
    )


def submit(client, request=None, key=None, **kwargs):
    request = request or original()
    return client.post(
        "/v1/history-jobs",
        json=request.model_dump(mode="json"),
        headers={**AUTH, "Idempotency-Key": key or str(uuid4())},
        **kwargs,
    )


def wait_for(client, job_id, status="completed", timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/v1/history-jobs/{job_id}", headers=AUTH)
        assert response.status_code == 200, response.text
        job = response.json()
        if job["status"] == status:
            return job
        if job["status"] == "failed" and status != "failed":
            pytest.fail(f"Unexpected safe failure: {job['error']}")
        time.sleep(0.01)
    pytest.fail("Offline job did not reach expected status")


def test_health_and_authentication_before_parsing(tmp_path):
    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, manager)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        for path in (
            "/v1/history-jobs",
            f"/v1/history-jobs/{uuid4()}",
            f"/v1/history-jobs/{uuid4()}/result",
        ):
            result = (
                client.post(path, content=b"bad") if path.endswith("jobs") else client.get(path)
            )
            assert result.status_code == 401
            assert result.json()["error"]["code"] == "unauthorized"
        result = client.get(
            f"/v1/history-jobs/{uuid4()}", headers={"Authorization": "Bearer wrong"}
        )
        assert result.status_code == 401
        assert "sample-secret" not in result.text and "DATABASE_URL" not in result.text


def test_submit_transition_manifest_and_exact_csv_download(tmp_path):
    settings = config(tmp_path)
    entered, release = threading.Event(), threading.Event()

    class Blocking(FakeCollector):
        def fetch_history(self, *args):
            entered.set()
            assert release.wait(5)
            return bars()

    manager = JobManager(settings, credentials, Blocking)
    with TestClient(create_app(settings, manager)) as client:
        request = original()
        response = submit(client, request)
        assert response.status_code == 202 and response.json()["job_id"] == str(request.job_id)
        assert response.json()["status"] == "queued"
        assert response.headers["location"].endswith(str(request.job_id))
        assert entered.wait(3)
        running = client.get(response.headers["location"], headers=AUTH).json()
        assert running["status"] == "running"
        assert client.get(response.headers["location"] + "/result", headers=AUTH).status_code == 409
        release.set()
        job = wait_for(client, request.job_id)
        result = client.get(response.headers["location"] + "/result", headers=AUTH)
        assert result.status_code == 200
        assert result.headers["content-type"].startswith("text/csv")
        assert result.headers["x-checksum-sha256"] == hashlib.sha256(result.content).hexdigest()
        assert result.headers["cache-control"] == "no-store"
        assert "owner" not in job and "key_hash" not in job
        from stock_research.ingestion.breeze_transfer import ResultManifest

        manifest = ResultManifest.model_validate(job["result_manifest"])
        assert manifest.file_size == len(result.content) and manifest.row_count == 2
        assert verify_result(result.content, manifest, request).stock == STOCK
        assert client.get(response.headers["location"] + "/result").status_code == 401
        assert (
            client.get(
                response.headers["location"] + "/result?path=../../.env", headers=AUTH
            ).status_code
            == 400
        )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda x: x.update(job_id="../../.env"),
        lambda x: x["stock"].update(nse_symbol="TCS"),
        lambda x: x.update(requested_to="2099-01-01"),
        lambda x: x.update(requested_from="2020-01-01"),
        lambda x: x.update(output="/tmp/secret"),
        lambda x: x.update(url="http://127.0.0.1:5440"),
        lambda x: x["stock"].update(stock_id="00000000-0000-0000-0000-000000000000"),
        lambda x: x["stock"].update(isin=" "),
    ],
)
def test_submission_validation_rejects_untrusted_fields(tmp_path, mutate):
    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, manager)) as client:
        payload = original().model_dump(mode="json")
        mutate(payload)
        result = client.post(
            "/v1/history-jobs", json=payload, headers={**AUTH, "Idempotency-Key": "request-key-1"}
        )
        assert result.status_code == 422, result.text
        assert not manager.jobs


def test_idempotency_duplicate_payload_and_persistent_restart(tmp_path):
    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, manager)) as client:
        request = original()
        first = submit(client, request, "original-key")
        repeated = submit(client, request, "original-key")
        assert first.status_code == repeated.status_code == 202
        assert len(manager.jobs) == 1
        assert submit(client, original(), "original-key").status_code == 409
        assert (
            submit(client, original(), "different-key").json()["error"]["code"]
            == "duplicate_request"
        )
        wait_for(client, request.job_id)
    replacement = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, replacement)) as client:
        assert submit(client, request, "original-key").json()["status"] == "completed"
        assert len(replacement.jobs) == 1


def test_queue_capacity_unique_ids_and_storage_lease(tmp_path):
    settings = config(tmp_path, queue_capacity=1)
    manager = JobManager(settings, credentials, FakeCollector)
    manager.start(worker=False)
    try:
        request = original()
        manager.submit(request, "first-key")
        other = original().model_copy(update={"requested_from": date(2023, 11, 29)})
        with pytest.raises(BridgeError) as caught:
            manager.submit(other, "second-key")
        assert caught.value.code == "queue_full"
        collision = request.model_copy(update={"requested_from": date(2023, 11, 29)})
        with pytest.raises(BridgeError) as caught:
            manager.submit(collision, "third-key")
        assert caught.value.code == "job_id_conflict"
        with pytest.raises(RuntimeError, match="owns this storage"):
            JobManager(settings, credentials, FakeCollector).start(worker=False)
    finally:
        manager.close()


def test_single_worker_and_shared_pacing_across_jobs(tmp_path):
    settings = config(tmp_path)
    active, maximum = 0, 0
    times = []
    lock = threading.Lock()

    class Observed(FakeCollector):
        def fetch_history(self, *args):
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
                times.append(time.monotonic())
            time.sleep(0.02)
            with lock:
                active -= 1
            return bars()

    manager = JobManager(settings, credentials, Observed)
    with TestClient(create_app(settings, manager)) as client:
        first = original()
        second = original().model_copy(update={"requested_from": date(2023, 11, 29)})
        assert submit(client, first).status_code == 202
        assert submit(client, second).status_code == 202
        wait_for(client, first.job_id)
        wait_for(client, second.job_id)
        assert maximum == 1 and len(times) == 2
        assert times[1] - times[0] >= settings.pace_seconds


@pytest.mark.parametrize(
    "code,attempts",
    [
        ("authentication_failed", 1),
        ("request_rejected", 1),
        ("invalid_candle", 1),
        ("empty_window", 1),
        ("request_failed", 2),
        ("collection_timeout", 2),
    ],
)
def test_safe_failures_and_bounded_retry_policy(tmp_path, code, attempts):
    settings = config(tmp_path, retry_seconds=1)
    calls = []

    class Failing(FakeCollector):
        def fetch_history(self, *args):
            calls.append(1)
            raise breeze.BreezeError("DO_NOT_EXPOSE_sample-secret", code=code)

    manager = JobManager(settings, credentials, Failing)
    with TestClient(create_app(settings, manager)) as client:
        request = original()
        assert submit(client, request).status_code == 202
        job = wait_for(client, request.job_id, "failed")
        assert job["attempts"] == attempts == len(calls)
        assert job["error"]["code"] == code
        assert "DO_NOT_EXPOSE" not in json.dumps(job)
        assert (
            client.get(f"/v1/history-jobs/{request.job_id}/result", headers=AUTH).status_code == 409
        )
        # Same key returns its failure; new key/UUID may retry the same failed payload.
        assert submit(client, original()).status_code == 202


def test_transient_failure_then_success(tmp_path):
    settings = config(tmp_path, retry_seconds=1)
    calls = 0

    class Flaky(FakeCollector):
        def fetch_history(self, *args):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise breeze.BreezeError("Private failure", code="request_failed")
            return bars()

    with TestClient(create_app(settings, JobManager(settings, credentials, Flaky))) as client:
        request = original()
        submit(client, request)
        assert wait_for(client, request.job_id)["attempts"] == 2


def test_size_limits_streaming_body_and_media_type(tmp_path):
    settings = config(tmp_path, max_csv_bytes=1024)

    class Large(FakeCollector):
        def fetch_history(self, *args):
            return [
                bars()[0].model_copy(update={"trade_date": date(2024, 1, n)}) for n in range(1, 20)
            ]

    manager = JobManager(settings, credentials, Large)
    with TestClient(create_app(settings, manager)) as client:
        response = client.post("/v1/history-jobs", content=b"x" * 9000, headers=AUTH)
        assert response.status_code == 413
        response = client.post(
            "/v1/history-jobs", content=iter([b"x" * 5000, b"x" * 5000]), headers=AUTH
        )
        assert response.status_code == 413
        assert client.post("/v1/history-jobs", content=b"{}", headers=AUTH).status_code == 415
        assert client.post("/v1/history-jobs", json={}, headers=AUTH).status_code == 400
        request = original()
        submit(client, request)
        assert wait_for(client, request.job_id, "failed")["error"]["code"] == "result_too_large"
        assert not list((settings.storage_dir / str(request.job_id)).glob("*.csv"))


@pytest.mark.parametrize(
    "path",
    [
        "/v1/history-jobs/%2e%2e/result",
        "/v1/history-jobs/not-a-uuid/result",
        "/v1/history-jobs/%2e%2e%2f.env/result",
        "/v1/history-jobs/../../.env",
    ],
)
def test_path_traversal_and_unknown_jobs(tmp_path, path):
    settings = config(tmp_path)
    with TestClient(
        create_app(settings, JobManager(settings, credentials, FakeCollector))
    ) as client:
        assert client.get(path, headers=AUTH).status_code == 404


def test_recovery_fails_interrupted_jobs_and_hides_partial_results(tmp_path):
    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    manager.start(worker=False)
    request = original()
    job = manager.submit(request, "recovery-key")
    manager.jobs[request.job_id].status = "running"
    manager.jobs[request.job_id].attempts = 1
    manager._save(manager.jobs[request.job_id])
    partial = settings.storage_dir / str(request.job_id) / "attempt-1.csv"
    partial.write_text("incomplete")
    manager.close()
    restarted = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, restarted)) as client:
        status = client.get(f"/v1/history-jobs/{request.job_id}", headers=AUTH).json()
        assert status["status"] == "failed" and status["error"]["code"] == "interrupted"
        assert not partial.exists()
        assert (
            client.get(f"/v1/history-jobs/{request.job_id}/result", headers=AUTH).status_code == 409
        )
        assert job.request == request


def test_tampered_artifact_is_never_downloadable(tmp_path):
    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, manager)) as client:
        request = original()
        submit(client, request)
        wait_for(client, request.job_id)
        path = settings.storage_dir / str(request.job_id) / "attempt-1.csv"
        path.write_text("tampered")
        assert (
            client.get(f"/v1/history-jobs/{request.job_id}/result", headers=AUTH).status_code == 409
        )
        assert manager.get(request.job_id).status == "failed"


def test_retention_cleanup_preserves_active_and_unrelated_files(tmp_path):
    settings = config(tmp_path, retention_seconds=60)
    manager = JobManager(settings, credentials, FakeCollector)
    manager.start(worker=False)
    try:
        first = original()
        manager.submit(first, "retention-key")
        job = manager.jobs[first.job_id]
        job.updated_at = datetime.now(UTC) - timedelta(seconds=120)
        manager._save(job)
        manager.cleanup()
        assert first.job_id in manager.jobs  # Active jobs are never age-deleted.
        job.status = "failed"
        manager._save(job)
        unrelated = settings.storage_dir / "keep-me.txt"
        unrelated.write_text("not a job")
        manager.cleanup()
        assert first.job_id not in manager.jobs
        assert not (settings.storage_dir / str(first.job_id)).exists()
        assert unrelated.exists()
    finally:
        manager.close()


def test_token_rotation_does_not_authorize_old_jobs(tmp_path):
    settings = config(tmp_path)
    first = JobManager(settings, credentials, FakeCollector)
    first.start(worker=False)
    request = original()
    first.submit(request, "rotation-key")
    first.close()
    rotated = settings.model_copy(
        update={"token": settings.token.__class__("different-token-" + "z" * 32)}
    )
    with TestClient(create_app(rotated, JobManager(rotated, credentials, FakeCollector))) as client:
        assert client.get(f"/v1/history-jobs/{request.job_id}", headers=AUTH).status_code == 401
        new_auth = {"Authorization": "Bearer " + rotated.token.get_secret_value()}
        assert client.get(f"/v1/history-jobs/{request.job_id}", headers=new_auth).status_code == 404


def test_raw_storage_exception_is_safe_structured_response(tmp_path, monkeypatch):
    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, manager), raise_server_exceptions=False) as client:
        monkeypatch.setattr(
            manager, "get", MagicMock(side_effect=OSError("DO_NOT_EXPOSE_DATABASE_PASSWORD"))
        )
        response = client.get(f"/v1/history-jobs/{uuid4()}", headers=AUTH)
        assert response.status_code == 500 and response.json()["error"]["code"] == "internal_error"
        assert "DO_NOT_EXPOSE" not in response.text


def test_bridge_import_has_no_database_dependency():
    code = """
import builtins
original = builtins.__import__
def guard(name, *args, **kwargs):
    if name.startswith(('psycopg', 'dastock.db', 'breeze_connect')):
        raise AssertionError('Forbidden eager dependency')
    return original(name, *args, **kwargs)
builtins.__import__ = guard
from stock_research.bridge.app import create_app
"""
    env = {**os.environ, "PYTHONPATH": "src"}
    response = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, timeout=15, env=env
    )
    assert response.returncode == 0, "Bridge imports must be independent of PostgreSQL and SDK I/O"


def test_bridge_uses_real_isolated_collector_protocol_with_mock_process(tmp_path, monkeypatch):
    from stock_research.ingestion import breeze_collector

    settings = config(tmp_path)
    monkeypatch.setattr(breeze.platform, "system", lambda: "Linux")
    run = MagicMock(
        return_value=subprocess.CompletedProcess(
            [],
            0,
            json.dumps(
                {"status": "ok", "candles": [bar.model_dump(mode="json") for bar in bars()]}
            ).encode(),
        )
    )
    monkeypatch.setattr(breeze_collector.IsolatedBreezeCollector, "_cancellable_run", run)
    with TestClient(create_app(settings, JobManager(settings, credentials))) as client:
        request = original()
        submit(client, request)
        wait_for(client, request.job_id)
        assert run.call_count == 1
        assert "sample-secret" not in str(run.call_args.args[0])


def test_collecting_subprocess_timeout_reaches_failed_status(tmp_path, monkeypatch):
    from stock_research.ingestion import breeze_collector

    settings = config(tmp_path, max_attempts=1)
    monkeypatch.setattr(breeze.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        breeze_collector.IsolatedBreezeCollector,
        "_cancellable_run",
        MagicMock(side_effect=subprocess.TimeoutExpired("hidden", 1)),
    )
    with TestClient(create_app(settings, JobManager(settings, credentials))) as client:
        request = original()
        submit(client, request)
        job = wait_for(client, request.job_id, "failed")
        assert job["error"]["code"] == "collection_timeout"


def test_completed_artifact_recovery_and_orphan_cleanup(tmp_path):
    settings = config(tmp_path, retention_seconds=60)
    manager = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, manager)) as client:
        request = original()
        submit(client, request)
        wait_for(client, request.job_id)
    manifest = settings.storage_dir / str(request.job_id) / "attempt-1.result.json"
    manifest.unlink()
    orphan = settings.storage_dir / str(uuid4())
    orphan.mkdir(mode=0o700)
    (orphan / "attempt-1.csv").write_text("partial")
    old = (datetime.now(UTC) - timedelta(seconds=120)).timestamp()
    os.utime(orphan, (old, old))
    restarted = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, restarted)) as client:
        result = client.get(f"/v1/history-jobs/{request.job_id}", headers=AUTH).json()
        assert result["status"] == "failed" and result["error"]["code"] == "artifact_invalid"
        assert not orphan.exists()


def test_worker_cancels_cleanly_on_service_shutdown(tmp_path):
    settings = config(tmp_path)
    entered = threading.Event()

    class Cancelling(FakeCollector):
        def __init__(self, *args, cancel_event, **kwargs):
            self.cancel_event = cancel_event

        def fetch_history(self, *args):
            entered.set()
            assert self.cancel_event.wait(5)
            raise breeze.BreezeError("Stopped", code="interrupted")

    manager = JobManager(settings, credentials, Cancelling)
    request = original()
    with TestClient(create_app(settings, manager)) as client:
        submit(client, request)
        assert entered.wait(3)
    assert manager.thread is None and manager.lease is None
    metadata = json.loads(
        (settings.storage_dir / str(request.job_id) / "metadata.json").read_bytes()
    )
    assert metadata["status"] == "failed" and metadata["error_code"] == "interrupted"


def test_artifact_symlink_cannot_read_or_delete_outside_store(tmp_path):
    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    with TestClient(create_app(settings, manager)) as client:
        request = original()
        submit(client, request)
        wait_for(client, request.job_id)
        artifact = settings.storage_dir / str(request.job_id) / "attempt-1.csv"
        outside = tmp_path / "outside.txt"
        outside.write_text("must stay private and untouched")
        artifact.unlink()
        try:
            artifact.symlink_to(outside)
        except OSError:
            pytest.skip("OS does not grant symlink creation to this local test user")
        response = client.get(f"/v1/history-jobs/{request.job_id}/result", headers=AUTH)
        assert response.status_code == 409
        assert outside.read_text() == "must stay private and untouched"
        assert "must stay private" not in response.text


def test_refuses_unowned_storage_and_never_cleans_its_files(tmp_path):
    settings = config(tmp_path)
    settings.storage_dir.mkdir(mode=0o700)
    unrelated = settings.storage_dir / str(uuid4())
    unrelated.mkdir()
    keep = unrelated / "keep.txt"
    keep.write_text("another application's file")
    with pytest.raises(RuntimeError, match="Refusing to adopt"):
        JobManager(settings, credentials, FakeCollector).start(worker=False)
    assert keep.read_text() == "another application's file"


def test_concurrent_idempotent_acceptance_and_record_limit(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    settings = config(tmp_path, max_job_records=1)
    manager = JobManager(settings, credentials, FakeCollector)
    manager.start(worker=False)
    try:
        request = original()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(
                pool.map(lambda _: manager.submit(request, "same-request-key"), range(16))
            )
        assert len(manager.jobs) == 1
        assert {job.request.job_id for job in results} == {request.job_id}
        with pytest.raises(BridgeError) as caught:
            manager.submit(
                original().model_copy(update={"requested_from": date(2023, 11, 29)}), "second-key"
            )
        assert caught.value.code == "storage_full"
        contents = (settings.storage_dir / str(request.job_id) / "metadata.json").read_text()
        assert (
            TOKEN not in contents
            and "sample-secret" not in contents
            and "DATABASE_URL" not in contents
        )
    finally:
        manager.close()


def test_request_body_timeout_and_duplicate_auth_headers(tmp_path):
    import asyncio

    settings = config(tmp_path, request_timeout_seconds=1)
    app = create_app(settings, JobManager(settings, credentials, FakeCollector))

    async def exercise():
        messages = []

        async def slow_receive():
            await asyncio.sleep(10)
            return {"type": "http.request", "body": b"{}"}

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "method": "POST",
            "path": "/v1/history-jobs",
            "headers": [(b"authorization", AUTH["Authorization"].encode())],
        }
        await app(scope, slow_receive, send)
        assert messages[0]["status"] == 408
        assert b"request_timeout" in messages[1]["body"]
        messages.clear()
        scope["headers"].append(scope["headers"][0])
        await app(scope, slow_receive, send)
        assert messages[0]["status"] == 401

    asyncio.run(exercise())


def test_corrupt_persisted_error_code_is_not_exposed(tmp_path):
    from stock_research.bridge.jobs import Job

    now = datetime.now(UTC)
    job = Job(
        request=original(),
        owner="x",
        key_hash="y",
        fingerprint="z",
        status="failed",
        created_at=now,
        updated_at=now,
        error_code="PRIVATE_CORRUPT_METADATA",
    )
    public = job.public()
    assert public["error"]["code"] == "collector_failed"
    assert "PRIVATE_CORRUPT_METADATA" not in json.dumps(public)


@pytest.mark.parametrize("interruption", ["submission", "poll", "download"])
def test_http_client_coordinator_end_to_end_recovery(tmp_path, interruption):
    import httpx

    from stock_research.local_breeze.client import BridgeClient
    from stock_research.local_breeze.coordinator import CollectionInput, Coordinator
    from tests.unit.test_local_breeze import config as local_config

    settings = config(tmp_path)
    manager = JobManager(settings, credentials, FakeCollector)
    imports, posts = [], []
    interrupted = False
    with TestClient(create_app(settings, manager)) as api:

        def relay(message):
            nonlocal interrupted
            path = message.url.path
            response = api.request(
                message.method, path, content=message.content, headers=dict(message.headers)
            )
            if message.method == "POST":
                posts.append(message.headers["idempotency-key"])
            is_target = (
                (interruption == "submission" and message.method == "POST")
                or (
                    interruption == "poll"
                    and message.method == "GET"
                    and response.status_code == 200
                    and not path.endswith("result")
                )
                or (interruption == "download" and path.endswith("/result"))
            )
            if is_target and not interrupted:
                interrupted = True
                raise httpx.ReadTimeout("PRIVATE_NETWORK_ERROR", request=message)
            return httpx.Response(
                response.status_code, content=response.content, headers=dict(response.headers)
            )

        local = local_config(tmp_path).model_copy(update={"bridge_token": settings.token})

        def imported(config, operation, work, request_file):
            verify_result(
                (work / "history.csv").read_bytes(), operation.manifest, operation.request
            )
            assert (
                CollectionRequest.model_validate_json(request_file.read_bytes())
                == operation.request
            )
            assert operation.replacement_policy == "reject"
            imports.append(operation.operation_id)

        coordinator = Coordinator(
            local,
            client_factory=lambda cfg: BridgeClient(cfg, transport=httpx.MockTransport(relay)),
            stock_reader=lambda *args: STOCK,
            import_runner=imported,
        )
        operation = coordinator.prepare(
            CollectionInput(stock_id=STOCK.stock_id, from_date=START, to_date=END)
        )
        for _ in range(4):
            result = coordinator.run(operation.operation_id)
            if result.status == "completed":
                break
            assert result.status == "waiting_retry"
            time.sleep(0.05)
        assert interrupted and result.status == "completed"
        coordinator.run(operation.operation_id)
        assert imports == [operation.operation_id]
        assert len(posts) == 1
