"""Tests for deanonymize robustness against AI token mangling."""

from __future__ import annotations

from pii_shield.vault import Vault


def _build_vault_with_person() -> tuple[Vault, str]:
    """Create a vault with one PERSON entry and return (vault, token)."""
    vault = Vault()
    token = vault.token_for("PERSON", "Ahmet Yılmaz")
    return vault, token


class TestDeanonymizeMangledTokens:
    """Test that deanonymize handles AI-mangled tokens.

    All tests share the same Anonymizer via session fixture (anon).
    """

    def test_lowercased_type(self, anon):
        vault = Vault()
        token = vault.token_for("PERSON", "Ahmet Yılmaz")
        # e.g. [person_abcd] (type lowercased)
        _, hex_part = token.split("_")
        mangled = f"Hello [person_{hex_part}] world"
        result = anon.deanonymize(mangled, vault)
        assert "Ahmet Yılmaz" in result.text
        assert result.replaced >= 1

    def test_uppercased_hex(self, anon):
        vault = Vault()
        token = vault.token_for("PERSON", "Ahmet Yılmaz")
        type_part, hex_part = token.split("_")
        mangled = f"Hello [PERSON_{hex_part.upper()}] world"
        result = anon.deanonymize(mangled, vault)
        assert "Ahmet Yılmaz" in result.text
        assert result.replaced >= 1

    def test_no_brackets(self, anon):
        vault, token = _build_vault_with_person()
        mangled = f"Hello {token} world"
        result = anon.deanonymize(mangled, vault)
        assert "Ahmet Yılmaz" in result.text
        assert result.replaced >= 1

    def test_extra_spaces(self, anon):
        vault, token = _build_vault_with_person()
        mangled = f"Hello [ PERSON_{token.split('_')[1]} ] world"
        result = anon.deanonymize(mangled, vault)
        assert "Ahmet Yılmaz" in result.text
        assert result.replaced >= 1

    def test_hyphen_separator(self, anon):
        vault, token = _build_vault_with_person()
        type_part, hex_part = token.split("_")
        mangled = f"Hello [PERSON-{hex_part}] world"
        result = anon.deanonymize(mangled, vault)
        assert "Ahmet Yılmaz" in result.text
        assert result.replaced >= 1

    def test_multiple_mangled_same_token(self, anon):
        vault = Vault()
        token = vault.token_for("PERSON", "Ahmet Yılmaz")
        type_part, hex_part = token.split("_")
        # Three different manglings of the same token in one text
        mangled = (
            f"[person_{hex_part}] contacted [PERSON-{hex_part}] "
            f"and also {token} was mentioned."
        )
        result = anon.deanonymize(mangled, vault)
        assert result.text.count("Ahmet Yılmaz") == 3
        assert result.replaced == 3

    def test_no_partial_hex_match(self, anon):
        """Vault has PERSON_xxxx (4 hex); text has PERSON_abcdef (6 hex) → no match."""
        vault = Vault()
        vault.token_for("PERSON", "Ahmet")  # generates PERSON_xxxx (4 hex chars)
        text = "Contact [PERSON_abcdef] today"  # 6 hex chars, NOT in vault
        result = anon.deanonymize(text, vault)
        assert "Ahmet" not in result.text
        # The unknown 6-hex token should survive and be reported as unmatched
        assert "[PERSON_abcdef]" in result.text or any(
            "abcdef" in u for u in result.unmatched
        )


class TestUnmatchedReporting:
    """Test that unknown tokens are reported in unmatched list."""

    def test_unmatched_token_reported(self, anon):
        vault, _ = _build_vault_with_person()
        # FOO_abcd is not in vault
        text = "Mentioned [FOO_abcd] here"
        result = anon.deanonymize(text, vault)
        assert "[FOO_abcd]" in result.unmatched, (
            f"Expected '[FOO_abcd]' in unmatched but got {result.unmatched}"
        )

    def test_no_unmatched_when_all_restored(self, anon):
        vault, token = _build_vault_with_person()
        text = f"Hello [{token}] world"
        result = anon.deanonymize(text, vault)
        assert result.unmatched == []
