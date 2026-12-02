"""Offline smoke check of the documented source-only bridge release."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_minimal_bridge_release_imports_without_database_or_sdk(tmp_path):
    root = Path(__file__).resolve().parents[2]
    files = [
        "scripts/run_breeze_bridge.py",
        "src/stock_research/__init__.py",
        "src/stock_research/ingestion/__init__.py",
        "src/stock_research/ingestion/adapters/__init__.py",
        "src/stock_research/ingestion/adapters/breeze.py",
        "src/stock_research/ingestion/breeze_collector.py",
        "src/stock_research/ingestion/breeze_transfer.py",
        "src/stock_research/ingestion/breeze_prices.py",
        "src/dastock/__init__.py",
        "src/dastock/models/__init__.py",
        "src/dastock/models/dhan.py",
    ]
    files += [str(p.relative_to(root)) for p in (root / "src/stock_research/bridge").glob("*.py")]
    for name in files:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
    code = """
import importlib.abc, pathlib, runpy, socket, sys
release = pathlib.Path(sys.argv[1])
sys.path[:] = [p for p in sys.path if not (pathlib.Path(p) / 'stock_research').is_dir()]
sys.path.insert(0, str(release / 'src'))
class Forbidden(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'psycopg', 'breeze_connect', 'dhanhq'} or fullname.startswith('dastock.db'):
            raise AssertionError('Forbidden bridge runtime import: ' + fullname)
sys.meta_path.insert(0, Forbidden())
def offline(*args, **kwargs):
    raise AssertionError('No network calls permitted')
socket.socket.connect = offline
from stock_research.bridge.app import create_app
from stock_research.bridge.config import BridgeSettings
config = BridgeSettings(_env_file=None, token='offline-placeholder-token-' + 'x'*32, storage_dir=release / 'state')
app = create_app(config)
assert app is not None
runpy.run_path(str(release / 'scripts/run_breeze_bridge.py'), run_name='offline_smoke')
print('offline import closure passed')
"""
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP"}
    }
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(tmp_path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "offline import closure passed"
    assert not (
        tmp_path / "state"
    ).exists()  # Import/construction has no storage or SDK side effects.
