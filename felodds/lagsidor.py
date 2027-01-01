"""Fliken Lag (2026-12-10, användarens val; bara visning, påverkar inga sannolikheter, spel eller rättningar).

Hockey: NHL-tabellen per division och wildcard (`hamta_nhl` i molnkörningen sparar `data/nhl_tabell.json` ur NHL:s öppna
`/v1/standings/{datum}`; sidan hämtar en färsk tabell när fliken öppnas). Ett tryck på ett lag öppnar lagsidan: placering,
svit och form, nästa match och de tio senaste (NHL:s spelschema), våra spel i lagets matcher (pappersböckerna) och bästa
spelarna och målvakterna (NHL:s lagstatistik). Spelschemat och spelarna hämtas i webbläsaren när lagsidan öppnas.

Fotboll: en ruta per liga med ligans logga; ett tryck ger tabellen, räknad ur football-datas fil för den pågående
säsongen, och ett tryck på ett lag ger lagsidan: snitt per match (mål, skott, skott på mål, hörnor, kort), de tio senaste,
nästa match, våra spel och bästa spelarna. Ligornas loggor och spelarna hämtas en gång i veckan från apifootball.com
(`hamta_fotboll`, sju anrop; bara namn, siffror och bildadresser sparas, aldrig nyckeln).
"""
from __future__ import annotations

import csv
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

NHL_FIL = "nhl_tabell.json"
FB_FIL = "fotboll_lagsidor.json"
FB_DAGAR = 7
NHL_URL = "https://api-web.nhle.com/v1/standings/{}"
_BILD = re.compile(r"https://apiv3\.apifootball\.com/[\w./%-]+\.(?:png|jpe?g|svg)")


def _las(p: Path):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _hamta_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "felodds/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def nhl_dag(now: datetime) -> str:
    """NHL:s speldag (östkusttid, ungefär): datumet tio timmar före UTC."""
    return (now - timedelta(hours=10)).date().isoformat()


def sasong(dag: str) -> str:
    """"2026-12-10" -> "20262027"."""
    a, m = int(dag[:4]), int(dag[5:7])
    return f"{a}{a + 1}" if m >= 7 else f"{a - 1}{a}"


def _d(x) -> str:
    return str((x or {}).get("default") or "") if isinstance(x, dict) else str(x or "")


def nhl_rader(standings: list) -> list[dict]:
    """NHL:s tabellrader i kort form (samma fält som webbläsaren läser ur en färsk tabell)."""
    ut = []
    for s in standings or []:
        ab = _d(s.get("teamAbbrev"))
        if not ab:
            continue
        ut.append(dict(
            ab=ab, namn=_d(s.get("teamName")), kort=_d(s.get("teamCommonName")), konf=str(s.get("conferenceName") or ""),
            div=str(s.get("divisionName") or ""), m=s.get("gamesPlayed", 0), v=s.get("wins", 0), f=s.get("losses", 0),
            ofl=s.get("otLosses", 0), gm=s.get("goalFor", 0), im=s.get("goalAgainst", 0), p=s.get("points", 0),
            rw=s.get("regulationWins", 0), ppct=s.get("pointPctg", 0), divpos=s.get("divisionSequence", 0),
            konfpos=s.get("conferenceSequence", 0), ligapos=s.get("leagueSequence", 0), wc=s.get("wildcardSequence", 0),
            svit=f"{s.get('streakCode') or ''}{s.get('streakCount') or ''}",
            l10=[s.get("l10Wins", 0), s.get("l10Losses", 0), s.get("l10OtLosses", 0)],
            hem=[s.get("homeWins", 0), s.get("homeLosses", 0), s.get("homeOtLosses", 0)],
            borta=[s.get("roadWins", 0), s.get("roadLosses", 0), s.get("roadOtLosses", 0)]))
    return ut


def hamta_nhl(lage: Path, now: datetime | None = None, hamta=None) -> bool:
    """Hämtar NHL-tabellen (ett anrop mot NHL:s öppna API). True om filen ändrades. Kastar aldrig fel vidare."""
    now = now or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    dag = nhl_dag(now)
    try:
        svar = (hamta or _hamta_json)(NHL_URL.format(dag))
        rader = nhl_rader(svar.get("standings") if isinstance(svar, dict) else None)
    except Exception:
        return False
    if len(rader) < 20:
        return False
    gammal = _las(data / NHL_FIL) or {}
    if gammal.get("lag") == rader and gammal.get("datum") == dag:
        return False
    data.mkdir(parents=True, exist_ok=True)
    (data / NHL_FIL).write_text(json.dumps(dict(tid=now.isoformat(timespec="minutes"), datum=dag, sasong=sasong(dag),
                                                lag=rader), ensure_ascii=False), encoding="utf-8")
    return True


# ---------------------------------------------------------------- våra spel per lag

def _spel_rad(x: dict, sport: str) -> dict:
    from .dashboard import _rubrik
    return dict(rubrik=_rubrik(x), match=str(x.get("match") or ""), odds=float(x.get("odds") or 0),
                status=str(x.get("status") or "oppen"), start=str(x.get("start") or x.get("tid") or ""),
                faktiskt=x.get("faktiskt"), kombo=False)


def _bocker(udata: Path, sport: str) -> list[dict]:
    """Visade tips (singlar och kombos) i pappersböckerna, som (home, away, rad)."""
    from .pappersbok import dold
    namn = ("spelbok_mojliga.json",) if sport == "hockey" else ("spelbok_fotboll.json",)
    ut = []
    for n in namn:
        bok = _las(Path(udata) / n) or {}
        for x in bok.get("spel") or [] if isinstance(bok, dict) else []:
            if dold(x):
                continue
            if x.get("niva") == "kombo":
                ben = x.get("ben") or []
                for b in ben:
                    r = _spel_rad(b, sport)
                    r.update(kombo=True, odds=float(x.get("odds") or 0), status=str(x.get("status") or "oppen"),
                             ben=len(ben))
                    ut.append((str(b.get("home") or ""), str(b.get("away") or ""), r))
            elif x.get("tips"):
                ut.append((str(x.get("home") or ""), str(x.get("away") or ""), _spel_rad(x, sport)))
    return ut


def spel_per_lag(udata: Path, sport: str, nyckel) -> dict:
    """Lagets nyckel -> våra visade spel i lagets matcher (nyast först, högst 12)."""
    ut: dict = {}
    for h, a, r in _bocker(udata, sport):
        for lag in {nyckel(h), nyckel(a)} - {None, ""}:
            ut.setdefault(lag, []).append(r)
    return {k: sorted(v, key=lambda r: r["start"], reverse=True)[:12] for k, v in ut.items()}


def _nhl_nyckel(namn: str) -> str | None:
    from . import lagmarken as LM
    i = LM.info(namn)
    return i["kod"] if i.get("typ") == "nhl" else None


def nhl_data(udata: Path) -> dict:
    """Det som bäddas in på sidan för hockeyns Lag-flik."""
    from . import spelarstats as SPS
    t = _las(Path(udata) / NHL_FIL) or {}
    sp = SPS.sida(udata)
    try:
        sps = SPS.spel_per_spelare(udata, sp)
    except Exception:
        sps = {}
    return dict(tid=t.get("tid"), datum=t.get("datum"), sasong=t.get("sasong"), lag=t.get("lag") or [],
                spel=spel_per_lag(udata, "hockey", _nhl_nyckel), spelartid=sp.get("tid"), spelarspel=sps)


# ---------------------------------------------------------------- fotboll

def _tal(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _csv(p: Path) -> list[dict]:
    for kod in ("utf-8-sig", "latin-1"):
        try:
            with open(p, encoding=kod, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
        except OSError:
            return []
    return []


def _datum(s: str) -> str:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except (TypeError, ValueError):
            pass
    return ""


def _senaste_fil(mapp: Path, liga: str) -> Path | None:
    filer = sorted(Path(mapp).glob(f"{liga}_*.csv"), key=lambda f: f.stem.split("_")[1][:2])
    return filer[-1] if filer else None


STATS = (("mal", "FTHG", "FTAG"), ("skott", "HS", "AS"), ("sot", "HST", "AST"), ("hornor", "HC", "AC"))


def _kompakt(m: dict) -> list:
    """En match som lista: [datum, motståndare, hemma 1/0, gjorda, insläppta, skott, skott mot, skott på mål,
    skott på mål mot, hörnor, hörnor mot, kort, kort mot] (None där källan saknar siffran)."""
    ut = [m["d"], m["mot"], 1 if m["h"] else 0, m["gm"], m["im"]]
    for k in ("skott", "sot", "hornor", "kort"):
        ut += m.get(k) or [None, None]
    return ut


def liga_tabell(rader: list[dict]) -> tuple[list, dict, dict]:
    """Tabellens ordning (lagnycklar), per-lag-data och lagmärken (namn -> HTML) ur en säsongsfil från football-data."""
    from . import lagmarken as LM
    lag: dict = {}
    matcher = []
    for r in rader:
        h, a = (r.get("HomeTeam") or "").strip(), (r.get("AwayTeam") or "").strip()
        hg, ag = _tal(r.get("FTHG")), _tal(r.get("FTAG"))
        if not h or not a or hg is None or ag is None:
            continue
        matcher.append((_datum(r.get("Date") or ""), h, a, int(hg), int(ag), r))
    matcher.sort(key=lambda m: m[0])
    for dag, h, a, hg, ag, r in matcher:
        for namn, hemma, gm, im in ((h, True, hg, ag), (a, False, ag, hg)):
            L = lag.setdefault(namn, dict(namn=namn, m=0, v=0, o=0, f=0, gm=0, im=0, hem=[0, 0, 0], borta=[0, 0, 0],
                                          summa={}, n={}, matcher=[]))
            res = "V" if gm > im else "O" if gm == im else "F"
            L["m"] += 1
            L[{"V": "v", "O": "o", "F": "f"}[res]] += 1
            L["gm"] += gm
            L["im"] += im
            (L["hem"] if hemma else L["borta"])["VOF".index(res)] += 1
            mot = a if hemma else h
            rad = dict(d=dag, mot=mot, h=hemma, gm=gm, im=im, r=res)
            for k, hk, ak in STATS[1:]:
                egen, deras = _tal(r.get(hk if hemma else ak)), _tal(r.get(ak if hemma else hk))
                if egen is not None and deras is not None:
                    rad[k] = [int(egen), int(deras)]
            kh = [_tal(r.get(x)) for x in (("HY", "HR") if hemma else ("AY", "AR"))]
            ka = [_tal(r.get(x)) for x in (("AY", "AR") if hemma else ("HY", "HR"))]
            if None not in kh and None not in ka:
                rad["kort"] = [int(kh[0] + kh[1]), int(ka[0] + ka[1])]
            rad["mal"] = [gm, im]
            for k in ("mal", "skott", "sot", "hornor", "kort"):
                if k in rad:
                    s = L["summa"].setdefault(k, [0, 0])
                    s[0] += rad[k][0]
                    s[1] += rad[k][1]
                    L["n"][k] = L["n"].get(k, 0) + 1
            L["matcher"].append(rad)
    tabell = sorted(lag.values(), key=lambda L: (-(3 * L["v"] + L["o"]), -(L["gm"] - L["im"]), -L["gm"], L["namn"]))
    ut_lag = {}
    for i, L in enumerate(tabell, 1):
        k = LM._nyckel(L["namn"])
        snitt = {s: [round(v[0] / L["n"][s], 1), round(v[1] / L["n"][s], 1)] for s, v in L["summa"].items() if L["n"].get(s)}
        ut_lag[k] = dict(namn=L["namn"], pos=i, m=L["m"], v=L["v"], o=L["o"], f=L["f"], gm=L["gm"], im=L["im"],
                         p=3 * L["v"] + L["o"], hem=L["hem"], borta=L["borta"], snitt=snitt,
                         senaste=[_kompakt(m) for m in L["matcher"][-10:][::-1]],
                         form="".join(m["r"] for m in L["matcher"][-5:]))
    ordning = [LM._nyckel(L["namn"]) for L in tabell]
    return ordning, ut_lag, {L["namn"]: LM.marke(L["namn"]) for L in tabell}


def _nasta(kommande: dict, liga: str, nyckel: str, now: datetime) -> dict | None:
    from . import lagmarken as LM
    bast = None
    for m in (kommande.get("fotboll") or {}).get(liga) or []:
        try:
            t = datetime.fromisoformat(str(m.get("start")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if t < now:
            continue
        h, a = str(m.get("home") or ""), str(m.get("away") or "")
        if nyckel in (LM._nyckel(h), LM._nyckel(a)) and (bast is None or t < bast[0]):
            hemma = LM._nyckel(h) == nyckel
            mot = a if hemma else h
            bast = (t, dict(start=t.isoformat(timespec="minutes"), mot=mot, h=hemma, marke=LM.marke(mot)))
    return bast[1] if bast else None


_ORDALIAS = {"espanol": "espanyol"}


def _ord(namn: str) -> set:
    from . import lagmarken as LM
    return {_ORDALIAS.get(o, o) for o in LM._norm(namn).split() if len(o) > 2 and o not in ("club", "real", "city")}


def _spelare_ord(namn: str, spelare: dict) -> list:
    """Reserv när lagnyckeln inte känner igen laget: football-datas namn ("Sociedad", "Vallecano", "Bolton") ska finnas
    som ord i apifootballs namn ("Real Sociedad", "Rayo Vallecano", "Bolton Wanderers"), och bara ett lag får passa."""
    egna = _ord(namn)
    if not egna:
        return []
    traff = [v for n, v in spelare.items() if egna <= _ord(n)]
    return traff[0] if len(traff) == 1 else []


def fotboll_data(udata: Path, now: datetime | None = None) -> dict:
    """Det som bäddas in på sidan för fotbollens Lag-flik: en post per liga med tabell och lag."""
    from . import lagmarken as LM
    from .fotbollsfiler import LIGANAMN
    now = now or datetime.now(timezone.utc)
    udata = Path(udata)
    extra = _las(udata / FB_FIL) or {}
    kommande = _las(udata / "kommande.json") or {}
    spel = spel_per_lag(udata, "fotboll", LM._nyckel)
    ligor = []
    for kod in ("E0", "E1", "SP1", "D1", "F1"):      # Serie A borttagen 2026-12-19
        f = _senaste_fil(udata / "fotboll_historik", kod)
        rader = _csv(f) if f else []
        if rader:          # omgången som football-data ännu inte har (2027-01-01)
            from .fotboll_luckor import csv_rader
            rader += csv_rader(f.parent, kod, f.stem.split("_")[1], {(r.get("HomeTeam"), r.get("AwayTeam")) for r in rader})
        if not rader:
            continue
        ordning, lag, marken = liga_tabell(rader)
        if not ordning:
            continue
        spelare = (extra.get("spelare") or {}).get(kod) or {}
        sp_nyckel = {LM._nyckel(n): v for n, v in spelare.items()}
        for k, L in lag.items():
            L["spel"] = spel.get(k, [])
            L["nasta"] = _nasta(kommande, kod, k, now)
            L["spelare"] = sp_nyckel.get(k) or _spelare_ord(L["namn"], spelare)
            if L["nasta"]:
                marken.setdefault(L["nasta"]["mot"], L["nasta"].pop("marke"))
            else:
                L.pop("nasta")
        senast = max((m[0] for L in lag.values() for m in L["senaste"]), default="")
        ligor.append(dict(kod=kod, namn=LIGANAMN.get(kod, kod), logga=(extra.get("loggor") or {}).get(kod),
                          land={"E0": "England", "E1": "England", "SP1": "Spanien", "I1": "Italien", "D1": "Tyskland",
                                "F1": "Frankrike"}[kod], senast=senast, ordning=ordning, lag=lag, marken=marken))
    return dict(ligor=ligor)


def _int(x) -> int:
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return 0


def toppspelare(players: list) -> list[dict]:
    """De bästa utespelarna (mål plus assist) och målvakten med flest matcher ur apifootballs truppsvar."""
    ute, mv = [], []
    for p in players or []:
        if not isinstance(p, dict):
            continue
        namn = str(p.get("player_name") or "").strip()
        if not namn:
            continue
        bild = str(p.get("player_image") or "").strip()
        r = dict(namn=namn, nr=str(p.get("player_number") or ""), typ=str(p.get("player_type") or ""),
                 m=_int(p.get("player_match_played")), mal=_int(p.get("player_goals")),
                 ass=_int(p.get("player_assists")), bild=bild if _BILD.fullmatch(bild) else "")
        if r["m"] <= 0:
            continue
        (mv if "goal" in r["typ"].lower() else ute).append(r)
    ute.sort(key=lambda r: (-(r["mal"] + r["ass"]), -r["mal"], -r["m"]))
    mv.sort(key=lambda r: -r["m"])
    return [r for r in ute[:5] if r["mal"] + r["ass"] > 0] + mv[:1]


def hamta_fotboll(lage: Path, now: datetime | None = None, anropa=None, nyckel: str | None = None) -> bool:
    """Ligornas loggor och lagens bästa spelare, högst en gång i veckan (sju anrop). Kastar aldrig fel vidare."""
    now = now or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    gammal = _las(data / FB_FIL) or {}
    try:
        if now - datetime.fromisoformat(gammal["tid"]) < timedelta(days=FB_DAGAR):
            return False
    except (KeyError, TypeError, ValueError):
        pass
    nyckel = nyckel if nyckel is not None else os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not nyckel:
        return False
    try:
        if anropa is None:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
            from apifootball_com_test import anropa
        from .startelva_live import LIGOR, _liga_id
        from .apifootball_ligor import har as api_har  # övriga ligors loggor och spelare ligger kvar (2026-12-14)
        ider = {kod: _liga_id(data, kod, nyckel, anropa) for kod in LIGOR if api_har(kod)}
        loggor = dict(gammal.get("loggor") or {})
        alla = anropa(nyckel, action="get_leagues")
        for x in alla if isinstance(alla, list) else []:
            for kod, lid in ider.items():
                url = str(x.get("league_logo") or "").strip()
                if lid and str(x.get("league_id")) == lid and _BILD.fullmatch(url) and nyckel not in url:
                    loggor[kod] = url
        spelare = dict(gammal.get("spelare") or {})
        for kod, lid in ider.items():
            svar = anropa(nyckel, action="get_teams", league_id=lid) if lid else None
            lag = {}
            for t in svar if isinstance(svar, list) else []:
                namn = str(t.get("team_name") or "").strip()
                topp = [r for r in toppspelare(t.get("players")) if nyckel not in r["bild"]]
                if namn and topp:
                    lag[namn] = topp
            if lag:
                spelare[kod] = lag
    except Exception:
        return False
    if not loggor and not spelare:
        return False
    (data / FB_FIL).write_text(json.dumps(dict(tid=now.isoformat(timespec="minutes"), loggor=loggor, spelare=spelare),
                                          ensure_ascii=False), encoding="utf-8")
    return True
