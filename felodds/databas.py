"""Lokal databas (SQLite, data/felodds.db): hämtningar, odds och dagens spel.

Filen ligger bara på din dator och versionshanteras inte.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS hamtningar (
    id INTEGER PRIMARY KEY, hamtad TEXT NOT NULL, syfte TEXT, kvar INTEGER, anvant INTEGER, kostnad INTEGER, fil TEXT);
CREATE TABLE IF NOT EXISTS odds (
    hamtning_id INTEGER REFERENCES hamtningar(id), event_id TEXT, start TEXT, home TEXT, away TEXT, bookmaker TEXT,
    market TEXT, outcome TEXT, point REAL, price REAL, last_update TEXT);
CREATE INDEX IF NOT EXISTS odds_event ON odds(event_id, market, outcome, point);
CREATE TABLE IF NOT EXISTS dagens_spel (
    id INTEGER PRIMARY KEY, datum TEXT NOT NULL, nr INTEGER, typ TEXT, odds REAL, p REAL, ev REAL, ev_lag REAL,
    insats REAL, ben TEXT, spelbok_index INTEGER, skapad TEXT);
CREATE TABLE IF NOT EXISTS ben_clv (
    spel_id INTEGER REFERENCES dagens_spel(id), ben_nr INTEGER, p_stangning REAL, clv REAL, hamtning_id INTEGER,
    PRIMARY KEY (spel_id, ben_nr));
CREATE TABLE IF NOT EXISTS dagens_analys (
    datum TEXT PRIMARY KEY, hamtning_id INTEGER, jamforda INTEGER, godkanda_ben INTEGER, spel INTEGER, notering TEXT);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def save_fetch(con, hamtad: str, syfte: str, kvot: dict, fil: str, rows: pd.DataFrame) -> int:
    cur = con.execute("INSERT INTO hamtningar (hamtad, syfte, kvar, anvant, kostnad, fil) VALUES (?,?,?,?,?,?)",
                      (hamtad, syfte, kvot.get("kvar"), kvot.get("anvant"), kvot.get("kostnad"), fil))
    hid = cur.lastrowid
    if not rows.empty:
        r = rows.drop(columns=["hamtad"], errors="ignore").assign(hamtning_id=hid)
        r = r[["hamtning_id", "event_id", "start", "home", "away", "bookmaker", "market", "outcome", "point", "price",
               "last_update"]]
        con.executemany("INSERT INTO odds VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        [tuple(None if pd.isna(v) else v for v in t) for t in r.itertuples(index=False)])
    con.commit()
    return hid


def odds_for_fetch(con, hamtning_id: int) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM odds WHERE hamtning_id = ?", con, params=(hamtning_id,))


def senaste_kvot(con) -> int | None:
    r = con.execute("SELECT kvar FROM hamtningar WHERE kvar IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return None if r is None else r[0]


def spel_for_datum(con, datum: str) -> list[dict]:
    cur = con.execute("SELECT id, nr, typ, odds, p, ev, ev_lag, insats, ben, spelbok_index FROM dagens_spel "
                      "WHERE datum = ? ORDER BY nr", (datum,))
    return [dict(id=r[0], nr=r[1], typ=r[2], odds=r[3], p=r[4], ev=r[5], ev_lag=r[6], insats=r[7],
                 ben=json.loads(r[8]), spelbok_index=r[9]) for r in cur.fetchall()]


def alla_spel(con) -> list[dict]:
    cur = con.execute("SELECT id, datum, nr, typ, odds, p, ev, ev_lag, insats, ben, spelbok_index FROM dagens_spel "
                      "ORDER BY datum, nr")
    return [dict(id=r[0], datum=r[1], nr=r[2], typ=r[3], odds=r[4], p=r[5], ev=r[6], ev_lag=r[7], insats=r[8],
                 ben=json.loads(r[9]), spelbok_index=r[10]) for r in cur.fetchall()]


def spara_spel(con, datum: str, spel: list[dict], skapad: str) -> list[int]:
    ids = []
    forsta = con.execute("SELECT COALESCE(MAX(nr), 0) FROM dagens_spel WHERE datum = ?", (datum,)).fetchone()[0] + 1
    # Ett id får aldrig återanvändas (sidans papperskassa pekar på id): räknaren överlever borttagna spel.
    con.execute("CREATE TABLE IF NOT EXISTS raknare (namn TEXT PRIMARY KEY, varde INTEGER)")
    r = con.execute("SELECT varde FROM raknare WHERE namn = 'dagens_spel'").fetchone()
    nasta = max(r[0] if r else 0, con.execute("SELECT COALESCE(MAX(id), 0) FROM dagens_spel").fetchone()[0]) + 1
    for i, s in enumerate(spel, forsta):
        con.execute("INSERT INTO dagens_spel (id, datum, nr, typ, odds, p, ev, ev_lag, insats, ben, spelbok_index, "
                    "skapad) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (nasta, datum, i, s["typ"], s["odds"], s["p"], s["ev"], s["ev_lag"], s.get("insats"),
                     json.dumps(s["ben"], ensure_ascii=False, default=float), s.get("spelbok_index"), skapad))
        ids.append(nasta)
        nasta += 1
    con.execute("INSERT OR REPLACE INTO raknare VALUES ('dagens_spel', ?)", (nasta - 1,))
    con.commit()
    return ids


def spara_analys(con, datum: str, hamtning_id: int, jamforda: int, godkanda: int, spel: int, notering: str = ""):
    con.execute("INSERT OR REPLACE INTO dagens_analys VALUES (?,?,?,?,?,?)",
                (datum, hamtning_id, jamforda, godkanda, spel, notering))
    con.commit()


def spara_clv(con, spel_id: int, ben_nr: int, p_stangning: float, clv: float, hamtning_id: int):
    con.execute("INSERT OR REPLACE INTO ben_clv VALUES (?,?,?,?,?)", (spel_id, ben_nr, p_stangning, clv, hamtning_id))
    con.commit()


def alla_clv(con) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM ben_clv", con)


# ------------------------------------------------------------------ analysens detaljer (för dashboarden)
SCHEMA_DETALJER = """
CREATE TABLE IF NOT EXISTS match_analys (
    datum TEXT, event_id TEXT, home TEXT, away TEXT, start TEXT, detaljer TEXT, PRIMARY KEY (datum, event_id));
CREATE TABLE IF NOT EXISTS jamforelser (
    datum TEXT, event_id TEXT, market TEXT, outcome TEXT, point REAL, val TEXT, bolag TEXT, odds REAL, p_fair REAL,
    pinnacle_odds REAL, ev REAL, p_varde REAL, bh_ok INTEGER, p_modell REAL, godkand INTEGER, skal TEXT,
    alla_bolag TEXT, start TEXT, match TEXT);
CREATE TABLE IF NOT EXISTS skanningar (
    hamtad TEXT, syfte TEXT, event_id TEXT, match TEXT, start TEXT, market TEXT, outcome TEXT, val TEXT, bolag TEXT,
    odds REAL, p_fair REAL, ev REAL, godkand INTEGER, harledd INTEGER, n_ref INTEGER);
CREATE INDEX IF NOT EXISTS skanningar_tid ON skanningar(hamtad);
CREATE TABLE IF NOT EXISTS ben_clv_alla (
    datum TEXT, event_id TEXT, market TEXT, outcome TEXT, point REAL, odds REAL, p_stangning REAL, clv REAL,
    PRIMARY KEY (datum, event_id, market, outcome, point));
"""


def _rensa_clv_dubbletter(con):
    """Äldre versioner kunde spara flera rader per ben i ben_clv_alla; behåll den senaste."""
    con.execute("DELETE FROM ben_clv_alla WHERE rowid NOT IN (SELECT MAX(rowid) FROM ben_clv_alla "
                "GROUP BY datum, event_id, market, outcome, COALESCE(point, -999))")
    con.commit()


def _detaljer(con):
    con.executescript(SCHEMA_DETALJER)
    finns = {r[1] for r in con.execute("PRAGMA table_info(skanningar)")}
    if "mojlig" not in finns:   # nivån möjliga fynd (avsnitt 25)
        con.execute("ALTER TABLE skanningar ADD COLUMN mojlig INTEGER")
        con.execute("UPDATE skanningar SET mojlig = godkand")
        con.commit()
    if "stoppad" not in finns:   # stoppade av modellen och modellens sannolikhet (avsnitt 29)
        con.execute("ALTER TABLE skanningar ADD COLUMN stoppad INTEGER")
        con.execute("ALTER TABLE skanningar ADD COLUMN p_modell REAL")
        con.commit()


def spara_match_analys(con, datum: str, matcher: list[dict]):
    _detaljer(con)
    con.execute("DELETE FROM match_analys WHERE datum = ?", (datum,))
    con.executemany("INSERT INTO match_analys VALUES (?,?,?,?,?,?)",
                    [(datum, m["event_id"], m["home"], m["away"], m["start"],
                      json.dumps(m, ensure_ascii=False, default=float)) for m in matcher])
    con.commit()


def spara_jamforelser(con, datum: str, comp: pd.DataFrame, alla_bolag: dict):
    _detaljer(con)
    con.execute("DELETE FROM jamforelser WHERE datum = ?", (datum,))
    rows = []
    for r in comp.itertuples():
        pt = None if pd.isna(r.point) else float(r.point)
        rows.append((datum, r.event_id, r.market, r.outcome, pt, r.val, r.bookmaker, float(r.price), float(r.p_fair),
                     float(r.pinnacle_odds), float(r.ev), float(r.p_varde), int(bool(r.bh_ok)),
                     None if pd.isna(r.p_modell) else float(r.p_modell), int(bool(r.godkand)), r.skal,
                     json.dumps(alla_bolag.get((r.event_id, r.market, r.outcome, pt), {})), r.start, r.match))
    con.executemany("INSERT INTO jamforelser VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()


STARTADE_H = 9   # startade matcher från en tidigare analys står kvar så länge (som Kvällens matcher)


def _startade(con, datum: str, nu=None) -> list[tuple[str, str]]:
    """(datum, event_id) för matcher som startat de senaste STARTADE_H timmarna men saknas i dagens analys.

    En analys efter nedsläpp får inte matchen från The Odds API (den listar bara matcher som inte börjat), så
    Boston–New Jersey 2026-12-19 försvann ur matchrapporterna när uppdateringen 18:23 kördes (fel som rättats).
    """
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    nu = nu.tz_localize("UTC") if nu.tzinfo is None else nu.tz_convert("UTC")
    har = {r[0] for r in con.execute("SELECT event_id FROM match_analys WHERE datum = ?", (datum,))}
    lag = {(r[0], r[1]) for r in con.execute("SELECT home, away FROM match_analys WHERE datum = ?", (datum,))}
    ut, sedda = [], set()
    for d, eid, h, a, st in con.execute("SELECT datum, event_id, home, away, start FROM match_analys WHERE datum < ? "
                                        "ORDER BY datum DESC", (datum,)):
        try:
            t = pd.Timestamp(st)
            t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        except (ValueError, TypeError):
            continue
        if eid in har or (h, a) in lag or eid in sedda or not (nu - pd.Timedelta(hours=STARTADE_H) <= t <= nu):
            continue
        sedda.add(eid)
        ut.append((d, eid))
    return ut


def match_analys_for(con, datum: str, nu=None) -> list[dict]:
    _detaljer(con)
    ut = [json.loads(r[0]) for r in con.execute("SELECT detaljer FROM match_analys WHERE datum = ? ORDER BY start",
                                                (datum,))]
    for d, eid in _startade(con, datum, nu):
        r = con.execute("SELECT detaljer FROM match_analys WHERE datum = ? AND event_id = ?", (d, eid)).fetchone()
        if r:
            ut.append(json.loads(r[0]))
    return sorted(ut, key=lambda m: str(m.get("start", "")))


def jamforelser_for(con, datum: str, nu=None) -> pd.DataFrame:
    _detaljer(con)
    df = pd.read_sql_query("SELECT * FROM jamforelser WHERE datum = ?", con, params=(datum,))
    extra = [pd.read_sql_query("SELECT * FROM jamforelser WHERE datum = ? AND event_id = ?", con, params=(d, eid))
             for d, eid in _startade(con, datum, nu)]
    extra = [x for x in extra if not x.empty]
    return pd.concat([df, *extra], ignore_index=True) if extra else df


def godkanda_ben(con, fran_datum: str) -> pd.DataFrame:
    _detaljer(con)
    return pd.read_sql_query("SELECT * FROM jamforelser WHERE godkand = 1 AND datum >= ?", con, params=(fran_datum,))


def spara_clv_alla(con, datum, event_id, market, outcome, point, odds, p, clv):
    _detaljer(con)
    # point är NULL för 1X2/vinnare, och NULL räknas inte som lika i en primärnyckel: ta bort först
    con.execute("DELETE FROM ben_clv_alla WHERE datum = ? AND event_id = ? AND market = ? AND outcome = ? "
                "AND point IS ?", (datum, event_id, market, outcome, point))
    con.execute("INSERT INTO ben_clv_alla VALUES (?,?,?,?,?,?,?,?)",
                (datum, event_id, market, outcome, point, odds, p, clv))
    con.commit()


def alla_clv_alla(con) -> pd.DataFrame:
    _detaljer(con)
    _rensa_clv_dubbletter(con)
    return pd.read_sql_query("SELECT * FROM ben_clv_alla", con)


def ta_bort_spel(con, datum: str, nu: str | None = None) -> list[dict]:
    """Tar bort dagens spel vid ny analys och returnerar de borttagna.

    nu (ISO-tid): spel där någon match redan har startat behålls; de får inte ersättas i efterhand.
    """
    bort = []
    for s in spel_for_datum(con, datum):
        if nu is not None and any(pd.Timestamp(b["start"]) <= pd.Timestamp(nu) for b in s["ben"]):
            continue
        bort.append(s)
    for s in bort:
        con.execute("DELETE FROM ben_clv WHERE spel_id = ?", (s["id"],))
        con.execute("DELETE FROM dagens_spel WHERE id = ?", (s["id"],))
    con.commit()
    return bort


def spara_skanning(con, hamtad: str, syfte: str, comp: pd.DataFrame):
    """Alla jämförelser från en hämtning (analys, uppdatering eller skanning), för mätning under dygnet."""
    _detaljer(con)
    if comp is None or comp.empty:
        return
    har_mojlig = "mojlig" in comp.columns
    har_stoppad, har_pm = "stoppad" in comp.columns, "p_modell" in comp.columns
    con.executemany("INSERT INTO skanningar (hamtad, syfte, event_id, match, start, market, outcome, val, bolag, odds, "
                    "p_fair, ev, godkand, harledd, n_ref, mojlig, stoppad, p_modell) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(hamtad, syfte, r.event_id, r.match, r.start, r.market, r.outcome, r.val, r.bookmaker,
                      float(r.price), float(r.p_fair), float(r.ev), int(bool(r.godkand)), int(bool(r.harledd)),
                      int(r.n_ref) if not pd.isna(r.n_ref) else 1,
                      int(bool(r.mojlig)) if har_mojlig else int(bool(r.godkand)),
                      int(bool(r.stoppad)) if har_stoppad else 0,
                      float(r.p_modell) if har_pm and not pd.isna(r.p_modell) else None) for r in comp.itertuples()])
    con.commit()
    from . import pappersbok   # fyndboken (avsnitt 30): nya utfall läggs in, öppna rader får senaste rättvisa pris
    pappersbok.uppdatera_slutpris(con, comp, hamtad)
    pappersbok.registrera(con, comp, hamtad)


def skanningar(con, fran: str | None = None) -> pd.DataFrame:
    _detaljer(con)
    q, par = "SELECT * FROM skanningar", ()
    if fran:
        q, par = q + " WHERE hamtad >= ?", (fran,)
    return pd.read_sql_query(q + " ORDER BY hamtad", con, params=par)


def marknadspar_1x2(con, dagar: int = 45, nu: str | None = None, max_minuter: int = 20) -> pd.DataFrame:
    """Par av Pinnacles vinnarmarknad och direkta 1X2 för samma match (avsnitt 36): ph, p1, px, p2. En rad per match.

    Vinnarmarknaden tas från hämtningen närmast i tid, högst max_minuter ifrån. Den senaste paret per match behålls.
    """
    from .odds import devig
    kol = ["event_id", "hamtad", "ph", "p1", "px", "p2"]
    grans = (pd.Timestamp(nu) if nu else pd.Timestamp.now(tz="UTC")) - pd.Timedelta(days=dagar)
    o = pd.read_sql_query("SELECT o.event_id, o.hamtning_id, o.home, o.away, o.market, o.outcome, o.price, h.hamtad FROM odds o "
                          "JOIN hamtningar h ON h.id = o.hamtning_id WHERE o.bookmaker = 'pinnacle' AND o.market IN ('h2h', 'h2h_3_way') "
                          "AND h.hamtad >= ?", con, params=(grans.isoformat(),))
    if o.empty:
        return pd.DataFrame(columns=kol)
    o["t"] = pd.to_datetime(o["hamtad"], utc=True, errors="coerce")
    rader = []
    for (eid, hid), g in o[o["market"] == "h2h_3_way"].groupby(["event_id", "hamtning_id"]):
        g = g.drop_duplicates("outcome")
        home, away = g["home"].iloc[0], g["away"].iloc[0]
        if len(g) != 3 or set(g["outcome"]) != {home, away, "Draw"}:
            continue
        ml = o[(o["event_id"] == eid) & (o["market"] == "h2h")]
        ml = ml[ml.groupby("hamtning_id")["outcome"].transform("nunique") == 2]
        if ml.empty:
            continue
        avst = (ml["t"] - g["t"].iloc[0]).abs()
        narmast = ml[ml["hamtning_id"] == ml.loc[avst.idxmin(), "hamtning_id"]].drop_duplicates("outcome")
        if avst.min() > pd.Timedelta(minutes=max_minuter) or set(narmast["outcome"]) != {home, away}:
            continue
        try:
            p3 = dict(zip(g["outcome"], devig(g["price"].to_numpy(float), "shin")))
            p2 = dict(zip(narmast["outcome"], devig(narmast["price"].to_numpy(float), "shin")))
        except ValueError:
            continue
        rader.append(dict(event_id=eid, hamtad=g["hamtad"].iloc[0], ph=float(p2[home]), p1=float(p3[home]),
                          px=float(p3["Draw"]), p2=float(p3[away])))
    if not rader:
        return pd.DataFrame(columns=kol)
    return pd.DataFrame(rader).sort_values("hamtad").drop_duplicates("event_id", keep="last").reset_index(drop=True)[kol]


def senaste_modell(con, event_ids) -> dict:
    """Senaste sparade modellanalys per match (från analys/uppdatering), för skanningarnas modellkontroll."""
    _detaljer(con)
    ids = set(event_ids)
    out = {}
    for datum, eid, det in con.execute("SELECT datum, event_id, detaljer FROM match_analys ORDER BY datum"):
        if eid in ids:
            out[eid] = json.loads(det)
    return out


def senaste_hamtning(con) -> tuple[int | None, str | None]:
    r = con.execute("SELECT kvar, hamtad FROM hamtningar WHERE kvar IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return (r[0], r[1]) if r else (None, None)


def rensa(con, fran: str):
    """Tar bort sparade oddsrader från hämtningar före `fran` (ISO-tid); jämförelserna och CLV finns kvar."""
    con.execute("DELETE FROM odds WHERE hamtning_id IN (SELECT id FROM hamtningar WHERE hamtad < ?)", (fran,))
    con.commit()
    con.execute("VACUUM")


def slapp_clv_for_ej_godkanda(con, datum: str):
    """Efter en ny analys: ta bort CLV-rader för ben som jämförs igen men inte längre är godkända.

    Annars skulle ett ben som godkändes på morgonen men inte vid uppdateringen ligga kvar med ett gammalt pris
    som "stängning". Ben vars match redan har startat finns inte i den nya jämförelsen och rörs inte.
    """
    _detaljer(con)
    con.execute("DELETE FROM ben_clv_alla WHERE datum = ? AND EXISTS (SELECT 1 FROM jamforelser j WHERE j.datum = "
                "ben_clv_alla.datum AND j.event_id = ben_clv_alla.event_id AND j.market = ben_clv_alla.market AND "
                "j.outcome = ben_clv_alla.outcome AND j.godkand = 0)", (datum,))
    con.commit()
