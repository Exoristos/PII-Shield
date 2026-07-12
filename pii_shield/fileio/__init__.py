"""File I/O for PII Shield: anonymize and deanonymize CSV/JSON/XLSX files.

Public API:
    anonymize_file(path_in, path_out, anonymizer, vault) → AnonFileResult
    deanonymize_file(path_in, path_out, anonymizer, vault) → DeanonFileResult

anonymize_file dispatches by file suffix (.csv → csv_handler, .json → json_handler,
.xlsx → excel_handler).
deanonymize_file is text-level for .csv/.json/.txt, XLSX-specific for .xlsx.
"""

from __future__ import annotations

from pathlib import Path

from pii_shield.fileio._common import AnonFileResult, DeanonFileResult, _read_text, _write_text
from pii_shield.fileio.csv_handler import anonymize_csv
from pii_shield.fileio.json_handler import anonymize_json

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


def anonymize_file(path_in, path_out, anonymizer, vault) -> AnonFileResult:
    """Anonymize PII in a structured file, dispatching by suffix.

    Supported formats: .csv, .json, .xlsx.
    Checks file size against the 5 MB soft cap before processing.
    """
    path = Path(path_in)
    # Soft cap: reject files > 5 MB
    if path.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("Dosya çok büyük (>5MB), lütfen parçalara bölün.")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return anonymize_csv(path_in, path_out, anonymizer, vault)
    elif suffix == ".json":
        return anonymize_json(path_in, path_out, anonymizer, vault)
    elif suffix == ".xlsx":
        from pii_shield.fileio.excel_handler import anonymize_xlsx
        return anonymize_xlsx(path_in, path_out, anonymizer, vault)
    else:
        raise ValueError(
            f"Desteklenmeyen dosya türü: {suffix} (.csv, .json veya .xlsx kullanın)"
        )


def deanonymize_file(path_in, path_out, anonymizer, vault) -> DeanonFileResult:
    """Deanonymize a file, dispatching by suffix.

    Text formats (.csv, .json, .txt): read raw text, regex-restore tokens,
    write text back.

    Binary formats (.xlsx): cell-level token restoration via openpyxl.

    Checks file size against the 5 MB soft cap before processing.
    """
    path = Path(path_in)
    # Soft cap: reject files > 5 MB
    if path.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("Dosya çok büyük (>5MB), lütfen parçalara bölün.")
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        from pii_shield.fileio.excel_handler import deanonymize_xlsx
        return deanonymize_xlsx(path_in, path_out, anonymizer, vault)
    elif suffix in {".csv", ".json", ".txt"}:
        # Text-level: read text, regex-restore tokens, write text back.
        text = _read_text(path)
        result = anonymizer.deanonymize(text, vault)
        _write_text(Path(path_out), result.text)
        return DeanonFileResult(replaced=result.replaced, unmatched=list(result.unmatched))
    else:
        raise ValueError(
            f"Desteklenmeyen dosya türü: {suffix} (.csv, .json, .txt veya .xlsx kullanın)"
        )
