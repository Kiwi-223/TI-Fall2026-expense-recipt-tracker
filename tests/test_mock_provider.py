import json
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from receipt_tracker.models import LineItem
from receipt_tracker.ocr.mock import MockProvider

FIXTURES = Path(__file__).parent / "fixtures" / "receipts"
SAMPLE1 = FIXTURES / "sample1.jpg"


def test_sample1_parses_to_expected_receipt():
    receipt = MockProvider(FIXTURES).parse(SAMPLE1)

    assert receipt.provider == "mock"
    assert receipt.merchant == "Sample Street Grill"
    assert receipt.transaction_date == date(2026, 1, 15)
    assert receipt.subtotal == Decimal("11.75")
    assert receipt.tax == Decimal("0.85")
    assert receipt.total == Decimal("12.60")
    assert receipt.currency == "USD"
    assert receipt.line_items[0] == LineItem(
        description="Chicken Tender Meal",
        quantity=Decimal("1"),
        unit_price=Decimal("9.50"),
        amount=Decimal("9.50"),
    )
    assert len(receipt.line_items) == 4
    assert json.loads(receipt.raw_json)["merchant"] == "Sample Street Grill"


def test_sample1_totals_add_up():
    receipt = MockProvider(FIXTURES).parse(SAMPLE1)
    assert receipt.subtotal + receipt.tax == receipt.total
    assert sum(item.amount for item in receipt.line_items) == receipt.subtotal


def test_renamed_copy_still_matches_by_content(tmp_path):
    copy = tmp_path / "anything.jpg"
    shutil.copy(SAMPLE1, copy)
    assert MockProvider(FIXTURES).parse(copy).merchant == "Sample Street Grill"


def test_unknown_file_returns_empty_mock_receipt(tmp_path):
    unknown = tmp_path / "unknown.jpg"
    unknown.write_bytes(b"not a fixture")

    receipt = MockProvider(FIXTURES).parse(unknown)

    assert receipt.provider == "mock"
    assert receipt.merchant is None
    assert receipt.total is None
    assert receipt.line_items == []
    assert json.loads(receipt.raw_json)["matched_fixture"] is None


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        MockProvider(FIXTURES).parse(tmp_path / "missing.jpg")


def test_default_fixtures_dir_finds_sample1():
    assert MockProvider().parse(SAMPLE1).merchant == "Sample Street Grill"
