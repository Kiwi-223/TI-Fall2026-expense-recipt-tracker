"""Dev tool: send one receipt to your Azure Document Intelligence resource and print what it finds.

This is for trying Azure by hand until the real provider (milestone M3) exists. It is not part of
the app, and CI never runs it.

Reads AZURE_DOCINTEL_ENDPOINT and AZURE_DOCINTEL_KEY from .env (or the environment) and never
prints the key. Each run uses 1 page of your free F0 allowance (about 500 pages/month).

Usage:
    python scripts/try_azure.py path/to/receipt.pdf
    python scripts/try_azure.py path/to/receipt.jpg --save response.json

Saved responses from real receipts contain personal data (card digits, addresses). Keep them in
the git-ignored receipts/ folder and never commit them.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

API_VERSION = "2024-11-30"
MODEL = "prebuilt-receipt"
MAX_BYTES = 4 * 1024 * 1024  # free F0 tier limit


def analyze(path: Path, endpoint: str, key: str) -> dict:
    """Submit the file, then poll until Azure finishes. Returns Azure's full JSON response."""
    url = (
        f"{endpoint.rstrip('/')}/documentintelligence/documentModels/{MODEL}:analyze"
        f"?api-version={API_VERSION}"
    )
    submit = urllib.request.Request(
        url,
        data=path.read_bytes(),
        method="POST",
        headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/octet-stream"},
    )
    try:
        with urllib.request.urlopen(submit, timeout=30) as resp:
            operation_url = resp.headers["Operation-Location"]
    except urllib.error.HTTPError as exc:
        sys.exit(f"Azure rejected the request ({exc.code}): {exc.read().decode()[:500]}")
    except urllib.error.URLError as exc:
        sys.exit(f"Could not reach Azure: {exc.reason}")

    for _ in range(40):
        time.sleep(1.5)
        poll = urllib.request.Request(operation_url, headers={"Ocp-Apim-Subscription-Key": key})
        with urllib.request.urlopen(poll, timeout=30) as resp:
            result = json.load(resp)
        if result["status"] in ("succeeded", "failed"):
            return result
    sys.exit("Timed out waiting for Azure to finish.")


def field_text(fields: dict, name: str) -> str:
    """Prefer the exact text printed on the receipt (e.g. '$12.60') over Azure's parsed number."""
    f = fields.get(name)
    if not f:
        return "-"
    for key in ("valueString", "valueDate", "valueTime"):
        if key in f:
            return str(f[key])
    if "valueCurrency" in f:
        cur = f["valueCurrency"]
        return f"{f.get('content') or cur.get('amount')} ({cur.get('currencyCode', '?')})"
    return f.get("content") or "-"


def print_summary(result: dict) -> None:
    documents = result["analyzeResult"].get("documents") or []
    if not documents:
        print("Azure found no receipt in this file.")
        return
    for i, doc in enumerate(documents, start=1):
        fields = doc["fields"]
        if len(documents) > 1:
            print(f"\n--- Receipt {i} of {len(documents)} ---")
        print(f"Type:        {doc.get('docType')}   confidence: {doc.get('confidence')}")
        for label, name in [
            ("Merchant", "MerchantName"),
            ("Address", "MerchantAddress"),
            ("Phone", "MerchantPhoneNumber"),
            ("Date", "TransactionDate"),
            ("Time", "TransactionTime"),
            ("Subtotal", "Subtotal"),
            ("Tax", "TotalTax"),
            ("Tip", "Tip"),
            ("Total", "Total"),
        ]:
            if name in fields:
                text = field_text(fields, name).replace("\n", ", ")
                print(f"{label + ':':<12} {text}   ({fields[name].get('confidence')})")
        items = fields.get("Items", {}).get("valueArray", [])
        print(f"Items ({len(items)}):")
        for item in items:
            obj = item.get("valueObject", {})
            desc = obj.get("Description", {}).get("valueString", "?")
            qty = obj.get("Quantity", {}).get("content", "")
            price = obj.get("TotalPrice", {}).get("content", "-")
            qty_text = f"  x{qty}" if qty else ""
            print(f"  - {desc:<30}{qty_text:>10} {price:>10}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Send one receipt to Azure and print the result.")
    parser.add_argument("file", type=Path, help="receipt image (JPG/PNG) or PDF")
    parser.add_argument("--save", type=Path, help="also save Azure's full JSON response here")
    args = parser.parse_args()

    load_dotenv()
    endpoint = os.environ.get("AZURE_DOCINTEL_ENDPOINT", "").strip()
    key = os.environ.get("AZURE_DOCINTEL_KEY", "").strip()
    if not endpoint or not key:
        sys.exit("Set AZURE_DOCINTEL_ENDPOINT and AZURE_DOCINTEL_KEY in .env first (plan §8).")
    if not args.file.is_file():
        sys.exit(f"File not found: {args.file}")
    if args.file.stat().st_size > MAX_BYTES:
        sys.exit("File is over 4 MB, the free tier limit.")

    print(f"Sending {args.file} to Azure ({MODEL})...")
    result = analyze(args.file, endpoint, key)
    if args.save:
        args.save.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"Saved full response to {args.save}")
    if result["status"] != "succeeded":
        sys.exit(f"Azure could not analyze the file: {json.dumps(result.get('error'), indent=2)}")
    print_summary(result)


if __name__ == "__main__":
    main()
