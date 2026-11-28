"""Offline OCR provider for development and tests. Needs no network and no API keys.

It answers from fixtures: each `<name>.json` in the fixtures folder is the expected result for the
image or PDF next to it with the same name (e.g. `sample1.jpg` + `sample1.json`). Files are matched
by the SHA-256 of their bytes, so a renamed copy of a fixture still matches.

Any other file gets an empty receipt marked `provider="mock"`, so `receipts import` works on any
file while you develop.
"""

import json
import os
from pathlib import Path

from receipt_tracker.hashing import sha256_of
from receipt_tracker.models import ParsedReceipt

# src/receipt_tracker/ocr/mock.py -> repo root. Works for the editable dev install.
DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "receipts"


class MockProvider:
    name = "mock"

    def __init__(self, fixtures_dir: Path | None = None) -> None:
        env_dir = os.environ.get("MOCK_FIXTURES_DIR")
        self.fixtures_dir = fixtures_dir or (Path(env_dir) if env_dir else DEFAULT_FIXTURES_DIR)
        self._index: dict[str, Path] | None = None

    def parse(self, path: Path) -> ParsedReceipt:
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"Receipt file not found: {path}")

        file_hash = sha256_of(path)
        fixture = self._fixtures().get(file_hash)
        if fixture is None:
            raw = json.dumps({"matched_fixture": None, "sha256": file_hash})
            return ParsedReceipt(provider=self.name, raw_json=raw)

        raw = fixture.read_text(encoding="utf-8")
        return ParsedReceipt.from_dict(json.loads(raw), provider=self.name, raw_json=raw)

    def _fixtures(self) -> dict[str, Path]:
        """Map each fixture file's SHA-256 to its expected-result JSON. Built once, on first use."""
        if self._index is None:
            self._index = {}
            if self.fixtures_dir.is_dir():
                for expected in self.fixtures_dir.glob("*.json"):
                    for source in self.fixtures_dir.glob(f"{expected.stem}.*"):
                        if source.suffix != ".json":
                            self._index[sha256_of(source)] = expected
        return self._index
