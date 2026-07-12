"""Unit tests for custom PII recognizers (no model loading)."""

from __future__ import annotations

import pytest

from pii_shield.recognizers import (
    TCKimlikRecognizer,
    IbanTrRecognizer,
    TRPhoneRecognizer,
)


# ── TCKN valid test ────────────────────────────────────────────────

# Known valid TCKN: 10000000146
# Let's verify: digits = [1,0,0,0,0,0,0,0,1,4,6]
# odd_sum = 1+0+0+0+1 = 2
# even_sum = 0+0+0+0 = 0
# d10 = (2*7 - 0) % 10 = 14 % 10 = 4 ✓
# d11 = sum(1,0,0,0,0,0,0,0,1,4) % 10 = 6 % 10 = 6 ✓

VALID_TCKN = "10000000146"
INVALID_TCKN = "11111111111"  # wrong checksum


class TestTCKimlikRecognizer:
    def test_validate_valid_tckn(self):
        rec = TCKimlikRecognizer()
        score = rec.validate_result(VALID_TCKN)
        assert score == 1.0

    def test_validate_invalid_checksum(self):
        rec = TCKimlikRecognizer()
        score = rec.validate_result(INVALID_TCKN)
        assert score is None

    def test_validate_leading_zero_rejected(self):
        rec = TCKimlikRecognizer()
        score = rec.validate_result("01234567890")
        assert score is None

    def test_validate_wrong_length_rejected(self):
        rec = TCKimlikRecognizer()
        assert rec.validate_result("1234567890") is None
        assert rec.validate_result("123456789012") is None

    def test_validate_non_digit_rejected(self):
        rec = TCKimlikRecognizer()
        assert rec.validate_result("1000a000146") is None


# ── IBAN valid test ────────────────────────────────────────────────


def valid_test_iban() -> str:
    """Generate a valid TR IBAN via the check-digit algorithm.

    Uses BBAN "0006100519786457841326" (24 digits).
    """
    bban = "0006100519786457841326"
    n = int(bban + "2927" + "00")  # TR -> 29 27 (A=10, B=11, ... T=29, R=27)
    check = 98 - (n % 97)
    check_str = f"{check:02d}"
    return f"TR{check_str}{bban}"


class TestIbanTrRecognizer:
    def test_validate_valid_iban(self):
        rec = IbanTrRecognizer()
        iban = valid_test_iban()
        score = rec.validate_result(iban)
        assert score == 1.0

    def test_reject_invalid_iban(self):
        rec = IbanTrRecognizer()
        invalid = "TR00" + "0" * 22
        score = rec.validate_result(invalid)
        assert score is None

    def test_reject_wrong_length(self):
        rec = IbanTrRecognizer()
        assert rec.validate_result("TR1234567890123456789012345") is None  # 27 chars
        assert rec.validate_result("TR12345678901234567890123") is None   # 25 chars

    def test_reject_not_tr_prefix(self):
        rec = IbanTrRecognizer()
        assert rec.validate_result("GB12ABCD12345678901234") is None


# ── TR Phone valid test ────────────────────────────────────────────


class TestTRPhoneRecognizer:
    def test_validate_mobile_valid(self):
        rec = TRPhoneRecognizer()
        # 05301234567 -> last 10: 5301234567, starts with 5 ✓
        score = rec.validate_result("05301234567")
        assert score == 0.9

    def test_validate_landline_valid(self):
        rec = TRPhoneRecognizer()
        # +90 212 444 1234 -> digits: 902124441234, last 10: 2124441234, starts with 2 ✓
        score = rec.validate_result("+90 212 444 1234")
        assert score == 0.9

    def test_validate_with_formatting(self):
        rec = TRPhoneRecognizer()
        score = rec.validate_result("0530-123-45-67")
        assert score == 0.9

    def test_reject_invalid_prefix(self):
        rec = TRPhoneRecognizer()
        # Starts with 1 (invalid for Turkish numbers)
        score = rec.validate_result("01234567890")
        assert score is None

    def test_validate_country_code_variant(self):
        rec = TRPhoneRecognizer()
        score = rec.validate_result("+905301234567")
        assert score == 0.9
