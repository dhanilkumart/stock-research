"""Read the approved local stock identity for database-free VPS collection."""

from __future__ import annotations

import sys
from pathlib import Path

import click

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dastock.config import Settings  # noqa: E402
from dastock.db.client import PostgresClient  # noqa: E402
from stock_research.ingestion.adapters.breeze import BreezeError  # noqa: E402
from stock_research.ingestion.breeze_transfer import (  # noqa: E402
    require_local_database,
    write_manifest,
)


@click.command()
@click.option("--only-symbol", type=click.Choice(["RELIANCE"], case_sensitive=False), required=True)
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), required=True)
def main(only_symbol: str, output: Path) -> None:
    try:
        if output.exists():
            raise BreezeError("Output already exists; use a new filename.")
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        url = settings.database_url.get_secret_value()
        require_local_database(url)
        client = PostgresClient(url)
        try:
            write_manifest(client, only_symbol.upper(), output)
        finally:
            client.connection.close()
        click.echo(
            "Stock manifest written from the existing local identity. No database writes made."
        )
    except BreezeError as error:
        raise click.ClickException(str(error)) from None
    except Exception:
        raise click.ClickException(
            "Could not prepare stock manifest; check local database configuration."
        ) from None


if __name__ == "__main__":
    main()
