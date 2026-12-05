"""Snabb rättning av hockeyns spel direkt efter matchen (2026-12-05, användarens önskemål).

NHL-spelen rättades bara vid morgonanalysen och uppdateringen kl. 18 (`scripts/dagens.py`), alltså upp till ett dygn
efter matchen. Varje molnkörning (alla lägen) rättar nu öppna spel i spelboken och filboken vars matcher började för
minst `avgorande.VANTA_EFTER_START` sedan (cirka en halvtimme efter slutsignalen), direkt mot NHL:s öppna API: resultatet
ur /v1/score/{datum} och lagens skott på mål ur matchstatistiken (bara när matchen är officiell, gameState OFF).

Samma regler som förut (`avgorande.settle`); bara tidpunkten ändras. Spelarspel rättas fortfarande vid morgonanalysen
mot MoneyPucks spelarloggar, eftersom NHL:s matchstatistik bara har förkortade namn. Inga anrop när inget väntar.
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
FONSTER_H = 48              # äldre spel rättas vid morgonanalysen som förut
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
    """Öppna spel (eller kombos) där alla ben är lagmarknader och alla matcher började för minst 3 timmar sedan."""
    vanta = AV.VANTA_EFTER_START.to_pytimedelta()
    ut = []
    for s in spel:
        if s.get("utfall") is not None:
            continue
        ben = s.get("ben") or [s]
        starter = [_start(b) for b in ben]
        if any(t is None for t in starter) or any(b.get("familj") not in LAG_FAMILJER for b in ben):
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

    def boxskott(game_id: int):
        d = hamta(f"{BAS}/gamecenter/{int(game_id)}/boxscore")
        if d.get("gameState") != "OFF":
            return None
        return float(d["homeTeam"]["sog"]), float(d["awayTeam"]["sog"])

    gammal, AV.BOXSKOTT = AV.BOXSKOTT, boxskott
    n = 0
    try:
        for sb in bocker:
            valda = {id(s) for s in kandidater[id(sb)]}
            andrat = False
            for i, s in enumerate(sb.spel):
                if id(s) not in valda:
                    continue
                if s.get("ben"):
                    status, odds, why = AV.settle_combo(s, results, None)
                else:
                    (status, why), odds = AV.settle(s, results, None), None
                # lagens skott kräver NHL:s officiella statistik: utan den väntar spelet (MoneyPuck tas vid morgonanalysen)
                if status is None or "MoneyPuck" in str(why):
                    continue
                sb.avgor(i, status == "vann", status=status, forklaring=why, odds=odds)
                n += 1
                andrat = True
            if andrat:
                sb.save()
    finally:
        AV.BOXSKOTT = gammal
    return n
