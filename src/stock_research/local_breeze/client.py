"""Fixed-origin HTTPS client. Remote messages, paths and filenames are never trusted."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import ValidationError

from stock_research.ingestion.adapters.breeze import BreezeError
from stock_research.ingestion.breeze_transfer import (
    CollectionRequest,
    ResultManifest,
    verify_result,
)
from stock_research.local_breeze.config import LocalSettings

ERRORS = {
    "unauthorized": "Bridge authentication failed; check the private local token.",
    "conflict": "Bridge request conflicts with an existing job; review before creating another request.",
    "invalid_request": "Bridge rejected the stock identity or requested dates.",
    "unavailable": "Bridge is unavailable or its queue is full; resume this operation later.",
    "network": "Bridge network request failed; the original job and key have been retained.",
    "submission_uncertain": "Submission outcome is uncertain; reconcile the retained job before resubmitting.",
    "remote_expired": "The accepted remote job is no longer available; review before collecting again.",
    "remote_failed": "Remote collection failed; no data was imported.",
    "remote_interrupted": "Remote collection was interrupted; no data was imported.",
    "invalid_result": "Bridge result did not match the original request or failed validation.",
    "oversized_result": "Bridge response exceeded the configured size limit.",
    "poll_timeout": "Polling deadline reached; resume the same operation to check its existing job.",
    "import_failed": "Importer failed; verify local database state before any repeat import.",
    "import_timeout": "Importer timed out; its commit outcome requires local database review.",
    "local_interrupted": "Local worker stopped; resume this operation using its original job and key.",
    "operation_busy": "This local operation is already running.",
    "operation_conflict": "An active or uncertain operation already owns this stock and date range. Resume or review it before changing policy.",
    "local_error": "Local collection could not complete; inspect private configuration and storage.",
}


class LocalError(RuntimeError):
    def __init__(self, code: str, *, retryable: bool = False):
        self.code = code if code in ERRORS else "local_error"
        self.retryable = retryable
        super().__init__(ERRORS[self.code])


@dataclass(frozen=True)
class RemoteStatus:
    status: Literal["queued", "running", "completed", "failed"]
    manifest: ResultManifest | None = None
    interrupted: bool = False


def check_manifest(manifest: ResultManifest, request: CollectionRequest) -> None:
    expected = CollectionRequest.model_validate(
        manifest.model_dump(include=set(CollectionRequest.model_fields))
    )
    if expected != request:
        raise LocalError("invalid_result")


class BridgeClient:
    def __init__(self, settings: LocalSettings, *, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.http = httpx.Client(
            base_url=settings.bridge_url,
            headers={
                "Authorization": "Bearer " + settings.bridge_token.get_secret_value(),
                "Accept-Encoding": "identity",
            },
            verify=True,
            follow_redirects=False,
            trust_env=False,
            timeout=httpx.Timeout(settings.request_timeout, connect=settings.connect_timeout),
            transport=transport,
        )

    def close(self) -> None:
        self.http.close()

    @staticmethod
    def _check(response: httpx.Response) -> None:
        if response.status_code in (200, 202):
            return
        code = {
            401: "unauthorized",
            409: "conflict",
            422: "invalid_request",
            503: "unavailable",
            404: "remote_expired",
        }.get(response.status_code, "network")
        raise LocalError(code, retryable=response.status_code in (429, 500, 502, 503, 504))

    def _json(self, method: str, path: str, **kwargs: Any) -> dict[str, Any] | None:
        deadline = time.monotonic() + self.settings.request_timeout
        try:
            with self.http.stream(method, path, **kwargs) as response:
                if response.status_code == 404 and method == "GET":
                    return None
                self._check(response)
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise LocalError("invalid_result")
                raw = bytearray()
                for chunk in response.iter_bytes(4096):
                    raw.extend(chunk)
                    if len(raw) > 32768:
                        raise LocalError("oversized_result")
                    if time.monotonic() > deadline:
                        raise LocalError("network", retryable=True)
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError
                return data
        except httpx.HTTPError:
            raise LocalError("network", retryable=True) from None
        except (ValueError, TypeError):
            raise LocalError("invalid_result") from None

    @staticmethod
    def _status(data: dict[str, Any], request: CollectionRequest) -> RemoteStatus:
        try:
            if (
                data["job_id"] != str(request.job_id)
                or CollectionRequest.model_validate(data["request"]) != request
            ):
                raise ValueError
            state = data["status"]
            if state not in ("queued", "running", "completed", "failed"):
                raise ValueError
            manifest = (
                ResultManifest.model_validate(data["result_manifest"])
                if state == "completed"
                else None
            )
            if manifest is not None:
                check_manifest(manifest, request)
            return RemoteStatus(
                state,
                manifest,
                state == "failed" and (data.get("error") or {}).get("code") == "interrupted",
            )
        except (KeyError, TypeError, ValueError, AttributeError, BreezeError, ValidationError):
            raise LocalError("invalid_result") from None

    def status(self, request: CollectionRequest) -> RemoteStatus | None:
        data = self._json("GET", f"/v1/history-jobs/{request.job_id}")
        return self._status(data, request) if data is not None else None

    def ensure_submitted(
        self,
        request: CollectionRequest,
        key: str,
        *,
        accepted: bool = False,
        attempted: bool = False,
        allow_resubmit: bool = False,
    ) -> RemoteStatus:
        existing = self.status(request)  # Reconcile before every POST, including recovery.
        if existing is not None:
            return existing
        if accepted:
            raise LocalError("remote_expired")
        if attempted and not allow_resubmit:
            raise LocalError("submission_uncertain")
        try:
            data = self._json(
                "POST",
                "/v1/history-jobs",
                json=request.model_dump(mode="json"),
                headers={"Idempotency-Key": key},
            )
        except LocalError as error:
            if error.code == "network":
                reconciled = self.status(request)
                if reconciled is not None:
                    return reconciled
                raise LocalError("submission_uncertain", retryable=True) from None
            raise
        if data is None:
            raise LocalError("invalid_result")
        return self._status(data, request)

    def download(
        self, request: CollectionRequest, manifest: ResultManifest, directory: Path
    ) -> Path:
        check_manifest(manifest, request)
        if manifest.file_size > self.settings.max_csv_bytes:
            raise LocalError("oversized_result")
        directory.mkdir(mode=0o700, parents=False, exist_ok=True)
        if directory.is_symlink() or (
            hasattr(directory, "is_junction") and directory.is_junction()
        ):
            raise LocalError("local_error")
        final = directory / "history.csv"
        if final.is_symlink():
            raise LocalError("local_error")
        if final.exists():
            if final.stat().st_size > self.settings.max_csv_bytes:
                raise LocalError("oversized_result")
            try:
                verify_result(final.read_bytes(), manifest, request)
                return final
            except (BreezeError, ValidationError, ValueError):
                raise LocalError("invalid_result") from None
        fd, name = tempfile.mkstemp(prefix=".download-", dir=directory)
        deadline = time.monotonic() + self.settings.download_timeout
        try:
            with (
                os.fdopen(fd, "wb") as stream,
                self.http.stream("GET", f"/v1/history-jobs/{request.job_id}/result") as response,
            ):
                self._check(response)
                if (
                    response.headers.get("content-type", "").split(";")[0] != "text/csv"
                    or response.headers.get("content-encoding", "identity") != "identity"
                ):
                    raise LocalError("invalid_result")
                length = response.headers.get("content-length")
                if length is not None and int(length) != manifest.file_size:
                    raise LocalError("invalid_result")
                checksum, size = hashlib.sha256(), 0
                for chunk in response.iter_bytes(65536):
                    size += len(chunk)
                    if size > min(manifest.file_size, self.settings.max_csv_bytes):
                        raise LocalError("oversized_result")
                    if time.monotonic() > deadline:
                        raise LocalError("network", retryable=True)
                    stream.write(chunk)
                    checksum.update(chunk)
                stream.flush()
                os.fsync(stream.fileno())
            if size != manifest.file_size or checksum.hexdigest() != manifest.sha256:
                raise LocalError("invalid_result")
            verify_result(
                Path(name).read_bytes(), manifest, request
            )  # Bounded file; existing verifier.
            os.link(name, final)  # Fully verified publication, never overwrite another artifact.
            return final
        except httpx.HTTPError:
            raise LocalError("network", retryable=True) from None
        except (ValueError, BreezeError, ValidationError):
            raise LocalError("invalid_result") from None
        finally:
            Path(name).unlink(missing_ok=True)
