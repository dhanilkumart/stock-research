"""Collector process protocol tests; all SDK/network operations are fake."""

import io
import json
import logging
import subprocess
import sys
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from click.testing import CliRunner

from stock_research.ingestion import breeze_collector as collector
from stock_research.ingestion.adapters import breeze
from stock_research.ingestion.breeze_transfer import ExportSettings
from tests.unit.test_breeze_transfer import END, START, STOCK, bars


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Collector tests must not connect to APIs or databases")

    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("psycopg.connect", forbidden)


def settings():
    return ExportSettings(
        _env_file=None,
        breeze_api_key="sample-key",
        breeze_api_secret="sample-secret",
        breeze_session_token="sample-session",
    )


def test_child_boundary_sends_no_secrets_in_argv_or_database_environment(monkeypatch):
    monkeypatch.setattr(breeze.platform, "system", lambda: "Linux")
    monkeypatch.setenv("DATABASE_URL", "not-a-real-database-secret")
    monkeypatch.setenv("DHAN_ACCESS_TOKEN", "not-a-real-other-source-secret")
    run = MagicMock(
        return_value=SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {"status": "ok", "candles": [bar.model_dump(mode="json") for bar in bars()]}
            ).encode(),
        )
    )
    monkeypatch.setattr(collector.subprocess, "run", run)
    before = logging.root.manager.disable
    assert (
        collector.IsolatedBreezeCollector(settings(), 12).fetch_history("RELIANCE", START, END)
        == bars()
    )
    args, kwargs = run.call_args
    assert args[0] == [sys.executable, "-m", "stock_research.ingestion.breeze_collector"]
    assert "sample-secret" not in str(args)
    assert json.loads(kwargs["input"])["credentials"]["breeze_api_secret"] == "sample-secret"
    assert "DATABASE_URL" not in kwargs["env"] and "DHAN_ACCESS_TOKEN" not in kwargs["env"]
    assert kwargs["timeout"] == 12 and kwargs["stderr"] == subprocess.DEVNULL
    assert logging.root.manager.disable == before


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.TimeoutExpired("sample-secret", 1, output=b"sample-session"),
        OSError("sample-secret"),
    ],
)
def test_process_failure_is_safe_and_no_export_published(failure, monkeypatch, tmp_path):
    from stock_research.ingestion.breeze_transfer import export_csv

    monkeypatch.setattr(breeze.platform, "system", lambda: "Linux")
    monkeypatch.setattr(collector.subprocess, "run", MagicMock(side_effect=failure))
    with pytest.raises(breeze.BreezeError) as caught:
        export_csv(
            collector.IsolatedBreezeCollector(settings()), STOCK, START, END, tmp_path / "p.csv"
        )
    assert "sample-secret" not in str(caught.value) and "sample-session" not in str(caught.value)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "payload,returncode",
    [
        (b"sample-secret sample-session", 1),
        (b"[]", 0),
        (b'{"status":"ok","candles":[{}]}', 0),
        (b'{"status":"error","code":"sample-secret"}', 1),
        (b'{"status":"error","code":"empty_window"}', 1),
    ],
)
def test_child_output_is_never_relayed(payload, returncode, monkeypatch):
    monkeypatch.setattr(breeze.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        collector.subprocess,
        "run",
        MagicMock(return_value=SimpleNamespace(returncode=returncode, stdout=payload)),
    )
    with pytest.raises(breeze.BreezeError) as caught:
        collector.IsolatedBreezeCollector(settings()).fetch_history("RELIANCE", START, END)
    assert "sample-secret" not in str(caught.value) and "sample-session" not in str(caught.value)


def test_windows_guard_prevents_starting_child(monkeypatch):
    monkeypatch.setattr(breeze.platform, "system", lambda: "Windows")
    run = MagicMock()
    monkeypatch.setattr(collector.subprocess, "run", run)
    with pytest.raises(breeze.BreezeError, match="disabled on Windows"):
        collector.IsolatedBreezeCollector(settings()).fetch_history("RELIANCE", START, END)
    run.assert_not_called()


def worker_input(monkeypatch):
    data = {
        "credentials": {
            name: getattr(settings(), name).get_secret_value()
            for name in ("breeze_api_key", "breeze_api_secret", "breeze_session_token")
        },
        "symbol": "RELIANCE",
        "start": START.isoformat(),
        "end": END.isoformat(),
    }
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(data).encode())))


def test_worker_suppresses_sdk_noise_and_restores_logging(monkeypatch, capsys):
    worker_input(monkeypatch)

    def noisy_factory(config):
        print("sample-secret")
        print("sample-session", file=sys.stderr)
        logging.critical("sample-key")
        return SimpleNamespace(fetch_history=lambda *args: bars())

    monkeypatch.setattr(collector, "BreezeAdapter", noisy_factory)
    before = logging.root.manager.disable
    assert collector.worker_main() == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["status"] == "ok"
    assert "sample-secret" not in captured.out and captured.err == ""
    assert logging.root.manager.disable == before


def test_worker_never_prints_upstream_exception(monkeypatch, capsys):
    worker_input(monkeypatch)
    monkeypatch.setattr(
        collector, "BreezeAdapter", MagicMock(side_effect=RuntimeError("sample-secret"))
    )
    assert collector.worker_main() == 1
    assert json.loads(capsys.readouterr().out) == {"status": "error", "code": "collector_failed"}


def test_export_check_config_never_starts_child(tmp_path, monkeypatch):
    from scripts import export_breeze

    stock_path = tmp_path / "stock.json"
    stock_path.write_text(STOCK.model_dump_json())
    monkeypatch.setattr(export_breeze, "ExportSettings", MagicMock(return_value=settings()))
    run = MagicMock()
    monkeypatch.setattr(collector.subprocess, "run", run)
    result = CliRunner().invoke(
        export_breeze.main,
        [
            "--stock-file",
            str(stock_path),
            "--from-date",
            START.isoformat(),
            "--date",
            END.isoformat(),
            "--output",
            str(tmp_path / "p.csv"),
            "--check-config",
        ],
    )
    assert result.exit_code == 0, result.output
    run.assert_not_called()


def test_exporter_imports_without_database_or_sdk_modules():
    # Real local subprocess, but no environment loading, collection or network calls.
    code = """
import builtins, runpy
real_import = builtins.__import__
def guarded(name, *args, **kwargs):
    if name.startswith(('psycopg', 'dastock.db', 'breeze_connect')):
        raise AssertionError('Collector imported a database/SDK dependency eagerly')
    return real_import(name, *args, **kwargs)
builtins.__import__ = guarded
runpy.run_path('scripts/export_breeze.py', run_name='offline_import_check')
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=15)
    assert result.returncode == 0, "Exporter must import without database or SDK modules"


def test_cancellable_process_success_uses_private_stdin():
    instance = collector.IsolatedBreezeCollector(settings(), cancel_event=threading.Event())
    result = instance._cancellable_run(
        [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
        b"offline-sample",
        {},
    )
    assert result.returncode == 0 and result.stdout == b"offline-sample"


@pytest.mark.parametrize("cancel", [False, True])
def test_cancellable_deadline_and_shutdown_kill_and_reap_child(monkeypatch, cancel):
    event = threading.Event()
    instance = collector.IsolatedBreezeCollector(settings(), 1, cancel_event=event)
    real_popen = subprocess.Popen
    children = []

    def tracked(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(collector.subprocess, "Popen", tracked)
    timer = threading.Timer(0.1, event.set) if cancel else None
    if timer is not None:
        timer.start()
    try:
        with pytest.raises(breeze.BreezeError if cancel else subprocess.TimeoutExpired):
            instance._cancellable_run(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                b"",
                {},
            )
        assert len(children) == 1 and children[0].poll() is not None
    finally:
        if timer is not None:
            timer.cancel()
            timer.join()


def test_linux_parent_lifetime_guard_is_set_before_sdk(monkeypatch, capsys):
    import ctypes
    import signal

    data = {
        "parent_pid": 1234,
        "credentials": {
            name: getattr(settings(), name).get_secret_value()
            for name in ("breeze_api_key", "breeze_api_secret", "breeze_session_token")
        },
        "symbol": "RELIANCE",
        "start": START.isoformat(),
        "end": END.isoformat(),
    }
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(data).encode())))
    prctl = MagicMock(return_value=0)
    monkeypatch.setattr(ctypes, "CDLL", MagicMock(return_value=SimpleNamespace(prctl=prctl)))
    monkeypatch.setattr(signal, "SIGKILL", 9, raising=False)
    monkeypatch.setattr(collector.os, "getppid", lambda: 9999)  # Parent exited/reparented.
    adapter = MagicMock()
    monkeypatch.setattr(collector, "BreezeAdapter", adapter)
    with monkeypatch.context() as context:
        context.setattr(sys, "platform", "linux")
        assert collector.worker_main() == 1
    prctl.assert_called_once()
    adapter.assert_not_called()
    assert json.loads(capsys.readouterr().out)["code"] == "collector_failed"
