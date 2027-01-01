"""Räknar modellerna i drift med allt de är prövade med? (2026-12-30, användarens krav: "0 misstag".)

Domaren användes aldrig i molnet mellan 19 och 30 december, och spelarmodellerna hade bara årets loggar i stället för
tre säsonger. Båda felen var tysta: analysen gick igenom och siffrorna såg rimliga ut. Varje analys skriver därför ned
vad den faktiskt använde i data/modellkoll.json. Det visas under Teknik, och en brist ger en notis samma dag.
Kontrollen ändrar aldrig vilka spel som väljs.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

FIL = "modellkoll.json"
SASONGER = 3                 # så många säsonger spelarloggar modellerna är prövade på
MIN_SKOTTMATCHER = 2500      # två hela säsonger och en bit till
_FEL: Counter = Counter()


def nolla() -> None:
    _FEL.clear()


def fel(var: str, e: Exception) -> None:
    """Ett fel som inte får stoppa analysen: skrivs ut och räknas, så att det syns."""
    nyckel = f"{var}: {type(e).__name__}"
    if not _FEL[nyckel]:
        print(f"FEL i {var} ({type(e).__name__}: {str(e)[:120]}); analysen fortsätter utan den delen.")
    _FEL[nyckel] += 1


def punkt(namn: str, ok: bool, text: str) -> dict:
    return dict(namn=namn, ok=bool(ok), text=text)


def _fel_punkt() -> dict:
    return punkt("Fel under räkningen", not _FEL, ", ".join(f"{k} ({n})" for k, n in _FEL.items()) or "inga")


def _antal(n: int, en: str, flera: str) -> str:
    return f"{n} {en if n == 1 else flera}"


def hockey(logs, skott_n: int, pp_x: list[float], pp_lage: bool, igar: tuple[int, int] | None, lag: int, kedjor: int,
           malvakter: int, bets: list, saknas: list[str] = ()) -> list[dict]:
    """logs: spelarloggarna; igar: (lag som spelade i går enligt listan, enligt resultaten); lag: antal lag i filerna;
    saknas: säsongens spelade matcher enligt NHL som inte finns i skottunderlaget (2027-01-01)."""
    ar = sorted({int(s) for s in logs["season"].unique()}) if logs is not None and len(logs) else []
    skott = [b.meta for b in bets if b.meta.get("familj") in ("shots_team", "shots_total")]
    under = [m for m in skott if m.get("utfallstyp") == "OT_UNDER"]
    par = [b.meta for b in bets if b.meta.get("utfallstyp") in ("OT_OVER", "OT_UNDER", "OT_YES", "OT_NO")]
    ut = [punkt("Spelarloggar", len(ar) >= SASONGER, f"{_antal(len(ar), 'säsong', 'säsonger')}"
                + (f", till och med {str(logs['date'].max())[:10]}" if ar else "")),
          punkt("Lagens skott", skott_n >= MIN_SKOTTMATCHER and not saknas, f"{skott_n} matcher i underlaget"
                + (f"; saknar {', '.join(saknas[:4])}" if saknas else ", ingen spelad match saknas"))]
    if pp_x:
        med = sum(abs(x) > 1e-9 for x in pp_x)
        ut.append(punkt("Istid i powerplay", med >= .3 * len(pp_x), f"{med} av {len(pp_x)} spelare"))
    ut.append(punkt("PP-poäng", pp_lage, "läget byggt" if pp_lage else "läget saknas"))
    if igar is not None:
        ut.append(punkt("Match dagen efter match", igar[0] == igar[1], f"{igar[0]} lag spelade i går"
                        + ("" if igar[0] == igar[1] else f", resultaten säger {igar[1]}")))
    ut.append(punkt("Kedjor", lag > 0 and kedjor == lag, f"{kedjor} av {lag} lag"))
    ut.append(punkt("Målvakter", True, f"{malvakter} av {lag} lag klara"))         # släpps under dagen: bara upplysning
    if skott:
        v = sum(m.get("modellversion") == "v5" for m in skott)
        h = sum(m.get("p_hojd") is not None for m in under)
        ut.append(punkt("Skottmodellens version", v == len(skott) and h == len(under), f"version 5 på {v} av {len(skott)} linjer"))
    ut.append(punkt("Unibets pris", all(m.get("p_unibet") is not None for m in par), f"{len(par)} utfall"))
    return ut + [_fel_punkt()]


def fotboll(matcher: list[dict], domarmatcher: int, domare: int, historik_saknas: list[str], senaste: str, bets: list,
            stat_saknas: list[str]) -> list[dict]:
    """matcher: analysens matcher (med odds när matchbilden finns); domare: matcher i E0/E1 med känd domare."""
    mb = sum(bool(m.get("odds")) for m in matcher)
    par = [b.meta for b in bets if b.meta.get("utfallstyp") in ("OT_OVER", "OT_UNDER", "OT_YES", "OT_NO")]
    ut = []
    if domarmatcher:
        ut.append(punkt("Domaren", domare > 0, f"{domare} av {domarmatcher} matcher i Premier League och Championship"))
    ut.append(punkt("Matchbilden", mb >= .5 * len(matcher), f"{mb} av {_antal(len(matcher), 'match', 'matcher')}"))
    ut.append(punkt("Resultat och statistik", not historik_saknas, ("alla spelade matcher " if not historik_saknas else "") + f"till och med {senaste}"
                    + (f"; saknar {', '.join(historik_saknas[:4])}" if historik_saknas else "")))
    kort = [m for m in par if str(m.get("familj")).startswith("fb_kort") and m["utfallstyp"] == "OT_UNDER"]
    if kort:             # kravet för kort under (variant 173)
        h = sum(m.get("p_hojd") is not None for m in kort)
        ut.append(punkt("Kort under med höjt antal", h == len(kort), f"{h} av {len(kort)} linjer"))
    ut.append(punkt("Statistiker", not stat_saknas, "alla" if not stat_saknas else "saknar " + ", ".join(stat_saknas)))
    ut.append(punkt("Unibets pris", all(m.get("p_unibet") is not None for m in par), f"{len(par)} utfall"))
    return ut + [_fel_punkt()]


def las(udata: Path) -> dict:
    try:
        d = json.loads((Path(udata) / FIL).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def spara(udata: Path, sport: str, punkter: list[dict], now: datetime | None = None) -> list[dict]:
    """Sparar sportens senaste kontroll och skriver ut bristerna. Returnerar bristerna."""
    now = now or datetime.now(timezone.utc)
    d = las(udata)
    d[sport] = dict(tid=now.isoformat(timespec="minutes"), punkter=punkter)
    Path(udata).mkdir(parents=True, exist_ok=True)
    (Path(udata) / FIL).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    brist = [p for p in punkter if not p["ok"]]
    print(f"Modellkoll {sport}: " + ("allt på plats." if not brist else
                                     "BRIST: " + "; ".join(f"{p['namn']} ({p['text']})" for p in brist)))
    return brist


def handelser(udata: Path, now: datetime) -> list[dict]:
    """Notiser: en per sport, brist och dag, från dagens analyser. NHL-källor som saknas eller står still räknas också."""
    udata, dag, ut = Path(udata), now.date().isoformat(), []
    for sport, namn in (("hockey", "Hockey"), ("fotboll", "Fotboll")):
        s = las(udata).get(sport) or {}
        if str(s.get("tid"))[:10] != dag:
            continue
        for p in s.get("punkter") or []:
            if not p.get("ok"):
                ut.append(dict(nyckel=f"modellkoll|{sport}|{p['namn']}|{dag}", titel=f"{namn}: modellen saknar underlag",
                               text=f"{p['namn']}: {p['text']}. Vänta med spelen tills det är rättat.", taggar="warning"))
    try:
        st = json.loads((udata / "nhl_hamtning_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if str(st.get("slut"))[:10] == dag:
        for f in list(st.get("saknade_spelarfiler") or []) + [f"{x} står still" for x in st.get("efter") or []]:
            ut.append(dict(nyckel=f"modellkoll|nhl|{f}|{dag}", titel="Hockey: underlag saknas", text=f"{f}.", taggar="warning"))
    return ut
