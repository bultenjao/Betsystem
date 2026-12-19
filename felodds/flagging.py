"""Flaggning enligt de förregistrerade nivåerna i docs/utveckling-plan.md (avsnitt 0).

- Felodds (singel): EV >= +5 %, nedre gräns i 80 %-intervallet > 0, och klarar
  Benjamini–Hochberg (FDR 20 %) över dagens alla granskade marknader.
- Bevakning (singel): EV >= +3 %. Visas, flaggas inte.
- Kombo: 2–3 ben från OLIKA matcher, varje ben minst Bevakning, kombinerat EV >= +10 %,
  nedre gräns > 0 och Benjamini–Hochberg (FDR 20 %) över ALLA kombinationer som regeln kan bilda
  den dagen (2–3 ben från olika matcher bland validerade marknader). Kombos inom samma match
  flaggas inte (korrelationen är oskattad).
Alla flaggor märks "obevisad" tills systemets edge är bekräftad (avsnitt 8).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np

from .evaluate import benjamini_hochberg, p_value_positive_ev

Z80 = 1.2816
FELODDS_EV = 0.05
BEVAKNING_EV = 0.03
KOMBO_EV = 0.10
FDR_Q = 0.20
# Marknadsgrind: bara marknadstyper som slagit en enkel basnivå i walk-forward-backtestet får flaggas.
# Backtest v1: moneyline och 1X2 ordinarie tid klarade det; totals gjorde det inte (sämre än basnivå).
VALIDATED = {"ml", "reg_1x2", "dnb_reg"}
# Spelarmarknader per linje som klarat valideringen mot matchloggar (steg 3, docs/backtest-resultat.md,
# förregistrerat i docs/utveckling-plan.md avsnitt 10). Måste stämma med data/spelarkalibrering.json.
VALIDATED_PLAYER = {("player_shots", 1.5), ("player_shots", 2.5), ("player_shots", 3.5),
                    ("player_points", 1.0), ("player_points", 2.0), ("player_points", 3.0),
                    ("player_assists", 1.0), ("player_assists", 2.0), ("player_goal", 1.0)}


# Spelarens PP-poäng (minst 1, plan avsnitt 64, variant 149): godkänd mot basnivån, läses ur data/nhl_pp_v4.json.
def _pplinjer() -> set:
    from pathlib import Path
    from . import ppmodell
    return {(ppmodell.FAMILJ, ppmodell.LINJE)} if ppmodell.godkand(Path(__file__).resolve().parents[1]) else set()


VALIDATED_PP = _pplinjer()

# Skott på mål per lag och i matchen: linjer som klarat valideringen (plan avsnitt 33, data/skott_nhl.json).
VALIDATED_SKOTT = ({("shots_team", x + 0.5) for x in range(22, 33)}
                   | {("shots_total", x + 0.5) for x in (50, 52, 53, 55, 56, 57, 58, 59, 60)})


# Fotbollens antalsmarknader (hörnor, kort, skott, skott på mål): linjer som klarat valideringen mot basnivån
# (plan avsnitt 38). Läses ur data/fotboll_antal.json, som skrivs av scripts/fotboll_antal.py.
def _fotbollslinjer(extra: bool = False) -> set:
    from pathlib import Path
    from .antalsmodell import godkanda_linjer
    return godkanda_linjer(Path(__file__).resolve().parents[1], extra)


VALIDATED_FOTBOLL = _fotbollslinjer()
VALIDATED_FOTBOLL_EXTRA = _fotbollslinjer(extra=True)      # Premier League, Serie A, Bundesliga: egna godkända linjer (avsnitt 41)


def is_validated(meta: dict) -> bool:
    fam = meta.get("familj")
    if fam in VALIDATED:
        return True
    line = meta.get("marknadslinje")
    if line is None:
        return False
    nyckel = (fam, float(line))
    if str(fam).startswith("fb_"):
        from .antalsmodell import EXTRA_LIGOR
        return nyckel in (VALIDATED_FOTBOLL_EXTRA if meta.get("liga") in EXTRA_LIGOR else VALIDATED_FOTBOLL)
    return nyckel in VALIDATED_PLAYER or nyckel in VALIDATED_SKOTT or nyckel in VALIDATED_PP


@dataclass
class Bet:
    match: str
    marknad: str
    val: str
    odds: float
    p: float
    se: float
    skal: list = field(default_factory=list)
    bevisad: bool = False
    meta: dict = field(default_factory=dict)  # offer_id, utfallstyp, deltagare, linje, event_id, start (för CLV)

    @property
    def ev(self) -> float:
        return self.p * self.odds - 1

    @property
    def ev_lag(self) -> float:
        return max(0.0, self.p - Z80 * self.se) * self.odds - 1

    @property
    def p_value(self) -> float:
        return p_value_positive_ev(self.p, self.se, self.odds)


def classify(bets: list[Bet]) -> dict:
    """Delar in dagens granskade marknader. Antalet granskade ingår i korrigeringen."""
    if not bets:
        return {"felodds": [], "mojliga": [], "bevakning": [], "antal_granskade": 0}
    passed_bh = benjamini_hochberg([b.p_value for b in bets], q=FDR_Q)
    fel, bev, moj = [], [], []
    for b, ok in zip(bets, passed_bh):
        validerad = is_validated(b.meta)
        if b.ev >= FELODDS_EV and b.ev_lag > 0 and validerad and not ok:
            moj.append(b)     # möjligt felodds: allt utom Benjamini–Hochberg (plan avsnitt 30, filboken)
        if b.ev >= FELODDS_EV and b.ev_lag > 0 and ok and validerad:
            fel.append(b)
        elif b.ev >= BEVAKNING_EV:
            if not validerad and "ej validerad marknadstyp" not in b.skal:
                b.skal.append("ej validerad marknadstyp: flaggas inte")
            bev.append(b)
    key = lambda b: -b.ev
    return {"felodds": sorted(fel, key=key), "mojliga": sorted(moj, key=key), "bevakning": sorted(bev, key=key),
            "antal_granskade": len(bets)}


@dataclass
class Combo:
    ben: tuple

    @property
    def odds(self) -> float:
        return float(np.prod([b.odds for b in self.ben]))

    @property
    def p(self) -> float:
        return float(np.prod([b.p for b in self.ben]))

    @property
    def se(self) -> float:
        # deltametoden för en produkt av oberoende skattningar
        p = np.array([b.p for b in self.ben])
        s = np.array([b.se for b in self.ben])
        return float(self.p * np.sqrt(np.sum((s / np.clip(p, 1e-9, None)) ** 2)))

    @property
    def ev(self) -> float:
        return self.p * self.odds - 1

    @property
    def ev_lag(self) -> float:
        return max(0.0, self.p - Z80 * self.se) * self.odds - 1

    @property
    def p_value(self) -> float:
        return p_value_positive_ev(self.p, self.se, self.odds)


def combo_family_size(bets: list[Bet], max_legs: int = 3) -> int:
    """Antal kombinationer med 2..max_legs ben från olika matcher bland validerade marknader.

    Räknas kombinatoriskt ur antalet validerade marknader per match (elementära symmetriska summor),
    utan att kombinationerna byggs. Det är familjen som BH-korrigeringen för kombos görs över.
    """
    counts = {}
    for b in bets:
        if is_validated(b.meta):
            counts[b.match] = counts.get(b.match, 0) + 1
    e = [1] + [0] * max_legs                 # e[k] = summan av produkter av k olika matchers antal
    for n in counts.values():
        for k in range(max_legs, 0, -1):
            e[k] += e[k - 1] * n
    return int(sum(e[2:max_legs + 1]))


def find_combos(candidates: list[Bet], max_legs: int = 3, min_odds: float = 1.0, max_odds: float = 1e9,
                top: int = 10, q: float = FDR_Q, stats: dict | None = None) -> list[Combo]:
    """Kombos av ben från olika matcher som klarar kombonivån, inklusive BH-korrigering.

    candidates ska vara ALLA dagens granskade marknader (familjens storlek räknas ur dem).
    stats (valfri) fylls med antal möjliga kombinationer, antal som klarat EV-kraven och antal efter BH.
    """
    legs = [b for b in candidates if b.ev >= BEVAKNING_EV and is_validated(b.meta)]
    out = []
    for k in range(2, max_legs + 1):
        for combo in itertools.combinations(legs, k):
            if len({b.match for b in combo}) < k:
                continue  # samma match: korrelation oskattad -> flaggas inte
            c = Combo(combo)
            if not (min_odds <= c.odds <= max_odds):
                continue
            if c.ev >= KOMBO_EV and c.ev_lag > 0:
                out.append(c)
    m = combo_family_size(candidates, max_legs)
    ok = benjamini_hochberg([c.p_value for c in out], q=q, m=m) if out else np.zeros(0, bool)
    passed = [c for c, k in zip(out, ok) if k]
    if stats is not None:
        stats.update(antal_mojliga=m, antal_klarade_ev=len(out), antal_klarade_bh=len(passed), fdr=q)
    return sorted(passed, key=lambda c: -c.ev_lag)[:top]
