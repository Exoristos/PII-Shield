"""pii-shield: Local reversible PII anonymizer.

Anonymize and deanonymize text using Presidio-powered PII detection with
in-memory token vaulting.
"""

from pii_shield.engine import Anonymizer
from pii_shield.vault import Vault

__all__ = ["Anonymizer", "Vault"]
