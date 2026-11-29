"""Pick an OCR provider by name. Set `OCR_PROVIDER` in `.env` (default: `mock`)."""

import os
from collections.abc import Callable

from receipt_tracker.ocr.azure import AzureProvider
from receipt_tracker.ocr.base import OcrProvider, ProviderConfigError
from receipt_tracker.ocr.mock import MockProvider

# To add a provider: implement OcrProvider in ocr/<name>.py and register it here (plan §5).
PROVIDERS: dict[str, Callable[[], OcrProvider]] = {
    "mock": MockProvider,
    "azure": AzureProvider,
}


class UnknownProviderError(ProviderConfigError, ValueError):
    pass


def get_provider(name: str | None = None) -> OcrProvider:
    """Return the provider called `name`, or the one named by `OCR_PROVIDER`, or the mock.

    Raises ProviderConfigError if the name is unknown or the provider's settings are missing.
    """
    chosen = (name or os.environ.get("OCR_PROVIDER") or "mock").strip().lower()
    try:
        factory = PROVIDERS[chosen]
    except KeyError:
        available = ", ".join(sorted(PROVIDERS))
        raise UnknownProviderError(
            f"Unknown OCR provider {chosen!r}. Set OCR_PROVIDER to one of: {available}."
        ) from None
    return factory()


__all__ = ["OcrProvider", "ProviderConfigError", "UnknownProviderError", "get_provider"]
