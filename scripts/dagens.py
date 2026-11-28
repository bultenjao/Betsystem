"""Dagens spel: hämta odds, jämför Unibet/ATG mot Pinnacle, välj högst 3 spel, lägg dem med
papperspengar i övningsspelboken och uppdatera dashboarden. Inga riktiga spel läggs, aldrig.

    python3 scripts/dagens.py                      # morgon/eftermiddag: analys (2 anrop av 500/månad)
    python3 scripts/dagens.py --stangning          # nära första nedsläpp: stängningsodds och CLV (2 anrop)
    python3 scripts/dagens.py --fran-fil data/odds_api/<fil>.json   # analysera en sparad hämtning (0 anrop)
    python3 scripts/dagens.py --dailyfaceoff sparade/*.html         # med startmålvakter från DailyFaceoff

Reglerna är förregistrerade i docs/utveckling-plan.md, avsnitt 11. Nyckeln läses från .env (ODDS_API_KEY).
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
from felodds import oddsapi  # noqa: E402
from felodds.goals import MatchProbs  # noqa: E402
from felodds.livemodel import FULLNAME_TO_ABBR, LiveModel  # noqa: E402
from felodds.spelbok import VARNING, Spelbok  # noqa: E402

HORISONT_TIMMAR = 24   # "dagens matcher" = matcher som startar inom så många timmar


def hamta(con, udata: Path, syfte: str, fran_fil: str | None) -> tuple[int, pd.DataFrame, str]:
    if fran_fil:
        d = json.loads(Path(fran_fil).read_text(encoding="utf-8"))
        rows = oddsapi.to_rows(d["data"], d["hamtad"])
        hid = DB.save_fetch(con, d["hamtad"], syfte + " (från fil)", d.get("kvot", {}), str(fran_fil), rows)
        return hid, rows, d["hamtad"]
    kvar = DB.senaste_kvot(con)
    if kvar is not None and kvar < oddsapi.MIN_KVAR:
        raise oddsapi.OddsApiFel(f"Bara {kvar} anrop kvar denna månad; hämtar inte (gräns {oddsapi.MIN_KVAR}).")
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
        for ab, st in u.malvakter.items():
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
    if befintliga and a.om:   # ny analys samma dag ersätter dagens spel (och öppna övningsspel från dem)
        DB.ta_bort_spel(con, today)
        n = sb.ta_bort_oppna("dagens-spel", today)
        print(f"Ny analys: {len(befintliga)} tidigare spel idag ersätts ({n} öppna övningsspel borttagna).")
    hid, rows, hamtad = hamta(con, udata, "analys", a.fran_fil)
    idag = dagens_rader(D.klassa_marknader(rows), pd.Timestamp(hamtad).to_pydatetime())   # inom 24 h
    probs, detaljer = modell(idag, today, a.dailyfaceoff)
    pin = D.fair_probs(idag)   # marknadens (Pinnacles) chans för hemmalaget, inkl. förlängning, för matchkorten
    for eid, d in detaljer.items():
        x = pin[(pin["event_id"] == eid) & (pin["market"] == "h2h") & (pin["outcome"] == d["home"])]
        d["p_marknad"] = None if x.empty else float(x["p_fair"].iloc[0])
    comp = D.compare(idag, probs)
    spel = D.pick(comp)
    DB.spara_match_analys(con, today, list(detaljer.values()))
    if not comp.empty:
        alla = {}
        for r in idag.itertuples():
            pt = None if pd.isna(r.point) else float(r.point)
            alla.setdefault((r.event_id, r.market, r.outcome, pt), {})[r.bookmaker] = float(r.price)
        DB.spara_jamforelser(con, today, comp, alla)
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
    DB.spara_analys(con, today, hid, len(comp), godkanda, len(spel))
    for i, s in enumerate(spel, 1):
        print(f"\nSpel {i} ({s['typ']}): odds {s['odds']:.2f}, EV {s['ev']:+.1%} (nedre {s['ev_lag']:+.1%}), "
              f"{a.insats:g} kr i papperspengar")
        for b in s["ben"]:
            print(f"   {b['match']}: {b['val']} – {b['odds']:.2f} hos {_bolag(b['bolag'])} (Pinnacle rättvist {1 / b['p_fair']:.2f})")
    if not spel:
        print("Inget spel klarar kraven idag. Det är ett giltigt svar.")


def stangning(a, con, udata: Path, today: str, now: datetime):
    fran = (now - timedelta(days=2)).strftime("%Y-%m-%d")
    spel = [s for s in DB.alla_spel(con) if s["datum"] >= fran]
    oppna_ben = [(s, i, b) for s in spel for i, b in enumerate(s["ben"])
                 if pd.Timestamp(b["start"]) > pd.Timestamp(now)]
    godk = DB.godkanda_ben(con, fran)
    godk = godk[pd.to_datetime(godk["start"], utc=True) > pd.Timestamp(now)] if not godk.empty else godk
    if not oppna_ben and godk.empty:
        print("Inga ben kvar före nedsläpp; ingen hämtning (sparar anrop).")
        return
    hid, rows, _ = hamta(con, udata, "stangning", a.fran_fil)
    oavgjort = {}   # samma chans för oavgjort som vid analysen (avsnitt 14)
    for datum in sorted({s["datum"] for s in spel} | (set(godk["datum"]) if not godk.empty else set())):
        for m in DB.match_analys_for(con, datum):
            oavgjort[m["event_id"]] = (m.get("reg_1x2") or {}).get("X")
    fair = D.fair_probs(rows, oavgjort=oavgjort)
    n = 0
    for s, i, b in oppna_ben:
        f = fair[(fair["event_id"] == b["event_id"]) & (fair["market"] == b["market"]) & (fair["outcome"] == b["outcome"])]
        if b.get("point") is not None:
            f = f[f["point"].astype(float) == float(b["point"])]
        if f.empty:
            continue
        p = float(f["p_fair"].iloc[0])
        DB.spara_clv(con, s["id"], i, p, b["odds"] * p - 1, hid)
        n += 1
    print(f"Stängningsodds sparade för {n} av {len(oppna_ben)} ben i dagens spel.")
    # alla godkända ben (även de som inte fick plats bland dagens högst 3 spel); redovisas separat
    k = 0
    for r in godk.itertuples():
        f = fair[(fair["event_id"] == r.event_id) & (fair["market"] == r.market) & (fair["outcome"] == r.outcome)]
        if r.point is not None and not pd.isna(r.point):
            f = f[f["point"].astype(float) == float(r.point)]
        if f.empty:
            continue
        p = float(f["p_fair"].iloc[0])
        DB.spara_clv_alla(con, r.datum, r.event_id, r.market, r.outcome, None if pd.isna(r.point) else float(r.point),
                          r.odds, p, r.odds * p - 1)
        k += 1
    if len(godk):
        print(f"Stängningsodds sparade för {k} av {len(godk)} godkända ben totalt.")


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stangning", action="store_true", help="hämta stängningsodds för dagens spel (CLV)")
    ap.add_argument("--fran-fil", help="analysera en sparad hämtning i stället för att anropa tjänsten")
    ap.add_argument("--insats", type=float, default=100.0, help="papperspengar per spel (standard 100)")
    ap.add_argument("--dailyfaceoff", nargs="+", default=[], help="sparade DailyFaceoff-sidor (startmålvakter)")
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
    sb = Spelbok.load(udata / "spelbok.json")
    if sb.forlustgrans is None and sb.budget is None and not sb.spel:
        print("Tips: sätt en gräns för papperspengarna, t.ex. python3 scripts/spelbok.py granser --forlustgrans 3000\n")
    try:
        if a.stangning:
            stangning(a, con, udata, today, now)
        else:
            analys(a, con, udata, sb, today, now)
    except oddsapi.OddsApiFel as e:
        print(f"Avbröts: {e}")
        return 1
    if not a.utan_resultat and not a.fran_fil:
        import hamta_nhl
        season = f"{now.year}{now.year + 1}" if now.month >= 9 else f"{now.year - 1}{now.year}"
        try:
            hamta_nhl.main([season, "--utan-moneypuck", "--forny"])
        except Exception as e:  # nätverksfel ska inte stoppa resten
            print(f"Kunde inte uppdatera NHL-resultat: {e}")
    from matchdag import settle_open
    done = settle_open(sb)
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
