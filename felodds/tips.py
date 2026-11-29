"""Speltips ur uppladdade filer (plan avsnitt 38 E och 39): värde, hög chans och stöd i statistiken.

Ett tips är ett felodds eller möjligt felodds där modellen ger minst 60 %, oddset ligger i 1,20–2,00 och utfallet
har inträffat i minst 60 % av de senaste matcherna. Högst ett tips per match och fem per uppladdning.
Stödet i statistiken bevisar inget värde (spelbolaget ser samma matcher); det gör tipsen färre och begripligare.
"""
from __future__ import annotations

from .dagens import MIN_CHANS
from .flagging import Bet
from .fynd import ODDS_SINGEL

MIN_TRAFF = 0.60        # andel av de senaste matcherna där utfallet inträffat
SENASTE = 10            # så många matcher bakåt räknas (per lag eller spelare)
MIN_MATCHER = 8         # så många matcher måste finnas
MAX_PER_MATCH = 1
MAX_TOTALT = 5


def traff(varden, linje: float, over: bool) -> list[int]:
    """[antal träffar, antal matcher] bland de senaste värdena (nyast först)."""
    v = [float(x) for x in list(varden)[:SENASTE] if x == x]
    return [int(sum((x > linje) if over else (x < linje) for x in v)), len(v)]


def har_stod(t) -> bool:
    return bool(t) and t[1] >= MIN_MATCHER and t[0] / t[1] >= MIN_TRAFF


def ar_tips(b: Bet) -> bool:
    return bool(b.p >= MIN_CHANS and ODDS_SINGEL[0] <= b.odds <= ODDS_SINGEL[1] and har_stod(b.meta.get("traff")))


def valj(bets: list[Bet]) -> list[Bet]:
    """Tipsen bland bets (som redan ska vara felodds eller möjliga felodds), bäst nedre gräns först."""
    ut, per_match = [], {}
    for b in sorted((b for b in bets if ar_tips(b)), key=lambda b: -b.ev_lag):
        if len(ut) >= MAX_TOTALT:
            break
        if per_match.get(b.match, 0) >= MAX_PER_MATCH:
            continue
        ut.append(b)
        per_match[b.match] = per_match.get(b.match, 0) + 1
    return ut


def rad(b: Bet) -> dict:
    """Det som visas: spelet, oddset och de tre talen (senaste matcherna, modellen, oddsets chans)."""
    t = b.meta.get("traff") or [0, 0]
    return dict(match=b.match, marknad=b.marknad, val=b.val, odds=float(b.odds), p=float(b.p), ev=float(b.ev),
                traff=int(t[0]), matcher=int(t[1]), oddschans=1 / float(b.odds), start=b.meta.get("start"))


def motivering(x: dict) -> str:
    """T.ex. "8 av 10 senaste · modellen 68 % · oddset 57 %"."""
    return (f"{int(x.get('traff', 0))} av {int(x.get('matcher', 0))} senaste · modellen {float(x.get('p', 0)):.0%} · "
            f"oddset {float(x.get('oddschans', 0)):.0%}")
