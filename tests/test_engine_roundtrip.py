"""Integration tests: anonymize → deanonymize roundtrip."""

from __future__ import annotations

from pii_shield.vault import Vault


# Valid TCKN used in the test sentence
VALID_TCKN = "10000000146"


def test_roundtrip_restores_original_text(anon):
    """Anonymize then deanonymize: restored text must equal original."""
    vault = Vault()

    original = (
        f"Merhaba, ben Ahmet Yılmaz. TC kimlik numaram {VALID_TCKN}, "
        f"e-posta adresim ahmet.yilmaz@example.com, "
        f"telefon numaram 0530 123 45 67. "
        f"Ankara'da yaşıyorum."
    )

    result = anon.anonymize(original, vault)
    restored = anon.deanonymize(result.text, vault)

    assert restored.text == original, (
        f"Roundtrip mismatch.\nOriginal:  {original}\nRestored: {restored.text}"
    )
    assert restored.unmatched == [], (
        f"Unexpected unmatched tokens: {restored.unmatched}"
    )


def test_anonymized_text_contains_no_original_pii(anon):
    """Anonymized text must NOT contain original PII substrings."""
    vault = Vault()

    original = (
        f"Merhaba, ben Ahmet Yılmaz. TC kimlik numaram {VALID_TCKN}, "
        f"e-posta adresim ahmet.yilmaz@example.com, "
        f"telefon numaram 0530 123 45 67. "
        f"Ankara'da yaşıyorum."
    )

    result = anon.anonymize(original, vault)

    anonymized = result.text

    # None of the original PII values should appear in the result
    assert VALID_TCKN not in anonymized, "TCKN leaked to anonymized text"
    assert "ahmet.yilmaz@example.com" not in anonymized, "Email leaked to anonymized text"
    assert "0530" not in anonymized or "0530 123 45 67" not in anonymized, (
        "Phone number leaked to anonymized text"
    )

    # At least some replacements happened
    assert result.replaced > 0, "No PII was replaced"


def test_entities_counted(anon):
    """Verify entity breakdown is populated."""
    vault = Vault()

    original = (
        f"TC {VALID_TCKN} ve email ahmet@test.com "
        f"ile telefon 0532 111 22 33."
    )

    result = anon.anonymize(original, vault)

    assert result.entities, "No entities detected"
    assert sum(result.entities.values()) == result.replaced, "Count mismatch"


def test_pii_with_regex_special_chars(anon):
    """Values containing backslashes and regex group refs must survive roundtrip."""
    vault = Vault()
    original = r"Path: C:\Users\test\g<name> and $100 \1 end"
    result = anon.anonymize(original, vault)
    restored = anon.deanonymize(result.text, vault)
    assert restored.text == original


def test_adjacent_pii(anon):
    """Adjacent PII items (no space between) must roundtrip correctly."""
    vault = Vault()
    original = "TC 10000000146email:test@test.com"
    result = anon.anonymize(original, vault)
    restored = anon.deanonymize(result.text, vault)
    assert restored.text == original


def test_empty_text(anon):
    """Empty string must be handled gracefully."""
    vault = Vault()
    a = anon.anonymize("", vault)
    assert a.text == "" and a.replaced == 0
    d = anon.deanonymize("", vault)
    assert d.text == "" and d.unmatched == []


def test_same_value_different_types(anon):
    """Same value under different entity types gets distinct tokens."""
    vault = Vault()
    t1 = vault.token_for("PERSON", "John")
    t2 = vault.token_for("ORG", "John")
    assert t1 != t2
    assert vault.value_of(t1) == "John"
    assert vault.value_of(t2) == "John"


def test_resolve_overlaps_longest_wins():
    """Greedy overlap resolver must prefer longer spans."""
    import types

    from pii_shield.engine import Anonymizer

    spans = [
        types.SimpleNamespace(start=0, end=10, entity_type="PERSON", score=0.9),  # longer
        types.SimpleNamespace(start=0, end=4, entity_type="PERSON", score=0.5),   # shorter, overlaps
    ]
    kept = Anonymizer._resolve_overlaps(spans)
    assert len(kept) == 1
    assert kept[0].end == 10  # longest wins
