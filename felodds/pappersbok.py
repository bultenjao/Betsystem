"""Fyndboken (plan avsnitt 30): 100 kr papperspengar på varje utfall första gången det klarar nivån möjligt fynd.

Boken är skild från systemets spel (Dagens spel). Inga riktiga spel läggs, aldrig.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import januari as JAN

INSATS = 100.0
PROVPERIOD_START = "2026-11-30T11:00:00+00:00"   # 2026-11-30 kl. 12:00 svensk tid (användarens beslut 2026-11-29, plan avsnitt 38 G)
PROVPERIOD_SLUT = "2026-12-19T12:29:00+00:00"    # 2026-12-19 kl. 13:29 svensk tid: användaren skrev "kolla datan" (beslut samma dag)
PROVPERIOD_DAGAR = (pd.Timestamp(PROVPERIOD_SLUT) - pd.Timestamp(PROVPERIOD_START)) / pd.Timedelta(days=1)
# Testperioden (användarens beslut 2026-12-19): tre veckor från uppladdningarna efter kalibreringen. Spel på matcher som
# var uppladdade före modellversion 2 (kalibrering.GAMLA) och kvällens NHL-matcher (kalibrering.GAMLA_V3) hör inte dit.
# Startade 2026-12-19 kl. 16:30 svensk tid ("f.o.m. när nästa filer laddas upp", användarens svar samma dag).
TESTPERIOD_START = "2026-12-19T15:30:00+00:00"
TESTPERIOD_SLUT = JAN.START      # testperioden slutar när Januarimodellen börjar gälla (användaren 2026-12-29)
PERIODER = {"prov": ("Provperioden", PROVPERIOD_START, PROVPERIOD_SLUT),
            "test": ("Testperioden", TESTPERIOD_START, TESTPERIOD_SLUT),
            "jan": ("Januari", JAN.START, "2100-01-01T00:00:00+00:00")}       # utan slutdatum: låst till 300 avgjorda tips
AKTIV = "jan" if JAN.PA else "test"


def granser(namn: str | None = None) -> tuple[pd.Timestamp, pd.Timestamp]:
    _, a, b = PERIODER[namn or AKTIV]
    return pd.Timestamp(a), pd.Timestamp(b)


def gammal_match(x: dict) -> bool:
    """Spelet gäller en match som var uppladdad före modellversion 2, eller en NHL-match som var uppladdad före
    modellversion 3 (räknas inte i testperioden)."""
    from . import kalibrering as K
    GAMLA = K.GAMLA | K.GAMLA_V3
    ben = x.get("ben") or [x]
    for b in ben:
        eid = b.get("event_id")
        if eid is None:
            eid = str(b.get("id") or "").split("|")[0]
        if str(eid) in GAMLA and str(eid) not in K.OMLADDADE:     # uppladdad på nytt efter start: räknas
            return True
    return False


def i_period(x: dict, tid, namn: str | None = None) -> bool:
    """Om ett spel registrerat vid tid hör till perioden (testperioden utan gamla matcher)."""
    t0, t1 = granser(namn)
    try:
        t = pd.Timestamp(tid)
    except (ValueError, TypeError):
        return False
    if t is pd.NaT or t != t:
        return False
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return bool(t0 <= t < t1) and not ((namn or AKTIV) == "test" and gammal_match(x))
SCHEMA = """
CREATE TABLE IF NOT EXISTS pappersfynd (
    id INTEGER PRIMARY KEY, hittad TEXT, niva TEXT, event_id TEXT, match TEXT, home TEXT, away TEXT, start TEXT,
    market TEXT, outcome TEXT, val TEXT, bolag TEXT, odds REAL, p_fair REAL, ev REAL, insats REAL,
    status TEXT DEFAULT 'oppen', vinst REAL, avgjord TEXT, p_slut REAL,
    UNIQUE (event_id, market, outcome));
"""


def fore_test(tid) -> bool:
    """Sant om en analys gjord vid tid är från före den pågående periodens start (testperioden eller januari): dess tips visas inte längre på Dagens spel
    (användarens beslut 2026-12-19: dagens tips ligger bara i historiken, de nya singlarna kommer med nästa uppladdning)."""
    try:
        t = pd.Timestamp(tid)
    except (ValueError, TypeError):
        return True
    if t is pd.NaT or t != t:
        return True
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return bool(t < granser()[0])


def test_id(rad: dict, bok_reg: str | None, nu) -> str:
    """Id i boken för ett spel som hittas igen i en uppladdning efter testperiodens start men registrerades före den.
    Det gamla spelet ligger kvar i provperioden; det nya registreras med samma odds som filen har nu och suffixet #t."""
    if bok_reg is None or not fore_test(bok_reg) or fore_test(nu) or str(rad["id"]).endswith(("#t", "#j")):
        return rad["id"]
    return f"{rad['id']}#{AKTIV[0]}"


def period_av(x: dict, tid) -> str:
    """"jan", "test" eller "prov" (och allt äldre) för ett spel registrerat vid tid."""
    return next((n for n in ("jan", "test") if i_period(x, tid, n)), "prov")


def dold(x: dict) -> bool:
    """Ett spel från en tidigare period vars (sista) match spelas efter januaristarten: visas inte och ger ingen notis
    (användaren 2026-12-30 om kombon från dagen före). Boken är orörd; dashboard.VISA_TIDIGARE = True visar det igen."""
    from . import dashboard
    if AKTIV != "jan" or dashboard.VISA_TIDIGARE or period_av(x, x.get("registrerad") or x.get("tid")) == "jan":
        return False
    tider = [t for t in (pd.to_datetime(b.get("start"), utc=True, errors="coerce") for b in x.get("ben") or [x]) if t is not pd.NaT]
    return bool(tider) and max(tider) >= granser("jan")[0]


def provperiod(nu=None, namn: str = "prov") -> dict:
    """Start, slut och om perioden pågår (provperioden eller testperioden)."""
    start, slut = granser(namn)
    t = (pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC"))
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    dag = int((t - start) // pd.Timedelta(days=1)) + 1 if t >= start else 0
    lokal = lambda x: x.tz_convert("Europe/Stockholm").strftime("%Y-%m-%d")       # datumen visas i svensk tid
    dagar = (slut - start) / pd.Timedelta(days=1)
    return dict(start=lokal(start), slut=lokal(slut - pd.Timedelta(seconds=1)), pagar=bool(start <= t < slut), dag=dag,
                dagar=int(-(-dagar // 1)), namn=PERIODER[namn][0], oppen=namn == "jan")       # påbörjade dygn


def _schema(con):
    con.executescript(SCHEMA)
    if "harledd" not in {r[1] for r in con.execute("PRAGMA table_info(pappersfynd)")}:
        con.execute("ALTER TABLE pappersfynd ADD COLUMN harledd INTEGER DEFAULT 0")   # priset härlett ur vinnarmarknaden
        con.commit()


def registrera(con, comp: pd.DataFrame, hamtad: str) -> int:
    """Lägger nya utfall i boken. Returnerar antal nya rader."""
    from .fynd import inom_odds
    _schema(con)
    if comp is None or comp.empty or "mojlig" not in comp.columns:
        return 0
    t0, n = pd.Timestamp(hamtad), 0
    for r in comp[comp["mojlig"].astype(bool)].itertuples():
        start = pd.Timestamp(r.start)
        if inom_odds(float(r.price)) is None or (start.tz_localize("UTC") if start.tzinfo is None else start) <= t0:
            continue
        home, away = getattr(r, "home", None), getattr(r, "away", None)
        if not home or not away:
            home, _, away = str(r.match).partition(" - ")
        cur = con.execute(
            "INSERT OR IGNORE INTO pappersfynd (hittad, niva, event_id, match, home, away, start, market, outcome, val, bolag, "
            "odds, p_fair, ev, insats, harledd) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (hamtad, "fynd" if bool(r.godkand) else "mojligt", r.event_id, r.match, home, away, r.start, r.market, r.outcome,
             getattr(r, "val", r.outcome), r.bookmaker, float(r.price), float(r.p_fair), float(r.ev), INSATS,
             int(bool(getattr(r, "harledd", False)))))
        n += cur.rowcount
    con.commit()
    return n


def uppdatera_slutpris(con, comp: pd.DataFrame, hamtad: str) -> None:
    """Sparar det senaste rättvisa priset före start för öppna rader (CLV)."""
    _schema(con)
    if comp is None or comp.empty:
        return
    for r in comp.itertuples():
        con.execute("UPDATE pappersfynd SET p_slut = ? WHERE event_id = ? AND market = ? AND outcome = ? AND start > ? "
                    "AND hittad < ?", (float(r.p_fair), r.event_id, r.market, r.outcome, hamtad, hamtad))
    con.commit()


def _bokfor(con, rid: int, odds: float, vann: bool | None, nu: str) -> None:
    if vann is None:   # t.ex. oavgjort i ett spel utan oavgjort: insatsen tillbaka
        con.execute("UPDATE pappersfynd SET status = 'aterbetald', vinst = 0, avgjord = ? WHERE id = ?", (nu, rid))
    else:
        con.execute("UPDATE pappersfynd SET status = ?, vinst = ?, avgjord = ? WHERE id = ?",
                    ("vann" if vann else "forlorade", INSATS * (odds - 1) if vann else -INSATS, nu, rid))


def avgor_nhl(con, results: pd.DataFrame, nu: str) -> int:
    """Rättar öppna NHL-rader mot NHL:s resultat. h2h = vinnare inklusive förlängning, h2h_3_way = ordinarie tid."""
    from .avgorande import find_game
    _schema(con)
    n = 0
    for rid, home, away, start, market, outcome, odds in con.execute(
            "SELECT id, home, away, start, market, outcome, odds FROM pappersfynd WHERE status = 'oppen'").fetchall():
        g = find_game(results, home, away, start) if results is not None and not results.empty else None
        if g is None or market not in ("h2h", "h2h_3_way"):
            continue
        if market == "h2h":
            vann = bool(g["home_win"]) == (outcome == home)
        else:
            res = "H" if g["hg_reg"] > g["ag_reg"] else "A" if g["ag_reg"] > g["hg_reg"] else "D"
            vann = res == ("D" if outcome == "Draw" else "H" if outcome == home else "A")
        _bokfor(con, rid, float(odds), vann, nu)
        n += 1
    con.commit()
    return n


def avgor_fotboll(con, historik: pd.DataFrame, nu: str) -> int:
    """Rättar öppna fotbollsrader (1X2) mot football-datas resultat."""
    from .fotboll import matchresultat
    _schema(con)
    liga_for = dict(con.execute("SELECT event_id, liga FROM matcher").fetchall())
    n = 0
    for rid, eid, home, away, start, outcome, odds in con.execute(
            "SELECT id, event_id, home, away, start, outcome, odds FROM pappersfynd WHERE status = 'oppen'").fetchall():
        res = matchresultat(historik, liga_for.get(eid), home, away, start)
        if res is None:
            continue
        _bokfor(con, rid, float(odds), res == ("D" if outcome == "Draw" else "H" if outcome == home else "A"), nu)
        n += 1
    con.commit()
    return n


def las(con, fran: str | None = None, till: str | None = None) -> pd.DataFrame:
    """Bokens rader, valfritt bara de som hittades från och med `fran` och före `till`."""
    _schema(con)
    d = pd.read_sql_query("SELECT * FROM pappersfynd ORDER BY hittad", con)
    if d.empty or not (fran or till):
        return d
    t = pd.to_datetime(d["hittad"], utc=True, errors="coerce")
    utc = lambda x: (lambda v: v.tz_localize("UTC") if v.tzinfo is None else v.tz_convert("UTC"))(pd.Timestamp(x))
    urval = pd.Series(True, index=d.index)
    if fran:
        urval &= t >= utc(fran)
    if till:
        urval &= t < utc(till)
    return d[urval]


def provperiodens_rader(con, namn: str = "prov") -> pd.DataFrame:
    t0, t1 = granser(namn)
    return las(con, t0.isoformat(), t1.isoformat())


def sammanfatta(d: pd.DataFrame, n_boot: int = 2000, seed: int = 1) -> dict:
    """Antal, resultat i kronor, avkastning i procent och CLV, med 95 % KI (bootstrap över dagar)."""
    if d is None or d.empty:
        return dict(spel=0, avgjorda=0, oppna=0, resultat=0.0, insatt=0.0, roi=None, roi_ki=None, clv=None, clv_ki=None)
    klara = d[d["status"].isin(["vann", "forlorade", "aterbetald"])]
    ut = dict(spel=int(len(d)), avgjorda=int(len(klara)), oppna=int((d["status"] == "oppen").sum()),
              vunna=int((klara["status"] == "vann").sum()), resultat=float(klara["vinst"].sum()),
              insatt=float(klara["insats"].sum()), roi=None, roi_ki=None, clv=None, clv_ki=None)
    rng = np.random.default_rng(seed)

    def ki(v, w, dag):
        g = pd.DataFrame(dict(v=v, w=w, dag=dag)).groupby("dag").sum().to_numpy()
        if len(g) < 2:
            return None
        idx = rng.integers(0, len(g), size=(n_boot, len(g)))
        b = g[idx].sum(axis=1)
        b = b[:, 0] / np.where(b[:, 1] == 0, np.nan, b[:, 1])
        return [float(np.nanquantile(b, 0.025)), float(np.nanquantile(b, 0.975))]
    if ut["insatt"] > 0:
        ut["roi"] = ut["resultat"] / ut["insatt"]
        ut["roi_ki"] = ki(klara["vinst"].to_numpy(float), klara["insats"].to_numpy(float), klara["hittad"].str[:10].to_numpy())
    m = d[d["p_slut"].notna()]
    if not m.empty:
        clv = m["odds"].to_numpy(float) * m["p_slut"].to_numpy(float) - 1
        ut["clv"], ut["clv_n"] = float(clv.mean()), int(len(m))
        ut["clv_ki"] = ki(clv, np.ones(len(m)), m["hittad"].str[:10].to_numpy())
    return ut
