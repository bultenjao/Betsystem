"""Gemensamt för testerna.

apifootball gäller sedan 2026-12-14 bara Championship (felodds/apifootball_ligor.py). De äldre testerna prövar
funktionerna med andra ligor, så de körs med alla ligor påslagna; testerna för begränsningen sätter själva
APIFOOTBALL_LIGOR (tests/test_apifootball_ligor_2026_12_14.py).
"""
import pytest


@pytest.fixture(autouse=True)
def _apifootball_alla_ligor(monkeypatch):
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "alla")
