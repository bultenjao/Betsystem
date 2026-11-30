"""Anropsbudget för The Odds API: 500 anrop per månad ska räcka hela månaden (avsnitt 15).

Analys och uppdatering prioriteras. Skanningar hoppas över när budgeten inte räcker, de minst viktiga
(morgon) först och de närmast nedsläpp sist.
"""
from __future__ import annotations

import calendar
from datetime import datetime, timedelta

KVOT = 500
RESERV = 10
VIKTIGA = ("analys", "uppdatering")
# skanningarnas tider i UTC, viktigast först (närmast nedsläpp för kvällens matcher)
SKANNINGAR = ("23:45", "00:45", "23:00", "22:00", "01:45", "21:00", "19:30", "18:00", "16:00")
MAX_DIREKT = 4   # direkta 1X2-hämtningar per körning (avsnitt 17)
# Månadsplanen (plan avsnitt 42): NHL:s analys och uppdatering, sex skanningar per dag och fotbollens del.
FOTBOLL_PER_DAG = 5
SKYDDADE_SKANNINGAR = 6
PLAN_PER_DAG = len(VIKTIGA) + SKYDDADE_SKANNINGAR + FOTBOLL_PER_DAG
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
    # de sex viktigaste skanningarna är skyddade; utöver dem tas fotbollens planerade del först (plan avsnitt 42)
    skanningar = max(min(skanningar, SKYDDADE_SKANNINGAR), skanningar - FOTBOLL_PER_DAG)
    rang = _rang(now)
    if rang < skanningar:
        return True, f"{kvar} kvar, {per_dag:.1f} per dag räcker"
    return False, f"sparar anrop: {kvar} kvar räcker till {max(skanningar, 0)} skanningar per dag"


def direkt_tillatet(kvar: int | None, now: datetime, onskat: int) -> int:
    """Hur många direkta 1X2-hämtningar (1 anrop per match) som får göras nu (avsnitt 17)."""
    onskat = min(onskat, MAX_DIREKT)
    if kvar is None:
        return onskat
    # Bara när förbrukningen ligger före den raka linjen från hela kvoten ned till reserven vid månadens slut
    # (plan avsnitt 42). Då sprids det som blir över jämnt över månaden i stället för att ta slut första veckan.
    dagar = calendar.monthrange(now.year, now.month)[1]
    linje = RESERV + (KVOT - RESERV) * (dagar - now.day) / dagar      # så mycket ska finnas kvar när dagen är slut
    return max(0, min(onskat, int(kvar - linje)))


# Tät skanning med månadens överskott (plan avsnitt 26): kvoten nollställs vid månadsskiftet.
PLANERAT_PER_DAG = 16        # allt som redan är planerat per dag: NHL (11) och fotboll (5)
TAT_FONSTER_UTC = (12, 4)    # från 12:00 till 04:00 UTC
TAT_MIN_INTERVALL = 15       # minuter
TAT_KOSTNAD = 4              # vanlig kostnad per runda (styr takten)
TAT_TAK = 12                 # högsta kostnad för en runda: NHL 1 + direkt 1X2 upp till 4, fotboll 3, marginal 4
TAT_HORISONT_H = 8           # en sport eller liga hämtas bara om den har match inom så många timmar


def overskott(kvar: int, now: datetime) -> int:
    """Anrop som blir över när allt planerat resten av månaden är betalt."""
    return kvar - RESERV - PLANERAT_PER_DAG * dagar_kvar(now)


def _i_fonstret(t: datetime) -> bool:
    return t.hour >= TAT_FONSTER_UTC[0] or t.hour < TAT_FONSTER_UTC[1]


def fonsterminuter_kvar(now: datetime) -> int:
    """Minuter inom fönstret från nu till månadens slut."""
    slut = (now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) + timedelta(days=32)).replace(day=1)
    t, n = now.replace(second=0, microsecond=0), 0
    while t < slut:
        steg = min(60 - t.minute, int((slut - t).total_seconds() // 60))
        if _i_fonstret(t):
            n += steg
        t += timedelta(minutes=steg)
    return n


def tat_tillaten(kvar: int | None, senaste: str | None, now: datetime) -> tuple[bool, str]:
    """(ok, förklaring) för en tät skanning. senaste = tiden för den senaste hämtningen av något slag (ISO)."""
    if kvar is None or not senaste or senaste[:7] != now.strftime("%Y-%m"):
        return False, "kvoten okänd eller ny månad"
    if not _i_fonstret(now):
        return False, "utanför fönstret 12:00–04:00 UTC"
    o = overskott(kvar, now)
    if o < TAT_TAK:           # en runda får aldrig kunna kosta mer än överskottet
        return False, f"inget överskott ({kvar} kvar, {o} över)"
    intervall = max(TAT_MIN_INTERVALL, fonsterminuter_kvar(now) * TAT_KOSTNAD / o)
    sedan = (now - datetime.fromisoformat(senaste.replace("Z", "+00:00"))).total_seconds() / 60
    if sedan < intervall:
        return False, f"för tätt: {sedan:.0f} min sedan senaste hämtningen, takten är {intervall:.0f} min ({o} över)"
    return True, f"{o} anrop över, takt {intervall:.0f} min"
