"""Shared pytest fixtures for pii_shield tests."""

import pytest

from pii_shield.engine import Anonymizer


@pytest.fixture(scope="session")
def anon() -> Anonymizer:
    """Create ONE Anonymizer instance for the entire test session.

    Loading two spaCy models is expensive (~5s), so we share across tests.
    """
    return Anonymizer()
