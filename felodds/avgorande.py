"""Automatiskt avgörande av övningsspel mot riktiga resultat.

Matchmarknader (ml, reg_1x2, dnb_reg) avgörs mot NHL:s resultat (data/raw/nhl_games_<säsong>.json).
Spelarmarknader avgörs mot MoneyPucks spelarloggar (inklusive förlängning, som Kambis spelarmarknader).
En spelare som inte spelade ger "ogiltigt" (insatsen tillbaka), som hos spelbolagen.
Marknader som inte kan avgöras automatiskt lämnas öppna och avgörs för hand.
Data: NHL.com, MoneyPuck.com (krediteras enligt villkoren).
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .ingest import nhl_stats_games
from .livemodel import FULLNAME_TO_ABBR

VANN, FORLORADE, OGILTIGT = "vann", "forlorade", "ogiltigt"
AUTO_FAMILJER = {"ml", "reg_1x2", "dnb_reg", "total_ot", "player_shots", "player_points", "player_assists",
                 "player_goal", "shots_team", "shots_total", "player_pppoints"}


def load_results(raw_dir: str | Path) -> pd.DataFrame:
    """Färdigspelade grundseriematcher från NHL:s statistik-API (alla hämtade säsonger)."""
    raw = Path(raw_dir)
    rows = [g for p in sorted(raw.glob("nhl_games_2*.json")) for g in json.loads(p.read_text())]
    teams = json.loads((raw / "nhl_teams.json").read_text())["data"] if (raw / "nhl_teams.json").exists() else []
    if not rows or not teams:
        return pd.DataFrame(columns=["game_id", "date", "home", "away", "hg_reg", "ag_reg", "outcome", "home_win"])
    return nhl_stats_games(rows, teams)


def find_game(results: pd.DataFrame, home: str, away: str, start) -> pd.Series | None:
    """Matchen med samma lag vars datum (lokal tid i NHL-datan) ligger inom ett dygn från starttiden (UTC)."""
    if results.empty or not isinstance(start, str) or not start:
        return None
    h, a = FULLNAME_TO_ABBR.get(home, home), FULLNAME_TO_ABBR.get(away, away)
    d = pd.Timestamp(start).tz_localize(None) if pd.Timestamp(start).tzinfo is None else pd.Timestamp(start).tz_convert(None)
    c = results[(results["home"] == h) & (results["away"] == a)]
    if c.empty:
        return None
    diff = (pd.to_datetime(c["date"]).dt.normalize() - d.normalize()).abs()
    c = c[diff <= pd.Timedelta(days=1)]
    return None if c.empty else c.loc[diff[c.index].idxmin()]


def _side_home(spel: dict) -> bool:
    return spel.get("utfallstyp") == "OT_ONE" or (spel.get("deltagare") or "") == spel.get("home")


BOXSKOTT = None            # (game_id) -> (hemma, borta) skott på mål ur NHL:s matchstatistik; sätts av matchdag.settle_open
VANTA_EFTER_START = pd.Timedelta(hours=3)   # en NHL-match tar 2,5–3 timmar: rättas tidigast 3 timmar efter nedsläpp


def _nhl_lagskott(spel: dict, g) -> tuple[float, float] | None:
    """Lagens skott på mål ur NHL:s officiella matchstatistik (rättas 2026-12-03 direkt mot NHL i stället för MoneyPuck).

    Används först när matchen är markerad som officiell (OFF) och minst VANTA_EFTER_START har gått sedan nedsläpp, så
    att NHL hunnit rätta statistiken (användarens önskemål: 15–30 minuter efter matchen). Annars None.
    """
    if BOXSKOTT is None:
        return None
    try:
        start = pd.Timestamp(spel.get("start"))
        start = start.tz_localize("UTC") if start.tzinfo is None else start
        if pd.Timestamp.now(tz="UTC") < start + VANTA_EFTER_START:
            return None
        return BOXSKOTT(int(g["game_id"]))
    except Exception:
        return None


def settle(spel: dict, results: pd.DataFrame, player_logs: pd.DataFrame | None = None) -> tuple[str | None, str]:
    """(status, förklaring). status None = kan inte avgöras än (eller inte automatiskt)."""
    fam = spel.get("familj")
    if fam not in AUTO_FAMILJER:
        return None, "avgörs för hand (marknadstypen avgörs inte automatiskt)"
    g = find_game(results, spel.get("home"), spel.get("away"), spel.get("start"))
    if g is None:
        return None, "matchen är inte färdigspelad i NHL-datan än"
    score = f"{g['away']} {int(g['ag'])}–{int(g['hg'])} {g['home']} ({g['outcome']}, ordinarie tid {int(g['ag_reg'])}–{int(g['hg_reg'])})"
    if fam == "ml":
        won = bool(g["home_win"]) == _side_home(spel)
        return (VANN if won else FORLORADE), score
    if fam == "total_ot":
        # mål inklusive förlängning; NHL:s slutresultat räknar straffläggningen som ett mål för vinnaren,
        # vilket är hur totalmål inklusive förlängning och straffar normalt avgörs
        tot, line = int(g["hg"]) + int(g["ag"]), float(spel.get("linje"))
        if tot == line:
            return OGILTIGT, score + f"; {tot} mål = linjen, insatsen tillbaka"
        over = spel.get("utfallstyp") == "OT_OVER"
        return (VANN if (tot > line) == over else FORLORADE), score + f"; {tot} mål"
    if fam in ("reg_1x2", "dnb_reg"):
        hr, ar = int(g["hg_reg"]), int(g["ag_reg"])
        res = "OT_ONE" if hr > ar else ("OT_CROSS" if hr == ar else "OT_TWO")
        if fam == "dnb_reg":
            if res == "OT_CROSS":
                return OGILTIGT, score + "; oavgjort i ordinarie tid ger insatsen tillbaka"
            pick = "OT_ONE" if _side_home(spel) else "OT_TWO"
            return (VANN if res == pick else FORLORADE), score
        pick = spel.get("utfallstyp")
        return (VANN if res == pick else FORLORADE), score
    # spelarmarknader
    if fam in ("shots_team", "shots_total"):
        skott, kalla = _nhl_lagskott(spel, g), "NHL"
        if skott is None:                      # NHL:s statistik saknas: summan av spelarnas skott hos MoneyPuck (avsnitt 33)
            if player_logs is None or player_logs.empty:
                return None, "spelarloggar saknas (kör scripts/hamta_nhl.py)"
            gl = player_logs[player_logs["gameId"] == g["game_id"]]
            if gl.empty:
                return None, "MoneyPuck har inte matchen än"
            from .ingest import MONEYPUCK_TEAM_CODES
            per_lag = gl.assign(team=gl["team"].replace(MONEYPUCK_TEAM_CODES)).groupby("team")["skott"].sum()
            if g["home"] not in per_lag or g["away"] not in per_lag:
                return None, "skott saknas för något av lagen"
            skott, kalla = (float(per_lag[g["home"]]), float(per_lag[g["away"]])), "MoneyPuck"
        hs, as_ = skott
        marknad = str(spel.get("marknad") or "")          # laget står i marknadens namn ("... av <lag> - ...")
        lag = spel.get("lag") if spel.get("lag") in ("home", "away") else None
        if lag is None:                                    # äldre spel: hitta laget i marknadens namn, även förkortat
            kod = lambda x: FULLNAME_TO_ABBR.get(str(x), str(x))
            for sida in ("home", "away"):
                namn = str(spel.get(sida) or "")
                if namn and (namn in marknad or any(k in marknad for k, v in FULLNAME_TO_ABBR.items() if v == kod(namn))):
                    lag = sida
                    break
        val = hs + as_ if fam == "shots_total" else (hs if lag == "home" else as_ if lag == "away" else None)
        if val is None:
            return None, "laget kunde inte identifieras"
        line = float(spel.get("marknadslinje") if spel.get("marknadslinje") is not None else spel.get("linje"))
        over = spel.get("utfallstyp") == "OT_OVER"
        return (VANN if (val > line) == over else FORLORADE), f"{val:.0f} skott på mål ({score}; {kalla})"
    if player_logs is None or player_logs.empty:
        return None, "spelarloggar saknas (kör scripts/hamta_nhl.py)"
    from .spelarlogg import match_names
    if fam == "player_pppoints" and "ppp" not in player_logs.columns:     # avsnitt 64: bara NHL:s play-by-play har det
        return None, "PP-poäng rättas mot NHL:s play-by-play (nhl_snabb)"
    gl = player_logs[player_logs["gameId"] == g["game_id"]]
    if gl.empty:
        return None, "MoneyPuck har inte matchen än"
    name = spel.get("deltagare") or ""
    m = match_names([name], list(gl["namn"]))
    if name not in m:
        return OGILTIGT, f"{name} spelade inte (eller kunde inte identifieras entydigt); insatsen tillbaka"
    row = gl[gl["namn"] == m[name]].iloc[0]
    stat = {"player_shots": "skott", "player_points": "poang", "player_assists": "assist", "player_goal": "mal",
            "player_pppoints": "ppp"}[fam]
    val = float(row[stat])
    if val != val:                                         # PP-poängen saknas i källan: vänta
        return None, "PP-poäng saknas för matchen än"
    line = float(spel.get("marknadslinje") if spel.get("marknadslinje") is not None else spel.get("linje"))
    typ = spel.get("utfallstyp")
    if fam == "player_shots":
        won = val > line if typ == "OT_OVER" else val < line
    else:
        yes = typ in ("OT_YES", None) and str(spel.get("val", "")).lower() not in ("no", "nej")
        won = (val >= line) if yes else (val < line)
    enhet = "PP-poäng" if stat == "ppp" else stat
    return (VANN if won else FORLORADE), f"{m[name]}: {val:.0f} {enhet} ({score})"


def settle_combo(spel: dict, results: pd.DataFrame, player_logs: pd.DataFrame | None = None
                 ) -> tuple[str | None, float | None, str]:
    """Avgör ett spel med flera ben (spel["ben"]). Returnerar (status, faktiska odds, förklaring).

    Ett förlorat ben avgör direkt. Ogiltiga ben stryks och oddset räknas på resten; är alla ogiltiga
    blir spelet ogiltigt. Annars väntar spelet tills alla ben är avgjorda.
    """
    odds, texts, open_ = 1.0, [], False
    for b in spel["ben"]:
        st, why = settle(b, results, player_logs)
        texts.append(f"{b.get('val', '')}: {st or 'öppet'}")
        if st == FORLORADE:
            return FORLORADE, None, "; ".join(texts)
        if st is None:
            open_ = True
        elif st == VANN:
            odds *= float(b["odds"])
    if open_:
        return None, None, "; ".join(texts)
    if odds == 1.0:
        return OGILTIGT, 1.0, "; ".join(texts)
    return VANN, odds, "; ".join(texts)
