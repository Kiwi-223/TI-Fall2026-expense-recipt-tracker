"""The `receipts` command-line interface.

`import` currently reads a receipt and prints it. M5 adds saving it to the ledger, and M6 adds
`list` / `show` / `edit` / `export`.
"""

from pathlib import Path
from typing import Annotated

import typer
from dotenv import load_dotenv

from receipt_tracker import __version__
from receipt_tracker.models import ParsedReceipt
from receipt_tracker.ocr import UnknownProviderError, get_provider

app = typer.Typer(
    help="Import receipts into a local expense ledger.",
    no_args_is_help=True,
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"receipts {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_print_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Import receipts into a local expense ledger."""
    # Settings like OCR_PROVIDER come from .env. Real environment variables take precedence.
    load_dotenv()


@app.command("import")
def import_receipt(
    file: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help="Receipt image (JPG/PNG) or PDF to import.",
        ),
    ],
) -> None:
    """Read a receipt with the selected OCR provider and print it.

    Saving to the ledger (with duplicate checking) arrives in milestone M5.
    """
    try:
        provider = get_provider()
    except UnknownProviderError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=2) from None

    try:
        receipt = provider.parse(file)
    except Exception as exc:  # any provider failure: report it, save nothing
        typer.echo(f"Error: {provider.name} could not read {file}: {exc}", err=True)
        raise typer.Exit(code=1) from None

    typer.echo(format_receipt(receipt))
    typer.echo("\n(Not saved: the ledger arrives in milestone M5.)")


def format_receipt(receipt: ParsedReceipt) -> str:
    """Human-readable view of a parsed receipt. Missing fields show as a dash."""

    def show(value: object) -> str:
        return "-" if value is None else str(value)

    currency = f" {receipt.currency}" if receipt.currency else ""
    lines = [
        f"Provider:   {receipt.provider}",
        f"Merchant:   {show(receipt.merchant)}",
        f"Date:       {show(receipt.transaction_date)}",
        "Items:",
    ]
    if receipt.line_items:
        for item in receipt.line_items:
            lines.append(f"  {item.description:<28} {show(item.amount):>8}")
    else:
        lines.append("  (none found)")
    lines += [
        f"Subtotal:   {show(receipt.subtotal)}",
        f"Tax:        {show(receipt.tax)}",
        f"Total:      {show(receipt.total)}{currency}",
        f"Confidence: {show(receipt.confidence)}",
    ]
    return "\n".join(lines)
