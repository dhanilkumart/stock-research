"""Single-owner filesystem job store and one isolated-collector worker. No database imports."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from stock_research.bridge.config import BridgeSettings
from stock_research.ingestion.adapters.breeze import BreezeError
from stock_research.ingestion.breeze_collector import IsolatedBreezeCollector
from stock_research.ingestion.breeze_transfer import (
    CollectionRequest,
    ExportSettings,
    HistoryCollector,
    ResultManifest,
    export_csv,
    verify_result,
)

KEY = re.compile(r"[A-Za-z0-9_.:-]{8,128}\Z")
FAILURES = {
    "authentication_failed": "Breeze session unavailable; refresh credentials on the VPS before resubmitting.",
    "request_rejected": "Breeze rejected the request; review session, IP registration or rate limits.",
    "request_failed": "Breeze historical request failed after bounded retries.",
    "collection_timeout": "Collection exceeded its execution deadline.",
    "empty_window": "An empty historical window requires source-coverage review.",
    "invalid_candle": "Invalid or incomplete historical candles were rejected.",
    "conflicting_candles": "Conflicting duplicate candles were rejected.",
    "interrupted": "Collection interrupted; submit a new request after review.",
    "artifact_invalid": "Result artifacts failed integrity validation.",
    "result_too_large": "Result exceeded the configured file-size limit.",
    "collector_failed": "Collection failed; review bridge configuration and provider availability.",
}


class BridgeError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code = status, code


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: CollectionRequest
    owner: str
    key_hash: str
    fingerprint: str
    status: Literal["queued", "running", "completed", "failed"] = "queued"
    created_at: datetime
    updated_at: datetime
    attempts: int = 0
    error_code: str | None = None
    result: ResultManifest | None = None

    def public(self) -> dict[str, Any]:
        return {
            "job_id": str(self.request.job_id),
            "status": self.status,
            "request": self.request.model_dump(mode="json"),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "attempts": self.attempts,
            "error": {
                "code": self.error_code if self.error_code in FAILURES else "collector_failed",
                "message": FAILURES.get(self.error_code or "", FAILURES["collector_failed"]),
            }
            if self.error_code
            else None,
            "result_manifest": self.result.model_dump(mode="json") if self.result else None,
        }


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def load_credentials() -> ExportSettings:
    return ExportSettings(_env_file=None)  # type: ignore[call-arg]


def atomic_json(path: Path, data: str) -> None:
    fd, name = tempfile.mkstemp(prefix=".metadata-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        if os.name != "nt":
            directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    finally:
        Path(name).unlink(missing_ok=True)


class JobManager:
    def __init__(
        self,
        settings: BridgeSettings,
        credentials: Callable[[], ExportSettings] = load_credentials,
        collector_factory: Callable[..., HistoryCollector] = IsolatedBreezeCollector,
    ):
        self.settings, self.credentials, self.collector_factory = (
            settings,
            credentials,
            collector_factory,
        )
        self.root = settings.storage_dir
        self.owner = digest(settings.token.get_secret_value())
        self.lock = threading.RLock()
        self.wake = threading.Condition(self.lock)
        self.stop_event = threading.Event()
        self.jobs: dict[UUID, Job] = {}
        self.thread: threading.Thread | None = None
        self.lease: BinaryIO | None = None
        self.not_before = datetime.now(UTC)
        self.next_monotonic = time.monotonic()

    def _path(self, job_id: UUID) -> Path:
        path = self.root / str(job_id)
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise BridgeError(500, "storage_error", "Bridge storage is unavailable.")
        if path.resolve().parent != self.root.resolve():
            raise BridgeError(500, "storage_error", "Bridge storage is unavailable.")
        return path

    def _file(self, job_id: UUID, name: str) -> Path:
        path = self._path(job_id) / name
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise BridgeError(500, "storage_error", "Bridge storage is unavailable.")
        if path.resolve().parent != self._path(job_id).resolve():
            raise BridgeError(500, "storage_error", "Bridge storage is unavailable.")
        return path

    def start(self, *, worker: bool = True) -> None:
        """Acquire the process lease before recovery. worker=False is an offline test hook."""
        if self.lease is not None:
            raise RuntimeError("Job manager already started")
        if self.root.is_symlink() or (
            hasattr(self.root, "is_junction") and self.root.is_junction()
        ):
            raise RuntimeError("Bridge storage must not be a link")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt" and self.root.stat().st_mode & 0o077:
            raise RuntimeError("Bridge storage must be private (mode 0700)")
        if not (self.root / ".bridge-store.json").exists() and any(
            path.name != ".service.lock" for path in self.root.iterdir()
        ):
            raise RuntimeError("Refusing to adopt a nonempty, unmarked storage directory")
        lock_path = self.root / ".service.lock"
        if lock_path.is_symlink():
            raise RuntimeError("Invalid bridge lock file")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        lease = os.fdopen(fd, "r+b")
        try:
            if os.name == "nt":
                import msvcrt

                lease.seek(0)
                msvcrt.locking(lease.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lease.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)  # type: ignore[attr-defined]
        except OSError:
            lease.close()
            raise RuntimeError("Another bridge owns this storage directory") from None
        self.lease = lease
        try:
            marker = self.root / ".bridge-store.json"
            if marker.is_symlink():
                raise RuntimeError("Invalid bridge storage marker")
            if marker.exists():
                if marker.stat().st_size > 128 or json.loads(marker.read_text()) != {
                    "format_version": 1
                }:
                    raise RuntimeError("Invalid bridge storage marker")
            else:
                if any(path.name != ".service.lock" for path in self.root.iterdir()):
                    raise RuntimeError("Refusing to adopt a nonempty, unmarked storage directory")
                atomic_json(marker, json.dumps({"format_version": 1}))
            self._recover()
            self.cleanup()
            self.stop_event.clear()
            if worker:
                self.thread = threading.Thread(
                    target=self._work, name="breeze-single-worker", daemon=True
                )
                self.thread.start()
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        self.stop_event.set()
        with self.wake:
            self.wake.notify_all()
        if self.thread is not None:
            self.thread.join(self.settings.timeout_seconds + 5)
            if self.thread.is_alive():
                raise RuntimeError("Collector has not stopped; storage lease retained")
            self.thread = None
        if self.lease is not None:
            self.lease.close()
            self.lease = None

    def _save(self, job: Job) -> None:
        atomic_json(self._file(job.request.job_id, "metadata.json"), job.model_dump_json())

    def _recover(self) -> None:
        self.jobs.clear()
        pacing = self.root / ".pacing.json"
        if pacing.is_symlink():
            raise RuntimeError("Invalid pacing file")
        if pacing.exists():
            self.not_before = datetime.fromisoformat(json.loads(pacing.read_text())["not_before"])
            if self.not_before.tzinfo is None:
                raise RuntimeError("Invalid pacing timestamp")
        self.not_before = max(
            self.not_before, datetime.now(UTC) + timedelta(seconds=self.settings.pace_seconds)
        )
        remaining = (self.not_before - datetime.now(UTC)).total_seconds()
        if remaining > 301:
            raise RuntimeError("Invalid pacing deadline; inspect service clock and state")
        self.next_monotonic = time.monotonic() + max(0, remaining)
        for directory in self.root.iterdir():
            try:
                job_id = UUID(directory.name)
            except ValueError:
                continue  # Never interpret/remove unrelated files or directories.
            if str(job_id) != directory.name:
                continue
            path = self._file(job_id, "metadata.json")
            if not path.exists():
                # A crash between mkdir and metadata write leaves an unaccepted orphan.
                continue
            if len(self.jobs) >= self.settings.max_job_records or path.stat().st_size > 65536:
                raise RuntimeError("Job metadata storage limit exceeded")
            job = Job.model_validate_json(path.read_bytes())
            if (
                job.request.job_id != job_id
                or job.created_at.tzinfo is None
                or job.updated_at.tzinfo is None
            ):
                raise RuntimeError("Invalid stored job metadata")
            self.jobs[job_id] = job
            if job.status in ("queued", "running"):
                self._fail(job, "interrupted")
            elif job.status == "completed":
                try:
                    if job.result is None:
                        raise ValueError("Completed job missing result metadata")
                    self._read_result(job)
                except Exception:
                    self._fail(job, "artifact_invalid")

    def submit(self, request: CollectionRequest, key: str) -> Job:
        if not KEY.fullmatch(key):
            raise BridgeError(
                400,
                "invalid_idempotency_key",
                "Supply an Idempotency-Key of 8-128 safe ASCII characters.",
            )
        if (request.requested_to - request.requested_from).days + 1 > self.settings.max_range_days:
            raise BridgeError(
                422, "date_range_too_large", "Requested date range exceeds the configured limit."
            )
        stock = request.stock
        if stock.stock_id.int == 0 or any(
            value is not None and (not value.strip() or value != value.strip() or len(value) > 64)
            for value in (stock.isin, stock.bse_code)
        ):
            raise BridgeError(422, "invalid_identity", "Invalid stock identity metadata.")
        key_hash = digest(key)
        payload = request.model_dump(mode="json")
        fingerprint = digest(
            json.dumps({k: v for k, v in payload.items() if k != "job_id"}, sort_keys=True)
        )
        with self.wake:
            if self.lease is None or self.stop_event.is_set():
                raise BridgeError(503, "unavailable", "Bridge is not accepting work.")
            self.cleanup()
            for job in self.jobs.values():
                if job.owner != self.owner:
                    continue
                if job.key_hash == key_hash:
                    if job.request != request:
                        raise BridgeError(
                            409,
                            "idempotency_conflict",
                            "Idempotency-Key was used for a different request.",
                        )
                    return job.model_copy(deep=True)
                if job.fingerprint == fingerprint and job.status != "failed":
                    raise BridgeError(
                        409,
                        "duplicate_request",
                        "This stock/date request already exists; use its original Idempotency-Key.",
                    )
            if request.job_id in self.jobs or self._path(request.job_id).exists():
                raise BridgeError(409, "job_id_conflict", "Job ID is already in use.")
            if (
                sum(j.status == "queued" for j in self.jobs.values())
                >= self.settings.queue_capacity
            ):
                raise BridgeError(
                    503,
                    "queue_full",
                    "Collection queue is full; retry later with the same request and key.",
                )
            if len(self.jobs) >= self.settings.max_job_records:
                raise BridgeError(
                    503, "storage_full", "Job retention capacity reached; retry later."
                )
            orphan_count = sum(
                1
                for path in self.root.iterdir()
                if self._directory_id(path) is not None
                and self._directory_id(path) not in self.jobs
            )
            if len(self.jobs) + orphan_count >= self.settings.max_job_records:
                raise BridgeError(
                    503, "storage_full", "Job retention capacity reached; retry later."
                )
            now = datetime.now(UTC)
            job = Job(
                request=request,
                owner=self.owner,
                key_hash=key_hash,
                fingerprint=fingerprint,
                created_at=now,
                updated_at=now,
            )
            self._path(request.job_id).mkdir(mode=0o700)
            self._save(job)  # Acceptance is durable before returning 202.
            self.jobs[request.job_id] = job
            self.wake.notify()
            return job.model_copy(deep=True)

    def get(self, job_id: UUID) -> Job:
        with self.lock:
            if self.lease is None:
                raise BridgeError(503, "unavailable", "Bridge storage is not open.")
            self.cleanup()
            job = self.jobs.get(job_id)
            if job is None or job.owner != self.owner:
                raise BridgeError(404, "not_found", "Job not found.")
            return job.model_copy(deep=True)

    def _artifact_paths(self, job: Job) -> tuple[Path, Path]:
        return (
            self._file(job.request.job_id, f"attempt-{job.attempts}.csv"),
            self._file(job.request.job_id, f"attempt-{job.attempts}.result.json"),
        )

    def _read_result(self, job: Job) -> tuple[bytes, ResultManifest]:
        csv_path, manifest_path = self._artifact_paths(job)
        if (
            csv_path.stat().st_size > self.settings.max_csv_bytes
            or manifest_path.stat().st_size > 16384
        ):
            raise BreezeError("Result exceeds storage limits", code="result_too_large")
        raw = csv_path.read_bytes()
        if len(raw) > self.settings.max_csv_bytes:
            raise BreezeError("Result exceeds storage limits", code="result_too_large")
        result = ResultManifest.model_validate_json(manifest_path.read_bytes())
        verify_result(raw, result, job.request)
        if job.result is not None and job.result != result:
            raise BreezeError("Result changed", code="artifact_invalid")
        return raw, result

    def download(self, job_id: UUID) -> tuple[bytes, ResultManifest]:
        with self.lock:
            job = self.get(job_id)
            if job.status != "completed":
                raise BridgeError(
                    409, "result_not_ready", "A completed validated result is not available."
                )
            try:
                return self._read_result(
                    job
                )  # Bounded immutable snapshot avoids cleanup/download races.
            except Exception:
                self._fail(self.jobs[job_id], "artifact_invalid")
                raise BridgeError(
                    409, "artifact_invalid", "Result integrity verification failed."
                ) from None

    def _fail(self, job: Job, code: str) -> None:
        job.status, job.error_code, job.result = (
            "failed",
            code if code in FAILURES else "collector_failed",
            None,
        )
        job.updated_at = datetime.now(UTC)
        self._save(job)
        for attempt in range(1, self.settings.max_attempts + 1):
            for name in (f"attempt-{attempt}.csv", f"attempt-{attempt}.result.json"):
                # Unlink a malicious artifact symlink itself, never its target.
                path = self._path(job.request.job_id) / name
                path.unlink(missing_ok=True)

    def cleanup(self) -> None:
        with self.lock:
            if self.lease is None:
                raise RuntimeError("Cleanup requires the exclusive storage lease")
            cutoff = datetime.now(UTC) - timedelta(seconds=self.settings.retention_seconds)
            for job_id, job in list(self.jobs.items()):
                if job.status not in ("completed", "failed") or job.updated_at >= cutoff:
                    continue
                path = self._path(job_id)
                # Canonical UUID, direct child, resolved containment and no link verified above.
                shutil.rmtree(path)
                del self.jobs[job_id]
            for path in self.root.iterdir():
                orphan_id = self._directory_id(path)
                if orphan_id is None or orphan_id in self.jobs:
                    continue
                target = self._path(orphan_id)
                if target.is_dir() and target.stat().st_mtime < cutoff.timestamp():
                    # Orphan from a crash before acceptance, inside the dedicated private store.
                    shutil.rmtree(target)

    @staticmethod
    def _directory_id(path: Path) -> UUID | None:
        try:
            value = UUID(path.name)
            return value if str(value) == path.name else None
        except ValueError:
            return None

    def _pace(self) -> bool:
        remaining = max(0.0, self.next_monotonic - time.monotonic())
        return not self.stop_event.wait(remaining)

    def _record_pacing(self, retry: bool) -> None:
        delay = max(self.settings.pace_seconds, self.settings.retry_seconds if retry else 0)
        self.not_before = datetime.now(UTC) + timedelta(seconds=delay)
        self.next_monotonic = time.monotonic() + delay
        atomic_json(
            self.root / ".pacing.json", json.dumps({"not_before": self.not_before.isoformat()})
        )

    def _run(self, job: Job) -> None:
        for attempt in range(1, self.settings.max_attempts + 1):
            if not self._pace():
                with self.lock:
                    self._fail(job, "interrupted")
                return
            with self.lock:
                job.status, job.attempts, job.updated_at = "running", attempt, datetime.now(UTC)
                self._save(job)
            failure = "collector_failed"
            try:
                collector = self.collector_factory(
                    self.credentials(),
                    self.settings.timeout_seconds,
                    cancel_event=self.stop_event,
                )
                csv_path, result_path = self._artifact_paths(job)
                export_csv(
                    collector,
                    job.request.stock,
                    job.request.requested_from,
                    job.request.requested_to,
                    csv_path,
                    request=job.request,
                    result_manifest=result_path,
                )
                raw, result = self._read_result(job)
                del raw
                with self.lock:
                    if self.stop_event.is_set():
                        self._fail(job, "interrupted")
                    else:
                        job.status, job.result, job.updated_at = (
                            "completed",
                            result,
                            datetime.now(UTC),
                        )
                        self._save(job)
                self._record_pacing(False)
                return
            except BreezeError as error:
                failure = error.code if error.code in FAILURES else "collector_failed"
            except Exception:
                pass  # No upstream exception/credential text enters metadata or API responses.
            retry = (
                failure in ("request_failed", "collection_timeout")
                and attempt < self.settings.max_attempts
            )
            self._record_pacing(retry)
            if not retry or self.stop_event.is_set():
                with self.lock:
                    self._fail(job, "interrupted" if self.stop_event.is_set() else failure)
                return

    def _work(self) -> None:
        while not self.stop_event.is_set():
            try:
                with self.wake:
                    self.cleanup()
                    queued = next((j for j in self.jobs.values() if j.status == "queued"), None)
                    if queued is None:
                        self.wake.wait(timeout=30)
                        continue
                self._run(queued)
            except Exception:
                # Storage failures stop acceptance. Recovery marks unfinished jobs failed.
                self.stop_event.set()
