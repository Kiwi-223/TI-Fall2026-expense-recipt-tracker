from datetime import date
from decimal import Decimal

import pytest

from receipt_tracker.models import LineItem, ParsedReceipt


def test_from_dict_converts_money_and_dates():
    receipt = ParsedReceipt.from_dict(
        {
            "merchant": "Shop",
            "transaction_date": "2026-01-15",
            "total": "10.10",
            "line_items": [{"description": "Thing", "amount": "10.10"}],
        },
        provider="test",
        raw_json="{}",
    )
    assert receipt.transaction_date == date(2026, 1, 15)
    assert receipt.total == Decimal("10.10")
    assert receipt.line_items == [LineItem(description="Thing", amount=Decimal("10.10"))]


def test_missing_fields_are_none():
    receipt = ParsedReceipt.from_dict({}, provider="test", raw_json="{}")
    assert receipt.merchant is None
    assert receipt.total is None
    assert receipt.transaction_date is None
    assert receipt.line_items == []


def test_float_money_is_rejected():
    with pytest.raises(TypeError, match="float"):
        ParsedReceipt.from_dict({"total": 12.34}, provider="test", raw_json="{}")


def test_money_always_has_two_decimal_places():
    receipt = ParsedReceipt.from_dict(
        {
            "total": "12.6",
            "subtotal": "11",
            "tax": "0.85",
            "line_items": [{"description": "Fries", "amount": "2.5"}],
        },
        provider="test",
        raw_json="{}",
    )
    assert str(receipt.total) == "12.60"
    assert str(receipt.subtotal) == "11.00"
    assert str(receipt.tax) == "0.85"
    assert str(receipt.line_items[0].amount) == "2.50"


def test_money_rounds_half_up_to_cents():
    receipt = ParsedReceipt(provider="test", raw_json="{}", total=Decimal("12.345"))
    assert receipt.total == Decimal("12.35")


def test_unit_price_and_quantity_keep_full_precision():
    item = LineItem.from_dict(
        {
            "description": "Unleaded 87",
            "quantity": "12.450",
            "unit_price": "3.199",
            "amount": "39.83",
        }
    )
    assert str(item.unit_price) == "3.199"
    assert str(item.quantity) == "12.450"
    assert str(item.amount) == "39.83"


def test_two_decimal_money_adds_up_exactly():
    receipt = ParsedReceipt(
        provider="test",
        raw_json="{}",
        subtotal=Decimal("0.1"),
        tax=Decimal("0.2"),
        total=Decimal("0.3"),
    )
    assert receipt.subtotal + receipt.tax == receipt.total
