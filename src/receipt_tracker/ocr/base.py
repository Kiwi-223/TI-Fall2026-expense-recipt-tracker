"""The interface every OCR provider implements, so the app doesn't care which one runs."""

from pathlib import Path
from typing import Protocol

from receipt_tracker.models import ParsedReceipt


class ProviderConfigError(Exception):
    """A provider can't start because its settings (e.g. keys in .env) are missing or invalid."""


class OcrProvider(Protocol):
    name: str

    def parse(self, path: Path) -> ParsedReceipt:
        """Read a receipt image or PDF. Raise an exception on failure; never return partial data."""
        ...
