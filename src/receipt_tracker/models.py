"""Data shapes shared by every OCR provider and the ledger.

Money is always `Decimal`, never `float`. Money amounts (totals, tax, line amounts) always have
exactly 2 decimal places, e.g. `12.60`. Unit prices and quantities keep their full precision,
because fuel receipts use values like `$3.199` per gallon and `12.450` gallons.

Every field can be `None`, because OCR misses things; the user fills gaps later (milestone M6).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

CENTS = Decimal("0.01")


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, float):
        raise TypeError("Money must not be a float; pass a string like '12.34'.")
    return Decimal(str(value))


def to_money(value: Any) -> Decimal | None:
    """Convert to a Decimal with exactly 2 decimal places, rounding half up (12.345 -> 12.35)."""
    amount = _to_decimal(value)
    return None if amount is None else amount.quantize(CENTS, rounding=ROUND_HALF_UP)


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

    def __post_init__(self) -> None:
        self.amount = to_money(self.amount)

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

    def __post_init__(self) -> None:
        # Applies however the receipt is built (from_dict, a provider adapter, or directly).
        self.total = to_money(self.total)
        self.subtotal = to_money(self.subtotal)
        self.tax = to_money(self.tax)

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
