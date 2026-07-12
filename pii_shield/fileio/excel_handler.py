"""Excel (XLSX) anonymize + deanonymize handlers using openpyxl.

Walks every sheet, row, and cell.  Numeric PII is handled by converting
cell values to string before analysis.  Formula cells are preserved as-is.
Multi-sheet workbooks are fully supported.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from pii_shield.fileio._common import AnonFileResult, DeanonFileResult


def anonymize_xlsx(path_in, path_out, anonymizer, vault) -> AnonFileResult:
    """Anonymize PII in an Excel workbook, preserving structure and styles.

    Each non-empty, non-formula cell's value is converted to a string
    candidate.  If the anonymizer finds PII, the cell value is replaced
    with the anonymized text (as a string).  Cells without PII keep their
    original value and type.

    Args:
        path_in:  Input .xlsx path.
        path_out: Output (anonymized) .xlsx path.
        anonymizer: Anonymizer instance.
        vault: Vault instance.

    Returns:
        AnonFileResult with total replaced count and entity breakdown.
    """
    wb = load_workbook(path_in)
    total_replaced = 0
    total_entities: dict[str, int] = {}

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                # Formula cells: PII inside formulas is rare and rewriting
                # them safely is hard — skip entirely.
                if cell.data_type == "f":
                    continue

                candidate = str(cell.value)
                if not candidate.strip():
                    continue

                result = anonymizer.anonymize(candidate, vault)
                if result.replaced > 0:
                    cell.value = result.text
                    total_replaced += result.replaced
                    for etype, count in result.entities.items():
                        total_entities[etype] = (
                            total_entities.get(etype, 0) + count
                        )

    wb.save(path_out)
    return AnonFileResult(replaced=total_replaced, entities=total_entities)


def deanonymize_xlsx(path_in, path_out, anonymizer, vault) -> DeanonFileResult:
    """Deanonymize tokens in an Excel workbook back to original values.

    Walks every sheet, row, and cell.  Each cell's string value is passed
    through the deanonymizer.  If any tokens are restored, the cell value
    is updated (always as a string after token replacement).

    Formula cells are skipped — they never received tokens during
    anonymization and must not be overwritten.

    Args:
        path_in:  Input .xlsx path (containing tokens).
        path_out: Output (restored) .xlsx path.
        anonymizer: Anonymizer instance.
        vault: Vault instance.

    Returns:
        DeanonFileResult with total restored count and unmatched tokens.
    """
    wb = load_workbook(path_in)
    total_replaced = 0
    all_unmatched: list[str] = []

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                # Formula cells are skipped — they were never anonymized.
                if cell.data_type == "f":
                    continue

                candidate = str(cell.value)
                if not candidate.strip():
                    continue

                result = anonymizer.deanonymize(candidate, vault)
                if result.replaced > 0:
                    cell.value = result.text
                    total_replaced += result.replaced
                if result.unmatched:
                    all_unmatched.extend(result.unmatched)

    wb.save(path_out)

    # Deduplicate unmatched tokens while preserving order
    seen: set[str] = set()
    unique_unmatched: list[str] = []
    for u in all_unmatched:
        if u not in seen:
            seen.add(u)
            unique_unmatched.append(u)

    return DeanonFileResult(replaced=total_replaced, unmatched=unique_unmatched)
