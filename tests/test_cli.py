from pathlib import Path

from typer.testing import CliRunner

from receipt_tracker import __version__
from receipt_tracker.cli import app
from receipt_tracker.ocr import PROVIDERS

runner = CliRunner()
SAMPLE1 = Path(__file__).parent / "fixtures" / "receipts" / "sample1.jpg"


def test_version_flag_prints_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_help_lists_import_command():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "import" in result.output


def test_import_rejects_missing_file(tmp_path):
    result = runner.invoke(app, ["import", str(tmp_path / "missing.jpg")])
    assert result.exit_code != 0


def test_import_prints_sample1_with_mock(monkeypatch):
    monkeypatch.setenv("OCR_PROVIDER", "mock")
    result = runner.invoke(app, ["import", str(SAMPLE1)])
    assert result.exit_code == 0
    assert "Provider:   mock" in result.output
    assert "Sample Street Grill" in result.output
    assert "2026-01-15" in result.output
    assert "Chicken Tender Meal" in result.output
    assert "12.60 USD" in result.output
    assert "Not saved" in result.output


def test_import_unknown_file_shows_dashes(monkeypatch, tmp_path):
    monkeypatch.setenv("OCR_PROVIDER", "mock")
    receipt = tmp_path / "receipt.jpg"
    receipt.write_bytes(b"not a fixture")
    result = runner.invoke(app, ["import", str(receipt)])
    assert result.exit_code == 0
    assert "Merchant:   -" in result.output
    assert "(none found)" in result.output


def test_import_unknown_provider_exits_2(monkeypatch):
    monkeypatch.setenv("OCR_PROVIDER", "nope")
    result = runner.invoke(app, ["import", str(SAMPLE1)])
    assert result.exit_code == 2
    assert "Unknown OCR provider 'nope'" in result.output


def test_import_provider_failure_exits_1(monkeypatch):
    class BrokenProvider:
        name = "broken"

        def parse(self, path):
            raise TimeoutError("service did not respond")

    monkeypatch.setitem(PROVIDERS, "broken", BrokenProvider)
    monkeypatch.setenv("OCR_PROVIDER", "broken")
    result = runner.invoke(app, ["import", str(SAMPLE1)])
    assert result.exit_code == 1
    assert "broken could not read" in result.output
    assert "service did not respond" in result.output


def test_import_with_azure_but_no_settings_exits_2(monkeypatch):
    monkeypatch.setenv("OCR_PROVIDER", "azure")
    result = runner.invoke(app, ["import", str(SAMPLE1)])
    assert result.exit_code == 2
    assert "AZURE_DOCINTEL_ENDPOINT" in result.output
