"""Provperioden och testperioden är dolda i Januariläget men finns kvar i koden och böckerna (användaren 2026-12-30)."""
import pandas as pd

from felodds import dashboard as D
from felodds import pappersbok


def _rader():
    return [D._historikrad("singel", f"Spel {p}", "A–B", 1.8, "vann", 80, "2026-12-31T18:00:00+00:00", period=p)
            for p in ("prov", "test", "jan")]


def test_historiken_visar_bara_januari(monkeypatch):
    monkeypatch.setattr(pappersbok, "AKTIV", "jan")
    h = D._historik_perioder(_rader())
    assert "Spel jan" in h and "Spel test" not in h and "Spel prov" not in h and "data-pv" not in h
    assert "Inga spel med Januarimodellen än" in D._historik_perioder(_rader()[:2])


def test_statistiken_har_inga_tidigare_perioder(monkeypatch, tmp_path):
    monkeypatch.setattr(pappersbok, "AKTIV", "jan")
    assert D._tidigare_perioder(tmp_path, "hockey") == ""
    sk = pd.DataFrame({"hamtad": ["2026-12-29T10:00:00+00:00", pappersbok.granser("jan")[0].isoformat()]})
    assert len(D._fran_perioden(sk)) == 1


def test_strombrytaren_visar_dem_igen(monkeypatch):
    monkeypatch.setattr(pappersbok, "AKTIV", "jan")
    monkeypatch.setattr(D, "VISA_TIDIGARE", True)
    h = D._historik_perioder(_rader())
    assert "Spel test" in h and "Spel prov" in h and "Spel jan" in h
