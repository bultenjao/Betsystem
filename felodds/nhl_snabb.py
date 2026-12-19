"""Snabb rättning av hockeyns spel direkt efter matchen (2026-12-05, användarens önskemål).

NHL-spelen rättades bara vid morgonanalysen och uppdateringen kl. 18 (`scripts/dagens.py`), alltså upp till ett dygn
efter matchen. Varje molnkörning (alla lägen) rättar nu öppna spel i spelboken och filboken vars matcher började för
minst `avgorande.VANTA_EFTER_START` sedan (cirka en halvtimme efter slutsignalen), direkt mot NHL:s öppna API: resultatet
ur /v1/score/{datum} och lagens skott på mål ur matchstatistiken (bara när matchen är officiell, gameState OFF).

Samma regler som förut (`avgorande.settle`); bara tidpunkten ändras. Inga anrop när inget väntar.

Spelarspel (skott, poäng, assist, mål) rättas sedan 2026-12-14 också här (användarens önskemål: 15–20 minuter efter
matchen, så att korrigeringar hunnit göras): när NHL markerat matchen som officiell (gameState OFF) läses spelarnas
siffror ur matchstatistiken (boxscore) och de fullständiga namnen ur play-by-playens trupplista. Spelare som inte kan
identifieras entydigt rättas inte här utan vid morgonanalysen mot MoneyPuck som förut (där en spelare som inte spelade
ger insatsen tillbaka). Nattbevakningen `scripts/rattning_vakt.py` startar en körning när en sådan match blivit officiell.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import avgorande as AV
from .ingest import nhl_score_rader
from .spelbok import Spelbok

BOCKER = ("spelbok.json", "spelbok_mojliga.json")
LAG_FAMILJER = {"ml", "total_ot", "reg_1x2", "dnb_reg", "shots_team", "shots_total"}
SPELAR_FAMILJER = {"player_shots", "player_points", "player_assists", "player_goal", "player_pppoints"}
FAMILJER = LAG_FAMILJER | SPELAR_FAMILJER
FONSTER_H = 48              # äldre spel rättas vid morgonanalysen som förut
MIN_EFTER_START = timedelta(hours=2, minutes=15)   # ingen NHL-match är slut tidigare; OFF (officiell) avgör resten
BAS = "https://api-web.nhle.com/v1"


def _hamta(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "felodds-privat-analys/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _start(s: dict) -> datetime | None:
    try:
        t = pd.Timestamp(s.get("start"))
    except (TypeError, ValueError):
        return None
    if pd.isna(t):
        return None
    return (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).to_pydatetime()


def att_ratta(spel: list[dict], now: datetime) -> list[dict]:
    """Öppna spel (eller kombos) där alla ben går att rätta här och alla matcher började för minst 2 h 15 min sedan.

    Själva rättningen kräver dessutom att NHL markerat matchen som officiell (OFF) för skott och spelarspel."""
    vanta = MIN_EFTER_START
    ut = []
    for s in spel:
        if s.get("utfall") is not None:
            continue
        ben = s.get("ben") or [s]
        starter = [_start(b) for b in ben]
        if any(t is None for t in starter) or any(b.get("familj") not in FAMILJER for b in ben):
            continue
        if all(now - timedelta(hours=FONSTER_H) <= t <= now - vanta for t in starter):
            ut.append(s)
    return ut


def uppdatera(lage: Path, now: datetime | None = None, hamta=None) -> int:
    """Rättar färdiga NHL-spel i båda böckerna. Returnerar antal rättade. Kastar inte fel vidare för en enskild dag."""
    now = now or datetime.now(timezone.utc)
    hamta = hamta or _hamta
    data = Path(lage) / "data"
    bocker = [Spelbok.load(data / namn) for namn in BOCKER if (data / namn).exists()]
    kandidater = {id(sb): att_ratta(sb.spel, now) for sb in bocker}
    if not any(kandidater.values()):
        return 0
    # NHL:s datum är lokal tid i Nordamerika: hämta både UTC-dagen och dagen före
    dagar = sorted({(t - timedelta(days=d)).strftime("%Y-%m-%d") for lista in kandidater.values() for s in lista
                    for b in (s.get("ben") or [s]) for t in [_start(b)] for d in (0, 1)})
    rader = []
    for dag in dagar:
        try:
            rader += nhl_score_rader(hamta(f"{BAS}/score/{dag}"))
        except Exception as e:      # ett dygn som inte svarar får vänta till nästa körning
            print(f"NHL: resultaten för {dag} kunde inte hämtas ({type(e).__name__}).")
    if not rader:
        return 0
    results = pd.DataFrame(rader).drop_duplicates("game_id")

    boxar: dict[int, dict | None] = {}

    def box(game_id: int) -> dict | None:
        """Matchstatistiken, bara när matchen är officiell (OFF); hämtas högst en gång per körning och match."""
        gid = int(game_id)
        if gid not in boxar:
            try:
                d = hamta(f"{BAS}/gamecenter/{gid}/boxscore")
                boxar[gid] = d if d.get("gameState") == "OFF" else None
            except Exception as e:
                print(f"NHL: matchstatistiken för {gid} kunde inte hämtas ({type(e).__name__}).")
                boxar[gid] = None
        return boxar[gid]

    def boxskott(game_id: int):
        d = box(game_id)
        if d is None:
            return None
        return float(d["homeTeam"]["sog"]), float(d["awayTeam"]["sog"])

    spelar_ben = [b for lista in kandidater.values() for s in lista for b in (s.get("ben") or [s])
                  if b.get("familj") in SPELAR_FAMILJER]
    loggar = spelarloggar(results, spelar_ben, box, hamta) if spelar_ben else None

    gammal, AV.BOXSKOTT = AV.BOXSKOTT, boxskott
    gammal_vanta, AV.VANTA_EFTER_START = AV.VANTA_EFTER_START, pd.Timedelta(MIN_EFTER_START)
    n = 0
    try:
        for sb in bocker:
            valda = {id(s) for s in kandidater[id(sb)]}
            andrat = False
            for i, s in enumerate(sb.spel):
                if id(s) not in valda:
                    continue
                ben = s.get("ben") or [s]
                # ett spelarben som inte kan läsas säkert här väntar till morgonanalysen (MoneyPuck), hela spelet med det
                if any(b.get("familj") in SPELAR_FAMILJER and not _spelare_klar(b, results, loggar) for b in ben):
                    continue
                if s.get("ben"):
                    status, odds, why = AV.settle_combo(s, results, loggar)
                else:
                    (status, why), odds = AV.settle(s, results, loggar), None
                # lagens skott kräver NHL:s officiella statistik: utan den väntar spelet (MoneyPuck tas vid morgonanalysen)
                if status is None or "MoneyPuck" in str(why):
                    continue
                if s.get("familj") in SPELAR_FAMILJER and str(why).endswith(")"):
                    why = str(why)[:-1] + "; NHL)"
                sb.avgor(i, status == "vann", status=status, forklaring=why, odds=odds)
                n += 1
                andrat = True
            if andrat:
                sb.save()
    finally:
        AV.BOXSKOTT = gammal
        AV.VANTA_EFTER_START = gammal_vanta
    return n


def _spelare_klar(b: dict, results: pd.DataFrame, loggar: pd.DataFrame | None) -> bool:
    """Kan spelarbenet rättas säkert ur NHL:s statistik: matchen officiell och spelaren entydigt identifierad?"""
    if loggar is None or loggar.empty:
        return False
    g = AV.find_game(results, b.get("home"), b.get("away"), b.get("start"))
    if g is None:
        return False
    gl = loggar[loggar["gameId"] == g["game_id"]]
    if gl.empty:
        return False
    from .spelarlogg import match_names
    namn = b.get("deltagare") or ""
    return namn in match_names([namn], list(gl["namn"]))


def spelarloggar(results: pd.DataFrame, ben: list[dict], box, hamta) -> pd.DataFrame:
    """Spelarnas siffror i de officiella matcherna, i samma form som MoneyPucks loggar (gameId, namn, skott, poang,
    assist, mal, team). Namnen tas ur play-by-playens trupplista (boxscore har bara förkortade namn)."""
    rader = []
    spel_id = set()
    for b in ben:
        g = AV.find_game(results, b.get("home"), b.get("away"), b.get("start"))
        if g is not None:
            spel_id.add(int(g["game_id"]))
    for gid in sorted(spel_id):
        d = box(gid)
        if d is None:
            continue
        try:
            pbp = hamta(f"{BAS}/gamecenter/{gid}/play-by-play")
        except Exception as e:
            print(f"NHL: trupplistan för {gid} kunde inte hämtas ({type(e).__name__}).")
            continue
        namn = {r.get("playerId"): f"{(r.get('firstName') or {}).get('default', '')} {(r.get('lastName') or {}).get('default', '')}".strip()
                for r in pbp.get("rosterSpots") or []}
        from .ppmodell import kompakt, ppp_per_spelare
        k = kompakt(pbp)
        ppp = ppp_per_spelare(k) if k else {}
        per = d.get("playerByGameStats") or {}
        for sida, lag in (("homeTeam", d["homeTeam"].get("abbrev")), ("awayTeam", d["awayTeam"].get("abbrev"))):
            for grupp in ("forwards", "defense"):
                for x in (per.get(sida) or {}).get(grupp) or []:
                    fullt = namn.get(x.get("playerId"))
                    if not fullt:
                        continue
                    rader.append(dict(gameId=gid, namn=fullt, team=lag, skott=float(x.get("sog") or 0),
                                      mal=float(x.get("goals") or 0), assist=float(x.get("assists") or 0),
                                      poang=float(x.get("points") or 0),
                                      ppp=float(ppp.get(x.get("playerId"), 0)) if k else float("nan")))
    d = pd.DataFrame(rader, columns=["gameId", "namn", "team", "skott", "mal", "assist", "poang", "ppp"])
    return d
