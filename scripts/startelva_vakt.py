"""Bevakar startelvan inför matcher som systemet har gett fotbollssinglar på (plan avsnitt 46).

GitHub kan inte starta en körning vid ett valt klockslag. Den här körningen startar därför varje timme (och när en
vanlig körning ser en singel med avspark snart), tittar om någon singel har avspark inom HORISONT_MIN minuter och
väntar i så fall in matchen: från FORE_MIN minuter före avspark frågas källan var fjärde minut. När elvan finns startas
den vanliga körningen i läget inkorg, som sparar elvan och bygger om sidan. Finns ingen singel att bevaka avslutas
körningen direkt.

Bara information: ändrar aldrig vilka spel som väljs. Skriver ingenting till grenarna data och dashboard (det gör bara
den vanliga körningen). Nyckeln APIFOOTBALL_KEY och GitHubs token skrivs aldrig ut.

  python3 scripts/startelva_vakt.py kolla     # skriver bevaka=ja eller bevaka=nej (bara standardbiblioteket)
  python3 scripts/startelva_vakt.py vakta     # väntar in matcherna och startar den vanliga körningen
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HORISONT_MIN = 80           # singlar med avspark inom så många minuter bevakas av den här körningen
FORE_MIN = 32               # första frågan till källan så långt före avspark (källan har elvan 25–30 minuter före)
PAUS_S = 240                # mellan frågorna
SISTA_MIN = 2               # så nära avspark slutar bevakningen
FILER = ("fotboll_marknad.json", "fotboll_startelva.json", "fotboll_startelva_ligor.json")
HUVUD, VAKT = "dagens.yml", "startelva.yml"


def _tid(x) -> datetime:
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def ute(post: dict | None) -> bool:
    """Har källan startelvan för alla lag som spelet gäller?"""
    lag = (post or {}).get("lag") or []
    return bool(lag) and all(x.get("ute") for x in lag)


def kandidater(tips: list, elvor: dict, now: datetime, horisont: int = HORISONT_MIN) -> list[dict]:
    """Singlar vars match börjar inom horisonten och som saknar startelva, närmast avspark först."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from felodds.apifootball_ligor import har as api_har     # bara standardbiblioteket; ligor utan apifootball bevakas inte
    ut = []
    for t in tips or []:
        if t.get("liga") and not api_har(t.get("liga")):
            continue
        try:
            kvar = _tid(t["start"]) - now
        except (KeyError, ValueError, TypeError):
            continue
        if timedelta(minutes=SISTA_MIN) < kvar <= timedelta(minutes=horisont) and not ute(elvor.get(t.get("id"))):
            ut.append(t)
    return sorted(ut, key=lambda t: _tid(t["start"]))


def _api(metod: str, sokvag: str, token: str, kropp: dict | None = None, ra: bool = False, oppna=urllib.request.urlopen):
    """Anrop till GitHubs API. Returnerar (statuskod, text); (0, feltyp) om inget svar kom."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{sokvag}", method=metod,
        data=None if kropp is None else json.dumps(kropp).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "betsystem-startelva",
                 "Accept": "application/vnd.github.raw+json" if ra else "application/vnd.github+json"})
    try:
        with oppna(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, type(e).__name__


def hamta_fil(repo: str, namn: str, token: str, api=_api) -> str | None:
    """En fil ur data/ på grenen data, eller None om den saknas."""
    kod, text = api("GET", f"{repo}/contents/data/{namn}?ref=data", token, ra=True)
    return text if kod == 200 else None


def starta(repo: str, token: str, arbetsflode: str, inputs: dict | None = None, api=_api) -> bool:
    """Startar ett arbetsflöde på main (workflow_dispatch). True om GitHub tog emot det."""
    kod, _ = api("POST", f"{repo}/actions/workflows/{arbetsflode}/dispatches", token,
                 kropp=dict(ref="main", **({"inputs": inputs} if inputs else {})))
    return kod == 204


def las_lage(repo: str, token: str, mapp: Path, hamta=hamta_fil) -> tuple[list, dict]:
    """Hämtar lägets filer till mapp/data. Returnerar (tips, startelvor)."""
    data = Path(mapp) / "data"
    data.mkdir(parents=True, exist_ok=True)
    for namn in FILER:
        text = hamta(repo, namn, token)
        if text is not None:
            (data / namn).write_text(text, encoding="utf-8")
    return _las(data)


def _las(data: Path) -> tuple[list, dict]:
    def js(namn):
        try:
            return json.loads((data / namn).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return (js("fotboll_marknad.json").get("tips") or []), (js("fotboll_startelva.json").get("spel") or {})


def be_om_vakt(lage: Path, now: datetime | None = None, starta_=starta) -> bool:
    """Anropas av den vanliga körningen: startar bevakningen om en singel har avspark snart och saknar startelva."""
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GH_TOKEN", "")
    if not repo or not token or os.environ.get("GITHUB_ACTIONS") != "true":     # bara inifrån GitHubs körningar
        return False
    tips, elvor = _las(Path(lage) / "data")
    if not kandidater(tips, elvor, now or datetime.now(timezone.utc)):
        return False
    return starta_(repo, token, VAKT)


def vakta(mapp: Path, uppdatera, starta_huvud, nu=lambda: datetime.now(timezone.utc), sov=time.sleep, skriv=print) -> int:
    """Väntar in matcherna och startar den vanliga körningen när en startelva har kommit. Returnerar antal starter."""
    starter, ostartad, forsok = 0, False, 0
    while True:
        now = nu()
        tips, elvor = _las(Path(mapp) / "data")
        kvar = kandidater(tips, elvor, now)    # de som fått sin elva faller bort av sig själva
        if ostartad and forsok < 3:            # elvan kom, men den vanliga körningen gick inte att starta: försök igen
            forsok += 1
            if starta_huvud():
                starter, ostartad = starter + 1, False
        if not kvar:
            if ostartad and forsok < 3:
                sov(60)
                continue
            return starter
        forsta = _tid(kvar[0]["start"]) - timedelta(minutes=FORE_MIN)
        if now < forsta:                       # för tidigt att fråga: vänta in den närmaste matchen
            skriv(f"Väntar till {forsta:%H:%M} UTC ({kvar[0].get('match')}).")
            sov((forsta - now).total_seconds())
            continue
        try:
            uppdatera(mapp, now)
        except Exception as e:                 # källan svarade inte: försök igen vid nästa varv
            skriv(f"Källan kunde inte läsas ({type(e).__name__}).")
        _, elvor = _las(Path(mapp) / "data")
        nya = [t for t in kvar if ute(elvor.get(t.get("id")))]
        if nya:
            skriv(f"Startelvan är ute för {', '.join(str(t.get('match')) for t in nya)}.")
            if starta_huvud():
                starter += 1
            else:
                ostartad, forsok = True, 0
                skriv("Den vanliga körningen kunde inte startas; försöker igen.")
        sov(PAUS_S)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    lage = argv[0] if argv else "kolla"
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GH_TOKEN", "")
    if not repo or not token:
        print("bevaka=nej")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        tips, elvor = las_lage(repo, token, Path(tmp))
        if lage == "kolla":
            print("bevaka=ja" if kandidater(tips, elvor, datetime.now(timezone.utc)) else "bevaka=nej")
            return 0
        if not os.environ.get("APIFOOTBALL_KEY", "").strip():
            print("APIFOOTBALL_KEY saknas: ingen bevakning.")
            return 0
        sys.path.insert(0, str(ROOT))
        from felodds import startelva_live
        n = vakta(Path(tmp), startelva_live.uppdatera, lambda: starta(repo, token, HUVUD, dict(lage="inkorg")))
        print(f"Bevakningen klar: {n} start(er) av den vanliga körningen.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
