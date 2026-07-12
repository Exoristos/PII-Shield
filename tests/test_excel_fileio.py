"""P4 Excel (XLSX) file I/O tests.

Uses the shared session-scoped ``anon`` fixture from conftest.py.
Each test creates its own Vault instance.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.styles import Font

from pii_shield.fileio import anonymize_file, deanonymize_file
from pii_shield.fileio._common import _read_text
from pii_shield.vault import Vault

VALID_TCKN = "10000000146"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _cells_to_dict(ws) -> list[list]:
    """Read all rows from a worksheet into a list-of-lists (cell values)."""
    out = []
    for row in ws.iter_rows():
        out.append([cell.value for cell in row])
    return out


def _has_token(text: str) -> bool:
    """Return True if *text* contains a [TYPE_hex] token pattern."""
    import re
    return bool(re.search(r"\[[A-Z_]+_[0-9a-fA-F]{4}\]", text))


# ---------------------------------------------------------------------------
# 1. XLSX roundtrip — no AI mangling
# ---------------------------------------------------------------------------

def test_xlsx_roundtrip_no_ai(anon, tmp_path):
    """Write workbook with PII → anonymize → deanonymize → cells restored."""
    vault = Vault()

    wb = Workbook()
    # Remove default sheet, create named sheets
    wb.remove(wb.active)
    ws1 = wb.create_sheet("Sheet1")
    ws2 = wb.create_sheet("Sheet2")

    # Sheet1: header + data
    ws1.append(["name", "tckn", "email", "phone"])
    ws1.append(["Ahmet Yılmaz", VALID_TCKN, "ahmet.yilmaz@example.com", "0530 123 45 67"])
    ws1.append(["Ayşe Demir", VALID_TCKN, "ayse.demir@test.org", "0532 999 88 77"])

    # Sheet2: different layout
    ws2.append(["city", "note"])
    ws2.append(["Ankara", "İstanbul ofisi"])  # city name + no PII note

    xlsx_in = tmp_path / "original.xlsx"
    wb.save(xlsx_in)

    # Anonymize
    anon_xlsx = tmp_path / "anon.xlsx"
    result_anon = anonymize_file(xlsx_in, anon_xlsx, anon, vault)
    assert result_anon.replaced > 0

    # Verify anonymized workbook
    wb_anon = openpyxl_load(anon_xlsx)
    # Sheet1 row 2 (data) — PII cells should be tokens, not original values
    anon_cell_str = str(wb_anon["Sheet1"].cell(2, 1).value or "")
    anon_tckn_str = str(wb_anon["Sheet1"].cell(2, 2).value or "")
    assert VALID_TCKN not in anon_tckn_str, "TCKN leaked in anonymized cell"
    assert _has_token(anon_tckn_str), f"Expected token in TCKN cell, got: {anon_tckn_str!r}"
    assert "Ahmet" not in anon_cell_str or _has_token(anon_cell_str)

    # Sheet2 "Ankara" is a city — might not be PII (PERSON context), check it's untouched
    s2_cell = str(wb_anon["Sheet2"].cell(2, 1).value or "")
    assert s2_cell == "Ankara" or _has_token(s2_cell), (
        f"Sheet2 city cell changed unexpectedly: {s2_cell!r}"
    )

    # Deanonymize
    restored_xlsx = tmp_path / "restored.xlsx"
    result_deanon = deanonymize_file(anon_xlsx, restored_xlsx, anon, vault)
    assert result_deanon.replaced > 0
    assert result_deanon.unmatched == []

    # Verify restored equals original
    wb_restored = openpyxl_load(restored_xlsx)
    assert wb_restored["Sheet1"].cell(1, 1).value == "name"
    assert wb_restored["Sheet1"].cell(2, 1).value == "Ahmet Yılmaz"
    assert wb_restored["Sheet1"].cell(2, 2).value == VALID_TCKN
    assert wb_restored["Sheet1"].cell(2, 3).value == "ahmet.yilmaz@example.com"
    assert str(wb_restored["Sheet1"].cell(3, 2).value) == VALID_TCKN
    assert str(wb_restored["Sheet2"].cell(2, 1).value) == "Ankara"


# ---------------------------------------------------------------------------
# 2. Numeric PII — TCKN / phone stored as ints MUST be anonymized
# ---------------------------------------------------------------------------

def test_xlsx_numeric_pii(anon, tmp_path):
    """TCKN as int, phone as int → anonymize replaces them → deanon restores."""
    vault = Vault()
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"

    ws.append(["id", "tckn", "phone"])
    # Store TCKN and phone as actual integers
    ws.append([1, 10000000146, 5301234567])

    xlsx_in = tmp_path / "numeric.xlsx"
    wb.save(xlsx_in)

    # Anonymize
    anon_xlsx = tmp_path / "anon.xlsx"
    result_anon = anonymize_file(xlsx_in, anon_xlsx, anon, vault)
    assert result_anon.replaced > 0, (
        f"Numeric PII was NOT caught: replaced={result_anon.replaced}"
    )

    # Verify anon workbook has tokens, not original ints
    wb_anon = openpyxl_load(anon_xlsx)
    tckn_val = str(wb_anon["Data"].cell(2, 2).value or "")
    phone_val = str(wb_anon["Data"].cell(2, 3).value or "")
    assert VALID_TCKN not in tckn_val, f"TCKN leaked: {tckn_val!r}"
    assert "5301234567" not in phone_val, f"Phone leaked: {phone_val!r}"
    assert _has_token(tckn_val), f"Expected token for TCKN, got: {tckn_val!r}"
    assert _has_token(phone_val), f"Expected token for phone, got: {phone_val!r}"

    # Deanonymize
    restored_xlsx = tmp_path / "restored.xlsx"
    result_deanon = deanonymize_file(anon_xlsx, restored_xlsx, anon, vault)
    assert result_deanon.replaced > 0
    assert result_deanon.unmatched == []

    # Restored cells should contain the original PII strings
    wb_restored = openpyxl_load(restored_xlsx)
    assert str(wb_restored["Data"].cell(2, 2).value) == VALID_TCKN
    assert str(wb_restored["Data"].cell(2, 3).value) == "5301234567"


# ---------------------------------------------------------------------------
# 3. Multi-sheet: same PII value → same token across sheets
# ---------------------------------------------------------------------------

def test_xlsx_multi_sheet(anon, tmp_path):
    """Same PII on two sheets → same token (vault reuse)."""
    vault = Vault()
    wb = Workbook()
    wb.remove(wb.active)
    ws_a = wb.create_sheet("Alpha")
    ws_b = wb.create_sheet("Beta")

    ws_a.append(["data"])
    ws_a.append(["ahmet@test.com"])
    ws_b.append(["info"])
    ws_b.append(["ahmet@test.com"])

    xlsx_in = tmp_path / "multi.xlsx"
    wb.save(xlsx_in)

    anon_xlsx = tmp_path / "anon.xlsx"
    anonymize_file(xlsx_in, anon_xlsx, anon, vault)

    wb_anon = openpyxl_load(anon_xlsx)
    token_a = str(wb_anon["Alpha"].cell(2, 1).value)
    token_b = str(wb_anon["Beta"].cell(2, 1).value)
    assert _has_token(token_a)
    assert _has_token(token_b)
    # Same value → same token
    assert token_a == token_b, (
        f"Same PII got different tokens: {token_a!r} vs {token_b!r}"
    )

    # Deanonymize — both restore to same value
    restored_xlsx = tmp_path / "restored.xlsx"
    deanonymize_file(anon_xlsx, restored_xlsx, anon, vault)
    wb_restored = openpyxl_load(restored_xlsx)
    assert str(wb_restored["Alpha"].cell(2, 1).value) == "ahmet@test.com"
    assert str(wb_restored["Beta"].cell(2, 1).value) == "ahmet@test.com"


# ---------------------------------------------------------------------------
# 4. Formula cells preserved
# ---------------------------------------------------------------------------

def test_xlsx_formula_preserved(anon, tmp_path):
    """Formula cells are NOT touched during anonymization."""
    vault = Vault()
    wb = Workbook()
    ws = wb.active
    ws.title = "Formulas"

    ws.append(["A", "B"])
    ws.append([VALID_TCKN, None])
    # Formula referencing A2 (which contains a TCKN)
    ws["B2"] = '=A2&"x"'

    xlsx_in = tmp_path / "formula.xlsx"
    wb.save(xlsx_in)

    anon_xlsx = tmp_path / "anon.xlsx"
    result_anon = anonymize_file(xlsx_in, anon_xlsx, anon, vault)
    # A2 should be anonymized, so replaced > 0
    assert result_anon.replaced > 0

    wb_anon = openpyxl_load(anon_xlsx)
    # Formula cell B2 must still be a formula string
    b2_val = wb_anon["Formulas"]["B2"].value
    assert b2_val == '=A2&"x"', (
        f"Formula cell was modified: {b2_val!r}"
    )
    # A2 should be a token (not the original TCKN)
    a2_val = str(wb_anon["Formulas"]["A2"].value or "")
    assert VALID_TCKN not in a2_val

    # Deanonymize — formula cell still untouched
    restored_xlsx = tmp_path / "restored.xlsx"
    deanonymize_file(anon_xlsx, restored_xlsx, anon, vault)
    wb_restored = openpyxl_load(restored_xlsx)
    assert wb_restored["Formulas"]["B2"].value == '=A2&"x"'


# ---------------------------------------------------------------------------
# 5. No PII workbook → no-op
# ---------------------------------------------------------------------------

def test_xlsx_no_pii_noop(anon, tmp_path):
    """Workbook with only plain text/numbers → replaced=0, structure unchanged."""
    vault = Vault()
    wb = Workbook()
    ws = wb.active
    ws.title = "Plain"
    ws.append(["a", "b", "c"])
    ws.append(["veri", "test", 42])
    ws.append(["xyz", "abc", 7])

    xlsx_in = tmp_path / "nopii.xlsx"
    wb.save(xlsx_in)

    anon_xlsx = tmp_path / "anon.xlsx"
    result_anon = anonymize_file(xlsx_in, anon_xlsx, anon, vault)
    assert result_anon.replaced == 0

    # Compare cell-by-cell
    wb_orig = openpyxl_load(xlsx_in)
    wb_anon = openpyxl_load(anon_xlsx)
    for wn in wb_orig.sheetnames:
        ws_o = wb_orig[wn]
        ws_a = wb_anon[wn]
        for r_o, r_a in zip(ws_o.iter_rows(), ws_a.iter_rows()):
            for c_o, c_a in zip(r_o, r_a):
                assert c_o.value == c_a.value, (
                    f"Cell {c_o.coordinate} changed: {c_o.value!r} → {c_a.value!r}"
                )


# ---------------------------------------------------------------------------
# 6. Dropped row + injected foreign token → reports unmatched
# ---------------------------------------------------------------------------

def test_xlsx_dropped_cell_reports_unmatched(anon, tmp_path):
    """Inject a bogus token → deanonymize reports it as unmatched."""
    vault = Vault()
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["col"])
    ws.append(["ahmet@test.com"])
    ws.append([VALID_TCKN])

    xlsx_in = tmp_path / "in.xlsx"
    wb.save(xlsx_in)

    anon_xlsx = tmp_path / "anon.xlsx"
    anonymize_file(xlsx_in, anon_xlsx, anon, vault)

    # Load anon workbook and inject a foreign token
    wb_anon = openpyxl_load(anon_xlsx)
    wb_anon["Data"].cell(3, 1).value = "[BOGUS_ffff]"
    injected_xlsx = tmp_path / "injected.xlsx"
    wb_anon.save(injected_xlsx)

    restored_xlsx = tmp_path / "restored.xlsx"
    result_deanon = deanonymize_file(injected_xlsx, restored_xlsx, anon, vault)

    assert len(result_deanon.unmatched) > 0, (
        f"Expected unmatched tokens but got {result_deanon.unmatched}"
    )
    assert any("[BOGUS_ffff]" in u for u in result_deanon.unmatched), (
        f"Expected '[BOGUS_ffff]' in unmatched, got {result_deanon.unmatched}"
    )

    # Row 1 email should restore
    wb_restored = openpyxl_load(restored_xlsx)
    assert str(wb_restored["Data"].cell(2, 1).value) == "ahmet@test.com"
    # Row 2 still has the bogus token text
    assert "[BOGUS_ffff]" in str(wb_restored["Data"].cell(3, 1).value)


# ---------------------------------------------------------------------------
# 7. Styles preserved
# ---------------------------------------------------------------------------

def test_xlsx_styles_preserved(anon, tmp_path):
    """Cell with bold style → after anonymize+save+reload, bold is preserved."""
    vault = Vault()
    wb = Workbook()
    ws = wb.active
    ws.title = "Styled"

    ws.append(["name", "email"])
    cell = ws.cell(2, 1)
    cell.value = "Ahmet Yılmaz"
    cell.font = Font(bold=True, size=14)
    ws.cell(2, 2).value = "ahmet@test.com"

    xlsx_in = tmp_path / "styled.xlsx"
    wb.save(xlsx_in)

    anon_xlsx = tmp_path / "anon.xlsx"
    anonymize_file(xlsx_in, anon_xlsx, anon, vault)

    # Verify bold style survived
    wb_anon = openpyxl_load(anon_xlsx)
    anon_cell = wb_anon["Styled"].cell(2, 1)
    assert anon_cell.font.bold is True, "Bold style was lost"
    assert anon_cell.font.size == 14, f"Font size changed: {anon_cell.font.size}"

    # Deanonymize and verify style still present
    restored_xlsx = tmp_path / "restored.xlsx"
    deanonymize_file(anon_xlsx, restored_xlsx, anon, vault)
    wb_restored = openpyxl_load(restored_xlsx)
    rest_cell = wb_restored["Styled"].cell(2, 1)
    assert rest_cell.font.bold is True, "Bold style lost after deanonymize"
    assert str(rest_cell.value) == "Ahmet Yılmaz"


# ---------------------------------------------------------------------------
# helper: load_workbook with data_only=False to preserve formulas
# ---------------------------------------------------------------------------

def openpyxl_load(path: Path) -> Workbook:
    """Load workbook, preserving formulas."""
    from openpyxl import load_workbook as _load
    return _load(path)
