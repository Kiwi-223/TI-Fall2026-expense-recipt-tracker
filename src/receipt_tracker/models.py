"""Data shapes shared by every OCR provider and the ledger.

Money is always `Decimal`, never `float`. Every field can be `None`, because OCR misses things;
the user fills gaps later (milestone M6).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, float):
        raise TypeError("Money must not be a float; pass a string like '12.34'.")
    return Decimal(str(value))


def _to_date(value: Any) -> date | None:
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)


@dataclass
class LineItem:
    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    amount: Decimal | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LineItem:
        return cls(
            description=data["description"],
            quantity=_to_decimal(data.get("quantity")),
            unit_price=_to_decimal(data.get("unit_price")),
            amount=_to_decimal(data.get("amount")),
        )


@dataclass
class ParsedReceipt:
    provider: str  # "mock", "azure", ...
    raw_json: str  # provider's original response, for debugging
    merchant: str | None = None
    transaction_date: date | None = None
    total: Decimal | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    currency: str | None = None  # ISO 4217, e.g. "USD"
    line_items: list[LineItem] = field(default_factory=list)
    confidence: float | None = None  # 0..1, provider's overall confidence

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, provider: str, raw_json: str) -> ParsedReceipt:
        """Build a receipt from JSON-style data: money as strings, dates as YYYY-MM-DD."""
        return cls(
            provider=provider,
            raw_json=raw_json,
            merchant=data.get("merchant"),
            transaction_date=_to_date(data.get("transaction_date")),
            total=_to_decimal(data.get("total")),
            subtotal=_to_decimal(data.get("subtotal")),
            tax=_to_decimal(data.get("tax")),
            currency=data.get("currency"),
            line_items=[LineItem.from_dict(item) for item in data.get("line_items", [])],
            confidence=data.get("confidence"),
        )
