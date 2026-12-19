"""Datainläsning.

- Kambi-JSON (t.ex. Unibets oddsfiler) som DU har laddat ner manuellt. Verktyget hämtar aldrig
  något från spelbolagens sidor och automatiserar inget mot spelkonton.
- Ögonblicksbilder av odds sparas med tidsstämpel, så att CLV kan mätas framåt.
- MoneyPuck (lag per match) och NHL:s öppna API-JSON (schema/resultat) för historik.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


# ------------------------------------------------------------------ Kambi
MAX_ODDS = 1000.0     # odds utanför (1, MAX_ODDS] är inte spelbara och räknas som fel i filen


def read_kambi(path: str | Path) -> pd.DataFrame:
    """Läser en Kambi-fil. Trasiga erbjudanden och utfall med orimliga odds eller linjer hoppas över."""
    d = json.loads(Path(path).read_text(encoding="utf-8-sig", errors="ignore"))
    ev = {e["id"]: e for e in d.get("events", []) if isinstance(e, dict) and "id" in e}
    rows = []
    for o in d.get("betOffers", []):
        try:
            e = ev.get(o["eventId"], {})
            crit = o["criterion"]
            for x in o["outcomes"]:
                if x.get("status", "OPEN") != "OPEN" or "odds" not in x:
                    continue
                odds = float(x["odds"]) / 1000
                linje = float(x["line"]) / 1000 if "line" in x else np.nan
                if not (1.0 < odds <= MAX_ODDS) or (linje == linje and abs(linje) > 1000):
                    continue
                rows.append(dict(
                    event_id=o["eventId"], home=e.get("homeName"), away=e.get("awayName"), start=e.get("start"),
                    kriterium=crit.get("label"), kriterium_en=crit.get("englishLabel", crit.get("label")),
                    typ=o["betOfferType"]["id"], deltagare=x.get("participant", ""), val=x.get("englishLabel", x.get("label")),
                    val_sv=x.get("label"), utfallstyp=x.get("type"), linje=linje,
                    odds=odds, andrad=x.get("changedDate"), offer_id=o["id"],
                ))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue      # ett trasigt erbjudande får inte stoppa resten av filen
    return pd.DataFrame(rows)


def save_snapshot(df: pd.DataFrame, directory: str | Path, source: str) -> Path:
    """Sparar en tidsstämplad ögonblicksbild (append) för senare CLV-mätning."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    out = directory / "odds_snapshots.csv"
    df = df.copy()
    df["hamtad"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    df["kalla"] = source
    df.to_csv(out, mode="a", header=not out.exists(), index=False)
    return out


# Mappning av Kambis engelska kriterier till modellens marknader.
_RULES = [
    (r"^Match Odds - Regular Time$", "reg_1x2"),
    (r"^Moneyline - Including Overtime and penalty shootout$", "ml"),
    (r"^Draw No Bet - Regular Time$", "dnb_reg"),
    (r"^Double Chance - Regular Time$", "dc_reg"),
    (r"^Total Goals - Regular Time$", "total_reg"),
    (r"^Total Goals - Including Overtime and Penalty Shootout$", "total_ot"),
    (r"^Total Goals by (.+) - Regular Time$", "team_total_reg"),
    (r"^Total Goals by (.+) - Including Overtime and Penalty Shootout$", "team_total_ot"),
    (r"^Puck Line - Regular Time$", "handicap_reg"),
    (r"^Puck Line - Including Overtime and Penalty Shootout$", "handicap_ot"),
    (r"^Both Teams To Score - Regular Time$", "btts_reg"),
    (r"^Match to reach Overtime$", "to_ot"),
    (r"^Total Shots on Goal - Including Overtime$", "shots_total"),
    (r"^Total Shots on Goal by (.+) - Including Overtime$", "shots_team"),
    (r"^Total Power Play Goals - Including Overtime$", "ppg_total"),
    (r"^Total Power Play Goals by (.+) - Including Overtime$", "ppg_team"),
    (r"^Player's shots on goal - Including Overtime$", "player_shots"),
    (r"^Player to score at least (\d) points - Including Overtime$", "player_points"),
    (r"^Player to record at least (\d) assists - Including Overtime$", "player_assists"),
    (r"^To score - Including Overtime$", "player_goal"),
    (r"^Player To score at least 1 Power Play Points\s+-\s+Including Overtime$", "player_pppoints"),   # avsnitt 64
]


def classify_market(label_en: str) -> tuple[str | None, str | None]:
    for pat, key in _RULES:
        m = re.match(pat, label_en or "")
        if m:
            return key, (m.group(1) if m.groups() else None)
    return None, None


# --------------------------------------------------------------- MoneyPuck
# MoneyPucks lagkoder som skiljer sig från NHL:s triCode.
MONEYPUCK_TEAM_CODES = {"L.A": "LAK", "N.J": "NJD", "S.J": "SJS", "T.B": "TBL"}


def moneypuck_games(path: str | Path) -> pd.DataFrame:
    """Läser MoneyPucks 'all_teams.csv' (lag per match) och gör en rad per match.

    Data: MoneyPuck.com, fritt för icke-kommersiellt bruk med kreditering.
    Observera: målen här gäller hela matchen (förlängning ingår, straffar inte). Resultat i
    ordinarie tid och förlängningstyp hämtas från NHL:s schema (nhl_schedule_games) och slås ihop på gameId.
    """
    df = pd.read_csv(path)
    df = df[df["situation"] == "all"]
    keep = {"gameId": "game_id", "gameDate": "date", "playerTeam": "team", "opposingTeam": "opp", "home_or_away": "ha",
            "season": "season", "xGoalsFor": "xgf", "goalsFor": "gf", "shotsOnGoalFor": "sogf",
            "penaltiesAgainst": "pp_opp_proxy"}
    df = df[[c for c in keep if c in df.columns]].rename(columns=keep)
    df["team"] = df["team"].replace(MONEYPUCK_TEAM_CODES)
    df["opp"] = df["opp"].replace(MONEYPUCK_TEAM_CODES)
    # Källfilen har trasiga rader (t.ex. 2011 där ARI står som både lag och motståndare).
    # Sådana rader och matcher som ändå inte har exakt en hemma- och en bortarad tas bort.
    df = df[df["team"] != df["opp"]]
    df = df[~df.duplicated(["game_id", "ha"], keep=False)]
    h = df[df["ha"] == "HOME"].set_index("game_id")
    a = df[df["ha"] == "AWAY"].set_index("game_id")
    g = pd.DataFrame({
        "date": pd.to_datetime(h["date"].astype(str), format="%Y%m%d", errors="coerce"),
        "season": h["season"], "home": h["team"], "away": h["opp"],
        "hxg": h["xgf"], "axg": a["xgf"].reindex(h.index), "hsog": h["sogf"], "asog": a["sogf"].reindex(h.index),
        "hg_total": h["gf"], "ag_total": a["gf"].reindex(h.index),
    })
    return g.reset_index().rename(columns={"index": "game_id"})


def nhl_stats_games(games_rows: list[dict], teams_rows: list[dict]) -> pd.DataFrame:
    """Matcher från NHL:s statistik-API (/stats/rest/en/game). period 3 = ordinarie, 4 = förlängning, 5 = straffar."""
    tri = {t["id"]: t.get("triCode") for t in teams_rows}
    rows = []
    for g in games_rows:
        if g.get("gameType") != 2 or g.get("gameStateId") not in (6, 7) or g.get("homeScore") is None:
            continue
        hs, vs = int(g["homeScore"]), int(g["visitingScore"])
        per = int(g.get("period") or 3)
        ptype = "REG" if per <= 3 else ("OT" if per == 4 else "SO")
        home_win = hs > vs
        hg_reg, ag_reg = (hs, vs) if ptype == "REG" else ((hs - 1, vs) if home_win else (hs, vs - 1))
        rows.append(dict(game_id=g["id"], date=pd.to_datetime(g["gameDate"]), season=g["season"],
                         home=tri.get(g["homeTeamId"]), away=tri.get(g["visitingTeamId"]), hg=hs, ag=vs,
                         hg_reg=hg_reg, ag_reg=ag_reg, outcome=ptype, home_win=home_win))
    return pd.DataFrame(rows).drop_duplicates("game_id").sort_values("date").reset_index(drop=True)


def nhl_score_rader(d: dict) -> list[dict]:
    """Färdigspelade grundseriematcher i ett svar från /v1/schedule/{datum} eller /v1/score/{datum}."""
    rows = []
    games = d.get("games") or [g for day in d.get("gameWeek", []) for g in day.get("games", [])]
    for g in games:
        if g.get("gameType") != 2 or g.get("gameState") not in ("OFF", "FINAL"):
            continue
        hs, as_ = g["homeTeam"].get("score"), g["awayTeam"].get("score")
        if hs is None or as_ is None:
            continue
        ptype = (g.get("gameOutcome") or {}).get("lastPeriodType", "REG")
        home_win = hs > as_
        # resultat i ordinarie tid: förlängning/straffar gav vinnaren ett mål
        hg_reg, ag_reg = (hs, as_) if ptype == "REG" else ((hs - 1, as_) if home_win else (hs, as_ - 1))
        rows.append(dict(game_id=g["id"], date=pd.to_datetime(g.get("gameDate") or g["startTimeUTC"][:10]),
                         season=g.get("season"), home=g["homeTeam"]["abbrev"], away=g["awayTeam"]["abbrev"],
                         hg=hs, ag=as_, hg_reg=hg_reg, ag_reg=ag_reg, outcome=ptype, home_win=home_win))
    return rows


def nhl_schedule_games(json_paths: list[str | Path]) -> pd.DataFrame:
    """Läser sparade svar från NHL:s API (/v1/schedule/{datum} eller /v1/score/{datum}).

    Ger resultat och förlängningstyp (REG/OT/SO) per match.
    """
    rows = []
    for p in json_paths:
        rows += nhl_score_rader(json.loads(Path(p).read_text()))
    return pd.DataFrame(rows).drop_duplicates("game_id")
