"""La Liga visade Ath Bilbao två gånger: football-datas "Ath Madrid" lästes som Bilbao (2027-01-02)."""
import pytest

from felodds import fotboll_luckor as FL
from felodds import fotbollsmodell as M
from felodds import kommande as K
from felodds import lagmarken as LM
from felodds import startelva_live as S
from felodds.lagsidor import liga_tabell


def test_atletico_ar_inte_bilbao():
    assert LM.info("Ath Madrid")["kod"] == "ATM" and LM.info("Ath Bilbao")["kod"] == "ATH"
    for f in (S._samma_lag, K.samma_lag):
        assert f("Ath Madrid", "Atl. Madrid") and f("Ath Bilbao", "Athletic Bilbao") and not f("Ath Madrid", "Ath Bilbao")


def test_bada_lagen_star_i_tabellen():
    rad = dict(Date="01/12/2026", FTHG="1", FTAG="0")
    ordning, lag, _ = liga_tabell([dict(rad, HomeTeam="Ath Bilbao", AwayTeam="Ath Madrid")])
    assert len(set(ordning)) == 2 and {x["namn"] for x in lag.values()} == {"Ath Bilbao", "Ath Madrid"}


@pytest.mark.parametrize("namn, fd", sorted({**M.ALIAS, **FL.ALIAS}.items()))
def test_varje_kand_stavning_ger_samma_marke_som_football_datas_namn(namn, fd):
    a, b = LM._nyckel(namn), LM._nyckel(fd)
    if "|" in a or "|" in b:
        assert a == b
