"""Private local operation records. This store contains no API/database credentials."""

from __future__ import annotations

import json
import os
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from stock_research.ingestion.breeze_prices import ReplacementPolicy
from stock_research.ingestion.breeze_transfer import (
    CollectionRequest,
    ResultManifest,
    atomic_write_new,
)
from stock_research.local_breeze.client import ERRORS, LocalError

State = Literal[
    "prepared",
    "submitting",
    "queued",
    "running",
    "downloading",
    "verified",
    "importing",
    "completed",
    "waiting_retry",
    "failed",
    "attention_required",
]


def linked(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


class Lease:
    """OS-backed lock releases after a crash. State locks avoid Windows read/replace races."""

    def __init__(self, path: Path, *, wait: float = 0):
        self.path, self.wait = path, wait
        self.file: BinaryIO | None = None

    def __enter__(self) -> Lease:
        if linked(self.path):
            raise LocalError("local_error")
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        file: BinaryIO = os.fdopen(fd, "r+b")
        deadline = time.monotonic() + self.wait
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)  # type: ignore[attr-defined]
                self.file = file
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    file.close()
                    raise LocalError("operation_busy") from None
                time.sleep(0.02)

    def __exit__(self, *args: object) -> None:
        if self.file is not None:
            self.file.close()
            self.file = None


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID
    request: CollectionRequest
    idempotency_key: str
    bridge_origin_hash: str
    replacement_policy: ReplacementPolicy = "reject"
    status: State = "prepared"
    remote_status: str | None = None
    accepted: bool = False
    submission_started_at: datetime | None = None
    updated_at: datetime
    manifest: ResultManifest | None = None
    error_code: str | None = None

    def public(self) -> dict[str, object]:
        return {
            "operation_id": str(self.operation_id),
            "job_id": str(self.request.job_id),
            "stock_id": str(self.request.stock.stock_id),
            "status": self.status,
            "remote_status": self.remote_status,
            "replacement_policy": self.replacement_policy,
            "updated_at": self.updated_at.isoformat(),
            "rows_processed": self.manifest.row_count
            if self.status == "completed" and self.manifest
            else None,
            "result_manifest": self.manifest.model_dump(mode="json") if self.manifest else None,
            "error": {
                "code": self.error_code if self.error_code in ERRORS else "local_error",
                "message": ERRORS.get(self.error_code, ERRORS["local_error"]),
            }
            if self.error_code
            else None,
        }


class OperationStore:
    def __init__(self, root: Path):
        self.root = root
        if not root.is_absolute() or linked(root):
            raise LocalError("local_error")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt" and root.stat().st_mode & 0o077:
            raise LocalError("local_error")
        marker = root / ".local-breeze-store.json"
        if not marker.exists() and any(path.name != ".admission.lock" for path in root.iterdir()):
            raise LocalError("local_error")
        with Lease(root / ".admission.lock", wait=5):
            if linked(marker):
                raise LocalError("local_error")
            if not marker.exists():
                atomic_write_new(marker, b'{"version":1}\n')
            if marker.stat().st_size > 128 or json.loads(marker.read_bytes()) != {"version": 1}:
                raise LocalError("local_error")

    def directory(self, operation_id: UUID) -> Path:
        path = self.root / str(operation_id)
        if linked(path) or path.resolve().parent != self.root.resolve():
            raise LocalError("local_error")
        return path

    def path(self, operation_id: UUID, name: str) -> Path:
        path = self.directory(operation_id) / name
        if linked(path) or path.resolve().parent != self.directory(operation_id).resolve():
            raise LocalError("local_error")
        return path

    def load(self, operation_id: UUID) -> Operation:
        with Lease(self.path(operation_id, ".state.lock"), wait=5):
            path = self.path(operation_id, "operation.json")
            if path.stat().st_size > 65536:
                raise LocalError("local_error")
            result = Operation.model_validate_json(path.read_bytes())
        if result.operation_id != operation_id:
            raise LocalError("local_error")
        request_path = self.path(operation_id, "request.json")
        if (
            request_path.stat().st_size > 16384
            or CollectionRequest.model_validate_json(request_path.read_bytes()) != result.request
        ):
            raise LocalError("local_error")
        return result

    def save(self, operation: Operation) -> None:
        operation.updated_at = datetime.now(UTC)
        with Lease(self.path(operation.operation_id, ".state.lock"), wait=5):
            fd, name = tempfile.mkstemp(
                prefix=".state-", dir=self.directory(operation.operation_id)
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    stream.write(operation.model_dump_json())
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(name, self.path(operation.operation_id, "operation.json"))
            finally:
                Path(name).unlink(missing_ok=True)
