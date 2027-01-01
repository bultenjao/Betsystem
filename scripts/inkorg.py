"""Inkorgen: Unibet-filer som DU har öppnat, sparat och laddat upp i mappen inkorg/ (plan avsnitt 18).

Sedan 2026-12-27 hämtas samma filer även automatiskt (scripts/unibet_hamta.py) och går samma väg. Två sorters filer känns igen:
- översikten (alla kvällens matcher): ger match-id, så att dashboarden kan visa en länk per match
- en matchfil (hela marknaden för en match): analyseras av scripts/matchdag.py

Filer för matcher som redan har startat, som inte är NHL eller som inte går att läsa analyseras aldrig.

    python3 scripts/inkorg.py inkorg/ --utdata .      # lokalt
I molnet körs detta av scripts/moln.py när du laddar upp filer i inkorg/ på GitHub.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds.livemodel import FULLNAME_TO_ABBR  # noqa: E402
from felodds.tips import TIPSFORMAT  # noqa: E402

HOPPA = {"LÄS MIG.md", "README.md", ".gitkeep"}
MAX_BYTES = 20_000_000
DFO_MAX_ALDER_H = 3          # DailyFaceoff-sidor äldre än så hämtas om när nya matchfiler kommer in
BEHALL_ODDS_DAGAR = 7
TEXT = {"startad": "matchen har redan startat", "ej_nhl": "varken NHL eller fotboll", "okand": "gick inte att läsa"}
FOTBOLLSMAPP = "odds_fotboll"      # uppladdade matchfiler för fotboll (plan avsnitt 38 F)
FOTBOLLSLISTA = "unibet_fotboll_matcher.json"



def svensk_dag(t: datetime) -> str:
    """Datumet i svensk tid. Fotbollsfilernas mappar har uppladdningens svenska datum, som matchdagen i
    fotbollsfiler.analysera; med UTC hamnade en uppladdning strax efter midnatt under gårdagen (2026-12-13)."""
    from zoneinfo import ZoneInfo
    return t.astimezone(ZoneInfo("Europe/Stockholm")).strftime("%Y-%m-%d")

def speldag(now: datetime | None = None) -> str:
    """NHL-speldagen i UTC: dygnet räknas från 10:00 UTC, så att nattens matcher hör till kvällen före."""
    return ((now or datetime.now(timezone.utc)) - timedelta(hours=10)).strftime("%Y-%m-%d")


def nhl_ikvall(dag: str, now: datetime | None = None) -> bool:
    """Hör speldagen till kvällen och natten som gäller nu? Senare speldagar analyseras först när dagen kommer."""
    return dag <= svensk_dag(now or datetime.now(timezone.utc))


def _tid(x) -> datetime:
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def las(path: Path, now: datetime | None = None) -> tuple[str, dict | None]:
    """('lista' | 'fotbollslista' | 'match' | 'fotboll' | 'startad' | 'ej_nhl' | 'okand', innehåll). Kastar aldrig fel."""
    now = now or datetime.now(timezone.utc)
    try:
        if path.stat().st_size > MAX_BYTES:
            return "okand", None
        d = json.loads(path.read_text(encoding="utf-8-sig", errors="ignore"))
        ev = d.get("events") if isinstance(d, dict) else None
        if not isinstance(ev, list) or not ev or not isinstance(ev[0], dict):
            return "okand", None
        if "event" in ev[0]:
            fot = any(isinstance(x, dict) and str((x.get("event") or {}).get("sport", "")).upper() == "FOOTBALL" for x in ev)
            return ("fotbollslista" if fot else "lista"), d
        e = ev[0]
        if not isinstance(d.get("betOffers"), list) or "id" not in e:
            return "okand", None
        int(e["id"])
        fotboll = str(e.get("sport", "")).upper() == "FOOTBALL" and e.get("homeName") and e.get("awayName")
        if not fotboll and (e.get("homeName") not in FULLNAME_TO_ABBR or e.get("awayName") not in FULLNAME_TO_ABBR):
            return "ej_nhl", None
        if str(e.get("state", "NOT_STARTED")).upper() != "NOT_STARTED" or _tid(e["start"]) <= now:
            return "startad", None     # liveodds får aldrig bli spel
        for o in d["betOffers"]:        # det läsaren behöver ska finnas
            if not isinstance(o, dict) or "eventId" not in o or "criterion" not in o:
                return "okand", None
        return ("fotboll" if fotboll else "match"), d
    except Exception:   # en trasig fil får aldrig stoppa inkorgen
        return "okand", None


LISTA_DAGAR = 10   # översikten innehåller flera dagars matcher; alla sparas så att länkarna finns varje dag


def matcher_fran_lista(d: dict, now: datetime | None = None, fotboll: bool = False) -> list[dict]:
    """Kommande matcher (inom LISTA_DAGAR dagar) ur översikten: NHL, eller fotboll om fotboll=True."""
    now = now or datetime.now(timezone.utc)
    ut = []
    for e in d.get("events", []):
        try:
            ev = e.get("event") or {}
            start = _tid(ev["start"])
            if fotboll:
                if str(ev.get("sport", "")).upper() != "FOOTBALL" or not ev.get("homeName") or not ev.get("awayName"):
                    continue   # t.ex. vinnarspel på hela säsongen
            elif ev.get("homeName") not in FULLNAME_TO_ABBR or ev.get("awayName") not in FULLNAME_TO_ABBR:
                continue   # t.ex. vinnarspel på hela säsongen eller en annan liga
            if now < start <= now + timedelta(days=LISTA_DAGAR):
                ut.append(dict(id=int(ev["id"]), home=ev["homeName"], away=ev["awayName"], start=ev["start"]))
        except Exception:
            continue
    return sorted(ut, key=lambda m: m["start"])


def behandla(inkorg: Path, lage: Path, now: datetime | None = None, auto: bool = False) -> dict:
    """Sorterar in filerna i lage/data. Returnerar vad som hittades. Kastar aldrig fel för en enskild fil.

    auto=True: filerna är hämtade av scripts/unibet_hamta.py. Då töms inte Avgjort på sidan (det görs bara när
    användaren själv laddar upp)."""
    now = now or datetime.now(timezone.utc)
    dag = speldag(now)
    data = lage / "data"
    res = dict(listor=0, matchfiler=[], fotbollsfiler=[], avvisade=[], behandlade=[], datum=dag)
    fotbollslista: list[dict] = []
    filer = sorted(p for p in inkorg.iterdir() if p.is_file() and p.name not in HOPPA) if inkorg.exists() else []
    for p in filer:
        typ, d = las(p, now)
        try:
            if typ == "lista":
                data.mkdir(parents=True, exist_ok=True)
                (data / "unibet_matcher.json").write_text(json.dumps(
                    dict(datum=dag, matcher=matcher_fran_lista(d, now)), ensure_ascii=False, indent=1), encoding="utf-8")
                res["listor"] += 1
            elif typ == "fotbollslista":      # en översikt per liga: slås ihop
                fotbollslista += matcher_fran_lista(d, now, fotboll=True)
                res["listor"] += 1
            elif typ == "fotboll":
                mal = data / FOTBOLLSMAPP / svensk_dag(now)     # svensk tid, som matchdagen (2026-12-13)
                mal.mkdir(parents=True, exist_ok=True)
                ut = mal / f"{int(d['events'][0]['id'])}.json"
                shutil.copyfile(p, ut)
                res["fotbollsfiler"].append(ut)
            elif typ == "match":       # speldagen avgörs av matchens start, inte av när filen laddades upp
                mal = data / "odds" / speldag(_tid(d["events"][0]["start"]))
                mal.mkdir(parents=True, exist_ok=True)
                ut = mal / f"{int(d['events'][0]['id'])}.json"
                shutil.copyfile(p, ut)
                res["matchfiler"].append(ut)
            else:
                res["avvisade"].append(f"{p.name}: {TEXT.get(typ, typ)}")
        except Exception as e:
            res["avvisade"].append(f"{p.name}: {type(e).__name__}")
        res["behandlade"].append(p)
    if res["matchfiler"] or res["fotbollsfiler"]:     # gamla matcher som laddas upp på nytt räknas i testperioden
        from felodds import kalibrering as KAL
        KAL.spara_omladdade(data, [f.stem for f in res["matchfiler"] + res["fotbollsfiler"]], now)
    if res["matchfiler"]:     # NHL-filerna analyseras på sin egen speldag (före kl. 10 UTC är det kvällen som kommer)
        res["datum"] = min(f.parent.name for f in res["matchfiler"])
    if fotbollslista:   # behåll tidigare sparade kommande matcher: ligornas översikter kan komma en i taget
        try:
            gamla = json.loads((data / FOTBOLLSLISTA).read_text(encoding="utf-8")).get("matcher", [])
        except (OSError, ValueError):
            gamla = []
        alla = {int(m["id"]): m for m in gamla if isinstance(m, dict) and "id" in m and _tid(m["start"]) > now}
        alla.update({m["id"]: m for m in fotbollslista})
        data.mkdir(parents=True, exist_ok=True)
        (data / FOTBOLLSLISTA).write_text(json.dumps(dict(datum=dag, matcher=sorted(alla.values(), key=lambda m: m["start"])),
                                                     ensure_ascii=False, indent=1), encoding="utf-8")
    if filer:   # visas på dashboarden
        data.mkdir(parents=True, exist_ok=True)
        try:
            gammal = json.loads((data / "inkorg_status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            gammal = {}
        senast = {k: gammal.get(k) for k in ("hockey_tid", "fotboll_tid", "hockey_last", "fotboll_last") if gammal.get(k)}
        if res["matchfiler"]:                   # när oddsen senast lästes per sport, även automatiskt (tips.last_tid, 2026-12-30)
            senast["hockey_last"] = now.isoformat(timespec="minutes")
        if res["fotbollsfiler"]:
            senast["fotboll_last"] = now.isoformat(timespec="minutes")
        if res["matchfiler"] and not auto:      # när matchfiler senast kom per sport: Avgjort töms då på sidan (2026-12-12)
            senast["hockey_tid"] = now.isoformat(timespec="minutes")
        if res["fotbollsfiler"] and not auto:
            senast["fotboll_tid"] = now.isoformat(timespec="minutes")
        (data / "inkorg_status.json").write_text(json.dumps(
            dict(datum=dag, tid=now.isoformat(timespec="minutes"), listor=res["listor"],
                 matchfiler=len(res["matchfiler"]), fotbollsfiler=len(res["fotbollsfiler"]), avvisade=res["avvisade"],
                 **senast), ensure_ascii=False), encoding="utf-8")
    grans = (now - timedelta(days=BEHALL_ODDS_DAGAR)).strftime("%Y-%m-%d")
    for mapp in ("odds", FOTBOLLSMAPP):
        for kat in (data / mapp).glob("20*") if (data / mapp).exists() else []:
            if kat.is_dir() and kat.name < grans:
                shutil.rmtree(kat)
    if filer:
        rensa_snapshots(data, now)
    return res


FOTBOLL_DAGAR = 1     # bara filer från matchdagen granskas, så att oddsen är dagens (användaren 2026-12-29)


def fotbollsfiler(lage: Path, now: datetime | None = None) -> list[Path]:
    """Fotbollsfiler uppladdade de senaste FOTBOLL_DAGAR dagarna (svensk tid), den nyaste filen per match.

    En match granskas bara på sin matchdag (användaren 2026-12-29; de automatiska hämtningarna ger dagens filer).
    Startade matcher hoppas över i analysen, så gamla filer ger aldrig liveodds.
    """
    from datetime import timedelta
    now = now or datetime.now(timezone.utc)
    dagar = [svensk_dag(now - timedelta(days=i)) for i in range(FOTBOLL_DAGAR)]
    ut = {}
    for d in reversed(dagar):          # äldst först, så att en nyare fil för samma match ersätter den äldre
        for f in sorted((lage / "data" / FOTBOLLSMAPP / d).glob("*.json")):
            ut[f.stem] = f
    return sorted(ut.values())


BEHALL_SNAPSHOTS_DAGAR = 10


def rensa_snapshots(data: Path, now: datetime | None = None) -> int:
    """Tar bort rader äldre än BEHALL_SNAPSHOTS_DAGAR ur odds_snapshots.csv (annars växer filen utan gräns)."""
    import pandas as pd
    f = data / "odds_snapshots.csv"
    if not f.exists():
        return 0
    grans = ((now or datetime.now(timezone.utc)) - timedelta(days=BEHALL_SNAPSHOTS_DAGAR)).isoformat(timespec="seconds")
    try:
        d = pd.read_csv(f, low_memory=False)
        kvar = d[d["hamtad"].astype(str) >= grans]
        if len(kvar) < len(d):
            kvar.to_csv(f, index=False)
        return len(d) - len(kvar)
    except Exception as e:      # en trasig fil får inte stoppa körningen
        print(f"odds_snapshots.csv kunde inte rensas ({type(e).__name__}).")
        return 0


def analysera_fotboll(lage: Path, now: datetime | None = None, lagg_i_bok: bool = True) -> dict | None:
    """Fotbollsfilerna mot antalsmodellerna (plan avsnitt 38 F). Inga anrop mot The Odds API och inget hämtas från Unibet."""
    from felodds import fotbollsfiler as FF
    from felodds import fotbollsmodell as M
    now = now or datetime.now(timezone.utc)
    data = lage / "data"
    filer = fotbollsfiler(lage, now)
    if not filer:
        return None
    mapp = data / "fotboll_historik"
    if not list(mapp.glob("E0_*.csv")):         # historiken saknas, eller saknar de tre nya ligorna (plan avsnitt 41)
        M.hamta_historik(mapp, now)
    historik = M.las_historik(mapp, ligor=FF.ALLA_LIGOR)
    from felodds import kalibrering as KAL
    KAL.hamta_fixtures(mapp, now)              # domarna i Premier League och Championship (modellversion 2)
    FF.avgor(data, historik, now)              # rättas bara mot football-data
    from felodds import fotboll_luckor
    luckor = fotboll_luckor.hamta(data, now)   # spelade matcher som football-datas filer ännu saknar (2027-01-01)
    print("Fotbollens underlag: " + ", ".join(f"{k} " + (v["fel"] if v.get("fel") else f"{v['egna']} egna matcher, {len(v['saknas'])} saknas")
                                               for k, v in luckor.items()) + ".")
    historik = M.las_historik(mapp, ligor=FF.ALLA_LIGOR, egna=True)
    ut = FF.analysera(ROOT, data, filer, historik, now, lagg_i_bok=lagg_i_bok)
    print(f"Fotbollsfiler: {len(ut['matcher'])} matcher, {ut['granskade']} spel granskade, {len(ut['felodds'])} felodds, "
          f"{len(ut['mojliga'])} möjliga, {ut['nya_i_boken']} nya i pappersboken"
          + (f", {len(ut['okanda'])} okända marknadsnamn" if ut["okanda"] else "")
          + (f", avvisade: {'; '.join(ut['avvisade'])}" if ut["avvisade"] else "") + ".")
    return ut


def ordna_speldagar(lage: Path, now: datetime | None = None) -> int:
    """Flyttar kommande matchfiler som ligger under fel speldag (uppladdade före kl. 10 UTC innan rättelsen 2026-12-01)."""
    now = now or datetime.now(timezone.utc)
    rot, flyttade = lage / "data" / "odds", 0
    grans = speldag(now - timedelta(days=1))
    for kat in sorted(rot.glob("20*")) if rot.exists() else []:
        if not kat.is_dir() or kat.name < grans:
            continue
        for f in sorted(kat.glob("*.json")):
            typ, d = las(f, now)
            if typ != "match":
                continue
            ratt = speldag(_tid(d["events"][0]["start"]))
            if ratt != kat.name:
                mal = rot / ratt / f.name
                mal.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), str(mal))
                flyttade += 1
    return flyttade


def ej_analyserade(lage: Path, now: datetime | None = None) -> dict[str, list[Path]]:
    """{speldag: filer} med kommande NHL-matchfiler som inte ingår i den senaste analysen (t.ex. när NHL-datan inte gick
    att hämta vid uppladdningen). Tomt när allt är analyserat."""
    now = now or datetime.now(timezone.utc)
    try:
        last = json.loads((lage / "data" / "senaste_matchdag.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        last = {}
    ut = {}
    for dag in (speldag(now), speldag(now + timedelta(days=1))):
        filer = dagens_matchfiler(lage, dag, now) if nhl_ikvall(dag, now) else []
        if not filer:
            continue
        gjorda = set((last.get("analyserade") or {}).get(dag) or [])        # per speldag (kvällens och morgondagens)
        gjorda |= set(last.get("filer") or []) if last.get("datum") == dag else set()
        if last.get("datum") == dag and int(last.get("tipsformat") or 1) < TIPSFORMAT:
            ut[dag] = filer             # analys från före tipsradernas senaste fält (bara visning): görs om en gång
            continue
        if last.get("datum") == dag and "filer" not in last and int(last.get("antal_filer") or 0) >= len(filer):
            continue                    # analys från före fältet filer fanns: räknas som gjord om antalet räcker
        if {f.stem for f in filer} - gjorda:
            ut[dag] = filer
    return ut


def dagens_matchfiler(lage: Path, dag: str, now: datetime | None = None) -> list[Path]:
    """Dagens uppladdade matchfiler vars match ännu inte har startat."""
    return [f for f in sorted((lage / "data" / "odds" / dag).glob("*.json")) if las(f, now)[0] == "match"]


def lag_i_filer(filer: list[Path]) -> set[str]:
    lag = set()
    for f in filer:
        try:
            e = json.loads(f.read_text(encoding="utf-8-sig", errors="ignore"))["events"][0]
            lag |= {e.get("homeName"), e.get("awayName")}
        except Exception:
            continue
    return {x for x in lag if x}


def dfo_sidor(lage: Path, dag: str, lag: set[str], now: datetime | None = None) -> list[str]:
    """DailyFaceoff-sidor för lagen: hämtas om de saknas eller är äldre än DFO_MAX_ALDER_H."""
    from felodds import dfo_hamta
    now = now or datetime.now(timezone.utc)
    kat = lage / "data" / "dailyfaceoff" / dag
    tider = {}
    try:
        tider = json.loads((kat / "hamtad.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    behov = []
    for namn, url in dfo_hamta.urls(lag):
        try:
            farsk = (kat / namn).exists() and now - _tid(tider[namn]) <= timedelta(hours=DFO_MAX_ALDER_H)
        except (KeyError, ValueError):
            farsk = False
        if not farsk:
            behov.append((namn, url))
    for p in dfo_hamta.hamta_urls(behov, kat) if behov else []:
        tider[p.name] = now.isoformat(timespec="seconds")
    if behov and kat.exists():
        (kat / "hamtad.json").write_text(json.dumps(tider), encoding="utf-8")
    return [str(p) for p in sorted(kat.glob("*.html"))] if kat.exists() else []


def analysera(lage: Path, res: dict, utan_dfo: bool = False) -> bool:
    """Kör matchdagen på dagens ännu inte startade matchfiler. True om något analyserades."""
    filer = dagens_matchfiler(lage, res["datum"])
    if not filer:
        return False
    dfo = [] if utan_dfo else dfo_sidor(lage, res["datum"], lag_i_filer(filer))
    import matchdag
    nya = {str(f) for f in res["matchfiler"]}
    argv = [str(f) for f in filer] + ["--utdata", str(lage), "--rollregel", "--ovningsinsats", "100", "--ersatt-oppna",
                                      "--speldag", res["datum"]]
    if nya:
        argv += ["--snapshot-bara"] + sorted(nya)
    else:
        argv += ["--utan-snapshot"]
    if dfo:
        argv += ["--farska-malvakter", "--dailyfaceoff"] + dfo
    matchdag.main(argv)
    try:   # vinnare, totalmål och handikapp marknad mot marknad (plan avsnitt 24)
        mot_pinnacle(lage, filer, res["datum"])
    except Exception as e:
        print(f"Jämförelsen mot Pinnacle kunde inte göras ({type(e).__name__}: {str(e)[:150]}).")
    return True


def mot_pinnacle(lage: Path, filer: list[Path], dag: str, now: datetime | None = None) -> dict | None:
    """Jämför Unibets vinnare, totalmål och handikapp i filerna med de skarpa referenserna (3 anrop)."""
    from felodds import databas as DB
    from felodds import oddsapi
    from felodds import unibetjamforelse as U
    from felodds.budget import direkt_tillatet
    now = now or datetime.now(timezone.utc)
    try:
        key = oddsapi.load_key(ROOT)
    except oddsapi.OddsApiFel:
        print("Ingen jämförelse mot Pinnacle: ODDS_API_KEY saknas.")
        return None
    data = lage / "data"
    con = DB.connect(data / "felodds.db")
    kvar, _ = DB.senaste_hamtning(con)
    dagstart = f"{speldag(now)}T10:00:00+00:00"            # högst en jämförelse per speldag (plan avsnitt 42)
    if con.execute("SELECT COUNT(*) FROM hamtningar WHERE syfte = 'unibetfil' AND hamtad >= ?", (dagstart,)).fetchone()[0]:
        print("Ingen ny jämförelse mot Pinnacle: en är redan gjord den här speldagen.")
        return None
    if direkt_tillatet(kvar, now, len(U.MARKNADER)) < len(U.MARKNADER):
        print("Ingen jämförelse mot Pinnacle: anropen sparas till dagens analyser.")
        return None
    svar, kvot = oddsapi.fetch(key, bookmakers=oddsapi.SKARPA, markets=U.MARKNADER)
    f = oddsapi.save_raw(svar, kvot, data / "odds_api", "unibetfil")
    hamtad = json.loads(f.read_text(encoding="utf-8"))["hamtad"]
    rows = oddsapi.to_rows(svar, hamtad)
    DB.save_fetch(con, hamtad, "unibetfil", kvot, str(f), rows)
    import dagens
    comp = U.jamfor(filer, rows, dagens.modell_fran_db(con, set(rows["event_id"])), hamtad)
    ut = dict(datum=dag, tid=hamtad, jamforda=int(len(comp)), fynd=int(comp["godkand"].sum()) if not comp.empty else 0,
              rader=[dict(match=r.match, val=r.val, odds=float(r.price), rattvist=round(1 / float(r.p_fair), 2),
                          ev=float(r.ev), godkand=bool(r.godkand), skal=str(r.skal))
                     for r in comp.head(12).itertuples()] if not comp.empty else [])
    (data / "unibet_marknad.json").write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Mot Pinnacle: {ut['jamforda']} utfall jämförda (vinnare, totalmål, handikapp), {ut['fynd']} fynd.")
    return ut


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inkorg")
    ap.add_argument("--utdata", default=str(ROOT))
    ap.add_argument("--utan-dfo", action="store_true", help="hämta inte DailyFaceoff (då granskas inga spelarspel)")
    a = ap.parse_args(argv)
    lage = Path(a.utdata)
    res = behandla(Path(a.inkorg), lage)
    print(f"Inkorg: {res['listor']} översikter, {len(res['matchfiler'])} matchfiler, {len(res['avvisade'])} avvisade"
          + (f" ({'; '.join(res['avvisade'])})" if res["avvisade"] else "") + ".")
    analysera(lage, res, a.utan_dfo)
    if res["fotbollsfiler"]:
        analysera_fotboll(lage)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
