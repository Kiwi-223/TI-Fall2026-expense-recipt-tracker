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
