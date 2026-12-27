"""Unibets korta lagnamn räknas som samma lag i Att ladda upp (2026-12-27, Manchester United–Nottingham)."""
from datetime import datetime, timezone

import pytest

from felodds import kommande as K


@pytest.mark.parametrize("a,b", [("Nottingham", "Nottingham Forest"), ("Man Utd", "Manchester United"),
                                 ("Dep. La Coruña", "Deportivo La Coruña"), ("PSG", "Paris Saint Germain"),
                                 ("Racing Santander", "Real Racing Club de Santander"), ("QPR", "Queens Park Rangers")])
def test_samma_lag(a, b):
    assert K.samma_lag(a, b) and K.samma_lag(b, a)


@pytest.mark.parametrize("a,b", [("Manchester City", "Manchester United"), ("PSG", "Paris FC"),
                                 ("Sheffield United", "Sheffield Wednesday"), ("Real Madrid", "Real Sociedad")])
def test_olika_lag(a, b):
    assert not K.samma_lag(a, b) and not K.samma_lag(b, a)


def test_uppladdad_match_ar_inne():
    t = datetime(2026, 12, 27, 16, 30, tzinfo=timezone.utc)
    m = dict(home="Manchester United", away="Nottingham Forest", start="2026-12-27T16:30:00Z")
    assert K.ar_inne(m, [("Manchester United", "Nottingham", t, "2026-12-26")])
