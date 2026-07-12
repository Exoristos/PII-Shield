"""Custom PII recognizers for Turkish data.

Provides recognizers for:
- TCKimlikRecognizer: Turkish National ID (TCKN) with MOD10 checksum
- IbanTrRecognizer: Turkish IBAN with ISO 7064 mod-97 validation
- TRPhoneRecognizer: Turkish phone numbers (mobile + landline)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from presidio_analyzer import PatternRecognizer, Pattern

if TYPE_CHECKING:
    from presidio_analyzer import AnalyzerEngine


class TCKimlikRecognizer(PatternRecognizer):
    """Recognizer for Turkish TC Kimlik Number (11-digit national ID).

    Validates MOD10 checksum:
    - d10 = (odd_sum * 7 - even_sum) % 10
    - d11 = sum(first 10 digits) % 10
    """

    PATTERN = Pattern(
        name="tckn_pattern",
        regex=r"\b[1-9]\d{10}\b",
        score=0.4,
    )

    CONTEXT = [
        "tc", "kimlik", "tckn", "identity", "tn", "kimlik no",
    ]

    def __init__(self, supported_language: str = "tr") -> None:
        super().__init__(
            supported_entity="TR_TCKN",
            patterns=[self.PATTERN],
            context=self.CONTEXT,
            supported_language=supported_language,
        )

    def validate_result(self, pattern_text: str) -> Optional[float]:
        """Validate TCKN using MOD10 checksum algorithm."""
        n = pattern_text.strip()
        if len(n) != 11 or n[0] == "0":
            return None

        try:
            digits = [int(c) for c in n]
        except ValueError:
            return None

        odd_sum = digits[0] + digits[2] + digits[4] + digits[6] + digits[8]
        even_sum = digits[1] + digits[3] + digits[5] + digits[7]
        d10 = (odd_sum * 7 - even_sum) % 10
        d11 = sum(digits[:10]) % 10

        if d10 == digits[9] and d11 == digits[10]:
            return 1.0
        return None


class IbanTrRecognizer(PatternRecognizer):
    """Recognizer for Turkish IBAN (TR + 24 digits).

    Validates ISO 7064 mod-97 check digits.
    """

    PATTERN = Pattern(
        name="iban_tr_pattern",
        regex=r"\b[Tt][Rr]\d{24}\b",
        score=0.5,
    )

    CONTEXT = [
        "iban", "banka", "hesap", "account",
    ]

    def __init__(self, supported_language: str = "tr") -> None:
        super().__init__(
            supported_entity="IBAN_TR",
            patterns=[self.PATTERN],
            context=self.CONTEXT,
            supported_language=supported_language,
        )

    def validate_result(self, pattern_text: str) -> Optional[float]:
        """Validate IBAN using ISO 7064 mod-97 algorithm."""
        s = pattern_text.upper().replace(" ", "")

        if len(s) != 26 or not s.startswith("TR"):
            return None

        # Rearrange: move first 4 chars to end
        rearranged = s[4:] + s[:4]

        # Convert each character to base-36 integer string
        digits_str = ""
        for c in rearranged:
            if c.isdigit():
                digits_str += c
            elif "A" <= c <= "Z":
                digits_str += str(ord(c) - ord("A") + 10)
            else:
                return None

        try:
            remainder = int(digits_str) % 97
        except ValueError:
            return None

        if remainder == 1:
            return 1.0
        return None


class TRPhoneRecognizer(PatternRecognizer):
    """Recognizer for Turkish phone numbers (mobile and landline).

    Validates that the last 10 digits form a valid TR number (first digit 2-5).
    """

    PATTERNS = [
        Pattern(
            name="tr_mobile",
            regex=r"(?:\+90[ -]?)?5\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}",
            score=0.4,
        ),
        Pattern(
            name="tr_landline",
            regex=r"(?:\+90[ -]?)?(?:2\d{2}|3\d{2}|4\d{2}|8\d{2})[ -]?\d{3}[ -]?\d{4}",
            score=0.4,
        ),
    ]

    CONTEXT = [
        "telefon", "phone", "tel", "mobile", "cep", "numara",
    ]

    def __init__(self, supported_language: str = "tr") -> None:
        super().__init__(
            supported_entity="TR_PHONE",
            patterns=list(self.PATTERNS),
            context=self.CONTEXT,
            supported_language=supported_language,
        )

    def validate_result(self, pattern_text: str) -> Optional[float]:
        """Validate TR phone number.

        Strips non-digits, then checks that the final 10-digit number
        starts with a digit in 2-5.
        """
        digits = "".join(c for c in pattern_text if c.isdigit())

        if len(digits) < 10:
            return None

        # Get the last 10 digits
        last_10 = digits[-10:]
        if last_10[0] not in "2345":
            return None

        return 0.9


def register_recognizers(
    analyzer: "AnalyzerEngine",
    languages: tuple[str, ...] = ("tr", "en"),
) -> None:
    """Add Turkish PII recognizers to the analyzer for each language.

    Creates an instance of each recognizer per language so that Presidio
    can use them in both language contexts.
    """
    for lang in languages:
        analyzer.registry.add_recognizer(TCKimlikRecognizer(supported_language=lang))
        analyzer.registry.add_recognizer(IbanTrRecognizer(supported_language=lang))
        analyzer.registry.add_recognizer(TRPhoneRecognizer(supported_language=lang))
