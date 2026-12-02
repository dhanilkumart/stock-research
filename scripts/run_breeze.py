"""VPS-only historical NSE cash ingestion. --check-config is entirely offline."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import click
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dastock.config import Settings  # noqa: E402
from dastock.db.client import PostgresClient  # noqa: E402
from stock_research.ingestion.adapters.breeze import (  # noqa: E402
    BreezeAdapter,
    BreezeError,
    require_vps,
    validate_credentials,
    validate_requested_range,
)
from stock_research.ingestion.breeze import ingest_breeze  # noqa: E402


@click.command()
@click.option("--only-symbol", type=click.Choice(["RELIANCE"], case_sensitive=False), required=True)
@click.option("--from-date", type=click.DateTime(formats=["%Y-%m-%d"]), required=True)
@click.option("--date", "end_date", type=click.DateTime(formats=["%Y-%m-%d"]), required=True)
@click.option(
    "--check-config",
    is_flag=True,
    help="Validate local configuration only; no SDK, API or database connection",
)
def main(only_symbol: str, from_date: datetime, end_date: datetime, check_config: bool) -> None:
    try:
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        validate_credentials(settings)
        validate_requested_range(from_date.date(), end_date.date())
        if check_config:
            click.echo(
                "Required settings are present. No authentication, API or database request made."
            )
            return
        require_vps()
        client = PostgresClient(settings.database_url.get_secret_value())
        try:
            count = ingest_breeze(
                client,
                BreezeAdapter(settings),
                only_symbol.upper(),
                from_date.date(),
                end_date.date(),
            )
        finally:
            client.connection.close()
        click.echo(f"Breeze: upserted {count} validated daily candles for {only_symbol.upper()}.")
    except ValidationError:
        raise click.ClickException(
            "Invalid configuration. Set DATABASE_URL and Breeze settings in the ignored root .env."
        ) from None
    except BreezeError as error:
        raise click.ClickException(str(error)) from None
    except Exception:
        raise click.ClickException(
            "Breeze ingestion failed. Check local database configuration; no credential details logged."
        ) from None


if __name__ == "__main__":
    main()
