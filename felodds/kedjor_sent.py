"""Kvällens kedjor för sena matcher (2026-12-08; fel som rättats, användaren: "varför är inte Washingtons lineup uppe").

DailyFaceoffs sidor hämtades bara vid analysen, uppdateringen (senast cirka 19 svensk tid) och vid uppladdning. Lag som
spelar sent (västkusten, nedsläpp 02–04 svensk tid) får sina kedjor efter morgonträningen, ofta 19–23 svensk tid, så
fliken Line up stod på "Inte släppta än" hela kvällen (VAN–WSH 2026-12-08: kedjorna uppdaterade 19:25 och 23:21,
senaste hämtningen 18:59).

Varje molnkörning (alla lägen) hämtar nu på nytt kedjesidan för lag vars match börjar inom `FONSTER_H` timmar och vars
sparade kedjor inte gäller kvällens match (`dashboard_matcher._slappt`), högst en gång per `PAUS_MIN` minuter och lag
och högst `MAX_SIDOR` sidor per körning. Bara kedjorna (linjer, PP1 och tidpunkten) i den sparade matchrapporten byts;
sannolikheter, spel och rollregeln påverkas inte. Inga anrop när inget väntar.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import dailyfaceoff, dfo_hamta
from .livemodel import FULLNAME_TO_ABBR

FONSTER_H = 5          # matcher med nedsläpp inom så här många timmar
PAUS_MIN = 40          # samma lags sida hämtas högst så här ofta
MAX_SIDOR = 6          # varsamt: högst så här många sidor per körning


def _utc(x) -> pd.Timestamp | None:
    try:
        t = pd.Timestamp(x)
    except (TypeError, ValueError):
        return None
    if pd.isna(t):
        return None
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _slappt(t: dict, start) -> bool:
    from .dashboard_matcher import _slappt as s
    return s(t, start)


def behov(con, now: datetime) -> list[tuple[str, str, str, str]]:
    """(datum, event_id, sida, lag) för lag vars kedjor inte är släppta och vars match börjar inom FONSTER_H timmar."""
    nu = pd.Timestamp(now)
    ut = []
    for datum, eid, start, det in con.execute("SELECT datum, event_id, start, detaljer FROM match_analys"):
        st = _utc(start)
        if st is None or not (nu <= st <= nu + pd.Timedelta(hours=FONSTER_H)):
            continue
        try:
            d = json.loads(det)
        except (TypeError, ValueError):
            continue
        r = d.get("rapport") or {}
        for sida, namn in (("hemma", d.get("home")), ("borta", d.get("away"))):
            lag = FULLNAME_TO_ABBR.get(namn)
            if lag in dfo_hamta.SLUG and not _slappt(r.get(sida) or {}, start):
                ut.append((datum, eid, sida, lag))
    return ut


def uppdatera(lage: Path, now: datetime | None = None, oppna=None) -> int:
    """Hämtar kedjorna på nytt där de saknas för kvällens sena matcher. Returnerar antal matchsidor som fick nya kedjor."""
    now = now or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    db = data / "felodds.db"
    if not db.exists():
        return 0
    con = sqlite3.connect(db)
    try:
        try:
            lista = behov(con, now)
        except sqlite3.OperationalError:      # tabellen finns inte än
            return 0
        if not lista:
            return 0
        hamtade: dict[tuple[str, str], Path] = {}
        sidor = 0
        for datum, _eid, _sida, lag in lista:
            if (datum, lag) in hamtade or sidor >= MAX_SIDOR:
                continue
            kat = data / "dailyfaceoff" / datum
            tider = {}
            try:
                tider = json.loads((kat / "hamtad.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            namn = f"kedjor_{lag}.html"
            senast = _utc(tider.get(namn))
            if senast is not None and pd.Timestamp(now) - senast < pd.Timedelta(minutes=PAUS_MIN):
                continue
            url = f"{dfo_hamta.BAS}/teams/{dfo_hamta.SLUG[lag]}/line-combinations"
            kw = {} if oppna is None else {"oppna": oppna}
            filer = dfo_hamta.hamta_urls([(namn, url)], kat, paus=0, **kw)
            sidor += 1
            if not filer:
                continue
            tider[namn] = now.isoformat(timespec="seconds")
            (kat / "hamtad.json").write_text(json.dumps(tider), encoding="utf-8")
            hamtade[(datum, lag)] = filer[0]
        andrade = 0
        for datum, eid, sida, lag in lista:
            fil = hamtade.get((datum, lag))
            if fil is None:
                continue
            u = dailyfaceoff.read_files([fil])
            info = u.lag.get(lag)
            if not info:
                continue
            rad = con.execute("SELECT start, detaljer FROM match_analys WHERE datum = ? AND event_id = ?",
                              (datum, eid)).fetchone()
            if not rad:
                continue
            d = json.loads(rad[1])
            r = d.setdefault("rapport", {}) or {}
            d["rapport"] = r
            t = r.setdefault(sida, {"lag": lag})
            ny_tid = info.get("uppdaterad", "")
            if not info.get("linjer") or ny_tid == t.get("linjer_uppdaterad"):
                continue
            t["linjer"] = info.get("linjer") or {}
            t["linjer_uppdaterad"] = ny_tid
            t["uppstallning_kalla"] = info.get("kalla", "")
            t["pp1"] = [n for n, p in u.spelare(lag).items() if p.get("pp") == "pp1"]
            con.execute("UPDATE match_analys SET detaljer = ? WHERE datum = ? AND event_id = ?",
                        (json.dumps(d, ensure_ascii=False, default=float), datum, eid))
            andrade += 1
            if _slappt(t, rad[0]):
                print(f"DailyFaceoff: kvällens kedjor för {lag} är inne.")
        con.commit()
        return andrade
    finally:
        con.close()
