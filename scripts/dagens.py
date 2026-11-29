"""Dagens spel: hämta odds, jämför de svenska bolagen (oddsapi.SPELBARA) mot Pinnacle, välj högst 3 spel, lägg dem med
papperspengar i övningsspelboken och uppdatera dashboarden. Inga riktiga spel läggs, aldrig.

    python3 scripts/dagens.py                      # analys: dagens spel (1 anrop av 500/månad)
    python3 scripts/dagens.py --skanning           # skanning: logga jämförelser och uppdatera CLV (1 anrop)
    python3 scripts/dagens.py --fran-fil data/odds_api/<fil>.json   # analysera en sparad hämtning (0 anrop)
    python3 scripts/dagens.py --dailyfaceoff sparade/*.html         # med startmålvakter från DailyFaceoff

Reglerna är förregistrerade i docs/utveckling-plan.md, avsnitt 11–15. Nyckeln läses från .env (ODDS_API_KEY).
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
from felodds import dashboard  # noqa: E402
from felodds.dashboard import _bolag  # noqa: E402
from felodds import databas as DB  # noqa: E402
from felodds import fynd  # noqa: E402
from felodds import oddsapi  # noqa: E402
from felodds.budget import far_hamta  # noqa: E402
from felodds.goals import MatchProbs  # noqa: E402
from felodds.livemodel import FULLNAME_TO_ABBR, LiveModel  # noqa: E402
from felodds.spelbok import VARNING, Spelbok  # noqa: E402

HORISONT_TIMMAR = 24   # "dagens matcher" = matcher som startar inom så många timmar
BEHALL_RADATA_DAGAR = 35     # hela provperioden ska finnas kvar vid uppföljningen
BEHALL_ODDSRADER_DAGAR = 35


class BudgetStopp(Exception):
    pass


def hamta(con, udata: Path, syfte: str, fran_fil: str | None) -> tuple[int, pd.DataFrame, str]:
    if fran_fil:
        d = json.loads(Path(fran_fil).read_text(encoding="utf-8"))
        rows = oddsapi.to_rows(d["data"], d["hamtad"])
        hid = DB.save_fetch(con, d["hamtad"], syfte + " (från fil)", d.get("kvot", {}), str(fran_fil), rows)
        return hid, rows, d["hamtad"]
    kvar, senaste = DB.senaste_hamtning(con)
    ok, varfor = far_hamta(syfte, kvar, senaste, datetime.now(timezone.utc))
    if not ok:
        raise BudgetStopp(varfor)
    data, kvot = oddsapi.fetch(oddsapi.load_key(ROOT))
    f = oddsapi.save_raw(data, kvot, udata / "odds_api", syfte)
    hamtad = json.loads(f.read_text(encoding="utf-8"))["hamtad"]
    rows = oddsapi.to_rows(data, hamtad)
    hid = DB.save_fetch(con, hamtad, syfte, kvot, str(f), rows)
    print(f"Hämtade odds för {rows['event_id'].nunique()} matcher. Kostnad {kvot.get('kostnad')}, "
          f"kvar denna månad: {kvot.get('kvar')}.")
    return hid, rows, hamtad


def dagens_rader(rows: pd.DataFrame, now: datetime) -> pd.DataFrame:
    start = pd.to_datetime(rows["start"], utc=True)
    return rows[(start > now) & (start <= now + timedelta(hours=HORISONT_TIMMAR))]


def modell(rows: pd.DataFrame, today: str, dfo_files: list[str]) -> tuple[dict, dict]:
    """Vår egen modells sannolikheter per match (för kontrollen i regel 3) och detaljerna bakom dem."""
    from matchdag import load_current_games, load_goalie_rows
    games = load_current_games()
    bp_path = ROOT / "data" / "backtest_prognoser.csv"
    lm = LiveModel.train(games, today, pd.read_csv(bp_path) if bp_path.exists() else None)
    goalies, starters = {}, {}
    u = None
    if dfo_files:
        from felodds.dailyfaceoff import malvakts_indata, read_files
        u, grows = read_files(dfo_files), load_goalie_rows()
        from felodds.dailyfaceoff import galler_match
        start_for = {}
        for ev in rows.drop_duplicates("event_id").itertuples():
            for namn in (ev.home, ev.away):
                start_for[FULLNAME_TO_ABBR.get(namn)] = ev.start
        for ab, st in u.malvakter.items():
            if not galler_match(st, start_for.get(ab)):   # sidan kan visa gårdagens match: beskedet måste gälla den här
                continue
            starters[ab] = st
            if st["status"] in ("Confirmed", "Likely"):
                ind = malvakts_indata(grows, ab, st["namn"])
                if ind:
                    goalies[ab] = ind
    from felodds.matchrapport import _clean, las_underlag, matchrapport
    underlag = las_underlag(ROOT / "data" / "raw", dfo=u)
    out, detaljer = {}, {}
    for ev in rows.drop_duplicates("event_id").itertuples():
        h, a = FULLNAME_TO_ABBR.get(ev.home), FULLNAME_TO_ABBR.get(ev.away)
        if not h or not a:
            continue
        gh, ga = goalies.get(h, [None, 0, None]), goalies.get(a, [None, 0, None])
        try:
            m = lm.match(ev.home, ev.away, gh[0], gh[1], ga[0], ga[1], 1.0, 1.0, gh[2], ga[2])
        except KeyError:
            continue
        mp = MatchProbs(m["lh"], m["la"], m["rho"], tie_boost=m["tie_boost"])
        r = mp.reg_1x2()
        out[ev.event_id] = {"ml": {ev.home: m["p_cal"], ev.away: 1 - m["p_cal"]},
                            "reg_1x2": {ev.home: r["1"], "Draw": r["X"], ev.away: r["2"]}}
        mv = {}
        for ab in (h, a):
            st = starters.get(ab)
            ind = goalies.get(ab)
            mv[ab] = None if not st else dict(namn=st["namn"], status=st["status"],
                                             raddning=None if not ind else ind[0], matcher=None if not ind else ind[1],
                                             lagets=None if not ind else ind[2])
        detaljer[ev.event_id] = dict(
            event_id=ev.event_id, home=ev.home, away=ev.away, start=ev.start, lh=m["lh"], la=m["la"],
            p_goal=m["p_goal"], p_elo=m["p_elo"], p_cal=m["p_cal"], reg_1x2=r, oavgjort_faktor=m["tie_boost"],
            over_55=mp.total_incl_ot(5.5)["over"], over_65=mp.total_incl_ot(6.5)["over"], malvakter=mv,
            rapport=_clean(matchrapport(underlag, ev.home, ev.away, ev.start)) if underlag is not None else None)
    return out, detaljer


def analys(a, con, udata: Path, sb: Spelbok, today: str, now: datetime):
    befintliga = DB.spel_for_datum(con, today)
    if befintliga and not a.om:
        print(f"Dagens spel finns redan ({len(befintliga)} st). Använd --om för att analysera igen.")
        return
    hid, rows, hamtad = hamta(con, udata, "analys", a.fran_fil)   # först: misslyckas hämtningen rörs inget
    kvar_fran_forr = 0
    if befintliga and a.om:   # ny analys samma dag ersätter dagens spel, men aldrig spel vars match har startat
        bort = DB.ta_bort_spel(con, today, nu=hamtad)
        n = sb.ta_bort_dagens_spel([s["id"] for s in bort])
        kvar_fran_forr = len(befintliga) - len(bort)
        print(f"Ny analys: {len(bort)} tidigare spel idag ersätts ({n} öppna övningsspel borttagna), "
              f"{kvar_fran_forr} behålls eftersom matchen har startat.")
    idag = dagens_rader(D.klassa_marknader(rows), pd.Timestamp(hamtad).to_pydatetime())   # inom 24 h
    if a.dfo_auto and not idag.empty:   # startmålvakter och kedjor för kvällens lag (varsamt, se dfo_hamta)
        from felodds import dfo_hamta
        filer = dfo_hamta.hamta(set(idag["home"]) | set(idag["away"]), udata / "dailyfaceoff" / today)
        print(f"DailyFaceoff: {len(filer)} sidor hämtade.")
        a.dailyfaceoff = list(a.dailyfaceoff) + [str(f) for f in filer]
    probs, detaljer = modell(idag, today, a.dailyfaceoff)
    pin = D.fair_probs(idag)   # marknadens (Pinnacles) chans för hemmalaget, inkl. förlängning, för matchkorten
    for eid, d in detaljer.items():
        x = pin[(pin["event_id"] == eid) & (pin["market"] == "h2h") & (pin["outcome"] == d["home"])]
        d["p_marknad"] = None if x.empty else float(x["p_fair"].iloc[0])
    comp = D.compare(idag, probs)
    if not a.fran_fil and not comp.empty:   # avsnitt 17: kontrollera lovande 1X2 mot Pinnacles direkta pris
        kand = comp[(comp["market"] == "h2h_3_way") & comp["harledd"] & (comp["ev"] >= 0.015)]
        ids = list(kand.sort_values("ev", ascending=False)["event_id"].drop_duplicates())
        extra = direkt_1x2(con, udata, ids, "analys", now)
        if not extra.empty:   # regel 4 (samma hämtning): för matcher med Pinnacles direkta 1X2 används bara den hämtningen
            direkt = set(extra.loc[(extra["bookmaker"] == oddsapi.REFERENS) & (extra["market"] == "h2h_3_way"), "event_id"])
            extra = extra[extra["event_id"].isin(direkt)]
            idag = pd.concat([idag[~idag["event_id"].isin(direkt)], extra], ignore_index=True)
            comp = D.compare(idag, probs)
    DB.spara_skanning(con, hamtad, "analys", comp)
    fynd.avisera_nya(con, comp, "NHL")
    upptagna = {b["event_id"] for s in DB.spel_for_datum(con, today) for b in s["ben"]}   # behållna spel
    spel = D.pick(comp, max_spel=max(0, D.MAX_SPEL - kvar_fran_forr), upptagna=upptagna)
    DB.spara_match_analys(con, today, list(detaljer.values()))
    if not comp.empty:
        alla = {}
        for r in idag.itertuples():
            pt = None if pd.isna(r.point) else float(r.point)
            alla.setdefault((r.event_id, r.market, r.outcome, pt), {})[r.bookmaker] = float(r.price)
        DB.spara_jamforelser(con, today, comp, alla)
        DB.slapp_clv_for_ej_godkanda(con, today)
    godkanda = int(comp["godkand"].sum()) if not comp.empty else 0
    print(f"Jämförde {len(comp)} utfall i {idag['event_id'].nunique()} matcher mot Pinnacle. "
          f"Godkända ben: {godkanda}. Dagens spel: {len(spel)} (högst {D.MAX_SPEL}).")
    if not comp.empty:
        top = comp.head(5)
        for r in top.itertuples():
            print(f"  {r.match}: {r.val} {r.price:.2f} ({_bolag(r.bookmaker)}) mot Pinnacle rättvist {1 / r.p_fair:.2f} "
                  f"-> EV {r.ev:+.1%}  {'GODKÄNT' if r.godkand else '(' + r.skal + ')'}")
    for s in spel:
        s["insats"] = a.insats
    ids = DB.spara_spel(con, today, spel, datetime.now(timezone.utc).isoformat(timespec="seconds"))
    for s, sid in zip(spel, ids):   # systemets egen mätning: alla spel à insats i övningsboken
        if a.torr:
            continue
        try:
            start = min(b["start"] for b in s["ben"])
            sb.lagg_till(D.beskrivning(s), s["odds"], a.insats, s["p"], ben=s["ben"], kalla="dagens-spel",
                         start=start, ev=s["ev"], dagens_spel_id=sid)
        except ValueError as e:
            print(f"  Lades inte i övningsboken: {e}")
    DB.spara_analys(con, today, hid, len(comp), godkanda, len(spel) + kvar_fran_forr)
    for i, s in enumerate(spel, 1):
        print(f"\nSpel {i} ({s['typ']}): odds {s['odds']:.2f}, EV {s['ev']:+.1%} (nedre {s['ev_lag']:+.1%}), "
              f"{a.insats:g} kr i papperspengar")
        for b in s["ben"]:
            print(f"   {b['match']}: {b['val']} – {b['odds']:.2f} hos {_bolag(b['bolag'])} (Pinnacle rättvist {1 / b['p_fair']:.2f})")
    if not spel:
        print("Inget spel klarar kraven idag. Det är ett giltigt svar.")


def direkt_1x2(con, udata: Path, event_ids: list, syfte: str, now: datetime) -> pd.DataFrame:
    """Pinnacles (och övriga bolags) 1X2 i ordinarie tid direkt, 1 anrop per match (avsnitt 17)."""
    from felodds.budget import direkt_tillatet
    kvar, _ = DB.senaste_hamtning(con)
    n = direkt_tillatet(kvar, now, len(event_ids))
    if not event_ids or n == 0:
        return pd.DataFrame()
    key = oddsapi.load_key(ROOT)
    delar = []
    for eid in event_ids[:n]:
        try:
            data, kvot = oddsapi.fetch_event(key, eid, ["h2h_3_way"])
        except oddsapi.OddsApiFel as e:
            print(f"Direkt 1X2 kunde inte hämtas: {e}")
            break
        f = oddsapi.save_raw([data], kvot, udata / "odds_api", f"{syfte}-1x2")
        hamtad = json.loads(f.read_text(encoding="utf-8"))["hamtad"]
        r = oddsapi.to_rows([data], hamtad)
        DB.save_fetch(con, hamtad, f"{syfte} 1x2", kvot, str(f), r)
        delar.append(r)
    if delar:
        print(f"Direkt 1X2 från Pinnacle m.fl. hämtad för {len(delar)} matcher.")
    return pd.concat(delar, ignore_index=True) if delar else pd.DataFrame()


def modell_fran_db(con, event_ids) -> dict:
    """Vår modells sannolikheter från senaste analysen (skanningar tränar inte om modellen)."""
    out = {}
    for eid, m in DB.senaste_modell(con, event_ids).items():
        r = m.get("reg_1x2") or {}
        out[eid] = {"ml": {m["home"]: m["p_cal"], m["away"]: 1 - m["p_cal"]},
                    "reg_1x2": {m["home"]: r.get("1"), "Draw": r.get("X"), m["away"]: r.get("2")}}
    return out


def uppdatera_clv(con, rows: pd.DataFrame, hid: int, now: datetime) -> tuple[int, int]:
    """Senaste rättvisa pris före nedsläpp för dagens spel och alla godkända ben (avsnitt 15, punkt 4)."""
    fran = (now - timedelta(days=2)).strftime("%Y-%m-%d")
    spel = [s for s in DB.alla_spel(con) if s["datum"] >= fran]
    oppna_ben = [(s, i, b) for s in spel for i, b in enumerate(s["ben"]) if pd.Timestamp(b["start"]) > pd.Timestamp(now)]
    godk = DB.godkanda_ben(con, fran)
    godk = godk[pd.to_datetime(godk["start"], utc=True) > pd.Timestamp(now)] if not godk.empty else godk
    if not oppna_ben and godk.empty:
        return 0, 0
    ids = {b["event_id"] for _, _, b in oppna_ben} | (set(godk["event_id"]) if not godk.empty else set())
    oavgjort = {e: (m.get("reg_1x2") or {}).get("X") for e, m in DB.senaste_modell(con, ids).items()}
    fair = D.rattvisa(D.farska(D.klassa_marknader(rows)), oavgjort=oavgjort)   # samma färskhetskrav som analysen
    if fair.empty:
        return 0, 0

    def _p(eid, market, outcome, point):
        f = fair[(fair["event_id"] == eid) & (fair["market"] == market) & (fair["outcome"] == outcome)]
        if point is not None and not pd.isna(point):
            f = f[f["point"].astype(float) == float(point)]
        return None if f.empty else float(f["p_fair"].iloc[0])

    n = k = 0
    for s, i, b in oppna_ben:
        p = _p(b["event_id"], b["market"], b["outcome"], b.get("point"))
        if p is not None:
            DB.spara_clv(con, s["id"], i, p, b["odds"] * p - 1, hid)
            n += 1
    for r in godk.itertuples():
        p = _p(r.event_id, r.market, r.outcome, r.point)
        if p is not None:
            DB.spara_clv_alla(con, r.datum, r.event_id, r.market, r.outcome,
                              None if pd.isna(r.point) else float(r.point), r.odds, p, r.odds * p - 1)
            k += 1
    return n, k


def skanning(a, con, udata: Path, now: datetime):
    hid, rows, hamtad = hamta(con, udata, "skanning", a.fran_fil)
    rows = D.klassa_marknader(rows)
    kommande = dagens_rader(rows, pd.Timestamp(hamtad).to_pydatetime())
    comp = D.compare(kommande, modell_fran_db(con, set(kommande["event_id"])))
    DB.spara_skanning(con, hamtad, "skanning", comp)
    fynd.avisera_nya(con, comp, "NHL")
    godk = int(comp["godkand"].sum()) if not comp.empty else 0
    print(f"Skanning: {len(comp)} utfall jämförda, {godk} godkända ben just nu (skapar inga spel).")
    if not a.fran_fil:   # avsnitt 17: direkt 1X2 nära nedsläpp för matcher med 1X2-ben i dagens spel
        t0 = pd.Timestamp(hamtad)
        snart = []
        for s_ in DB.alla_spel(con):
            for b in s_["ben"]:
                st = pd.Timestamp(b["start"])
                if b["market"] == "h2h_3_way" and t0 < st <= t0 + pd.Timedelta(minutes=75):
                    snart.append(b["event_id"])
        extra = direkt_1x2(con, udata, list(dict.fromkeys(snart)), "skanning", now)
        if not extra.empty:
            rows = pd.concat([rows, extra], ignore_index=True)
    n, k = uppdatera_clv(con, rows, hid, pd.Timestamp(hamtad).to_pydatetime())
    print(f"CLV uppdaterad för {n} ben i dagens spel och {k} godkända ben.")


def rensa(con, udata: Path, now: datetime):
    DB.rensa(con, (now - timedelta(days=BEHALL_ODDSRADER_DAGAR)).isoformat())
    grans = (now - timedelta(days=BEHALL_RADATA_DAGAR)).strftime("%Y-%m-%dT")
    for f in (udata / "odds_api").glob("*.json") if (udata / "odds_api").exists() else []:
        if f.name[:11] < grans:
            f.unlink()
    import shutil
    for d in (udata / "dailyfaceoff").glob("20*") if (udata / "dailyfaceoff").exists() else []:
        if d.is_dir() and d.name < (now - timedelta(days=7)).strftime("%Y-%m-%d"):
            shutil.rmtree(d)


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skanning", action="store_true", help="logga jämförelser och uppdatera CLV, inga nya spel")
    ap.add_argument("--stangning", action="store_true", help="samma som --skanning (äldre namn)")
    ap.add_argument("--fran-fil", help="analysera en sparad hämtning i stället för att anropa tjänsten")
    ap.add_argument("--insats", type=float, default=100.0, help="papperspengar per spel (standard 100)")
    ap.add_argument("--dailyfaceoff", nargs="+", default=[], help="sparade DailyFaceoff-sidor (startmålvakter)")
    ap.add_argument("--dfo-auto", action="store_true", help="hämta DailyFaceoffs sidor för kvällens lag automatiskt")
    ap.add_argument("--om", action="store_true", help="analysera igen fast dagens spel redan finns")
    ap.add_argument("--torr", action="store_true", help="lägg inte spelen i övningsboken")
    ap.add_argument("--utan-resultat", action="store_true", help="hämta inte nya NHL-resultat för avgörande")
    ap.add_argument("--utdata", help="mapp för data/ och rapporter/ (standard: repot)")
    ap.add_argument("--visa", action="store_true", help="öppna dashboarden i webbläsaren efteråt")
    ap.add_argument("--publicera", action="store_true", help="ladda upp dashboarden (privat länk som fungerar överallt)")
    a = ap.parse_args(argv)
    out_root = Path(a.utdata) if a.utdata else ROOT
    udata = out_root / "data"
    now = datetime.now(timezone.utc)
    today = datetime.now().strftime("%Y-%m-%d")
    print(VARNING, "\n")
    con = DB.connect(udata / "felodds.db")
    # härledd 1X2 kalibreras mot Pinnacles egna 1X2-priser när det finns tillräckligt många par (avsnitt 36)
    try:
        D.MARKNAD_1X2 = D.kalibrera_1x2(DB.marknadspar_1x2(con))
    except Exception as e:   # får aldrig stoppa körningen; då gäller avsnitt 14
        D.MARKNAD_1X2 = None
        print(f"Kalibreringen av härledd 1X2 kunde inte göras ({type(e).__name__}).")
    if D.MARKNAD_1X2:
        k = D.MARKNAD_1X2
        print(f"Härledd 1X2 kalibrerad mot Pinnacle: oavgjort {k['d0']:.3f} − {k['d1']:.2f}·|p − 0,5|, lutning {k['k']:.2f} "
              f"({k['n']} matcher).")
    sb = Spelbok.load(udata / "spelbok.json")
    if sb.forlustgrans is None and sb.budget is None and not sb.spel:
        print("Tips: sätt en gräns för papperspengarna, t.ex. python3 scripts/spelbok.py granser --forlustgrans 3000\n")
    try:
        if a.skanning or a.stangning:
            skanning(a, con, udata, now)
        else:
            analys(a, con, udata, sb, today, now)
    except BudgetStopp as e:
        print(f"Ingen hämtning ({e}).")
        return 0
    except oddsapi.OddsApiFel as e:
        print(f"Avbröts: {e}")
        return 1
    rensa(con, udata, now)
    if not a.utan_resultat and not a.fran_fil:
        import hamta_nhl
        season = f"{now.year}{now.year + 1}" if now.month >= 9 else f"{now.year - 1}{now.year}"
        try:
            hamta_nhl.main([season, "--utan-moneypuck", "--forny"])
        except Exception as e:  # nätverksfel ska inte stoppa resten
            print(f"Kunde inte uppdatera NHL-resultat: {e}")
    try:   # fyndboken (avsnitt 30) rättas mot samma NHL-resultat
        from felodds import pappersbok
        from felodds.avgorande import load_results
        n_fynd = pappersbok.avgor_nhl(con, load_results(ROOT / "data" / "raw"), now.isoformat(timespec="seconds"))
        if n_fynd:
            print(f"Fyndboken: {n_fynd} spel rättade.")
    except Exception as e:
        print(f"Fyndboken kunde inte rättas nu ({type(e).__name__}: {str(e)[:120]}).")
    from matchdag import FILBOK, settle_open
    done = settle_open(sb)
    try:      # filboken rättas här också, inte bara när nya filer laddas upp
        if (udata / FILBOK).exists():
            klara = settle_open(Spelbok.load(udata / FILBOK))
            if klara:
                print(f"Filboken: {len(klara)} spel avgjorda.")
    except Exception as e:
        print(f"Filboken kunde inte rättas nu ({type(e).__name__}: {str(e)[:120]}).")
    if done:
        print(f"\nÖvningsspelbok: {len(done)} spel avgjorda.")
    dash = dashboard.write(out_root / "rapporter" / "dashboard.html", dashboard.build(ROOT, user_dir=out_root))
    print(f"Dashboard: {dash}")
    if a.publicera:
        from felodds.publicera import publicera
        try:
            print(publicera(ROOT, dash))
        except RuntimeError as e:
            print(f"Uppladdningen misslyckades: {e}")
    if a.visa:
        import webbrowser
        webbrowser.open(dash.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
