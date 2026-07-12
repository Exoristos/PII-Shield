"""Shared helpers and result types for file I/O handlers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class AnonFileResult:
    """Result of anonymizing a file."""

    replaced: int
    entities: dict[str, int] = field(default_factory=dict)


@dataclass
class DeanonFileResult:
    """Result of deanonymizing a file."""

    replaced: int
    unmatched: list[str] = field(default_factory=list)


def _read_text(path: Path) -> str:
    """Read file text with utf-8 → cp1254 fallback.

    Raises ValueError with Turkish message if both encodings fail.
    """
    for enc in ("utf-8", "cp1254"):
        try:
            return Path(path).read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(
        f"Dosya okunamadı (denenen kodlamalar: utf-8, cp1254): {path}"
    )


def _write_text(path: Path, text: str) -> None:
    """Write text as utf-8."""
    Path(path).write_text(text, encoding="utf-8")
