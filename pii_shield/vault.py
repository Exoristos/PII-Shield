"""In-memory bidirectional PII vault.

Ephemeral storage mapping PII values ↔ anonymized tokens.
No persistence. Case-insensitive lookups via canonical tokens.
"""

from __future__ import annotations

from typing import Optional

from pii_shield.tokens import make_token, normalize_token


class Vault:
    """In-memory bidirectional mapping between PII values and tokens."""

    def __init__(self) -> None:
        self._by_value: dict[tuple[str, str], str] = {}  # (entity_type, value) -> token
        self._by_token: dict[str, str] = {}               # token -> value

    def token_for(self, entity_type: str, value: str) -> str:
        """Return a token for the given entity_type + value pair.

        Reuses existing tokens if the pair was already seen; otherwise
        generates a new unique token via make_token.
        """
        canonical_type = entity_type.upper()
        key = (canonical_type, value)

        if key in self._by_value:
            return self._by_value[key]

        # Generate a unique token
        while True:
            token = normalize_token(make_token(canonical_type))
            if token is None:
                # This shouldn't happen, but regenerate in case
                continue
            if token not in self._by_token:
                break

        self._by_value[key] = token
        self._by_token[token] = value
        return token

    def value_of(self, token: str) -> str | None:
        """Look up the PII value for a token.

        Token is normalized before lookup, so case and minor mangling is tolerated.
        Returns None if token is not found.
        """
        normalized = normalize_token(token)
        if normalized is None:
            return None
        return self._by_token.get(normalized)

    def items(self):
        """Return an iterable of (token, value) pairs (live view of the vault)."""
        return self._by_token.items()

    def clear(self) -> None:
        """Clear all stored data (best-effort memory scrub)."""
        # Overwrite values with None to help GC before clearing
        for k in self._by_value:
            self._by_value[k] = None  # type: ignore[assignment]
        for k in self._by_token:
            self._by_token[k] = None  # type: ignore[assignment]
        self._by_value.clear()
        self._by_token.clear()

    def __len__(self) -> int:
        return len(self._by_token)

    def __repr__(self) -> str:
        return f"<Vault len={len(self)}>"
