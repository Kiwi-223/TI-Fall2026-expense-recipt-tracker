"""Azure AI Document Intelligence provider, using the `prebuilt-receipt` model.

Needs AZURE_DOCINTEL_ENDPOINT and AZURE_DOCINTEL_KEY in .env (plan §6, §8).

The code is split in two so it can be tested without the network:
- `AzureProvider._analyze()` sends the file to Azure and returns its JSON result (network).
- `map_analyze_result()` turns that JSON into a `ParsedReceipt` (no network; tested offline).

Money is built from the exact text printed on the receipt (`content`, e.g. "$12.60"), not from
Azure's float `amount` (12.6), so values stay exact. The Azure SDK retries rate limits (429) and
server errors (5xx) on its own.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from receipt_tracker.models import LineItem, ParsedReceipt
from receipt_tracker.ocr.base import ProviderConfigError

MODEL_ID = "prebuilt-receipt"
POLL_TIMEOUT_SECONDS = 120

_NUMBER = re.compile(r"\d[\d.,\s]*")


class AzureProvider:
    name = "azure"

    def __init__(self, endpoint: str | None = None, key: str | None = None) -> None:
        self.endpoint = (endpoint or os.environ.get("AZURE_DOCINTEL_ENDPOINT") or "").strip()
        self.key = (key or os.environ.get("AZURE_DOCINTEL_KEY") or "").strip()
        missing = [
            name
            for name, value in [
                ("AZURE_DOCINTEL_ENDPOINT", self.endpoint),
                ("AZURE_DOCINTEL_KEY", self.key),
            ]
            if not value
        ]
        if missing:
            raise ProviderConfigError(
                f"Azure provider needs {' and '.join(missing)} in .env "
                "(see docs/implementation-plan.md §8)."
            )

    def parse(self, path: Path) -> ParsedReceipt:
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"Receipt file not found: {path}")
        return map_analyze_result(self._analyze(path))

    def _analyze(self, path: Path) -> dict[str, Any]:
        """Send the file to Azure and wait for the result. This is the only network call."""
        from azure.ai.documentintelligence import DocumentIntelligenceClient
        from azure.core.credentials import AzureKeyCredential
        from azure.core.exceptions import AzureError, HttpResponseError

        client = DocumentIntelligenceClient(self.endpoint, AzureKeyCredential(self.key))
        try:
            with path.open("rb") as f:
                poller = client.begin_analyze_document(
                    MODEL_ID, body=f, content_type="application/octet-stream"
                )
            return poller.result(timeout=POLL_TIMEOUT_SECONDS).as_dict()
        except HttpResponseError as exc:
            message = exc.error.message if exc.error else exc.message
            raise RuntimeError(f"Azure returned HTTP {exc.status_code}: {message}") from exc
        except AzureError as exc:
            raise RuntimeError(f"Could not reach Azure: {exc}") from exc
        finally:
            client.close()


def map_analyze_result(result: dict[str, Any]) -> ParsedReceipt:
    """Turn Azure's analyze result (REST JSON / SDK `as_dict()`) into a ParsedReceipt.

    Accepts either the full REST response ({"status": ..., "analyzeResult": {...}}) or just the
    analyze result. If Azure found several receipts in one file, only the first is used.
    """
    analyze = result.get("analyzeResult", result)
    raw = json.dumps(result)
    documents = analyze.get("documents") or []
    if not documents:
        return ParsedReceipt(provider=AzureProvider.name, raw_json=raw)

    doc = documents[0]
    fields = doc.get("fields") or {}
    return ParsedReceipt(
        provider=AzureProvider.name,
        raw_json=raw,
        merchant=_text(fields.get("MerchantName")),
        transaction_date=_date(fields.get("TransactionDate")),
        total=_money(fields.get("Total")),
        subtotal=_money(fields.get("Subtotal")),
        tax=_money(fields.get("TotalTax")),
        currency=_currency(fields),
        line_items=[_line_item(item) for item in _array(fields.get("Items"))],
        confidence=doc.get("confidence"),
    )


def _line_item(item: dict[str, Any]) -> LineItem:
    obj = item.get("valueObject") or {}
    return LineItem(
        description=_text(obj.get("Description")) or _text(item) or "(no description)",
        quantity=_number(obj.get("Quantity")),
        unit_price=_money(obj.get("Price")),
        amount=_money(obj.get("TotalPrice")),
    )


def _array(field: dict[str, Any] | None) -> list[dict[str, Any]]:
    return (field or {}).get("valueArray") or []


def _text(field: dict[str, Any] | None) -> str | None:
    if not field:
        return None
    value = field.get("valueString") or field.get("content")
    return value.strip() if value else None


def _date(field: dict[str, Any] | None) -> date | None:
    if not field or not field.get("valueDate"):
        return None
    return date.fromisoformat(field["valueDate"])


def _currency(fields: dict[str, Any]) -> str | None:
    for name in ("Total", "Subtotal", "TotalTax"):
        code = ((fields.get(name) or {}).get("valueCurrency") or {}).get("currencyCode")
        if code:
            return code
    return None


def _money(field: dict[str, Any] | None) -> Decimal | None:
    """Exact amount from the printed text, falling back to Azure's parsed number."""
    if not field:
        return None
    parsed = parse_amount(field.get("content"))
    if parsed is not None:
        return parsed
    amount = (field.get("valueCurrency") or {}).get("amount")
    return None if amount is None else Decimal(str(amount))


def _number(field: dict[str, Any] | None) -> Decimal | None:
    if not field:
        return None
    parsed = parse_amount(field.get("content"))
    if parsed is not None:
        return parsed
    value = field.get("valueNumber")
    return None if value is None else Decimal(str(value))


def parse_amount(text: str | None) -> Decimal | None:
    """Parse printed amounts like '$1,234.56', '12,50 €', '-3.00', '(3.00)' or '12.450 G'.

    Returns None if no number is found, so callers can fall back to Azure's parsed value.
    """
    if not text:
        return None
    match = _NUMBER.search(text)
    if not match:
        return None
    digits = re.sub(r"\s", "", match.group()).rstrip(".,")
    if "," in digits and "." in digits:
        # Whichever separator comes last is the decimal point: 1,234.56 or 1.234,56
        if digits.rfind(",") > digits.rfind("."):
            digits = digits.replace(".", "").replace(",", ".")
        else:
            digits = digits.replace(",", "")
    elif "," in digits:
        # 12,50 is a decimal comma; 1,234 is a thousands separator
        whole, _, frac = digits.rpartition(",")
        digits = f"{whole.replace(',', '')}.{frac}" if len(frac) != 3 else digits.replace(",", "")
    try:
        value = Decimal(digits)
    except InvalidOperation:
        return None
    negative = "-" in text[: match.start()] or (text.strip().startswith("(") and ")" in text)
    return -value if negative else value
