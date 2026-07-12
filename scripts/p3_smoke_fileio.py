"""P3 smoke test: end-to-end CSV anonymize → deanonymize roundtrip.

Usage:
    $env:PYTHONPATH = "."
    uv run python scripts/p3_smoke_fileio.py

Creates a sample CSV in a temp file, anonymizes it, prints both versions,
deanonymizes, and asserts restoration fidelity.
"""

from __future__ import annotations

import csv
import os
import sys
import tempfile
from pathlib import Path

# Ensure pii_shield is importable from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pii_shield.engine import Anonymizer
from pii_shield.fileio import anonymize_file, deanonymize_file
from pii_shield.vault import Vault


VALID_TCKN = "10000000146"


def main() -> None:
    print("P3 SMOKE: file I/O roundtrip")
    print("-" * 40)

    # Create sample CSV
    with tempfile.TemporaryDirectory() as tmpdir:
        csv_in = Path(tmpdir) / "sample.csv"
        fieldnames = ["name", "tckn", "email", "phone", "city"]

        original_rows = [
            {
                "name": "Ahmet Yılmaz",
                "tckn": VALID_TCKN,
                "email": "ahmet.yilmaz@example.com",
                "phone": "0530 123 45 67",
                "city": "Ankara",
            },
            {
                "name": "Ayşe Demir",
                "tckn": "10000000146",  # same TCKN
                "email": "ayse.demir@test.org",
                "phone": "0212 555 44 33",
                "city": "İstanbul",
            },
        ]

        with open(csv_in, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(original_rows)

        print(f"\n[1] Created sample CSV: {csv_in}")
        print(f"    Rows: {len(original_rows)}")

        # Initialize engine + vault
        print("\n[2] Loading Anonymizer (spaCy models)...")
        anon = Anonymizer()
        vault = Vault()

        # Anonymize
        anon_csv = Path(tmpdir) / "anon.csv"
        result_anon = anonymize_file(csv_in, anon_csv, anon, vault)
        print(f"\n[3] Anonymized → {anon_csv}")
        print(f"    Replaced: {result_anon.replaced}")
        print(f"    Entities: {result_anon.entities}")
        print(f"    Vault size: {len(vault)}")

        # Print anonymized content
        print("\n[4] Anonymized file content:")
        anon_text = anon_csv.read_text(encoding="utf-8")
        for line in anon_text.strip().splitlines():
            print(f"    {line}")

        # Verify no original PII leaked
        assert VALID_TCKN not in anon_text, "FAIL: TCKN leaked!"
        assert "ahmet.yilmaz@example.com" not in anon_text, "FAIL: Email leaked!"
        print("\n    [OK] No original PII leaked to anonymized output")

        # Deanonymize
        restored_csv = Path(tmpdir) / "restored.csv"
        result_deanon = deanonymize_file(anon_csv, restored_csv, anon, vault)
        print(f"\n[5] Deanonymized → {restored_csv}")
        print(f"    Replaced: {result_deanon.replaced}")
        print(f"    Unmatched: {result_deanon.unmatched}")

        assert result_deanon.unmatched == [], (
            f"FAIL: Unmatched tokens: {result_deanon.unmatched}"
        )

        # Print restored content
        print("\n[6] Restored file content:")
        restored_text = restored_csv.read_text(encoding="utf-8")
        for line in restored_text.strip().splitlines():
            print(f"    {line}")

        # Verify roundtrip: each restored row == original row
        with open(restored_csv, "r", encoding="utf-8", newline="") as f:
            restored_rows = list(csv.DictReader(f))

        assert len(restored_rows) == len(original_rows), "FAIL: Row count mismatch"
        for i, (orig, rest) in enumerate(zip(original_rows, restored_rows)):
            for key in fieldnames:
                assert rest[key] == orig[key], (
                    f"FAIL: Row {i}, field '{key}': {rest[key]} != {orig[key]}"
                )

        print("\n    [OK] All rows restored exactly")

        # Clear vault
        vault.clear()

    print("\n" + "=" * 40)
    print("P3 SMOKE OK")


if __name__ == "__main__":
    main()
