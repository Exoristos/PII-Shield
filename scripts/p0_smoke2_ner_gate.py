"""P0 smoke test #2: GO/NO-GO gate - Turkish spaCy NER via Presidio."""
from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern
from presidio_analyzer.nlp_engine import NlpEngineProvider


class TCKimlikRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="TR_TCKN",
            supported_language="tr",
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
    # First: inspect the raw labels the TR model produces (the gate question)
    import spacy
    nlp = spacy.load("tr_core_news_lg")
    sample = "Ahmet Yilmaz Istanbul'da yasiyor ve Is Bankasi'nda calisiyor."
    doc = nlp(sample)
    print("=== TR model raw entity labels ===")
    for ent in doc.ents:
        print(f"  {ent.label_:12s} {ent.text!r}")
    label_set = sorted({ent.label_ for ent in doc.ents})
    print(f"  label set: {label_set}")

    # Now: Presidio with TR NLP engine
    config = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "tr", "model_name": "tr_core_news_lg"}],
    }
    nlp_engine = NlpEngineProvider(nlp_configuration=config).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["tr"])
    analyzer.registry.add_recognizer(TCKimlikRecognizer())

    text = (
        "Ahmet Yilmaz adli musteri icin TCKN 10000000146, "
        "telefon 05301234567, e-posta a@b.com. "
        "Istanbul'da yasiyor ve Is Bankasi ile calisiyor."
    )
    res = analyzer.analyze(text=text, language="tr")
    print("=== Presidio analyze (language=tr) ===")
    for r in sorted(res, key=lambda x: x.start):
        print(f"  {r.entity_type:20s} score={r.score:.2f}  {text[r.start:r.end]!r}")

    found_types = {r.entity_type for r in res}
    gate_ok = "TR_TCKN" in found_types and "EMAIL_ADDRESS" in found_types
    ner_ok = any(t in found_types for t in ("PERSON", "ORGANIZATION", "LOCATION"))
    print(f"\nGATE regex+ner: {'PASS' if (gate_ok and ner_ok) else 'FAIL'}")
    print(f"  regex ok (TCKN+email): {gate_ok}")
    print(f"  NER ok (PERSON/ORG/LOC): {ner_ok}  -> {sorted(found_types)}")


if __name__ == "__main__":
    main()
