"""P3 file I/O tests: CSV and JSON round-trip, robustness, edge cases.

Uses the shared session-scoped ``anon`` fixture from conftest.py.
Each test creates its own Vault instance.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from pii_shield.fileio import anonymize_file, deanonymize_file
from pii_shield.fileio._common import _read_text
from pii_shield.vault import Vault


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

VALID_TCKN = "10000000146"


def _read_csv_rows(path: str | Path) -> list[dict[str, str]]:
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------------------
# 1. CSV roundtrip — no AI mangling
# ---------------------------------------------------------------------------

def test_csv_roundtrip_no_ai(anon, tmp_path):
    """Write CSV with TR PII → anonymize_csv → deanonymize_file → assert equality."""
    vault = Vault()

    # Build sample CSV
    csv_in = tmp_path / "original.csv"
    fieldnames = ["name", "tckn", "email", "phone"]
    rows = [
        {
            "name": "Ahmet Yılmaz",
            "tckn": VALID_TCKN,
            "email": "ahmet.yilmaz@example.com",
            "phone": "0530 123 45 67",
        },
        {
            "name": "Ayşe Demir",
            "tckn": "10000000146",  # same TCKN — vault reuses token
            "email": "ayse.demir@test.org",
            "phone": "0532 999 88 77",
        },
    ]

    with open(csv_in, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    # Anonymize
    anon_csv = tmp_path / "anon.csv"
    result_anon = anonymize_file(csv_in, anon_csv, anon, vault)
    assert result_anon.replaced > 0

    # Read anon CSV — tokens must contain [TYPE_hex] patterns
    anon_rows = _read_csv_rows(anon_csv)
    assert len(anon_rows) == len(rows)
    token_pattern = "[A-Z_]+_[0-9a-f]{4}"
    import re
    has_tokens = False
    for row in anon_rows:
        for val in row.values():
            if re.search(rf"\[{token_pattern}\]", val):
                has_tokens = True
    assert has_tokens, "Anonymized CSV should contain token patterns"

    # Deanonymize
    restored_csv = tmp_path / "restored.csv"
    result_deanon = deanonymize_file(anon_csv, restored_csv, anon, vault)
    assert result_deanon.replaced > 0
    assert result_deanon.unmatched == []

    # Verify restored equals original
    restored_rows = _read_csv_rows(restored_csv)
    assert len(restored_rows) == len(rows)
    for orig_row, restored_row in zip(rows, restored_rows):
        for key in fieldnames:
            assert restored_row[key] == orig_row[key], (
                f"Mismatch field '{key}': {restored_row[key]} != {orig_row[key]}"
            )


# ---------------------------------------------------------------------------
# 2. JSON roundtrip — no AI mangling
# ---------------------------------------------------------------------------

def test_json_roundtrip_no_ai(anon, tmp_path):
    """Write JSON with nested dict+list+mixed types → anonymize → deanonymize → deep equal."""
    vault = Vault()

    original = {
        "user": {
            "name": "Ahmet Yılmaz",
            "tckn": VALID_TCKN,
            "contacts": [
                {"type": "email", "value": "ahmet@test.com"},
                {"type": "phone", "value": "0530 123 45 67"},
            ],
            "active": True,
            "score": 95.5,
            "notes": None,
        },
        "meta": {"version": 2, "tags": ["pii", "test", "ankara"]},
    }

    json_in = tmp_path / "original.json"
    json_in.write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")

    # Anonymize
    anon_json = tmp_path / "anon.json"
    result_anon = anonymize_file(json_in, anon_json, anon, vault)
    assert result_anon.replaced > 0

    # Read anon — verify structure preserved (same keys, same non-str leaves)
    anon_obj = json.loads(_read_text(anon_json))
    assert isinstance(anon_obj, dict)
    assert "user" in anon_obj
    assert anon_obj["user"]["active"] is True
    assert anon_obj["user"]["score"] == 95.5
    assert anon_obj["user"]["notes"] is None
    assert anon_obj["meta"]["version"] == 2
    # String leaves should NOT contain original PII
    anon_text = json.dumps(anon_obj)
    assert VALID_TCKN not in anon_text
    assert "ahmet@test.com" not in anon_text

    # Deanonymize
    restored_json = tmp_path / "restored.json"
    result_deanon = deanonymize_file(anon_json, restored_json, anon, vault)
    assert result_deanon.replaced > 0
    assert result_deanon.unmatched == []

    restored_obj = json.loads(_read_text(restored_json))
    assert restored_obj == original


# ---------------------------------------------------------------------------
# 3. CSV AI row reorder — deanonymize survives shuffled rows
# ---------------------------------------------------------------------------

def test_csv_ai_row_reorder(anon, tmp_path):
    """Anonymize 3-row CSV → shuffle rows → deanonymize — tokens still restored."""
    vault = Vault()

    rows_orig = [
        {"col": "Ahmet Yılmaz"},
        {"col": "Ayşe Demir"},
        {"col": "Mehmet Kaya"},
    ]

    csv_in = tmp_path / "in.csv"
    with open(csv_in, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["col"])
        w.writeheader()
        w.writerows(rows_orig)

    anon_csv = tmp_path / "anon.csv"
    anonymize_file(csv_in, anon_csv, anon, vault)

    # Read anon rows and shuffle them
    anon_rows = _read_csv_rows(anon_csv)
    assert len(anon_rows) == 3
    reordered = [anon_rows[2], anon_rows[0], anon_rows[1]]  # shuffle
    shuffled_csv = tmp_path / "shuffled.csv"
    with open(shuffled_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["col"])
        w.writeheader()
        w.writerows(reordered)

    # Deanonymize shuffled CSV
    restored_csv = tmp_path / "restored.csv"
    result = deanonymize_file(shuffled_csv, restored_csv, anon, vault)
    assert result.replaced > 0

    restored_text = _read_text(restored_csv)
    # No bracketed tokens left
    import re
    assert not re.search(r"\[[A-Z_]+_[0-9a-f]{4}\]", restored_text), (
        f"Tokens still present: {restored_text}"
    )
    # Original values present regardless of order
    assert "Ahmet Yılmaz" in restored_text
    assert "Ayşe Demir" in restored_text
    assert "Mehmet Kaya" in restored_text


# ---------------------------------------------------------------------------
# 4. JSON AI text mangle — tolerant deanonymize handles lowercased types / extra spaces
# ---------------------------------------------------------------------------

def test_json_ai_text_mangle(anon, tmp_path):
    """Anonymize JSON → mangle token case + spacing → deanonymize still restores."""
    vault = Vault()

    original = {"name": "Ahmet Yılmaz", "email": "ahmet@test.com"}
    json_in = tmp_path / "in.json"
    json_in.write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")

    anon_json = tmp_path / "anon.json"
    anonymize_file(json_in, anon_json, anon, vault)

    # Read anonymized text and mangle tokens
    anon_text = _read_text(anon_json)

    # Lowercase entity types: [PERSON_abcd] → [person_abcd]
    import re
    mangled = re.sub(r"\[([A-Z_]+)_([0-9a-f]{4})\]", r"[\1_\2]", anon_text)  # no-op for now
    mangled = re.sub(r"\[([A-Z_]+)_([0-9a-f]{4})\]", lambda m: f"[{m.group(1).lower()}_{m.group(2)}]", mangled)
    # Also add some whitespace inside brackets for good measure
    mangled = re.sub(r"\[([a-z_]+)_([0-9a-f]{4})\]", r"[ \1 _ \2 ]", mangled)

    mangled_json = tmp_path / "mangled.json"
    mangled_json.write_text(mangled, encoding="utf-8")

    # Deanonymize mangled text
    restored_json = tmp_path / "restored.json"
    result = deanonymize_file(mangled_json, restored_json, anon, vault)
    assert result.replaced > 0

    # Verify restored object matches original
    restored_obj = json.loads(_read_text(restored_json))
    assert restored_obj == original

    # No remaining [TYPE_hex] bracket tokens
    restored_text = _read_text(restored_json)
    assert not re.search(r"\[[A-Za-z_]+_[0-9a-fA-F]{4}\]", restored_text), (
        f"Tokens leaked: {restored_text}"
    )


# ---------------------------------------------------------------------------
# 5. CSV dropped row reports unmatched tokens
# ---------------------------------------------------------------------------

def test_csv_dropped_row_reports_unmatched(anon, tmp_path):
    """Drop row 2 + inject a foreign token → deanonymize reports unmatched tokens.

    Scenario: row 2 has a unique PII value.  We drop that row, AND inject a
    bogus [BOGUS_ffff] token that isn't in the vault.  The injected token
    must appear in ``unmatched``, and the surviving rows must restore correctly.
    """
    vault = Vault()

    rows = [
        {"col": "ahmet@test.com"},
        {"col": "UniquePII_row2@example.com"},  # unique PII, will be tokenized
        {"col": "mehmet@test.com"},
    ]

    csv_in = tmp_path / "in.csv"
    with open(csv_in, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["col"])
        w.writeheader()
        w.writerows(rows)

    anon_csv = tmp_path / "anon.csv"
    anonymize_file(csv_in, anon_csv, anon, vault)

    # Read anonymized rows, drop row 2 (index 1)
    anon_rows = _read_csv_rows(anon_csv)
    assert len(anon_rows) == 3

    # Keep rows 1 and 3, but also inject a foreign token
    kept_rows = [
        anon_rows[0],
        {"col": "[BOGUS_ffff]"},  # NOT in vault → should be reported as unmatched
        anon_rows[2],
    ]

    dropped_csv = tmp_path / "dropped.csv"
    with open(dropped_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["col"])
        w.writeheader()
        w.writerows(kept_rows)

    restored_csv = tmp_path / "restored.csv"
    result = deanonymize_file(dropped_csv, restored_csv, anon, vault)

    # The injected token must be reported as unmatched
    assert len(result.unmatched) > 0, (
        f"Expected unmatched tokens but got {result.unmatched}"
    )
    # Verify the bogus token is in the unmatched list
    assert any("[BOGUS_ffff]" in u for u in result.unmatched), (
        f"Expected '[BOGUS_ffff]' in unmatched, got {result.unmatched}"
    )

    # Rows 1 and 3 should restore correctly
    restored_rows = _read_csv_rows(restored_csv)
    assert len(restored_rows) == 3
    assert restored_rows[0]["col"] == rows[0]["col"]  # row 1 restored
    assert restored_rows[2]["col"] == rows[2]["col"]  # row 3 restored
    # The foreign-token row still contains the unmatched token text
    assert "[BOGUS_ffff]" in restored_rows[1]["col"]


# ---------------------------------------------------------------------------
# 6. CSV cp1254 encoding roundtrip
# ---------------------------------------------------------------------------

def test_csv_cp1254_encoding(anon, tmp_path):
    """Write CSV with TR characters in cp1254 → anonymize → deanonymize → preserves chars."""
    vault = Vault()

    turkish_chars = "İstanbul, şişli, ğ, ü, ö, ç, I"
    row = {"city": turkish_chars, "name": "Ahmet Yılmaz"}

    csv_in = tmp_path / "cp1254_in.csv"
    with open(csv_in, "w", encoding="cp1254", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["city", "name"])
        w.writeheader()
        w.writerow(row)

    # Must not throw — _read_text / _detect_encoding fallback handles cp1254
    anon_csv = tmp_path / "anon.csv"
    result_anon = anonymize_file(csv_in, anon_csv, anon, vault)
    assert result_anon.replaced > 0  # name was anonymized

    restored_csv = tmp_path / "restored.csv"
    deanonymize_file(anon_csv, restored_csv, anon, vault)

    restored_rows = _read_csv_rows(restored_csv)
    assert len(restored_rows) == 1
    assert restored_rows[0]["city"] == turkish_chars
    assert restored_rows[0]["name"] == "Ahmet Yılmaz"


# ---------------------------------------------------------------------------
# 7. Empty file and no-PII file
# ---------------------------------------------------------------------------

def test_empty_csv_noop(anon, tmp_path):
    """Empty CSV (header only) → anonymize → deanonymize → no crash, no-op."""
    vault = Vault()

    csv_in = tmp_path / "empty.csv"
    with open(csv_in, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["col"])
        w.writeheader()

    anon_csv = tmp_path / "anon.csv"
    result_anon = anonymize_file(csv_in, anon_csv, anon, vault)
    assert result_anon.replaced == 0

    restored_csv = tmp_path / "restored.csv"
    result_deanon = deanonymize_file(anon_csv, restored_csv, anon, vault)
    assert result_deanon.replaced == 0
    assert result_deanon.unmatched == []


def test_csv_no_pii_noop(anon, tmp_path):
    """CSV with only non-PII text → replaced=0, deanonymize no-op."""
    vault = Vault()

    rows = [
        {"col": "Hello world"},
        {"col": "42 is the answer"},
        {"col": "just some text here"},
    ]

    csv_in = tmp_path / "nopii.csv"
    with open(csv_in, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["col"])
        w.writeheader()
        w.writerows(rows)

    anon_csv = tmp_path / "anon.csv"
    result_anon = anonymize_file(csv_in, anon_csv, anon, vault)
    assert result_anon.replaced == 0

    # Anonymized content should be semantically identical
    anon_rows = _read_csv_rows(anon_csv)
    for orig_row, anon_row in zip(rows, anon_rows):
        assert anon_row["col"] == orig_row["col"]

    restored_csv = tmp_path / "restored.csv"
    result_deanon = deanonymize_file(anon_csv, restored_csv, anon, vault)
    assert result_deanon.replaced == 0
    assert result_deanon.unmatched == []


# ---------------------------------------------------------------------------
# Bonus: large-file rejection guard
# ---------------------------------------------------------------------------

def test_rejects_large_file(anon, tmp_path):
    """File > 5MB must raise ValueError before processing on BOTH paths."""
    vault = Vault()
    big = tmp_path / "big.csv"
    # Write a file just over 5 MB
    big.write_text("x" * (5 * 1024 * 1024 + 1), encoding="utf-8")

    out = tmp_path / "out.csv"
    # deanonymize path (format-agnostic text-level)
    with pytest.raises(ValueError, match="5MB"):
        deanonymize_file(big, out, anon, vault)
    # anonymize path (must also enforce the cap)
    with pytest.raises(ValueError, match="5MB"):
        anonymize_file(big, out, anon, vault)
