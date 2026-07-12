"""P4 smoke test: end-to-end XLSX anonymize -> deanonymize roundtrip.

Usage:
    $env:PYTHONPATH = "."
    uv run python scripts/p4_smoke_xlsx.py

Creates a multi-sheet workbook with PII in a temp directory, anonymizes it,
prints anonymized cell contents, deanonymizes, and asserts restoration fidelity.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

# Ensure pii_shield is importable from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import Workbook, load_workbook

from pii_shield.engine import Anonymizer
from pii_shield.fileio import anonymize_file, deanonymize_file
from pii_shield.vault import Vault

VALID_TCKN = "10000000146"


def main() -> None:
    print("P4 SMOKE: Excel (XLSX) roundtrip")
    print("-" * 40)

    with tempfile.TemporaryDirectory() as tmpdir:
        # -- Build workbook --
        wb = Workbook()
        ws = wb.active
        ws.title = "Sheet1"

        ws.append(["name", "tckn", "email", "phone", "note"])
        ws.append(
            [
                "Ahmet Yılmaz",
                VALID_TCKN,
                "ahmet.yilmaz@example.com",
                "0530 123 45 67",
                "normal text",
            ]
        )
        ws.append(
            [
                "Ayşe Demir",
                10000000146,  # TCKN as int
                "ayse.demir@test.org",
                5301234567,  # phone as int
                "another note",
            ]
        )

        # Sheet 2
        ws2 = wb.create_sheet("Sheet2")
        ws2.append(["city", "description"])
        ws2.append(["Ankara", "Başkent ofisi"])
        ws2.append(["İstanbul", "ahmet@test.com"])  # PII here

        xlsx_in = Path(tmpdir) / "sample.xlsx"
        wb.save(xlsx_in)
        print(f"\n[1] Created workbook: {xlsx_in}")
        print(f"    Sheets: {wb.sheetnames}")

        # -- Init engine + vault --
        print("\n[2] Loading Anonymizer (spaCy models)...")
        anon = Anonymizer()
        vault = Vault()

        # -- Anonymize --
        anon_xlsx = Path(tmpdir) / "anon.xlsx"
        result_anon = anonymize_file(xlsx_in, anon_xlsx, anon, vault)
        print(f"\n[3] Anonymized -> {anon_xlsx}")
        print(f"    Replaced: {result_anon.replaced}")
        print(f"    Entities: {result_anon.entities}")
        print(f"    Vault size: {len(vault)}")

        # Print anonymized cell contents
        print("\n[4] Anonymized cell contents:")
        wb_anon = load_workbook(anon_xlsx)
        for sn in wb_anon.sheetnames:
            ws_a = wb_anon[sn]
            print(f"\n  Sheet: {sn}")
            for row in ws_a.iter_rows(values_only=True):
                print(f"    {list(row)}")

        # Verify no original PII leaked
        import re

        has_token = bool(re.search(r"\[[A-Z_]+_[0-9a-fA-F]{4}\]", str(wb_anon["Sheet1"].cell(2, 2).value or "")))
        assert has_token, "FAIL: TCKN not tokenized!"

        # Check numeric PII was caught
        token_row2 = str(wb_anon["Sheet1"].cell(3, 2).value or "")
        assert VALID_TCKN not in token_row2, "FAIL: Numeric TCKN leaked!"
        print("\n    [OK] No original PII leaked to anonymized output")

        # -- Deanonymize --
        restored_xlsx = Path(tmpdir) / "restored.xlsx"
        result_deanon = deanonymize_file(anon_xlsx, restored_xlsx, anon, vault)
        print(f"\n[5] Deanonymized -> {restored_xlsx}")
        print(f"    Replaced: {result_deanon.replaced}")
        print(f"    Unmatched: {result_deanon.unmatched}")
        assert result_deanon.unmatched == [], f"FAIL: Unmatched: {result_deanon.unmatched}"

        # Print restored cell contents
        print("\n[6] Restored cell contents:")
        wb_restored = load_workbook(restored_xlsx)
        for sn in wb_restored.sheetnames:
            ws_r = wb_restored[sn]
            print(f"\n  Sheet: {sn}")
            for row in ws_r.iter_rows(values_only=True):
                print(f"    {list(row)}")

        # Verify roundtrip
        # Sheet1 row 2: string PII restored
        assert str(wb_restored["Sheet1"].cell(2, 2).value) == VALID_TCKN, "FAIL: TCKN mismatch"
        assert str(wb_restored["Sheet1"].cell(2, 3).value) == "ahmet.yilmaz@example.com", "FAIL: Email mismatch"
        # Sheet1 row 3: numeric PII restored as strings
        assert str(wb_restored["Sheet1"].cell(3, 2).value) == VALID_TCKN, "FAIL: Numeric TCKN not restored"
        assert str(wb_restored["Sheet1"].cell(3, 4).value) == "5301234567", "FAIL: Numeric phone not restored"
        # Sheet2
        assert str(wb_restored["Sheet2"].cell(2, 1).value) == "Ankara", "FAIL: City mismatch"
        assert str(wb_restored["Sheet2"].cell(3, 2).value) == "ahmet@test.com", "FAIL: Sheet2 PII not restored"

        print("\n    [OK] All cells restored")
        vault.clear()

    print("\n" + "=" * 40)
    print("P4 SMOKE OK")


if __name__ == "__main__":
    main()
