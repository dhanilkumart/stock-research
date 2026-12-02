"""VPS collector: export validated CSV without connecting to a database."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import click
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stock_research.ingestion.adapters.breeze import (  # noqa: E402
    BreezeError,
    validate_credentials,
    validate_requested_range,
)
from stock_research.ingestion.breeze_collector import IsolatedBreezeCollector  # noqa: E402
from stock_research.ingestion.breeze_transfer import (  # noqa: E402
    ExportSettings,
    export_csv,
    read_manifest,
    read_request,
)


@click.command()
@click.option(
    "--stock-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True
)
@click.option("--from-date", type=click.DateTime(formats=["%Y-%m-%d"]), required=True)
@click.option("--date", "end_date", type=click.DateTime(formats=["%Y-%m-%d"]), required=True)
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), required=True)
@click.option("--request-file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--result-manifest", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--timeout-seconds", type=click.IntRange(1, 3600), default=300, show_default=True)
@click.option(
    "--check-config", is_flag=True, help="Offline validation only; no SDK/API/database connection"
)
def main(
    stock_file: Path,
    from_date: datetime,
    end_date: datetime,
    output: Path,
    check_config: bool,
    request_file: Path | None,
    result_manifest: Path | None,
    timeout_seconds: int,
) -> None:
    try:
        stock = read_manifest(stock_file)
        validate_requested_range(from_date.date(), end_date.date())
        request = read_request(request_file) if request_file is not None else None
        if (request is None) != (result_manifest is None):
            raise BreezeError("--request-file and --result-manifest must be supplied together.")
        if request is not None and (
            request.stock != stock
            or request.requested_from != from_date.date()
            or request.requested_to != end_date.date()
        ):
            raise BreezeError("Export arguments do not match the original collection request.")
        if result_manifest is not None and (
            result_manifest.exists() or result_manifest.resolve() == output.resolve()
        ):
            raise BreezeError("Result manifest must be a new, separate output file.")
        if output.exists():
            raise BreezeError("Output already exists; use a new filename.")
        settings = ExportSettings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        validate_credentials(settings)
        if check_config:
            click.echo("Configuration and manifest valid. No API or database request made.")
            return
        result = export_csv(
            IsolatedBreezeCollector(settings, timeout_seconds),
            stock,
            from_date.date(),
            end_date.date(),
            output,
            request=request,
            result_manifest=result_manifest,
        )
        click.echo(
            f"Exported {len(result.candles)} validated candles; actual coverage "
            f"{result.candles[0].trade_date} through {result.candles[-1].trade_date}."
        )
        click.echo(f"SHA256 {result.sha256}")
    except BreezeError as error:
        raise click.ClickException(str(error)) from None
    except ValidationError:
        raise click.ClickException(
            "Invalid Breeze configuration; check the ignored root .env."
        ) from None
    except Exception:
        raise click.ClickException(
            "CSV export failed; check file permissions and configuration."
        ) from None


if __name__ == "__main__":
    main()
