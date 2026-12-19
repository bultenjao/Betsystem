"""Vilka fotbollsligor apifootball.com ger oss (2026-12-14, användarens beslut).

Provet på planen "European" (alla sex ligorna) gick ut omkring 2026-12-14. Gratisnivån ger bara Championship (och
Ligue 2, som vi inte använder). Allt som bygger på apifootball (startelvan och "Brukar starta", bevakningen av
startelvan, livekort, Matchstatistik och vinstchans live på fotbollens Matcher, Pågår-räknaren för fotbollstips,
snabbrättningen och slutläget för startade matcher) gäller därför bara ligorna här. Övriga ligor får enkla matchkort
och rättas mot football-data som förut. Urvalet, modellerna och pappersböckerna påverkas inte.

Slå på igen efter köp: sätt repovariabeln APIFOOTBALL_LIGOR till "alla" (Settings → Secrets and variables →
Actions → Variables), eller ändra STANDARD nedan. En kommaseparerad lista med football-datas koder går också
("E1,E0").

2026-12-19: användaren har köpt en plan med alla ligor; standard är nu ALLA. Tillbaka till gratisnivån:
sätt APIFOOTBALL_LIGOR till "E1" eller ändra STANDARD till ("E1",).
"""
from __future__ import annotations

import os

ALLA = ("E1", "SP1", "F1", "E0", "I1", "D1")
STANDARD = ALLA             # köpt plan sedan 2026-12-19 (användarens besked); gratisnivån var ("E1",)


def ligor() -> set[str]:
    v = os.environ.get("APIFOOTBALL_LIGOR", "").strip()
    if not v:
        return set(STANDARD)
    if v.lower() == "alla":
        return set(ALLA)
    return {x.strip().upper() for x in v.split(",") if x.strip()}


def har(kod) -> bool:
    """Ger apifootball oss ligan (football-datas kod, t.ex. "E1")?"""
    return str(kod or "").strip().upper() in ligor()
