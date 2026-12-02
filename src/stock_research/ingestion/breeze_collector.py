"""Database-free child-process boundary for SDK side effects and execution deadlines."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from threading import Event

from pydantic import ValidationError

from dastock.models.dhan import DhanCandle
from stock_research.ingestion.adapters.breeze import (
    BreezeAdapter,
    BreezeError,
    quiet_sdk,
    require_vps,
    validate_credentials,
    validate_requested_range,
)
from stock_research.ingestion.breeze_transfer import ExportSettings

SAFE_FAILURES = {
    "authentication_failed": "Breeze authentication failed; refresh the VPS session and check IP registration.",
    "request_failed": "Breeze historical request failed; check session and provider availability.",
    "request_rejected": "Breeze rejected the request; check session, IP registration and rate limits.",
    "empty_window": "Breeze returned an empty historical window; review source coverage before retrying.",
    "invalid_candle": "Breeze returned invalid/incomplete candles; export rejected.",
    "conflicting_candles": "Breeze returned conflicting duplicate candles; export rejected.",
    "breeze_error": "Breeze collection rejected; check configuration and source response validity.",
}


class IsolatedBreezeCollector:
    def __init__(
        self,
        settings: ExportSettings,
        timeout_seconds: int = 300,
        *,
        cancel_event: Event | None = None,
    ):
        validate_credentials(settings)
        if not 1 <= timeout_seconds <= 3600:
            raise BreezeError("Collector timeout must be between 1 and 3600 seconds.")
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self.cancel_event = cancel_event

    def fetch_history(self, symbol: str, start: date, end: date) -> list[DhanCandle]:
        validate_requested_range(start, end)
        require_vps()
        payload = {
            "credentials": {
                field: getattr(self.settings, field).get_secret_value()
                for field in ("breeze_api_key", "breeze_api_secret", "breeze_session_token")
            },
            "symbol": symbol,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "parent_pid": os.getpid(),
        }
        # Secrets travel through stdin, never argv. Do not inherit DATABASE_URL or
        # any unrelated source credentials. The worker never reads an environment file.
        env = {
            key: value
            for key, value in os.environ.items()
            if key.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL"}
        }
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
        try:
            command = [sys.executable, "-m", "stock_research.ingestion.breeze_collector"]
            if self.cancel_event is None:
                result = subprocess.run(
                    command,
                    input=json.dumps(payload).encode(),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=self.timeout_seconds,
                    check=False,
                    env=env,
                )
            else:
                result = self._cancellable_run(command, json.dumps(payload).encode(), env)
        except subprocess.TimeoutExpired:
            # subprocess.run kills and waits for the child before raising.
            raise BreezeError(
                "Breeze collector timed out; no completed export published.",
                code="collection_timeout",
            ) from None

        except OSError:
            raise BreezeError("Could not start the isolated Breeze collector.") from None
        try:
            response = json.loads(result.stdout)
            if result.returncode != 0 or response.get("status") != "ok":
                # Never relay child stdout/stderr or exception text.
                code = response.get("code")
                if code in SAFE_FAILURES:
                    raise BreezeError(SAFE_FAILURES[code], code=code)
                raise BreezeError(
                    "Isolated Breeze collector failed; no completed export published."
                )
            return [DhanCandle.model_validate(bar) for bar in response["candles"]]
        except (ValueError, TypeError, KeyError, AttributeError, ValidationError):
            raise BreezeError(
                "Invalid isolated collector response; no completed export published."
            ) from None

    def _cancellable_run(
        self,
        command: list[str],
        raw: bytes,
        env: dict[str, str],
    ) -> subprocess.CompletedProcess[bytes]:
        assert self.cancel_event is not None
        if self.cancel_event.is_set():
            raise BreezeError("Collector interrupted.", code="interrupted")
        deadline = time.monotonic() + self.timeout_seconds
        with subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        ) as process:
            pending: bytes | None = raw
            try:
                while True:
                    if self.cancel_event.is_set():
                        raise BreezeError("Collector interrupted.", code="interrupted")
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, self.timeout_seconds)
                    try:
                        output, _ = process.communicate(input=pending, timeout=min(0.2, remaining))
                        return subprocess.CompletedProcess(command, process.returncode, output)
                    except subprocess.TimeoutExpired:
                        pending = None  # communicate safely resumes the same stdin/stdout buffers.
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait()


def worker_main() -> int:
    """Private stdin/stdout protocol. No files, database connections or raw SDK output."""
    try:
        request = json.loads(sys.stdin.buffer.read())
        if sys.platform == "linux" and "parent_pid" in request:
            # Set in the child, never preexec_fn in a threaded HTTP process.
            # Prevent an orphan SDK worker surviving a killed/restarted Linux bridge.
            import ctypes
            import signal

            if ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
                raise RuntimeError("Could not establish collector parent lifetime")
            if os.getppid() != request["parent_pid"]:
                raise RuntimeError("Collector parent exited")
        settings = ExportSettings(_env_file=None, **request["credentials"])  # type: ignore[call-arg]
        with quiet_sdk():
            candles = BreezeAdapter(settings).fetch_history(
                request["symbol"],
                date.fromisoformat(request["start"]),
                date.fromisoformat(request["end"]),
            )
        response = {"status": "ok", "candles": [bar.model_dump(mode="json") for bar in candles]}
        code = 0
    except BreezeError as error:
        response = {
            "status": "error",
            "code": error.code if error.code in SAFE_FAILURES else "breeze_error",
        }
        code = 1
    except Exception:
        response = {"status": "error", "code": "collector_failed"}
        code = 1
    sys.stdout.write(json.dumps(response))
    return code


if __name__ == "__main__":
    raise SystemExit(worker_main())
