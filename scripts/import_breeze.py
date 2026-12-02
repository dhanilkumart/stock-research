"""Windows/local import: never authenticates to or calls Breeze."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dastock.config import Settings  # noqa: E402
from dastock.db.client import PostgresClient  # noqa: E402
from stock_research.ingestion.adapters.breeze import BreezeError  # noqa: E402
from stock_research.ingestion.breeze_prices import ReplacementPolicy  # noqa: E402
from stock_research.ingestion.breeze_transfer import (  # noqa: E402
    ResultManifest,
    decode_csv,
    import_csv,
    read_request,
    require_local_database,
    verify_result,
)


@click.command()
@click.option(
    "--input",
    "input_file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
)
@click.option(
    "--sha256",
    "expected_sha256",
    type=str,
    help="Expected SHA256 printed by the VPS export command",
)
@click.option(
    "--validate-only", is_flag=True, help="Validate CSV only; no database or API connection"
)
@click.option(
    "--dry-run", is_flag=True, help="Validate CSV and read local stock mapping; no writes"
)
@click.option("--request-file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--result-manifest", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--replacement-policy",
    type=click.Choice(["reject", "replace-breeze", "replace-any"]),
    default="reject",
    show_default=True,
    help="Reject overlaps by default; replacement requires an explicit opt-in.",
)
def main(
    input_file: Path,
    expected_sha256: str | None,
    validate_only: bool,
    dry_run: bool,
    request_file: Path | None,
    result_manifest: Path | None,
    replacement_policy: ReplacementPolicy,
) -> None:
    try:
        if (request_file is None) != (result_manifest is None):
            raise BreezeError("--request-file and --result-manifest must be supplied together.")
        raw = input_file.read_bytes()
        transfer = decode_csv(raw, expected_sha256)
        if request_file is not None and result_manifest is not None:
            transfer = verify_result(
                raw,
                ResultManifest.model_validate_json(result_manifest.read_bytes()),
                read_request(request_file),
            )
        click.echo(
            f"Validated {len(transfer.candles)} unique candles for {transfer.stock.nse_symbol}; "
            f"{transfer.duplicate_rows} identical duplicate rows ignored. Actual coverage "
            f"{transfer.candles[0].trade_date} through {transfer.candles[-1].trade_date}."
        )
        if validate_only:
            click.echo("File validation only; database identity has not been checked.")
            return
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        url = settings.database_url.get_secret_value()
        require_local_database(url)
        client = PostgresClient(url)
        try:
            count = import_csv(
                client, transfer, dry_run=dry_run, replacement_policy=replacement_policy
            )
        finally:
            client.connection.close()
        click.echo(
            f"{'Would process' if dry_run else 'Processed'} {count} daily_prices rows "
            f"using policy={replacement_policy}; identical Breeze rows are unchanged."
        )
    except BreezeError as error:
        raise click.ClickException(str(error)) from None
    except ValidationError:
        raise click.ClickException("Invalid result manifest or local configuration.") from None
    except Exception:
        raise click.ClickException(
            "Import failed. Check local configuration and file access; verify database state before retrying."
        ) from None


if __name__ == "__main__":
    main()
