"""Domaren användes aldrig i molnet: paketet requests saknades där och felet syntes inte (2026-12-30)."""
import ast
import glob
import io
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from felodds import kalibrering as KAL

ROOT = Path(__file__).resolve().parents[1]
CSV = ("\ufeffDiv,Date,Time,HomeTeam,AwayTeam,Referee\nE0,30/12/2026,20:15,Ipswich,Chelsea,D England\n").encode("utf-8")


def test_bara_paket_som_finns_i_molnet_importeras():
    """Molnet installerar bara requirements.txt. Ett paket som saknas där får aldrig användas i koden."""
    namn = {"scikit-learn": "sklearn"}
    finns = {namn.get(m, m) for m in re.findall(r"^([A-Za-z0-9_.-]+)==", (ROOT / "requirements.txt").read_text(), re.M)}
    egna = {"felodds", "scripts", "tests"} | {Path(f).stem for f in glob.glob(str(ROOT / "scripts" / "*.py"))}
    fel = []
    for f in glob.glob(str(ROOT / "felodds" / "*.py")) + glob.glob(str(ROOT / "scripts" / "*.py")):
        for n in ast.walk(ast.parse(Path(f).read_text(encoding="utf-8"))):
            moduler = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                [n.module] if isinstance(n, ast.ImportFrom) and n.module and not n.level else []
            fel += [f"{Path(f).name}:{n.lineno} {m}" for m in moduler
                    if m.split(".")[0] not in finns | egna and m.split(".")[0] not in sys.stdlib_module_names]
    assert fel == []


def test_domarlistan_hamtas_och_ger_en_faktor(tmp_path):
    (tmp_path / "E0_2627.csv").write_text("Div,Date,HomeTeam,AwayTeam,HY,AY,HR,AR,Referee\n"
                                          + "E0,01/12/2026,A,B,4,4,0,0,D England\n" * 10
                                          + "E0,01/12/2026,A,B,1,1,0,0,B Annan\n" * 10, encoding="latin-1")
    sett = []

    def oppna(req, timeout=0):
        sett.append(req.full_url)
        return io.BytesIO(CSV)

    assert KAL.hamta_fixtures(tmp_path, datetime.now(timezone.utc), oppna) and sett == [KAL.FIXTURES]
    f, namn = KAL.Domare(tmp_path).faktor("E0", "Ipswich", "Chelsea")
    assert namn == "D England" and f > 1.1


@pytest.mark.parametrize("svar", [OSError("nere"), b"<html>"])
def test_fel_vid_hamtningen_syns(tmp_path, capsys, svar):
    def oppna(req, timeout=0):
        if isinstance(svar, Exception):
            raise svar
        return io.BytesIO(svar)

    assert KAL.hamta_fixtures(tmp_path, None, oppna) is False
    assert "Domarlistan kunde inte hämtas" in capsys.readouterr().out and not (tmp_path / KAL.FIXTURES_FIL).exists()
