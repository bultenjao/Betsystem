"""Målmarknadsmodellen (plan avsnitt 19): samma funktion i valideringen och på matchdagen.

Väntade mål multipliceras med nivåfaktorn k, förhållandet mellan lagen ställs in så att vinstchansen matchar den
kalibrerade, och oavgjortfaktorn styr andelen oavgjorda. k och oavgjortfaktorn skattas i
scripts/malmarknader_nhl.py och sparas i data/malmarknader.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .ensemble import scale_lambdas_to_ml
from .goals import MatchProbs

LINJER = (
    "total_reg>4.5", "total_reg>5.5", "total_reg>6.5",
    "total_ot>5.5", "total_ot>6.5", "total_ot>7.5",
    "team_total_reg:home>2.5", "team_total_reg:home>3.5", "team_total_reg:away>2.5", "team_total_reg:away>3.5",
    "team_total_ot:home>2.5", "team_total_ot:home>3.5", "team_total_ot:away>2.5", "team_total_ot:away>3.5",
    "handicap:home-1.5", "handicap:away-1.5",
    "btts_reg", "to_ot", "dc_reg:1X", "dc_reg:X2",
)
# 22 linjer i planen = de 20 ovan plus att handikappet räknas både i ordinarie tid och inklusive förlängning
# (samma händelse: en förlängningsseger är alltid med ett mål).


def malmodell(lh: float, la: float, p_cal: float, k: float, tb: float) -> MatchProbs:
    lh2, la2 = scale_lambdas_to_ml(lh * k, la * k, p_cal, 0.0, tb)
    return MatchProbs(lh2, la2, 0.0, tie_boost=tb)


def sannolikhet(m: MatchProbs, namn: str) -> float:
    if namn.startswith("total_reg>"):
        return m.total_reg(float(namn.split(">")[1]))["over"]
    if namn.startswith("total_ot>"):
        return m.total_incl_ot(float(namn.split(">")[1]))["over"]
    if namn.startswith("team_total_reg:"):
        sida, linje = namn.split(":")[1].split(">")
        return m.team_total_reg(sida, float(linje))["over"]
    if namn.startswith("team_total_ot:"):
        sida, linje = namn.split(":")[1].split(">")
        return m.team_total_incl_ot(sida, float(linje))["over"]
    if namn == "handicap:home-1.5":
        return m.handicap_reg(-1.5)["1"]
    if namn == "handicap:away-1.5":
        return m.handicap_reg(1.5)["2"]
    if namn == "btts_reg":
        return m.btts_reg()["ja"]
    if namn == "to_ot":
        return m.goes_to_ot()["ja"]
    if namn == "dc_reg:1X":
        return m.double_chance_reg()["1X"]
    if namn == "dc_reg:X2":
        return m.double_chance_reg()["X2"]
    raise ValueError(namn)


def handelse(d: pd.DataFrame, namn: str) -> pd.Series:
    """Om händelsen inträffade, ur kolumnerna hg_reg, ag_reg, outcome (REG/OT/SO) och home_win."""
    h, a = d["hg_reg"], d["ag_reg"]
    oavgjort = h == a
    if namn.startswith("total_reg>"):
        return (h + a) > float(namn.split(">")[1])
    if namn.startswith("total_ot>"):
        return (h + a + oavgjort.astype(int)) > float(namn.split(">")[1])
    if namn.startswith("team_total_reg:"):
        sida, linje = namn.split(":")[1].split(">")
        return (h if sida == "home" else a) > float(linje)
    if namn.startswith("team_total_ot:"):
        sida, linje = namn.split(":")[1].split(">")
        vann = d["home_win"].astype(bool) if sida == "home" else ~d["home_win"].astype(bool)
        return ((h if sida == "home" else a) + (oavgjort & vann).astype(int)) > float(linje)
    if namn == "handicap:home-1.5":
        return (h - a) >= 2
    if namn == "handicap:away-1.5":
        return (a - h) >= 2
    if namn == "btts_reg":
        return (h >= 1) & (a >= 1)
    if namn == "to_ot":
        return oavgjort
    if namn == "dc_reg:1X":
        return h >= a
    if namn == "dc_reg:X2":
        return a >= h
    raise ValueError(namn)


def las(root: str | Path) -> dict | None:
    try:
        return json.loads((Path(root) / "data" / "malmarknader.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
