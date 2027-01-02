"""Lagmärken på sidan: NHL-lagens loggor och fotbollslagens färger (användarens val 2026-12-06; bara visning).

NHL-loggorna visas direkt från NHL:s öppna bildserver (assets.nhle.com) i användarens webbläsare; inget sparas i repot.
Går bilden inte att hämta syns lagets förkortning på lagets färg i stället. Fotbollslagens klubbmärken hämtas en gång i
månaden från apifootball.com (`hamta`, ett anrop per liga, sparas som bildadresser i `data/fotboll_lagmarken.json`;
adresserna innehåller ingen nyckel) och visas från deras bildserver. Lag utan märke får en rund bricka med lagets
huvudfärg och en förkortning på tre bokstäver; okända lag får en färg som räknas fram ur namnet.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .livemodel import FULLNAME_TO_ABBR

NHL_LOGGA = "https://assets.nhle.com/logos/nhl/svg/{}_dark.svg"
KLUBBFIL = "fotboll_lagmarken.json"
KLUBB_DAGAR = 30
_BADGE = re.compile(r"https://apiv3\.apifootball\.com/badges/[\w.%-]+\.(?:png|jpe?g|svg)")
_KLUBB: dict[str, str] = {}          # nyckel (FOTBOLL-nyckel eller normaliserat namn) -> bildadress

NHL_FARG = {
    "ANA": "#F47A38", "BOS": "#FFB81C", "BUF": "#003087", "CGY": "#C8102E", "CAR": "#CE1126", "CHI": "#CF0A2C",
    "COL": "#6F263D", "CBJ": "#002654", "DAL": "#006847", "DET": "#CE1126", "EDM": "#FF4C00", "FLA": "#C8102E",
    "LAK": "#A2AAAD", "MIN": "#154734", "MTL": "#AF1E2D", "NSH": "#FFB81C", "NJD": "#CE1126", "NYI": "#00539B",
    "NYR": "#0038A8", "OTT": "#C52032", "PHI": "#F74902", "PIT": "#FCB514", "SJS": "#006D75", "SEA": "#99D9D9",
    "STL": "#002F87", "TBL": "#002868", "TOR": "#00205B", "UTA": "#71AFE5", "VAN": "#00205B", "VGK": "#B4975A",
    "WSH": "#C8102E", "WPG": "#041E42",
}

# Fotbollslag i de sex ligorna: nyckel (gemener, utan accenter, delsträng av lagnamnet) -> (färg, förkortning).
# Längre nycklar prövas först, så att "manchester city" går före "manchester".
FOTBOLL = {
    # Premier League
    "arsenal": ("#EF0107", "ARS"), "aston villa": ("#670E36", "AVL"), "bournemouth": ("#DA291C", "BOU"),
    "brentford": ("#E30613", "BRE"), "brighton": ("#0057B8", "BHA"), "burnley": ("#6C1D45", "BUR"),
    "chelsea": ("#034694", "CHE"), "crystal palace": ("#1B458F", "CRY"), "everton": ("#003399", "EVE"),
    "fulham": ("#CCCCCC", "FUL"), "leeds": ("#FFCD00", "LEE"), "liverpool": ("#C8102E", "LIV"),
    "manchester city": ("#6CABDD", "MCI"), "man city": ("#6CABDD", "MCI"), "manchester united": ("#DA291C", "MUN"),
    "man utd": ("#DA291C", "MUN"), "man united": ("#DA291C", "MUN"), "manchester utd": ("#DA291C", "MUN"), "newcastle": ("#241F20", "NEW"),
    "nottingham": ("#DD0000", "NFO"), "nott'm forest": ("#DD0000", "NFO"), "sunderland": ("#EB172B", "SUN"),
    "tottenham": ("#132257", "TOT"), "west ham": ("#7A263A", "WHU"), "wolverhampton": ("#FDB913", "WOL"),
    "wolves": ("#FDB913", "WOL"),
    # Championship
    "birmingham": ("#0000FF", "BIR"), "blackburn": ("#009EE0", "BLB"), "bristol city": ("#E21A23", "BRC"),
    "charlton": ("#D4021D", "CHA"), "coventry": ("#59CBE8", "COV"), "derby": ("#FFFFFF", "DER"),
    "hull": ("#F5A12D", "HUL"), "ipswich": ("#0033A0", "IPS"), "leicester": ("#003090", "LEI"),
    "middlesbrough": ("#E11B22", "MID"), "millwall": ("#001D5E", "MIL"), "norwich": ("#00A650", "NOR"),
    "oxford": ("#FFDD00", "OXF"), "portsmouth": ("#001489", "POR"), "preston": ("#FFFFFF", "PNE"),
    "qpr": ("#1D5BA4", "QPR"), "queens park": ("#1D5BA4", "QPR"), "sheffield united": ("#EE2737", "SHU"),
    "sheffield utd": ("#EE2737", "SHU"), "sheffield wednesday": ("#4A7BC2", "SHW"), "sheffield weds": ("#4A7BC2", "SHW"),
    "southampton": ("#D71920", "SOU"), "stoke": ("#E03A3E", "STK"), "swansea": ("#FFFFFF", "SWA"),
    "watford": ("#FBEE23", "WAT"), "west brom": ("#122F67", "WBA"), "wrexham": ("#D50032", "WRE"),
    "luton": ("#F78F1E", "LUT"), "plymouth": ("#00513B", "PLY"), "cardiff": ("#0070B5", "CAR"),
    "bolton": ("#263C7E", "BOL"), "lincoln": ("#E2001A", "LIN"),
    # La Liga
    "alaves": ("#0761AF", "ALA"), "athletic": ("#EE2523", "ATH"), "atletico": ("#CB3524", "ATM"), "atl madrid": ("#CB3524", "ATM"),
    "barcelona": ("#A50044", "BAR"), "betis": ("#00954C", "BET"), "celta": ("#8AC3EE", "CEL"),
    "elche": ("#05642C", "ELC"), "espanyol": ("#007FC8", "ESP"), "espanol": ("#007FC8", "ESP"), "getafe": ("#005999", "GET"),
    "girona": ("#CD2534", "GIR"), "levante": ("#B4053F", "LEV"), "mallorca": ("#E20613", "MLL"),
    "osasuna": ("#D91A21", "OSA"), "oviedo": ("#0047AB", "OVI"), "rayo": ("#E53027", "RAY"), "vallecano": ("#E53027", "RAY"),
    "real madrid": ("#FEBE10", "RMA"), "real sociedad": ("#0067B1", "RSO"), "sociedad": ("#0067B1", "RSO"), "sevilla": ("#D81E05", "SEV"),
    "valencia": ("#EE3524", "VAL"), "villarreal": ("#FFE667", "VIL"),
    "coruna": ("#0072CE", "DEP"), "santander": ("#00A651", "RAC"), "malaga": ("#0073CF", "MAL"),
    # Ligue 1
    "angers": ("#231F20", "ANG"), "auxerre": ("#0E4C92", "AUX"), "brest": ("#E30613", "BRS"),
    "le havre": ("#5DA9DD", "HAC"), "lens": ("#FFD700", "RCL"), "lille": ("#E01E13", "LIL"),
    "lorient": ("#F58113", "LOR"), "lyon": ("#1A3E8C", "OL"), "marseille": ("#2FAEE0", "OM"),
    "metz": ("#82012E", "MET"), "monaco": ("#E7202E", "ASM"), "nantes": ("#FCD405", "NAN"),
    "nice": ("#C8102E", "NIC"), "paris fc": ("#1E3A8A", "PFC"), "paris sg": ("#004170", "PSG"),
    "paris saint": ("#004170", "PSG"), "psg": ("#004170", "PSG"), "rennes": ("#E13327", "REN"),
    "strasbourg": ("#009FE3", "STR"), "troyes": ("#0054A6", "TRO"), "rennais": ("#E13327", "REN"), "toulouse": ("#5B2C83", "TFC"),
    # Serie A
    "atalanta": ("#1E71B8", "ATA"), "bologna": ("#1A2F48", "BOL"), "cagliari": ("#B01028", "CAG"),
    "como": ("#003DA5", "COM"), "cremonese": ("#C8102E", "CRE"), "fiorentina": ("#482E92", "FIO"),
    "genoa": ("#A6192E", "GEN"), "verona": ("#FFD200", "VER"), "inter": ("#0068A8", "INT"),
    "juventus": ("#FFFFFF", "JUV"), "lazio": ("#87D8F7", "LAZ"), "lecce": ("#FFED00", "LEC"),
    "ac milan": ("#FB090B", "MIL"), "milan": ("#FB090B", "MIL"), "napoli": ("#12A0D7", "NAP"),
    "parma": ("#FFD200", "PAR"), "pisa": ("#1E3A8A", "PIS"), "roma": ("#8E1F2F", "ROM"),
    "sassuolo": ("#00A752", "SAS"), "torino": ("#8A1E03", "TOR"), "udinese": ("#BBBBBB", "UDI"),
    # Bundesliga
    "augsburg": ("#BA3733", "FCA"), "union berlin": ("#EB1923", "FCU"), "bremen": ("#1D9053", "SVW"),
    "dortmund": ("#FDE100", "BVB"), "frankfurt": ("#E1000F", "SGE"), "freiburg": ("#E2001A", "SCF"),
    "hamburg": ("#0A3F86", "HSV"), "heidenheim": ("#E2001A", "FCH"), "hoffenheim": ("#1961B5", "TSG"),
    "koln": ("#ED1C24", "KOE"), "cologne": ("#ED1C24", "KOE"), "leipzig": ("#DD0741", "RBL"),
    "leverkusen": ("#E32221", "B04"), "mainz": ("#C3141E", "M05"), "monchengladbach": ("#1A1A1A", "BMG"),
    "gladbach": ("#1A1A1A", "BMG"), "bayern": ("#DC052D", "FCB"), "st. pauli": ("#624839", "STP"),
    "st pauli": ("#624839", "STP"), "stuttgart": ("#E32219", "VFB"), "wolfsburg": ("#65B32E", "WOB"),
    "schalke": ("#004D9D", "S04"), "elversberg": ("#000000", "SVE"),
}
_NYCKLAR = sorted(FOTBOLL, key=len, reverse=True)
_PREFIX = {"fc", "ac", "as", "sc", "sv", "vfb", "vfl", "tsg", "rc", "ogc", "afc", "cf", "ud", "cd", "rcd", "ssc", "us",
           "fk", "bk", "1.", "1", "real", "club", "stade", "olympique", "de", "le", "la", "sd", "ca", "sporting"}
_ALLMANNA = {"wanderers", "rovers", "city", "united", "town", "athletic", "albion", "county", "hotspur", "argyle",
             "wednesday", "athletico", "calcio", "town", "north", "end"}


def _norm(namn: str) -> str:
    t = unicodedata.normalize("NFKD", str(namn or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def _hashfarg(namn: str) -> str:
    h = int(hashlib.md5(_norm(namn).encode()).hexdigest()[:6], 16)
    return f"hsl({h % 360},55%,42%)"


def _kod(namn: str) -> str:
    ord_ = [o for o in re.split(r"[\s\-]+", _norm(namn)) if o and o not in _PREFIX and not o.isdigit()]
    # ortnamnet först: "Bolton Wanderers" blir BOL, inte WAN (2026-12-07); annars det längsta ordet som förut
    egna = [o for o in ord_ if o not in _ALLMANNA]
    huvud = (egna[0] if egna and len(egna[0]) >= 3 else max(ord_, key=len)) if ord_ else _norm(namn) or "?"
    return re.sub(r"[^a-z]", "", huvud)[:3].upper() or "?"


def _ljus(farg: str) -> bool:
    """Ljus bakgrund får mörk text. Gäller bara hex-färger; framräknade färger är medelmörka."""
    m = re.fullmatch(r"#([0-9A-Fa-f]{6})", farg)
    if not m:
        return False
    r, g, b = (int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b > 160


_FORKORTNING = ((r"^ath\.? madrid", "atletico madrid"),          # football-datas "Ath Madrid" är inte Bilbao (2027-01-02)
                (r"^ath\.? ", "athletic "), (r"^atl\.? madrid", "atletico madrid"), (r"^spurs$", "tottenham"),
                (r"^sheffield wed$", "sheffield wednesday"), (r"^dep\.? ", "deportivo "))


def _nyckel(namn: str) -> str:
    """Lagets nyckel: färg och kod ur FOTBOLL om namnet känns igen (så att "Man Utd" och "Manchester United" blir
    samma lag), annars det normaliserade namnet utan FC/AC m.m."""
    n = _norm(namn)
    for rx, ers in _FORKORTNING:          # apifootballs förkortningar
        n = re.sub(rx, ers, n)
    for k in _NYCKLAR:
        if k in n:
            return "|".join(FOTBOLL[k])
    return " ".join(o for o in n.split() if o not in _PREFIX and not o.isdigit())


_API: dict = {}


def ladda(udata: Path) -> int:
    """Läser in sparade klubbmärken (anropas när sidan byggs). Returnerar antal lag."""
    _KLUBB.clear()
    try:
        lag = json.loads((Path(udata) / KLUBBFIL).read_text(encoding="utf-8")).get("lag") or {}
    except (OSError, ValueError, AttributeError):
        return 0
    _API.clear()
    for namn, url in lag.items():
        if isinstance(url, str) and _BADGE.fullmatch(url):
            _KLUBB.setdefault(_nyckel(namn), url)
            _API.setdefault(_nyckel(namn), namn)
    return len(_KLUBB)


_TVETYDIG: dict = {}


def _TVETYDIGA() -> dict:
    """Normaliserat namn -> de lag (färg|kod) som har det bland sina alias."""
    if not _TVETYDIG:
        from .livelage import _norm
        for a, v in FOTBOLL.items():
            _TVETYDIG.setdefault(_norm(a), set()).add("|".join(v))
    return _TVETYDIG


def livenamn(*namn: str) -> list[str]:
    """Alla normaliserade namn ett lag kan ha i livekällan (2026-12-08): namnet självt, apifootballs stavning i
    klubbmärkesfilen och de kända kortnamnen i FOTBOLL. Livelistan skriver "West Brom" och "QPR" medan The Odds API
    skriver "West Bromwich Albion" och "Queens Park Rangers", så utan kortnamnen hittades inte matchen live."""
    from .livelage import _norm
    ut: set = set()
    for x in namn:
        x = str(x or "").strip()
        if not x:
            continue
        k = _nyckel(x)
        kand = [x, apinamn(x) or ""]
        ut.add(_norm(x))
        if "|" in k:
            kand += [a for a, v in FOTBOLL.items() if "|".join(v) == k]
        # ett kortnamn som flera lag delar ("Man City" och "Man United" blir båda "man") tas inte med: livekorten
        # matchar exakta namn först och får aldrig ta ett annat lags livedata (2026-12-08)
        ut |= {n for n in map(_norm, kand) if n and len(_TVETYDIGA().get(n, ())) < 2}
    return sorted(ut)


# Ord som skiljer lag i samma stad åt och som lagNorm/_norm stryker ("Manchester City"/"Manchester United",
# "Bristol City"/"Bristol Rovers", "Sheffield United"/"Sheffield Wednesday"). Livelistan omfattar alla pågående matcher
# i världen, så en lös namnjämförelse kunde ta fel match (granskningen 2026-12-08).
SKILJ = {"city", "united", "rovers", "wednesday", "town", "county", "albion", "wanderers", "rangers"}
_ERSATT = {"utd": "united", "wed": "wednesday"}
# dam-, ungdoms- och reservlag ("Arsenal W", "Liverpool U21", "Real Madrid II") får aldrig ta A-lagets livedata
_UNGDOM = re.compile(r"(^|[^a-z0-9])(w|women|fem|femenino|feminin|u1[5-9]|u2[0-3]|ii|b|res|reserves|youth)([^a-z0-9]|$)")


def _ord(namn: str) -> list[str]:
    s = unicodedata.normalize("NFKD", str(namn or "")).encode("ascii", "ignore").decode().lower()
    return [_ERSATT.get(o, o) for o in re.split(r"[^a-z0-9]+", s) if o]


def skilj(*namn: str) -> list[str]:
    """De skiljande orden (SKILJ) i alla namn laget kan ha: namnet, apifootballs stavning och kortnamnen i FOTBOLL.
    Ett namn i livekällan får bara ha skiljande ord ur den här listan."""
    ut: set = set()
    for x in namn:
        x = str(x or "").strip()
        if not x:
            continue
        kand = [x, apinamn(x) or ""]
        k = _nyckel(x)
        if "|" in k:
            kand += [a for a, v in FOTBOLL.items() if "|".join(v) == k]
        for n in kand:
            ut |= {o for o in _ord(n) if o in SKILJ}
    return sorted(ut)


def skilj_ok(namn: str, tillatna) -> bool:
    """Har namnet i livekällan bara skiljande ord som laget kan ha? ("Bristol Rovers" är inte "Bristol City")"""
    return all(o in set(tillatna) for o in _ord(namn) if o in SKILJ)


def ungdom(namn: str) -> bool:
    return bool(_UNGDOM.search(" ".join(_ord(namn))))


def apinamn(namn: str) -> str | None:
    """apifootballs namn på laget (ur klubbmärkesfilen), så att livedatan hittar rätt match även när
    The Odds API och apifootball stavar olika ("Man Utd" mot "Manchester United")."""
    return _API.get(_nyckel(str(namn or "")))


def hamta(lage: Path, now: datetime | None = None, anropa=None, nyckel: str | None = None) -> bool:
    """Hämtar klubbmärkena för de sex ligorna högst en gång i månaden (6 anrop). True om filen ändrades.

    Sparar bara lagnamn och bildadresser; nyckeln skrivs aldrig ut eller sparas. Kastar aldrig fel vidare.
    """
    now = now or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    gammal = {}
    try:
        gammal = json.loads((data / KLUBBFIL).read_text(encoding="utf-8"))
        if now - datetime.fromisoformat(gammal["tid"]) < timedelta(days=KLUBB_DAGAR) and gammal.get("lag"):
            return False
    except (OSError, ValueError, KeyError, TypeError):
        pass
    nyckel = nyckel if nyckel is not None else os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not nyckel:
        return False
    if anropa is None:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from apifootball_com_test import anropa
    from .startelva_live import LIGOR, _liga_id
    from .apifootball_ligor import har as api_har      # övriga ligors märken ligger kvar från tidigare (2026-12-14)
    nya = {}
    for liga in [x for x in LIGOR if api_har(x)]:
        lid = _liga_id(data, liga, nyckel, anropa)
        svar = anropa(nyckel, action="get_teams", league_id=lid) if lid else None
        for t in svar if isinstance(svar, list) else []:
            url = str(t.get("team_badge") or "").strip()
            namn = str(t.get("team_name") or "").strip()
            if namn and _BADGE.fullmatch(url) and nyckel not in url:
                nya[namn] = url
    if not nya:
        return False
    # Gamla märken behålls: på apifootballs gratisnivå svarar bara Championship (och Ligue 2), och de
    # andra ligornas lag får inte försvinna ur filen för det.
    gamla = gammal.get("lag") if isinstance(gammal, dict) else None
    lag = {k: v for k, v in (gamla or {}).items() if isinstance(k, str) and isinstance(v, str) and _BADGE.fullmatch(v)}
    lag.update(nya)
    (data / KLUBBFIL).write_text(json.dumps(dict(tid=now.isoformat(timespec="minutes"), lag=lag), ensure_ascii=False,
                                            indent=1), encoding="utf-8")
    return True


def info(namn: str) -> dict:
    """Färg, förkortning och bildadress (NHL-logga eller klubbmärke, om det finns) för ett lagnamn."""
    namn = str(namn or "").strip()
    abbr = FULLNAME_TO_ABBR.get(namn) or (namn if namn in NHL_FARG else None)     # även "CAR" (spelarloggarna)
    if abbr:
        return dict(farg=NHL_FARG.get(abbr, "#334155"), kod=abbr, logga=NHL_LOGGA.format(abbr), typ="nhl")
    k = _nyckel(namn)
    klubb = _KLUBB.get(k)
    if "|" in k:
        farg, kod = k.split("|", 1)
        return dict(farg=farg, kod=kod, logga=klubb, typ="klubb" if klubb else None)
    return dict(farg=_hashfarg(namn), kod=_kod(namn), logga=klubb, typ="klubb" if klubb else None)


def marke(namn: str, storlek: str = "") -> str:
    """Ett lagmärke som HTML: NHL-logga med förkortningen bakom, annars en färgad bricka."""
    i = info(namn)
    klass = "lm" + (f" {storlek}" if storlek else "") + (" ljus" if _ljus(i["farg"]) else "")
    stil = f"--lf:{i['farg']}"
    if i["logga"]:
        return (f"<span class='{klass} logga {i['typ']}' style='{stil}' data-k='{html.escape(i['kod'])}' aria-hidden='true'>"
                f"<img src='{html.escape(i['logga'])}' alt='' loading='lazy' decoding='async' referrerpolicy='no-referrer' "
                "onerror='this.remove()'></span>")
    return f"<span class='{klass}' style='{stil}' data-k='{html.escape(i['kod'])}' aria-hidden='true'></span>"


def matchkod(match: str, storlek: str = "") -> str:
    """"Hemma - Borta" kort: märke och förkortning per lag på en rad ("COL – WSH"); hela namnet som verktygstips."""
    hemma, sep, borta = str(match or "").partition(" - ")
    if not sep:
        return html.escape(str(match or ""))
    h, b = hemma.strip(), borta.strip()
    return (f"<span class='lmkod'><span class='lmlag' title='{html.escape(h)}'>{marke(h, storlek)}<b>{html.escape(info(h)['kod'])}</b></span>"
            f"<span class='lmsep'>–</span><span class='lmlag' title='{html.escape(b)}'><b>{html.escape(info(b)['kod'])}</b>{marke(b, storlek)}</span></span>")


def matchrad(match: str, storlek: str = "") -> str:
    """"Hemma - Borta" med lagmärken framför vardera laget, som HTML."""
    hemma, sep, borta = str(match or "").partition(" - ")
    if not sep:
        return html.escape(str(match or ""))
    return (f"<span class='lmrad'><span class='lmlag'>{marke(hemma, storlek)}<span>{html.escape(hemma.strip())}</span></span>"
            f"<span class='lmsep'>–</span><span class='lmlag'>{marke(borta, storlek)}<span>{html.escape(borta.strip())}</span></span></span>")
