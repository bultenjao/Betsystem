"""En enda notis när Januarimodellen är live (användaren 2026-12-29)."""
import json
from datetime import datetime, timezone

from felodds import januari as JAN
from felodds import notiser as N

AMNE = "felodds-test-abcdefghijklmnop"
KL8 = datetime(2026, 12, 30, 7, 12, tzinfo=timezone.utc)          # 08:12 svensk tid, före de vanliga notistiderna


class Svar:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, *a):
        return b"{}"


def test_en_notis_nar_modellen_ar_live(tmp_path, monkeypatch):
    skickat = []

    def oppna(req, timeout=None):
        skickat.append(req)
        return Svar()

    def trasig(req, timeout=None):
        raise OSError("nej")
    (tmp_path / N.FIL).write_text(json.dumps(dict(skickat=["a"])), encoding="utf-8")
    assert not N.januari_vantar(tmp_path) and not N.januari_live(tmp_path, KL8, AMNE, oppna)          # före starten
    monkeypatch.setattr(JAN, "PA", True)
    assert N.januari_vantar(tmp_path)
    assert not N.januari_live(tmp_path, KL8, AMNE, trasig) and N.januari_vantar(tmp_path)             # provas igen
    assert N.januari_live(tmp_path, KL8, AMNE, oppna) and len(skickat) == 1
    assert not N.januari_live(tmp_path, KL8, AMNE, oppna) and len(skickat) == 1
    # den vanliga bokföringen av notiser får inte glömma att den är skickad
    monkeypatch.setattr(N, "handelser", lambda *a: [dict(nyckel="b", titel="t", text="x")])
    N.kor(tmp_path, KL8.replace(hour=11), AMNE, oppna)
    st = json.loads((tmp_path / N.FIL).read_text(encoding="utf-8"))
    assert st["skickat"] == ["a", "b"] and st["januari_live"] and not N.januari_vantar(tmp_path)
