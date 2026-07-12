"""CSV file handler: anonymize_csv.

Walks row-by-row, cell-by-cell. Each string cell is anonymized individually.
Schema (fieldnames) preserved.  Non-string cells (rare in CSV) are passed through.
"""

from __future__ import annotations

import csv
from pathlib import Path

from pii_shield.fileio._common import AnonFileResult


def _detect_encoding(path_in: str | Path) -> str:
    """Try utf-8 then cp1254; raise if neither works."""
    for enc in ("utf-8", "cp1254"):
        try:
            with open(path_in, "r", encoding=enc, newline="") as f:
                next(csv.reader(f))
            return enc
        except (UnicodeDecodeError, StopIteration):
            continue
    raise ValueError(
        f"Dosya okunamadı (denenen kodlamalar: utf-8, cp1254): {path_in}"
    )


def anonymize_csv(path_in, path_out, anonymizer, vault) -> AnonFileResult:
    """Anonymize PII in a CSV file, preserving fieldnames and row count.

    Each cell is anonymized individually.  Entity counts are aggregated
    across all cells.

    Args:
        path_in: Input CSV path.
        path_out: Output (anonymized) CSV path.
        anonymizer: Anonymizer instance.
        vault: Vault instance.

    Returns:
        AnonFileResult with total replaced count and entity breakdown.
    """
    enc = _detect_encoding(path_in)

    total_replaced = 0
    total_entities: dict[str, int] = {}

    with open(path_in, "r", encoding=enc, newline="") as f_in:
        reader = csv.DictReader(f_in)
        fieldnames = reader.fieldnames or []
        rows: list[dict[str, str]] = []

        for row in reader:
            new_row: dict[str, str] = {}
            for key, value in row.items():
                if isinstance(value, str) and value.strip():
                    result = anonymizer.anonymize(value, vault)
                    new_row[key] = result.text
                    total_replaced += result.replaced
                    for etype, count in result.entities.items():
                        total_entities[etype] = (
                            total_entities.get(etype, 0) + count
                        )
                else:
                    new_row[key] = value
            rows.append(new_row)

    # Always write output as utf-8
    with open(path_out, "w", encoding="utf-8", newline="") as f_out:
        writer = csv.DictWriter(f_out, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return AnonFileResult(replaced=total_replaced, entities=total_entities)
