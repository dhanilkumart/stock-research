"""Authoritative local reads, HTTPS collection, existing importer subprocess writes only."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, model_validator

from stock_research.ingestion.adapters.breeze import validate_requested_range
from stock_research.ingestion.breeze_prices import ReplacementPolicy
from stock_research.ingestion.breeze_transfer import (
    CollectionRequest,
    StockManifest,
    atomic_write_new,
    require_local_database,
)
from stock_research.local_breeze.client import BridgeClient, LocalError
from stock_research.local_breeze.config import ROOT, LocalSettings
from stock_research.local_breeze.store import Lease, Operation, OperationStore

MAX_RANGE_DAYS = 1097


class CollectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stock_id: UUID
    from_date: date
    to_date: date
    replacement_policy: ReplacementPolicy = "reject"

    @model_validator(mode="after")
    def dates(self) -> CollectionInput:
        validate_requested_range(self.from_date, self.to_date)
        if self.stock_id.int == 0 or (self.to_date - self.from_date).days + 1 > MAX_RANGE_DAYS:
            raise ValueError("Invalid stock/range")
        return self


def read_stock(settings: LocalSettings, stock_id: UUID) -> StockManifest:
    from dastock.db.client import PostgresClient

    url = settings.database_url.get_secret_value()
    require_local_database(url)
    client = PostgresClient(url)
    try:
        client.connection.execute("SET default_transaction_read_only = on")
        client.connection.execute("SET statement_timeout = '5s'")
        rows = (
            client.table("stocks")
            .select("id,nse_symbol,isin,bse_code")
            .eq("id", str(stock_id))
            .limit(1)
            .execute()
            .data
        )
        if len(rows) != 1:
            raise LocalError("invalid_request")
        stock = StockManifest(
            stock_id=rows[0]["id"],
            nse_symbol=rows[0]["nse_symbol"],
            isin=rows[0]["isin"],
            bse_code=rows[0]["bse_code"],
        )
        if stock.stock_id != stock_id:
            raise LocalError("invalid_request")
        stock.require_supported()
        return stock
    finally:
        client.connection.close()


def importer(settings: LocalSettings, operation: Operation, work: Path, request_file: Path) -> None:
    executable = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    command = [
        str(executable),
        str(ROOT / "scripts" / "import_breeze.py"),
        "--input",
        str(work / "history.csv"),
        "--request-file",
        str(request_file),
        "--result-manifest",
        str(work / "result.json"),
        "--replacement-policy",
        operation.replacement_policy,
    ]
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL"}
    }
    env["DATABASE_URL"] = settings.database_url.get_secret_value()
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=env,
            capture_output=True,
            timeout=settings.import_timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise LocalError("import_timeout") from None
    except OSError:
        raise LocalError("import_failed") from None
    if result.returncode != 0:
        raise LocalError("import_failed")  # Never forward raw child output/driver diagnostics.


class Coordinator:
    def __init__(
        self,
        settings: LocalSettings,
        *,
        client_factory: Callable[..., BridgeClient] = BridgeClient,
        stock_reader: Callable[[LocalSettings, UUID], StockManifest] = read_stock,
        import_runner: Callable[[LocalSettings, Operation, Path, Path], None] = importer,
    ):
        self.settings = settings
        self.store = OperationStore(settings.storage_dir)
        self.client_factory, self.stock_reader, self.import_runner = (
            client_factory,
            stock_reader,
            import_runner,
        )
        # Bind recovery to origin + principal without persisting either credential.
        self.origin_hash = hashlib.sha256(
            (settings.bridge_url + "\0" + settings.bridge_token.get_secret_value()).encode()
        ).hexdigest()

    def prepare(self, data: CollectionInput) -> Operation:
        stock = self.stock_reader(self.settings, data.stock_id)
        stock.require_supported()
        if stock.stock_id != data.stock_id:
            raise LocalError("invalid_request")
        with Lease(self.store.root / ".admission.lock", wait=5):
            count = 0
            matching = None
            for directory in self.store.root.iterdir():
                try:
                    operation_id = UUID(directory.name)
                except ValueError:
                    continue
                count += 1
                operation = self.store.load(operation_id)
                exact = (
                    operation.request.stock == stock
                    and operation.request.requested_from == data.from_date
                    and operation.request.requested_to == data.to_date
                    and operation.replacement_policy == data.replacement_policy
                    and operation.bridge_origin_hash == self.origin_hash
                )
                same_stock = operation.request.stock.stock_id == stock.stock_id
                same_range = (
                    operation.request.requested_from == data.from_date
                    and operation.request.requested_to == data.to_date
                )
                overlaps = (
                    operation.request.requested_from <= data.to_date
                    and data.from_date <= operation.request.requested_to
                )
                if (
                    same_stock
                    and not exact
                    and (
                        same_range
                        and operation.status not in ("failed", "completed")
                        or overlaps
                        and operation.status in ("importing", "attention_required")
                    )
                ):
                    raise LocalError("operation_conflict")
                if exact and operation.status != "failed":
                    matching = operation
            # Scan every record first: an older completed match must not conceal
            # a later uncertain import for overlapping prices.
            if matching is not None:
                return matching
            if count >= 1000:
                raise LocalError("local_error")
            operation_id = uuid4()
            request = CollectionRequest(
                job_id=uuid4(),
                stock=stock,
                requested_from=data.from_date,
                requested_to=data.to_date,
            )
            operation = Operation(
                operation_id=operation_id,
                request=request,
                idempotency_key=uuid4().hex,
                bridge_origin_hash=self.origin_hash,
                replacement_policy=data.replacement_policy,
                updated_at=datetime.now(UTC),
            )
            self.store.directory(operation_id).mkdir(mode=0o700)
            atomic_write_new(
                self.store.path(operation_id, "request.json"), request.model_dump_json().encode()
            )
            self.store.save(operation)
            return operation

    def status(self, operation_id: UUID) -> Operation:
        operation = self.store.load(operation_id)
        if operation.bridge_origin_hash != self.origin_hash:
            raise LocalError("local_error")
        if operation.status in (
            "submitting",
            "queued",
            "running",
            "downloading",
            "verified",
            "importing",
        ):
            try:
                with Lease(self.store.path(operation_id, ".worker.lock")):
                    operation = self.store.load(operation_id)
                    if operation.status in (
                        "submitting",
                        "queued",
                        "running",
                        "downloading",
                        "verified",
                        "importing",
                    ):
                        uncertain_import = operation.status == "importing"
                        operation.status = (
                            "attention_required" if uncertain_import else "waiting_retry"
                        )
                        operation.error_code = (
                            "import_timeout" if uncertain_import else "local_interrupted"
                        )
                        self.store.save(operation)
            except LocalError as error:
                if error.code != "operation_busy":
                    raise
        return operation

    def run(self, operation_id: UUID) -> Operation:
        with Lease(self.store.path(operation_id, ".worker.lock")):
            operation = self.status(operation_id)
            if operation.status in ("completed", "failed", "attention_required"):
                return operation
            if operation.status == "importing":
                operation.status, operation.error_code = "attention_required", "import_timeout"
                self.store.save(operation)
                return operation  # A previous process may already have committed.
            work = self.store.path(operation_id, "work")
            if work.exists():
                shutil.rmtree(work)  # Restart downloads from zero; preserve the original request.
            client: BridgeClient | None = None
            try:
                client = self.client_factory(self.settings)
                attempted = operation.submission_started_at is not None
                recent = bool(
                    operation.submission_started_at
                    and 0
                    <= (datetime.now(UTC) - operation.submission_started_at).total_seconds()
                    <= 30
                )
                operation.status, operation.error_code = "submitting", None
                if operation.submission_started_at is None:
                    operation.submission_started_at = datetime.now(UTC)
                self.store.save(operation)
                remote = client.ensure_submitted(
                    operation.request,
                    operation.idempotency_key,
                    accepted=operation.accepted,
                    attempted=attempted,
                    allow_resubmit=recent,
                )
                operation.accepted = True
                deadline = time.monotonic() + self.settings.poll_timeout
                while True:
                    operation.remote_status = remote.status
                    if remote.status == "failed":
                        raise LocalError(
                            "remote_interrupted" if remote.interrupted else "remote_failed"
                        )
                    if remote.status == "completed":
                        break
                    operation.status = remote.status
                    self.store.save(operation)
                    if time.monotonic() >= deadline:
                        raise LocalError("poll_timeout", retryable=True)
                    time.sleep(self.settings.poll_seconds)
                    polled = client.status(operation.request)
                    if polled is None:
                        raise LocalError("remote_expired")
                    remote = polled
                if remote.manifest is None:
                    raise LocalError("invalid_result")
                operation.manifest, operation.status = remote.manifest, "downloading"
                self.store.save(operation)
                client.download(operation.request, remote.manifest, work)
                atomic_write_new(work / "result.json", remote.manifest.model_dump_json().encode())
                operation.status = "verified"
                self.store.save(operation)
                require_local_database(self.settings.database_url.get_secret_value())
                operation.status = "importing"
                self.store.save(operation)  # Persist uncertainty boundary before starting importer.
                self.import_runner(
                    self.settings, operation, work, self.store.path(operation_id, "request.json")
                )
                operation.status = "completed"
            except LocalError as error:
                operation.error_code = error.code
                operation.status = (
                    "attention_required"
                    if operation.status == "importing"
                    or error.code == "submission_uncertain"
                    and not error.retryable
                    else "waiting_retry"
                    if error.retryable
                    else "failed"
                )
            except Exception:
                operation.error_code = "local_error"
                operation.status = (
                    "attention_required" if operation.status == "importing" else "failed"
                )
            finally:
                # Persist the import outcome before best-effort resource cleanup.
                # If this save fails, the durable importing marker still blocks replay.
                self.store.save(operation)
                try:
                    if client is not None:
                        client.close()
                except Exception:
                    pass  # Cleanup must not obscure a completed or uncertain import.
                try:
                    checked = self.store.path(operation_id, "work")
                    if checked.exists():
                        shutil.rmtree(checked)
                except Exception:
                    pass  # Private leftovers can be removed after reviewing durable state.
            return operation
