"""Core anonymization / deanonymization engine.

Orchestrates Presidio analysis with a Vault to replace PII with tokens
and restore them later.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider

from pii_shield.recognizers import register_recognizers
from pii_shield.tokens import find_bracketed_tokens, tolerant_pattern
from pii_shield.vault import Vault


@dataclass
class AnonymizeResult:
    """Result of an anonymize operation."""

    text: str
    replaced: int                      # number of PII spans replaced
    entities: dict[str, int] = field(default_factory=dict)  # entity_type -> count


@dataclass
class DeanonymizeResult:
    """Result of a deanonymize operation."""

    text: str
    replaced: int
    unmatched: list[str] = field(default_factory=list)  # bracketed tokens still present


class Anonymizer:
    """PII anonymizer with reversible token-based replacement.

    Uses Presidio for detection and an in-memory Vault for token mapping.
    """

    def __init__(self, default_language: str = "tr") -> None:
        self.default_language = default_language

        config = {
            "nlp_engine_name": "spacy",
            "models": [
                {"lang_code": "tr", "model_name": "tr_core_news_lg"},
                {"lang_code": "en", "model_name": "en_core_web_sm"},
            ],
        }
        self.nlp_engine = NlpEngineProvider(nlp_configuration=config).create_engine()
        self.analyzer = AnalyzerEngine(
            nlp_engine=self.nlp_engine,
            supported_languages=["tr", "en"],
        )
        register_recognizers(self.analyzer)

    def anonymize(
        self,
        text: str,
        vault: Vault,
        language: str | None = None,
    ) -> AnonymizeResult:
        """Detect PII in text and replace with bracketed tokens.

        Args:
            text: Input text to anonymize.
            vault: Vault instance for token-to-value mapping.
            language: Language code for analysis (defaults to self.default_language).

        Returns:
            AnonymizeResult with replaced text, count of replacements, and entity breakdown.
        """
        lang = language or self.default_language
        results = self.analyzer.analyze(
            text=text,
            language=lang,
            return_decision_process=False,
        )

        spans = self._resolve_overlaps(results)
        out: list[str] = []
        pos = 0
        counts: dict[str, int] = {}

        for sp in sorted(spans, key=lambda r: (r.start, -(r.end - r.start))):
            if sp.start < pos:
                continue
            out.append(text[pos : sp.start])
            value = text[sp.start : sp.end]
            token = vault.token_for(sp.entity_type, value)
            out.append(f"[{token}]")
            counts[sp.entity_type] = counts.get(sp.entity_type, 0) + 1
            pos = sp.end

        out.append(text[pos:])
        return AnonymizeResult(
            text="".join(out),
            replaced=sum(counts.values()),
            entities=counts,
        )

    def deanonymize(self, text: str, vault: Vault) -> DeanonymizeResult:
        """Restore PII values from tokens in the text.

        Uses tolerant patterns to handle AI-mangled tokens (case changes,
        missing brackets, underscores vs hyphens).

        Args:
            text: Text containing bracketed tokens to restore.
            vault: Vault instance with token-to-value mappings.

        Returns:
            DeanonymizeResult with restored text, count of replacements,
            and list of unmatched bracketed tokens.
        """
        restored = text
        n = 0

        for token, value in vault.items():
            pat = tolerant_pattern(token)
            # Use function replacement to avoid issues with backslashes \g<ref> in values
            restored, k = pat.subn(lambda m, v=value: v, restored)
            n += k

        unmatched = find_bracketed_tokens(restored)
        return DeanonymizeResult(
            text=restored,
            replaced=n,
            unmatched=unmatched,
        )

    @staticmethod
    def _resolve_overlaps(results: list) -> list:
        """Resolve overlapping PII spans using greedy longest-first strategy.

        Sorts by (start asc, length desc), keeps spans if they don't overlap
        with the previous kept span.

        Args:
            results: List of RecognizerResult spans.
        """
        if not results:
            return []

        # Sort: earlier start first, longer match first for ties
        cand = sorted(results, key=lambda r: (r.start, -(r.end - r.start)))

        kept: list = []
        cur_end = -1

        for r in cand:
            if r.start >= cur_end:
                kept.append(r)
                cur_end = r.end

        return kept
