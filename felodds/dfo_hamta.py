"""Hämtar DailyFaceoffs sidor för startmålvakter och kedjor automatiskt (användarens beslut 2026-11-28).

DailyFaceoffs användarvillkor har inte gått att hitta. Deras robots.txt tillåter sidorna (bara /api/ och /cms/
är spärrade). Hämtningen är därför varsam: bara kvällens lag, en sida i taget med paus, ett namn som visar
vem som hämtar, och högst två körningar per dag (analys och uppdatering). Sidorna läses sedan av
felodds.dailyfaceoff precis som sparade sidor. Data: DailyFaceoff.com, privat och icke-kommersiellt bruk.
"""
from __future__ import annotations

import time
import urllib.error
import urllib.request
from pathlib import Path

from .livemodel import FULLNAME_TO_ABBR

BAS = "https://www.dailyfaceoff.com"
UA = {"User-Agent": "betsystem-privat-analys/1.0 (privat, icke-kommersiell; foljer robots.txt)"}
PAUS = 3.0
SLUG = {
    "ANA": "anaheim-ducks", "BOS": "boston-bruins", "BUF": "buffalo-sabres", "CGY": "calgary-flames",
    "CAR": "carolina-hurricanes", "CHI": "chicago-blackhawks", "COL": "colorado-avalanche",
    "CBJ": "columbus-blue-jackets", "DAL": "dallas-stars", "DET": "detroit-red-wings", "EDM": "edmonton-oilers",
    "FLA": "florida-panthers", "LAK": "los-angeles-kings", "MIN": "minnesota-wild", "MTL": "montreal-canadiens",
    "NSH": "nashville-predators", "NJD": "new-jersey-devils", "NYI": "new-york-islanders", "NYR": "new-york-rangers",
    "OTT": "ottawa-senators", "PHI": "philadelphia-flyers", "PIT": "pittsburgh-penguins", "SJS": "san-jose-sharks",
    "SEA": "seattle-kraken", "STL": "st-louis-blues", "TBL": "tampa-bay-lightning", "TOR": "toronto-maple-leafs",
    "UTA": "utah-mammoth", "VAN": "vancouver-canucks", "VGK": "vegas-golden-knights", "WSH": "washington-capitals",
    "WPG": "winnipeg-jets",
}


def urls(lag_namn) -> list[tuple[str, str]]:
    """(filnamn, url) för startmålvakter och kedjorna för lagen (fulla namn eller förkortningar)."""
    ut = [("startmalvakter.html", f"{BAS}/starting-goalies")]
    abbr = sorted({FULLNAME_TO_ABBR.get(n, n) for n in lag_namn} & set(SLUG))
    return ut + [(f"kedjor_{a}.html", f"{BAS}/teams/{SLUG[a]}/line-combinations") for a in abbr]


def hamta_urls(par: list[tuple[str, str]], katalog: str | Path, paus: float = PAUS,
               oppna=urllib.request.urlopen) -> list[Path]:
    """Hämtar (filnamn, url)-paren till katalog/. Fel på en sida stoppar inte resten."""
    k = Path(katalog)
    k.mkdir(parents=True, exist_ok=True)
    sparade = []
    for i, (namn, url) in enumerate(par):
        if not url.startswith(BAS + "/") or "/api/" in url or "/cms/" in url:   # bara tillåtna sidor
            continue
        if i:
            time.sleep(paus)
        try:
            with oppna(urllib.request.Request(url, headers=UA), timeout=20) as r:
                (k / namn).write_bytes(r.read())
            sparade.append(k / namn)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"DailyFaceoff: {namn} kunde inte hämtas ({getattr(e, 'reason', e)}).")
    return sparade


def hamta(lag_namn, katalog: str | Path, paus: float = PAUS, oppna=urllib.request.urlopen) -> list[Path]:
    """Hämtar startmålvakter och kedjor för lagen till katalog/. Returnerar sparade filer."""
    return hamta_urls(urls(lag_namn), katalog, paus, oppna)
