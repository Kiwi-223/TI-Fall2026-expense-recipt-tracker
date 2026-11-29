import pytest

from receipt_tracker.ocr.azure import AzureProvider


@pytest.fixture(autouse=True)
def no_real_azure(monkeypatch):
    """Tests must never call Azure or use a developer's real key (plan §11).

    Empty values here also stop the CLI's load_dotenv() from pulling keys out of a local .env,
    because load_dotenv never overrides variables that are already set.
    """
    monkeypatch.setenv("AZURE_DOCINTEL_ENDPOINT", "")
    monkeypatch.setenv("AZURE_DOCINTEL_KEY", "")

    def blocked(self, path):
        raise RuntimeError("Network calls to Azure are disabled in tests.")

    monkeypatch.setattr(AzureProvider, "_analyze", blocked)
