"""Token format and matching utilities.

Token format: TYPE_hex (e.g. PERSON_7f3a, TR_TCKN_2b1c, IBAN_TR_9d4e)
Represented in text wrapped in brackets: [PERSON_7f3a]
"""

from __future__ import annotations

import re
import secrets
from typing import Optional


def make_token(entity_type: str) -> str:
    """Generate a token for the given entity type.

    Uppercases the type, replaces any non-[A-Z0-9] char with '_',
    strips leading/trailing underscores, then appends _ + 4 lowercase hex chars.
    """
    canonical = "".join(c if c.isalnum() else "_" for c in entity_type.upper())
    canonical = canonical.strip("_")
    hex_part = secrets.token_hex(2)  # 4 lowercase hex chars
    return f"{canonical}_{hex_part}"


def normalize_token(raw: str) -> str | None:
    """Normalize a potentially mangled token string to canonical TYPE_hex form.

    Splits on the LAST '_', uppercases the type part, lowercases the hex part.
    Returns None if the hex part isn't 4 hex chars or the type part is empty.
    """
    raw = raw.strip()
    # Find the last '_' separator
    idx = raw.rfind("_")
    if idx == -1 or idx == 0 or idx == len(raw) - 1:
        return None
    type_part = raw[:idx]
    hex_part = raw[idx + 1 :]

    # Validate hex part: exactly 4 hex chars
    if len(hex_part) != 4 or not all(c in "0123456789abcdefABCDEF" for c in hex_part):
        return None

    # Canonicalize type part: uppercase, replace non-alnum with _
    type_canon = "".join(c if c.isalnum() else "_" for c in type_part.upper())
    type_canon = type_canon.strip("_")
    if not type_canon:
        return None

    return f"{type_canon}_{hex_part.lower()}"


def tolerant_pattern(token: str) -> re.Pattern:
    """Build a case-insensitive regex matching this token while tolerating AI mangling.

    Tolerates: optional '[' and ']', optional whitespace around parts,
    separator '_' or '-', and case variations on type and hex parts.
    """
    try:
        type_part, hex_part = token.rsplit("_", 1)
    except ValueError:
        raise ValueError(f"Invalid token format: {token}")

    # Escape characters for regex
    def _escape_chars(s: str) -> str:
        return "".join(f"[{c.upper()}{c.lower()}]" if c.isalpha() else re.escape(c) for c in s)

    type_escaped = _escape_chars(type_part)
    hex_escaped = _escape_chars(hex_part)

    pattern = (
        r"\[?\s*"                            # optional '[', optional whitespace
        + r"(?<![A-Za-z0-9_])"               # left boundary: not preceded by alnum/_
        + type_escaped + r"\s*"              # type chars with case tolerance
        + r"[_\-]\s*"                        # separator '_' or '-', optional whitespace
        + hex_escaped + r"(?![0-9a-fA-F])\s*"  # hex chars, then right boundary (no more hex)
        + r"\]?"                             # optional ']'
    )

    return re.compile(pattern, re.IGNORECASE)


def find_bracketed_tokens(text: str) -> list[str]:
    """Find all substrings shaped like bracketed tokens.

    Matches: [ TYPE_HEX ] with tolerance for whitespace and case variations.
    Returns the matched substrings as they appear in the text.
    """
    pattern = re.compile(
        r"\[\s*[A-Za-z][A-Za-z0-9_]*\s*[_\-]\s*[0-9A-Fa-f]{4}\s*\]"
    )
    return pattern.findall(text)
