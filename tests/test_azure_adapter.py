"""Azure adapter tests. They use recorded responses and never call the network."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from receipt_tracker.models import LineItem
from receipt_tracker.ocr import ProviderConfigError, get_provider
from receipt_tracker.ocr.azure import AzureProvider, map_analyze_result, parse_amount

FIXTURES = Path(__file__).parent / "fixtures" / "receipts"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


# --- Mapping recorded responses -------------------------------------------------------------


def test_maps_sample1_meal_receipt():
    receipt = map_analyze_result(load("azure_sample1_response.json"))

    assert receipt.provider == "azure"
    assert receipt.merchant == "Sample Street Grill"
    assert receipt.transaction_date == date(2026, 1, 15)
    assert receipt.subtotal == Decimal("11.75")
    assert receipt.tax == Decimal("0.85")
    assert str(receipt.total) == "12.60"  # exact text from the receipt, not Azure's float 12.6
    assert receipt.currency == "USD"
    assert receipt.confidence == pytest.approx(0.97, abs=0.02)
    # Azure skips the $0.00 add-ons, so only the two priced items come back
    assert [item.description for item in receipt.line_items] == ["Chicken Tender Meal", "Fries"]
    assert receipt.line_items[0].amount == Decimal("9.50")


def test_maps_gas_station_receipt_with_full_precision():
    receipt = map_analyze_result(load("azure_gas_station_response.json"))

    assert receipt.merchant == "CANYON FUEL STOP"
    assert receipt.transaction_date == date(2026, 11, 28)
    assert str(receipt.tax) == "0.00"
    assert receipt.total == Decimal("39.83")
    assert receipt.line_items == [
        LineItem(
            description="UNLEADED 87",
            quantity=Decimal("12.450"),
            unit_price=Decimal("3.199"),
            amount=Decimal("39.83"),
        )
    ]


def test_mapped_totals_add_up():
    for name in ("azure_sample1_response.json", "azure_gas_station_response.json"):
        receipt = map_analyze_result(load(name))
        assert receipt.subtotal + receipt.tax == receipt.total, name


def test_keeps_the_raw_response():
    response = load("azure_sample1_response.json")
    receipt = map_analyze_result(response)
    assert json.loads(receipt.raw_json) == response


def test_accepts_sdk_style_result_without_wrapper():
    analyze_only = load("azure_sample1_response.json")["analyzeResult"]
    assert map_analyze_result(analyze_only).merchant == "Sample Street Grill"


def test_no_receipt_found_returns_empty_receipt():
    receipt = map_analyze_result({"analyzeResult": {"documents": []}})
    assert receipt.provider == "azure"
    assert receipt.merchant is None
    assert receipt.total is None
    assert receipt.line_items == []


def test_missing_fields_stay_none():
    receipt = map_analyze_result(
        {"analyzeResult": {"documents": [{"docType": "receipt", "fields": {}}]}}
    )
    assert receipt.merchant is None
    assert receipt.currency is None


def test_money_falls_back_to_azure_amount_when_text_has_no_number():
    result = {
        "documents": [
            {
                "fields": {
                    "Total": {
                        "type": "currency",
                        "content": "TOTAL",
                        "valueCurrency": {"amount": 5.5, "currencyCode": "EUR"},
                    }
                }
            }
        ]
    }
    receipt = map_analyze_result(result)
    assert receipt.total == Decimal("5.50")
    assert receipt.currency == "EUR"


# --- Parsing printed amounts ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$12.60", "12.60"),
        ("$1,234.56", "1234.56"),
        ("12,50 €", "12.50"),
        ("1.234,56", "1234.56"),
        ("1,234", "1234"),
        ("12.450 G", "12.450"),
        ("-3.00", "-3.00"),
        ("(3.00)", "-3.00"),
        ("$0.00", "0.00"),
    ],
)
def test_parse_amount(text, expected):
    assert parse_amount(text) == Decimal(expected)


@pytest.mark.parametrize("text", [None, "", "TOTAL", "$"])
def test_parse_amount_without_number_returns_none(text):
    assert parse_amount(text) is None


# --- Provider setup -------------------------------------------------------------------------


def test_missing_settings_give_clear_error():
    with pytest.raises(ProviderConfigError, match="AZURE_DOCINTEL_ENDPOINT and AZURE_DOCINTEL_KEY"):
        AzureProvider()


def test_get_provider_builds_azure_from_env(monkeypatch):
    monkeypatch.setenv("AZURE_DOCINTEL_ENDPOINT", "https://example.cognitiveservices.azure.com/")
    monkeypatch.setenv("AZURE_DOCINTEL_KEY", "fake-key")
    assert get_provider("azure").name == "azure"


def test_parse_maps_the_analyze_result(monkeypatch):
    monkeypatch.setattr(
        AzureProvider, "_analyze", lambda self, path: load("azure_gas_station_response.json")
    )
    provider = AzureProvider(endpoint="https://example.test/", key="fake-key")
    receipt = provider.parse(FIXTURES / "sample1.jpg")  # file content doesn't matter here
    assert receipt.merchant == "CANYON FUEL STOP"


def test_parse_missing_file_raises_before_any_network_call(tmp_path):
    provider = AzureProvider(endpoint="https://example.test/", key="fake-key")
    with pytest.raises(FileNotFoundError):
        provider.parse(tmp_path / "missing.pdf")
