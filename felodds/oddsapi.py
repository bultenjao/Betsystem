"""Odds från The Odds API (licensierad oddstjänst; gratisnivå 500 anrop per månad).

Nyckeln läses från miljövariabeln ODDS_API_KEY eller från filen .env i repots rot. Den skrivs aldrig
ut, loggas aldrig och sparas aldrig i hämtade filer. Verktyget loggar aldrig in hos något spelbolag.

Kostnad per anrop = antal marknader x antal "regioner"; upp till 10 namngivna bolag räknas som en
region. Standard: 1 marknad (h2h) och 8 bolag = 1 anrop per hämtning (avsnitt 15).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

URL = "https://api.the-odds-api.com/v4/sports/icehockey_nhl/odds/"
REFERENS = "pinnacle"
SKARPA = ("pinnacle", "betfair_ex_eu", "matchbook")   # skarpa referenser (Pinnacle måste finnas med)
BORSER = ("betfair_ex_eu", "matchbook")
# Spelbara: de svenska bolag användaren kan spela hos (plan avsnitt 25). Tillsammans med de skarpa blir det 10 bolag,
# vilket är högsta antalet för ett anrop.
SPELBARA = ("unibet_se", "atg_se", "betsson", "betmgm_se", "expekt_se", "leovegas_se", "svenskaspel_se")
VISAS = ()
RESERVLISTA = ("pinnacle", "betfair_ex_eu", "matchbook", "unibet_se", "atg_se", "betsson", "betmgm_se", "expekt_se")
# Bara "featured markets" går att hämta för alla matcher i ett anrop. 1X2 i ordinarie tid (h2h_3_way) är en
# tilläggsmarknad som bara finns per match (/events/{id}/odds) och kostar då ett anrop per match. Svenska bolag ger
# ändå sin 1X2 under nyckeln h2h. Totalmål hämtas inte: de svenska bolagen gav inga (avsnitt 15).
MARKNADER = ("h2h",)
MIN_KVAR = 10          # hämta inte om färre anrop än så återstår denna månad
UA = {"User-Agent": "felodds-privat-analys/0.1"}


class OddsApiFel(RuntimeError):
    pass


def load_key(root: str | Path) -> str:
    key = os.environ.get("ODDS_API_KEY", "").strip()
    env = Path(root) / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "ODDS_API_KEY":
                key = v.strip().strip('"').strip("'")
    if not key:
        raise OddsApiFel("Ingen nyckel: lägg ODDS_API_KEY=... i filen .env i repots rot (filen är gitignorerad).")
    return key


def _get(url: str, params: dict, key: str, timeout: int = 30):
    q = urllib.parse.urlencode({"apiKey": key, **params})
    req = urllib.request.Request(url + "?" + q, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
            h = r.headers
    except urllib.error.HTTPError as e:   # meddelandet byggs själv så att nyckeln (i URL:en) aldrig visas
        orsak = {401: "nyckeln avvisades", 422: "felaktig fråga", 429: "för många anrop eller slut på kvoten"}
        try:   # tjänstens egen förklaring (svarets text innehåller aldrig nyckeln, men den rensas ändå bort)
            detalj = json.loads(e.read().decode("utf-8", "replace")).get("message", "")
        except Exception:
            detalj = ""
        detalj = detalj.replace(key, "***")[:200] if detalj else ""
        raise OddsApiFel(f"The Odds API svarade {e.code}: {orsak.get(e.code, 'okänt fel')}."
                         + (f" Tjänsten säger: {detalj}" if detalj else "")) from None
    except urllib.error.URLError as e:
        raise OddsApiFel(f"Kunde inte nå The Odds API ({e.reason}).") from None
    except (TimeoutError, OSError, ValueError) as e:      # tidsgräns, avbruten anslutning eller svar som inte är JSON
        raise OddsApiFel(f"Svaret från The Odds API gick inte att läsa ({type(e).__name__}).") from None
    kvot = dict(kvar=_int(h.get("x-requests-remaining")), anvant=_int(h.get("x-requests-used")),
                kostnad=_int(h.get("x-requests-last")))
    return data, kvot


def _url(sport: str | None, del_: str) -> str:
    """Adress för en sport (standard NHL). sport är tjänstens nyckel, t.ex. soccer_spain_la_liga."""
    if sport is None:
        return URL if del_ == "odds/" else URL.replace("/odds/", "/" + del_)
    if not sport.replace("_", "").isalnum():
        raise OddsApiFel("Ogiltig sportnyckel.")
    return f"https://api.the-odds-api.com/v4/sports/{sport}/{del_}"


def fetch(key: str, bookmakers=SKARPA + SPELBARA + VISAS, markets=MARKNADER, timeout: int = 30,
          sport: str | None = None) -> tuple[list, dict]:
    """Hämtar odds för en sport (standard NHL). Returnerar (data, kvot) där kvot = {kvar, anvant, kostnad}."""
    if len(bookmakers) > 10:
        raise OddsApiFel("Högst 10 bolag per hämtning (fler kostar en extra region).")
    return _med_reserv(lambda b: _get(_url(sport, "odds/"), {"bookmakers": ",".join(b), "markets": ",".join(markets),
                                                             "oddsFormat": "decimal", "dateFormat": "iso"}, key, timeout),
                       bookmakers)


def _med_reserv(anrop, bookmakers):
    """Kör anropet; avvisar tjänsten frågan (422, t.ex. ett okänt bolagsnamn) görs det om med den beprövade listan."""
    try:
        return anrop(bookmakers)
    except OddsApiFel as e:
        reserv = tuple(b for b in bookmakers if b in RESERVLISTA)
        if "422" not in str(e) or not reserv or reserv == tuple(bookmakers):
            raise
        print(f"Tjänsten avvisade bolagslistan ({str(e)[:120]}); hämtar med den tidigare listan.")
        return anrop(reserv)


def events(key: str, sport: str | None = None) -> list:
    """Kommande matcher för en sport (kostar inga anrop enligt tjänstens dokumentation)."""
    data, _ = _get(_url(sport, "events"), {"dateFormat": "iso"}, key)
    return data


def fetch_event(key: str, event_id: str, markets, bookmakers=SKARPA + SPELBARA + VISAS,
                sport: str | None = None) -> tuple[dict, dict]:
    """Odds för en match och valfria marknader (kostnad = antal marknader per 10 bolag)."""
    url = _url(sport, f"events/{urllib.parse.quote(event_id)}/odds")
    return _med_reserv(lambda b: _get(url, {"bookmakers": ",".join(b), "markets": ",".join(markets), "oddsFormat": "decimal",
                                            "dateFormat": "iso"}, key), bookmakers)


def _int(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def save_raw(data: list, kvot: dict, directory: str | Path, syfte: str) -> Path:
    """Sparar svaret (utan nyckel) som tidsstämplad fil, så att varje hämtning kan analyseras om."""
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    p = d / f"{now.strftime('%Y-%m-%dT%H%M%SZ')}_{syfte}.json"
    p.write_text(json.dumps(dict(hamtad=now.isoformat(timespec="seconds"), syfte=syfte, kvot=kvot, data=data),
                            ensure_ascii=False), encoding="utf-8")
    return p


def to_rows(data: list, hamtad: str) -> pd.DataFrame:
    """En rad per bolag, marknad och utfall."""
    rows = []
    for ev in data:
        for bk in ev.get("bookmakers", []):
            for mk in bk.get("markets", []):
                # 1X2 skickas av svenska bolag under nyckeln h2h; märk den redan här, innan utfall utan pris tas bort
                marknad = mk["key"]
                if marknad == "h2h" and any(o.get("name") == "Draw" for o in mk.get("outcomes", [])):
                    marknad = "h2h_3_way"
                for o in mk.get("outcomes", []):
                    if not o.get("price"):
                        continue
                    rows.append(dict(event_id=ev["id"], start=ev.get("commence_time"), home=ev.get("home_team"),
                                     away=ev.get("away_team"), bookmaker=bk["key"], market=marknad,
                                     outcome=o.get("name"), point=o.get("point"), price=float(o["price"]),
                                     last_update=mk.get("last_update") or bk.get("last_update"), hamtad=hamtad))
    return pd.DataFrame(rows, columns=["event_id", "start", "home", "away", "bookmaker", "market", "outcome", "point",
                                       "price", "last_update", "hamtad"])
