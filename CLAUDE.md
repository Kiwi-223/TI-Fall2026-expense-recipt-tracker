Debugging a symptom? Start with AGENTS.md's "Debugging a symptom (start here)" section; the rest is reference.
@AGENTS.md

# Architecture decisions (as built)

`AGENTS.md` and `docs/implementation-plan.md` were largely written before the code existed. The
plan still defines the **targets**. This section records what the code **actually does today** and
why. Where they disagree about current behaviour, trust this section and the code, then fix the
other docs. Update this section in any PR that changes one of these decisions.

Last updated: 2026-11-28, after M0, M1 and M3 merged (PRs #4, #8, #10, #11, #12, #13).

## Built so far

| Milestone | Built | Not built yet (added to the plan after merge) |
|---|---|---|
| M0 | `pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`, CI | `.claude/settings.json`, `make check-settings`, `AI_NOTES.md`, `make help` |
| M1 | `models.py`, `hashing.py`, `ocr/base.py`, `ocr/__init__.py`, `ocr/mock.py`, `sample1` fixture | `failures.py` (`FailureKind`), `OcrError` |
| M3 | `ocr/azure.py`, recorded Azure fixtures, offline tests | Mapping every Azure error to a `FailureKind` |
| M2, M4–M10 | Nothing yet | |

`receipts import` currently **parses and prints only**. It does not save, dedup or write records
until M2/M5/M7.

## Tooling

- Python **3.12+**, `src/` layout, package `receipt_tracker`, built with hatchling. The CLI is
  `receipts` (Typer), entry point `receipt_tracker.cli:app`; `python -m receipt_tracker` also works.
- `ruff` (line length 100, rules E/F/I/UP/B, target py312) and `pytest`. `docs/` and all `*.md`
  files are excluded from ruff, because ruff formats Python snippets inside Markdown (an
  `AGENTS.md` snippet broke CI on `main` this way).
- CI runs lint + tests on **Linux, Windows and macOS**, Python 3.12, `OCR_PROVIDER=mock`, no
  secrets. The Makefile is a convenience only: CI calls `python -m ...` directly, and Windows
  contributors run those commands since `make` isn't installed there by default.
- Dependencies: `typer`, `python-dotenv`, `azure-ai-documentintelligence`; dev: `pytest`, `ruff`.

## Money

- Always `Decimal`, **never `float`**. `models._to_decimal` raises `TypeError` on a float.
- `total`, `subtotal`, `tax` and `LineItem.amount` are rounded to **exactly 2 decimal places,
  half up** (`12.6` → `12.60`, `12.345` → `12.35`) by `models.to_money()`. It runs in
  `__post_init__`, so it applies however a receipt is built (JSON, provider adapter, direct).
- `unit_price` and `quantity` keep **full precision**. Fuel receipts print `$3.199`/gal and
  `12.450` gal, so rounding them would lose data.
- Fixture JSON stores money as **strings** (`"12.60"`) and dates as `YYYY-MM-DD`.

## OCR providers

- `OcrProvider` protocol: `name` + `parse(path) -> ParsedReceipt`. Registry is
  `ocr.PROVIDERS = {"mock": ..., "azure": ...}`; `get_provider(name=None)` uses `name`, then
  `OCR_PROVIDER`, then `"mock"` (trimmed, case-insensitive).
- Errors today: `ProviderConfigError` (unknown provider name, missing Azure settings) and
  `UnknownProviderError(ProviderConfigError, ValueError)`. Provider failures raise ordinary
  exceptions (`RuntimeError`, `FileNotFoundError`). The plan's `FailureKind`/`OcrError` will
  replace these; don't add more ad-hoc error types in the meantime.
- **Mock** (`ocr/mock.py`): matches the input file to a fixture by **SHA-256 of its bytes**, not
  its name, so renamed copies still match. Fixtures are `<stem>.json` next to `<stem>.<ext>` in
  `tests/fixtures/receipts/` (override with `MOCK_FIXTURES_DIR`). An **unknown file returns an
  empty `ParsedReceipt(provider="mock")`**, not an error, so the CLI works on any file. The mock
  never reads image content.
- **Azure** (`ocr/azure.py`), `prebuilt-receipt`, API via the official SDK:
  - The only network code is `AzureProvider._analyze()`. `map_analyze_result()` is pure and
    accepts the full REST response or the SDK's `as_dict()` (same camelCase JSON), so mapping is
    tested on recorded responses.
  - Money and quantities are parsed from Azure's printed `content` text (`"$12.60"`), not its float
    `amount` (12.6), falling back to the parsed value when the text has no number.
  - Uses only the **first** document if a file contains several receipts. Zero documents returns
    an empty receipt (see Known gaps).
  - Azure omits `$0.00` add-on items, so its line items can differ from the mock fixture.
  - Fields Azure returns but `ParsedReceipt` doesn't store yet (`TransactionTime`,
    `MerchantAddress`, `MerchantPhoneNumber`, `Tip`, `TaxDetails`, receipt type, `QuantityUnit`)
    stay in `raw_json`. Adding them is a schema decision for the team.
  - The SDK retries 429/5xx itself. Polling times out after 120 s.

## Configuration

- `.env` is loaded **once, in the CLI callback** (`cli.main`), not in `get_provider()`, so a
  developer's local `.env` can't change test results. Real environment variables win over `.env`.
- Each contributor uses **their own** free Azure F0 resource. Keys live only in their `.env`.

## CLI behaviour (current)

- `receipts import <file>`: Typer checks the file exists → `get_provider()` → `parse()` → print.
- Exit codes: **0** success (including an empty mock/Azure result), **1** provider failure (message
  `"<provider> could not read <file>: <reason>"`), **2** config error (unknown provider, missing
  Azure settings) and Typer usage errors.

## Tests

- Fully **offline**. `tests/conftest.py` has an autouse fixture that **blocks
  `AzureProvider._analyze`** and sets the Azure env vars to empty strings. The empty strings
  matter: `load_dotenv()` never overrides variables that are already set, so a real key in a
  local `.env` can't leak into tests.
- Fixtures in `tests/fixtures/receipts/` must be **made up**. `sample1.jpg` is a generated fake
  receipt ("Sample Street Grill", marked NOT REAL). Recorded Azure responses
  (`azure_*_response.json`) come only from made-up receipts.
- Real receipts and their saved responses go in the git-ignored **`/receipts/`** folder. The rule
  is anchored with a leading slash because plain `receipts/` also ignored
  `tests/fixtures/receipts/`.

## Dev tools and review

- `scripts/try_azure.py` / `make try-azure FILE=...`: sends one file to your Azure resource via
  REST and prints fields with confidence scores; `--save` writes the full response. Not part of
  the app; CI never runs it. Each run uses 1 free page.
- `.claude/agents/plan-reviewer.md`: a read-only, cold reviewer that checks changes against the
  plan and probes edge cases. Use it on each milestone before merging; its first run on M3 found
  bugs the tests had locked in.

## Known gaps (open, not yet fixed)

From the plan-reviewer's M3 review:

1. **High:** `parse_amount` treats a comma followed by 3 digits as a thousands separator and
   ignores Azure's number when they disagree: EUR `"12,345"` (Azure 12.345) maps to `12345.00`.
   The test `("1,234", "1234")` locks this in.
2. **High:** an Azure polling timeout surfaces as `'NoneType' object has no attribute 'as_dict'`.
3. Trailing or Unicode minus signs and multi-number text are misread (`"3.00-"` → `+3.00`,
   `"Coupon-1 $3.00"` → `-1`).
4. "No receipt found" returns an empty receipt with exit 0. Once M5 saves receipts, that would
   store an empty row and the SHA-256 dedup would block a retry.
5. Malformed Azure responses raise raw Python errors; extra documents are dropped silently;
   number-typed money isn't used as a fallback; errors without a response print `HTTP None`.
6. `azure_gas_station_response.json` contains mock card last-4 and an auth code that should be
   masked.

Also open:

- **M2 schema decisions** must be settled before `0001_init.sql` merges: SQLite vs DuckDB (plan
  assumes SQLite), copying receipt files vs storing path + hash only, and whether to add a
  `needs_review` flag.
- Plan §12 open questions are still unresolved.
