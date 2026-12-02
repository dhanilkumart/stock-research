"""Run only the Python bridge, with one server process and no access-log credentials."""

import sys
from pathlib import Path

import click

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@click.command()
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", type=click.IntRange(1, 65535), default=8765, show_default=True)
def main(host: str, port: int) -> None:
    try:
        import uvicorn

        from stock_research.bridge.app import configured_app

        app = configured_app()
    except Exception:
        raise click.ClickException(
            "Bridge dependencies/configuration unavailable; install the bridge extra and configure its private environment."
        ) from None
    uvicorn.run(
        app,
        host=host,
        port=port,
        workers=1,
        access_log=False,
        proxy_headers=False,
        limit_concurrency=32,
        timeout_keep_alive=5,
        h11_max_incomplete_event_size=16384,
    )


if __name__ == "__main__":
    main()
