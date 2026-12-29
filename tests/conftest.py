"""Gemensamt för testerna.

apifootball gäller sedan 2026-12-14 bara Championship (felodds/apifootball_ligor.py). De äldre testerna prövar
funktionerna med andra ligor, så de körs med alla ligor påslagna; testerna för begränsningen sätter själva
APIFOOTBALL_LIGOR (tests/test_apifootball_ligor_2026_12_14.py).
"""
import os

# De äldre testerna prövar reglerna före Januarimodellen; dess tester slår på den själva (test_januari_2026_12_29.py).
os.environ["FELODDS_JANUARI_START"] = "2099-01-01T00:00:00+00:00"

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _apifootball_alla_ligor(monkeypatch):
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "alla")
