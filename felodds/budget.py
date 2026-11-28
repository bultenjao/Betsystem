"""Anropsbudget för The Odds API: 500 anrop per månad ska räcka hela månaden (avsnitt 15).

Analys och uppdatering prioriteras. Skanningar hoppas över när budgeten inte räcker, de minst viktiga
(morgon) först och de närmast nedsläpp sist.
"""
from __future__ import annotations

import calendar
from datetime import datetime

KVOT = 500
RESERV = 10
VIKTIGA = ("analys", "uppdatering")
# skanningarnas tider i UTC, viktigast först (närmast nedsläpp för kvällens matcher)
SKANNINGAR = ("23:45", "00:45", "23:00", "22:00", "01:45", "21:00", "19:30", "18:00", "16:00")
MAX_DIREKT = 4   # direkta 1X2-hämtningar per körning (avsnitt 17)
KORNINGAR_PER_DAG = len(VIKTIGA) + len(SKANNINGAR)


def dagar_kvar(now: datetime) -> int:
    """Dagar kvar i månaden, i dag inräknad."""
    return calendar.monthrange(now.year, now.month)[1] - now.day + 1


def _rang(now: datetime) -> int:
    """Skanningens plats i prioritetsordningen: den tid i listan som ligger närmast nu."""
    m = now.hour * 60 + now.minute
    avst = []
    for i, t in enumerate(SKANNINGAR):
        h, mi = map(int, t.split(":"))
        d = abs(m - (h * 60 + mi))
        avst.append((min(d, 1440 - d), i))
    return min(avst)[1]


def far_hamta(syfte: str, kvar: int | None, senaste: str | None, now: datetime, kostnad: int = 1) -> tuple[bool, str]:
    """(ok, förklaring). kvar = anrop kvar enligt senaste hämtningen, senaste = dess tid (ISO)."""
    if kvar is None or not senaste or senaste[:7] != now.strftime("%Y-%m"):
        return True, "kvoten okänd eller ny månad"
    if kvar - kostnad < RESERV // 2:
        return False, f"bara {kvar} anrop kvar"
    if syfte in VIKTIGA:
        return True, f"{kvar} kvar"
    per_dag = (kvar - RESERV) / dagar_kvar(now)
    skanningar = int(per_dag // kostnad) - len(VIKTIGA)
    rang = _rang(now)
    if rang < skanningar:
        return True, f"{kvar} kvar, {per_dag:.1f} per dag räcker"
    return False, f"sparar anrop: {kvar} kvar räcker till {max(skanningar, 0)} skanningar per dag"


def direkt_tillatet(kvar: int | None, now: datetime, onskat: int) -> int:
    """Hur många direkta 1X2-hämtningar (1 anrop per match) som får göras nu (avsnitt 17)."""
    onskat = min(onskat, MAX_DIREKT)
    if kvar is None:
        return onskat
    reserv = RESERV + len(VIKTIGA) * dagar_kvar(now)
    return max(0, min(onskat, kvar - reserv))
