"""Avgjort på Dagens spel töms när nya matchfiler laddas upp (användarens önskemål 2026-12-12; bara visning)."""
import json
from datetime import datetime, timezone

from felodds import dashboard as D


def _post(status, forst):
    return dict(status=status, forst=forst)


def test_avgjorda_fore_uppladdningen_visas_inte(tmp_path):
    (tmp_path / "inkorg_status.json").write_text(json.dumps(
        dict(datum="2026-12-12", tid="2026-12-12T13:04+00:00", fotbollsfiler=0, matchfiler=0,
             fotboll_tid="2026-12-12T13:04+00:00", hockey_tid="2026-12-11T09:00+00:00")))
    poster = [_post("vann", "2026-12-11T20:00:00+00:00"), _post("forlorade", "2026-12-12T14:30:00+00:00"),
              _post("oppen", "2026-12-11T20:00:00+00:00")]
    ut = D._efter_uppladdning(poster, tmp_path, "fotboll")
    assert [p["status"] for p in ut] == ["forlorade", "oppen"]
    assert len(D._efter_uppladdning(poster, tmp_path, "hockey")) == 3     # hockeyn laddades upp före båda matcherna


def test_utan_kand_uppladdning_visas_allt(tmp_path):
    poster = [_post("vann", "2026-12-11T20:00:00+00:00")]
    assert D._efter_uppladdning(poster, tmp_path, "fotboll") == poster


def test_inkorgen_sparar_tid_per_sport(tmp_path):
    from scripts import inkorg
    data = tmp_path / "data"
    data.mkdir()
    (data / "inkorg_status.json").write_text(json.dumps(dict(tid="x", hockey_tid="2026-12-11T18:00+00:00")))
    ink = tmp_path / "inkorg"
    ink.mkdir()
    (ink / "trasig.json").write_text("{")
    inkorg.behandla(ink, data, now=datetime(2026, 12, 12, 13, 4, tzinfo=timezone.utc))
    st = json.loads((data / "inkorg_status.json").read_text())
    assert st["hockey_tid"] == "2026-12-11T18:00+00:00" and "fotboll_tid" not in st
