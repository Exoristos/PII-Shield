"""P0 smoke test #1: Presidio + custom Turkish recognizers (default EN engine)."""
from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern


class TCKimlikRecognizer(PatternRecognizer):
    """Turkish national id (11 digits) with MOD10 checksum validation."""

    def __init__(self):
        super().__init__(
            supported_entity="TR_TCKN",
            supported_language="en",  # regex is language-agnostic
            patterns=[Pattern("tckn", r"\b[1-9]\d{10}\b", 0.5)],
            context=["tc", "kimlik", "tckn", "identity", "tn"],
        )

    def validate_result(self, pattern_text):
        n = pattern_text.strip()
        if len(n) != 11 or n[0] == "0":
            return None
        odd = sum(int(n[i]) for i in range(0, 9, 2))
        even = sum(int(n[i]) for i in range(1, 9, 2))
        d10 = (odd * 7 - even) % 10
        d11 = sum(int(n[i]) for i in range(10)) % 10
        ok = d10 == int(n[9]) and d11 == int(n[10])
        return 1.0 if ok else None


def main():
    analyzer = AnalyzerEngine()  # uses en_core_web_lg (auto-fetched by Presidio)
    analyzer.registry.add_recognizer(TCKimlikRecognizer())

    # 10000000146 is a checksum-valid TCKN (computed manually)
    text = (
        "Musteri Ahmet Yilmaz icin TCKN 10000000146, "
        "telefon 05301234567, e-posta a@b.com adresine yazin."
    )
    res = analyzer.analyze(
        text=text, language="en",
        entities=["TR_TCKN", "EMAIL_ADDRESS", "PHONE_NUMBER"],
    )
    print("=== Smoke 1: regex recognizers ===")
    for r in sorted(res, key=lambda x: x.start):
        print(f"  {r.entity_type:20s} score={r.score:.2f}  {text[r.start:r.end]!r}")
    assert any(r.entity_type == "TR_TCKN" for r in res), "TCKN not detected"
    assert any(r.entity_type == "EMAIL_ADDRESS" for r in res), "email not detected"
    print("OK")


if __name__ == "__main__":
    main()
