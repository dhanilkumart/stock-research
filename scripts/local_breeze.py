"""Private JSON stdin/stdout interface for the local TanStack server. Never call Breeze SDK."""

import json
import sys
from pathlib import Path
from uuid import UUID

import click

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stock_research.ingestion.adapters.breeze import BREEZE_CODES  # noqa: E402
from stock_research.local_breeze.client import LocalError  # noqa: E402
from stock_research.local_breeze.config import LocalSettings  # noqa: E402
from stock_research.local_breeze.coordinator import (  # noqa: E402
    MAX_RANGE_DAYS,  # noqa: E402
    CollectionInput,
    Coordinator,
)


@click.command()
@click.argument("command", type=click.Choice(["prepare", "status", "run", "capabilities"]))
def main(command: str) -> None:
    try:
        raw = sys.stdin.buffer.read(8193)
        if len(raw) > 8192:
            raise LocalError("invalid_request")
        data = json.loads(raw)
        if command == "capabilities":
            click.echo(
                json.dumps(
                    {
                        "ok": True,
                        "capabilities": {
                            "supported_symbols": list(BREEZE_CODES),
                            "max_range_days": MAX_RANGE_DAYS,
                        },
                    }
                )
            )
            return  # Offline: no .env, coordinator, database or network access.
        settings = LocalSettings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        coordinator = Coordinator(settings)
        if command == "prepare":
            operation = coordinator.prepare(CollectionInput.model_validate(data))
        else:
            if not isinstance(data, dict) or set(data) != {"operation_id"}:
                raise LocalError("invalid_request")
            operation_id = UUID(data["operation_id"])
            operation = (
                coordinator.run(operation_id)
                if command == "run"
                else coordinator.status(operation_id)
            )
        click.echo(json.dumps({"ok": True, "operation": operation.public()}))
    except Exception as error:
        safe = error if isinstance(error, LocalError) else LocalError("local_error")
        click.echo(json.dumps({"ok": False, "error": {"code": safe.code, "message": str(safe)}}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
