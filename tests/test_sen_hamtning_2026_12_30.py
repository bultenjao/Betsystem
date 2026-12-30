"""Gul rad när Unibet-hämtningen är sen (2026-12-30; bara visning)."""
import json

from felodds import dashboard as D


def _logg(tmp_path, omg):
    (tmp_path / "unibet_hamtning.json").write_text(json.dumps(dict(omgangar=omg)), encoding="utf-8")


def test_raden_bar_sportens_senaste_lyckade_hamtning(tmp_path):
    assert D._sen_hamtning(tmp_path, "nhl") == ""                      # ingen hämtning än: ingen rad
    _logg(tmp_path, [dict(tid="2026-12-29T18:10:00+00:00", status="ok", sporter={"nhl": "x"}),
                     dict(tid="2026-12-29T19:10:00+00:00", status="ok", sporter={"fotboll": "x"}),
                     dict(tid="2026-12-29T20:10:00+00:00", status="fel", sporter={"nhl": "x"})])
    h, f = D._sen_hamtning(tmp_path, "nhl"), D._sen_hamtning(tmp_path, "fotboll")
    assert "18:10" in h and "data-tider='10,12,19,21' hidden" in h
    assert "19:10" in f and "data-tider='9,12,17,19' hidden" in f


def test_raden_star_i_ratt_sports_statusrad():
    rad = D._toppstatus("a", "b", [], "", dict(hockey="<i>H</i>", fotboll="<i>F</i>"))
    assert rad.index("<i>H</i>") < rad.index("data-sport='fotboll'") < rad.index("<i>F</i>")
