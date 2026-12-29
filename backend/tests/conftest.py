"""Fixtures partagées par toute la suite de tests."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def load_fixture() -> Callable[[str], bytes]:
    def load(name: str) -> bytes:
        return (FIXTURES_DIR / name).read_bytes()

    return load
