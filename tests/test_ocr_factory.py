import pytest

from receipt_tracker.ocr import UnknownProviderError, get_provider


def test_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("OCR_PROVIDER", raising=False)
    assert get_provider().name == "mock"


def test_reads_ocr_provider_env_var(monkeypatch):
    monkeypatch.setenv("OCR_PROVIDER", " Mock ")
    assert get_provider().name == "mock"


def test_explicit_name_wins_over_env(monkeypatch):
    monkeypatch.setenv("OCR_PROVIDER", "nope")
    assert get_provider("mock").name == "mock"


def test_unknown_provider_gives_clear_error(monkeypatch):
    monkeypatch.setenv("OCR_PROVIDER", "nope")
    with pytest.raises(UnknownProviderError, match="Unknown OCR provider 'nope'.*mock"):
        get_provider()
