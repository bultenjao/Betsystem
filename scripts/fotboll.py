"""Fotboll: hämta 1X2-odds för tre ligor, jämför de svenska bolagen mot de skarpa priserna och välj högst 3 spel.

    python3 scripts/fotboll.py                # analys: dagens fotbollsspel (1 anrop per liga som har match)
    python3 scripts/fotboll.py --skanning     # logga jämförelser och uppdatera CLV (kör analysen om den uteblivit)

Reglerna är förregistrerade i docs/utveckling-plan.md, avsnitt 20. Inga riktiga spel läggs, aldrig.
18+. Spelpaus.se. Stödlinjen 020-81 91 00.
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import dagens as D  # noqa: E402
from felodds import databas as DB  # noqa: E402
from felodds import fotboll as F  # noqa: E402
from felodds import fynd  # noqa: E402
from felodds import oddsapi  # noqa: E402


def _start(e) -> datetime:
    return datetime.fromisoformat(str(e["commence_time"]).replace("Z", "+00:00"))


def hamta_ligor(con, udata: Path, syfte: str, now: datetime, ligor=None,
                horisont: float | None = None) -> tuple[pd.DataFrame, int | None, str | None]:
    """Hämtar odds för de ligor som har match inom 36 timmar (eller inom `horisont` timmar vid tät skanning).

    Returnerar (rader, senaste hämtnings-id, tid).
    """
    key = oddsapi.load_key(ROOT)
    timmar = horisont or F.HORISONT_HAMTA_H
    delar, hid, hamtad = [], None, None
    for liga, (sport, namn) in (ligor or F.LIGOR).items():
        try:
            kommande = [e for e in oddsapi.events(key, sport)
                        if now < _start(e) <= now + timedelta(hours=timmar)]
        except oddsapi.OddsApiFel as e:
            print(f"{namn}: kunde inte läsa matchlistan ({e}).")
            continue
        if not kommande:
            print(f"{namn}: ingen match inom {timmar:g} timmar, inget anrop.")
            continue
        ok, varfor = F.far_hamta(F.senaste_kvot(udata), now)
        if not ok:
            print(f"{namn}: ingen hämtning ({varfor}).")
            continue
        try:
            data, kvot = oddsapi.fetch(key, markets=("h2h",), sport=sport)
        except oddsapi.OddsApiFel as e:
            print(f"{namn}: hämtningen misslyckades ({e}).")
            continue
        f = oddsapi.save_raw(data, kvot, udata / "odds_api", f"fotboll-{syfte}-{liga}")
        hamtad = json.loads(f.read_text(encoding="utf-8"))["hamtad"]
        rows = oddsapi.to_rows(data, hamtad)
        hid = DB.save_fetch(con, hamtad, f"{syfte}:{liga}", kvot, str(f), rows)
        con.executemany("INSERT OR REPLACE INTO matcher VALUES (?,?,?,?,?)",
                        [(e["id"], liga, e.get("home_team"), e.get("away_team"), e.get("commence_time")) for e in data])
        con.commit()
        delar.append(rows)
        print(f"{namn}: {rows['event_id'].nunique()} matcher hämtade. Kvar denna månad: {kvot.get('kvar')}.")
    return (pd.concat(delar, ignore_index=True) if delar else pd.DataFrame()), hid, hamtad


def modell_for(con, udata: Path, rows: pd.DataFrame, now: datetime) -> dict:
    """Vår fotbollsmodells 1X2 per match (plan avsnitt 22), i formatet som jämförelsen väntar sig.

    Hämtar säsongsfilerna från football-data.co.uk (gamla säsonger en gång, den pågående varje gång).
    """
    from felodds import fotbollsmodell as M
    if rows.empty:
        return {}
    mapp = udata / "fotboll_historik"
    try:
        n = M.hamta_historik(mapp, now)
        print(f"football-data: {n} säsongsfiler hämtade.")
        from felodds import fotboll_luckor
        fotboll_luckor.hamta(udata, now)       # spelade matcher som filerna ännu saknar
        liga_for = dict(con.execute("SELECT event_id, liga FROM matcher").fetchall())
        ev = rows.drop_duplicates("event_id")
        matcher = [dict(event_id=r.event_id, liga=liga_for.get(r.event_id), home=r.home, away=r.away, start=r.start)
                   for r in ev.itertuples()]
        p = M.live_prognoser(mapp, matcher)
    except Exception as e:   # utan modell godkänns inget (kontrollen saknas), men körningen ska inte krascha
        print(f"Fotbollsmodellen kunde inte köras ({type(e).__name__}: {str(e)[:150]}). Inga ben godkänns utan den.")
        return {}
    DB.spara_match_analys(con, now.strftime("%Y-%m-%d"), [
        dict(event_id=m["event_id"], home=m["home"], away=m["away"], start=m["start"], reg_1x2=p[m["event_id"]],
             p_cal=p[m["event_id"]]["1"]) for m in matcher if m["event_id"] in p])
    print(f"Fotbollsmodellen gav prognos för {len(p)} av {len(matcher)} matcher.")
    return {m["event_id"]: {"reg_1x2": {m["home"]: p[m["event_id"]]["1"], "Draw": p[m["event_id"]]["X"],
                                        m["away"]: p[m["event_id"]]["2"]}} for m in matcher if m["event_id"] in p}


def modell_fran_db(con, event_ids) -> dict:
    """Modellens prognoser från senaste analysen (skanningar räknar inte om modellen)."""
    ut = {}
    for eid, m in DB.senaste_modell(con, event_ids).items():
        r = m.get("reg_1x2") or {}
        ut[eid] = {"reg_1x2": {m["home"]: r.get("1"), "Draw": r.get("X"), m["away"]: r.get("2")}}
    return ut


def jamfor(rows: pd.DataFrame, hamtad: str, modell: dict) -> pd.DataFrame:
    """Matcher inom 24 timmar, jämförda med modellkontroll (avsnitt 20 och 22): modellen får inte säga emot."""
    if rows.empty:
        return pd.DataFrame()
    t0 = pd.Timestamp(hamtad)
    start = pd.to_datetime(rows["start"], utc=True)
    idag = rows[(start > t0) & (start <= t0 + pd.Timedelta(hours=F.HORISONT_SPEL_H))]
    comp = D.compare(idag, modell)
    if not comp.empty:
        comp["val"] = [F.val_text(o) for o in comp["outcome"]]
        comp["familj"] = "fotboll_1x2"
    return comp


def analys(con, udata: Path, today: str, now: datetime, insats: float) -> bool:
    rows, hid, hamtad = hamta_ligor(con, udata, "analys", now)
    if hid is None:
        print("Fotboll: inget hämtat (inga matcher eller inga anrop över).")
        return False
    comp = jamfor(rows, hamtad, modell_for(con, udata, rows, now))
    DB.spara_skanning(con, hamtad, "analys", comp)
    fynd.avisera_nya(con, comp, "fotboll")
    befintliga = DB.spel_for_datum(con, today)
    bort = DB.ta_bort_spel(con, today, nu=hamtad) if befintliga else []   # aldrig spel vars match har startat
    kvar_fran_forr = len(befintliga) - len(bort)
    if not comp.empty:
        idag = rows[rows["event_id"].isin(set(comp["event_id"]))]
        alla = {}
        for r in D.klassa_marknader(idag).itertuples():
            pt = None if pd.isna(r.point) else float(r.point)
            alla.setdefault((r.event_id, r.market, r.outcome, pt), {})[r.bookmaker] = float(r.price)
        DB.spara_jamforelser(con, today, comp, alla)
        DB.slapp_clv_for_ej_godkanda(con, today)
    upptagna = {b["event_id"] for s in DB.spel_for_datum(con, today) for b in s["ben"]}
    spel = D.pick(comp, max_spel=max(0, D.MAX_SPEL - kvar_fran_forr), upptagna=upptagna)
    for s in spel:
        s["insats"] = insats
    DB.spara_spel(con, today, spel, datetime.now(timezone.utc).isoformat(timespec="seconds"))
    godkanda = int(comp["godkand"].sum()) if not comp.empty else 0
    DB.spara_analys(con, today, hid, len(comp), godkanda, len(spel) + kvar_fran_forr)
    print(f"Fotboll: {len(comp)} utfall jämförda, {godkanda} godkända ben, {len(spel)} spel (högst {D.MAX_SPEL}).")
    for r in comp.head(5).itertuples() if not comp.empty else []:
        print(f"  {r.match}: {r.val} {r.price:.2f} ({r.bookmaker}) mot rättvist {1 / r.p_fair:.2f} -> EV {r.ev:+.1%}"
              f"  {'GODKÄNT' if r.godkand else '(' + r.skal + ')'}")
    return True


def skanning(con, udata: Path, now: datetime, horisont: float | None = None):
    from dagens import uppdatera_clv
    rows, hid, hamtad = hamta_ligor(con, udata, "skanning", now, horisont=horisont)
    if hid is None:
        print("Fotboll: inget hämtat.")
        return
    comp = jamfor(rows, hamtad, modell_fran_db(con, set(rows["event_id"])))
    DB.spara_skanning(con, hamtad, "skanning", comp)
    fynd.avisera_nya(con, comp, "fotboll")
    n, k = uppdatera_clv(con, rows, hid, pd.Timestamp(hamtad).to_pydatetime())
    godk = int(comp["godkand"].sum()) if not comp.empty else 0
    print(f"Fotboll, skanning: {len(comp)} utfall jämförda, {godk} godkända just nu. CLV uppdaterad för {n} + {k} ben.")


def bevakning(con, udata: Path, today: str, now: datetime, ligor: dict, namn: str,
              horisont: float | None = None) -> bool:
    """Ligor utan egen modell (SHL, Liiga): jämför och logga fynd, men skapa inga spel (plan avsnitt 23)."""
    rows, hid, hamtad = hamta_ligor(con, udata, "bevakning", now, ligor, horisont=horisont)
    if hid is None:
        print(f"{namn}: inget hämtat (inga matcher eller inga anrop över).")
        return False
    t0 = pd.Timestamp(hamtad)
    start = pd.to_datetime(rows["start"], utc=True)
    idag = rows[(start > t0) & (start <= t0 + pd.Timedelta(hours=F.HORISONT_SPEL_H))]
    # Pinnacle ger bara vinnarmarknaden här: kandidater tas fram med härledning och en antagen andel oavgjorda,
    # och kontrolleras sedan mot Pinnacles direkta 1X2 (plan avsnitt 23, tillägget)
    antagen = {e: {"reg_1x2": {"Draw": F.OAVGJORT_ANTAGEN}} for e in idag["event_id"].unique()}
    comp = D.compare(idag, antagen, modellkontroll=False)
    if not comp.empty:
        kand = comp[comp["harledd"] & (comp["ev"] >= F.KANDIDAT_EV)].sort_values("ev", ascending=False)
        sport_for = {e: ligor[l][0] for e, l in con.execute("SELECT event_id, liga FROM matcher").fetchall() if l in ligor}
        key = oddsapi.load_key(ROOT)
        for eid in list(kand["event_id"].drop_duplicates())[:F.MAX_DIREKT]:
            ok, _ = F.far_hamta(F.senaste_kvot(udata), now)
            if not ok or eid not in sport_for:
                break
            try:
                data, kvot = oddsapi.fetch_event(key, eid, ["h2h_3_way"], sport=sport_for[eid])
            except oddsapi.OddsApiFel as e:
                print(f"Direkt 1X2 kunde inte hämtas ({e}).")
                break
            f = oddsapi.save_raw([data], kvot, udata / "odds_api", "bevakning-1x2")
            h2 = json.loads(f.read_text(encoding="utf-8"))["hamtad"]
            extra = oddsapi.to_rows([data], h2)
            DB.save_fetch(con, h2, "bevakning 1x2", kvot, str(f), extra)
            if ((extra["bookmaker"] == oddsapi.REFERENS) & (extra["market"] == "h2h_3_way")).any():
                idag = pd.concat([idag[idag["event_id"] != eid], extra], ignore_index=True)   # samma hämtning för matchen
        comp = D.compare(idag, antagen, modellkontroll=False)
    if not comp.empty:
        harledd = comp["harledd"].astype(bool)
        comp.loc[harledd & comp["godkand"], "skal"] = "kräver Pinnacles direkta pris"
        for kol in ("godkand", "mojlig", "stoppad"):   # härledda priser godkänns aldrig i ligor utan egen modell,
            if kol in comp.columns:                    # inte heller som möjligt fynd (fyndboken, notiser, Just nu)
                comp.loc[harledd, kol] = False
        comp["val"] = [F.val_text(o) + (" (ord. tid)" if m == "h2h_3_way" else "") for o, m in zip(comp["outcome"], comp["market"])]
        alla = {}
        for r in D.klassa_marknader(idag).itertuples():
            pt = None if pd.isna(r.point) else float(r.point)
            alla.setdefault((r.event_id, r.market, r.outcome, pt), {})[r.bookmaker] = float(r.price)
        DB.spara_jamforelser(con, today, comp, alla)
    DB.spara_skanning(con, hamtad, "bevakning", comp)
    godk = int(comp["godkand"].sum()) if not comp.empty else 0
    DB.spara_analys(con, today, hid, len(comp), godk, 0)
    fynd.avisera_nya(con, comp, namn)
    print(f"{namn}: {len(comp)} utfall jämförda i {idag['event_id'].nunique()} matcher, {godk} fynd (inga spel skapas).")
    return True


def analys_saknas(con, today: str, now: datetime) -> bool:
    """True om dagens analys borde ha körts (efter 08:00 UTC) men inte har gjort det."""
    if (now.hour, now.minute) < F.ANALYS_UTC:
        return False
    return con.execute("SELECT 1 FROM dagens_analys WHERE datum = ?", (today,)).fetchone() is None


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skanning", action="store_true", help="logga jämförelser och uppdatera CLV, inga nya spel")
    ap.add_argument("--hockeyligor", action="store_true", help="SHL och Liiga: bevakning utan spel (egen databas)")
    ap.add_argument("--insats", type=float, default=100.0)
    ap.add_argument("--horisont", type=float, help="hämta bara ligor med match inom så många timmar (tät skanning)")
    ap.add_argument("--utan-ikapp", action="store_true", help="kör aldrig en missad analys i stället för skanningen")
    ap.add_argument("--utdata", help="mapp för data/ (standard: repot)")
    a = ap.parse_args(argv)
    udata = (Path(a.utdata) if a.utdata else ROOT) / "data"
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    D.MARKNAD_1X2 = None   # NHL:s kalibrering av härledd 1X2 (avsnitt 36) gäller inte andra ligor
    if a.hockeyligor:
        con = DB.connect(udata / F.HOCKEY_DB)
        con.executescript(F.SCHEMA)
        try:
            bevakning(con, udata, today, now, F.HOCKEYLIGOR, "SHL och Liiga", horisont=a.horisont)
        except oddsapi.OddsApiFel as e:
            print(f"Avbröts: {e}")
            return 1
        DB.rensa(con, (now - timedelta(days=35)).isoformat())
        return 0
    con = DB.connect(udata / F.DB_NAMN)
    con.executescript(F.SCHEMA)
    try:
        if a.skanning and (a.utan_ikapp or not analys_saknas(con, today, now)):
            skanning(con, udata, now, horisont=a.horisont)
        else:
            if a.skanning:
                print("Dagens fotbollsanalys har inte körts än; den körs nu.")
            analys(con, udata, today, now, a.insats)
    except oddsapi.OddsApiFel as e:
        print(f"Avbröts: {e}")
        return 1
    try:   # rätta spel vars matcher finns i football-datas resultat (hämtas vid analysen)
        from felodds import fotbollsmodell as M
        mapp = udata / "fotboll_historik"
        from felodds import fotbollsfiler as FF
        starter = [x.get("start") for x in FF.las_bok(udata) if x.get("status") == "oppen"]
        try:
            starter += [r[0] for r in con.execute("SELECT start FROM pappersfynd WHERE status = 'oppen'")]
        except Exception:
            pass
        n_h = M.hamta_for_rattning(mapp, now, starter)
        if n_h:
            print(f"football-data: {n_h} filer för pågående säsong hämtade för rättningen.")
        if mapp.exists():
            from felodds import pappersbok
            historik = M.las_historik(mapp)
            n = F.avgor(con, historik, now.isoformat(timespec="seconds")) \
                if con.execute("SELECT COUNT(*) FROM dagens_spel").fetchone()[0] else 0
            n_fynd = pappersbok.avgor_fotboll(con, historik, now.isoformat(timespec="seconds"))
            if n or n_fynd:
                print(f"Fotboll: {n} spel och {n_fynd} rader i fyndboken rättade.")
            from felodds import fotbollsfiler as FF
            n_fil = FF.avgor(udata, M.las_historik(mapp, ligor=FF.ALLA_LIGOR), now) if FF.las_bok(udata) else 0
            if n_fil:
                print(f"Fotbollsfilerna: {n_fil} spel rättade mot matchstatistiken.")
    except Exception as e:
        print(f"Fotbollsspelen kunde inte rättas nu ({type(e).__name__}).")
    DB.rensa(con, (now - timedelta(days=35)).isoformat())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
