"""Speltips ur uppladdade filer (plan avsnitt 38 E och 39): värde, hög chans och stöd i statistiken.

Ett tips är ett felodds eller möjligt felodds där modellen ger minst 60 %, oddset ligger i 1,20–2,00 och utfallet
har inträffat i minst 60 % av de senaste matcherna. Dagens singlar: högst tre, ett per match. Dagens kombos: högst
två, två ben från olika matcher med sammanlagt odds 2,00–2,75 (plan avsnitt 40). Spelarmål ingår aldrig.
Stödet i statistiken bevisar inget värde (spelbolaget ser samma matcher); det gör tipsen färre och begripligare.
"""
from __future__ import annotations

from .dagens import MIN_CHANS
from .flagging import Bet, Combo
from .fynd import ODDS_SINGEL

MIN_TRAFF = 0.60        # andel av de senaste matcherna där utfallet inträffat
SENASTE = 10            # så många matcher bakåt räknas (per lag eller spelare)
MIN_MATCHER = 8         # så många matcher måste finnas
MAX_PER_MATCH = 1
MAX_TOTALT = 3          # dagens singlar (plan avsnitt 40 A)
MAX_KOMBOS = 2          # dagens kombos (plan avsnitt 40 B)
KOMBO_ODDS = (2.00, 2.75)
UTAN = {"player_goal"}  # spelarmål ingår aldrig i listorna (användarens beslut)


def traff(varden, linje: float, over: bool) -> list[int]:
    """[antal träffar, antal matcher] bland de senaste värdena (nyast först)."""
    v = [float(x) for x in list(varden)[:SENASTE] if x == x]
    return [int(sum((x > linje) if over else (x < linje) for x in v)), len(v)]


def har_stod(t) -> bool:
    return bool(t) and t[1] >= MIN_MATCHER and t[0] / t[1] >= MIN_TRAFF


def ar_tips(b: Bet) -> bool:
    return bool(b.meta.get("familj") not in UTAN and b.p >= MIN_CHANS and ODDS_SINGEL[0] <= b.odds <= ODDS_SINGEL[1]
                and har_stod(b.meta.get("traff")))


def kandidater(bets: list[Bet]) -> list[Bet]:
    """Det bästa spelet per match bland dem som klarar kraven, bäst nedre gräns först."""
    ut, sedda = [], set()
    for b in sorted((b for b in bets if ar_tips(b)), key=lambda b: -b.ev_lag):
        if b.match in sedda:
            continue
        sedda.add(b.match)
        ut.append(b)
    return ut


def valj(bets: list[Bet]) -> list[Bet]:
    """Dagens singlar bland bets (som redan ska vara felodds eller möjliga felodds): högst MAX_TOTALT, ett per match."""
    return kandidater(bets)[:MAX_TOTALT]


def kombos(bets: list[Bet]) -> list[Combo]:
    """Dagens kombos: två kandidater från olika matcher, sammanlagt odds inom KOMBO_ODDS; en match i högst en kombo."""
    k = kandidater(bets)
    par = [Combo((a, b)) for i, a in enumerate(k) for b in k[i + 1:]]
    ut, upptagna = [], set()
    for c in sorted((c for c in par if KOMBO_ODDS[0] <= c.odds <= KOMBO_ODDS[1]), key=lambda c: -c.ev_lag):
        if len(ut) >= MAX_KOMBOS:
            break
        m = {x.match for x in c.ben}
        if m & upptagna:
            continue
        ut.append(c)
        upptagna |= m
    return ut


def komborad(c: Combo) -> dict:
    return dict(odds=float(c.odds), p=float(c.p), ev=float(c.ev), ben=[rad(b) for b in c.ben])


STORT_GAP = 0.15        # modellen minst så långt över oddsets chans: visa en varning (bara visning)


def rad(b: Bet) -> dict:
    """Det som visas: spelet, oddset, de tre talen och underlaget för motiveringen (senaste matcherna, väntat antal)."""
    from .flagging import FELODDS_EV
    t = b.meta.get("traff") or [0, 0]
    sen = [float(x) for x in (b.meta.get("senaste") or [])[:SENASTE] if x == x]
    return dict(match=b.match, marknad=b.marknad, val=b.val, odds=float(b.odds), p=float(b.p), ev=float(b.ev),
                traff=int(t[0]), matcher=int(t[1]), oddschans=1 / float(b.odds), start=b.meta.get("start"),
                senaste=sen, vantat=b.meta.get("vantat"), linje=b.meta.get("marknadslinje"),
                lagsta_odds=(1 + FELODDS_EV) / float(b.p))       # under det oddset finns inget värde kvar enligt modellen


def motivering(x: dict) -> str:
    """T.ex. "8 av 10 senaste · modellen 68 % · oddset 57 %"."""
    return (f"{int(x.get('traff', 0))} av {int(x.get('matcher', 0))} senaste · modellen {float(x.get('p', 0)):.0%} · "
            f"oddset {float(x.get('oddschans', 0)):.0%}")


def _tal(v: float) -> str:
    return f"{v:.0f}" if float(v).is_integer() else f"{v:.1f}".replace(".", ",")


def form(x: dict) -> str:
    """Kort motivering: de senaste matchernas värden (nyast först), deras snitt och vad modellen väntar sig."""
    delar = []
    sen = x.get("senaste") or []
    if sen:
        delar.append("Senaste: " + " ".join(_tal(v) for v in sen) + f" (snitt {_tal(round(sum(sen) / len(sen), 1))})")
    if x.get("vantat") is not None:
        delar.append(f"modellen väntar {_tal(round(float(x['vantat']), 1))}")
    return " · ".join(delar)


def kopvard(x: dict) -> str:
    """När spelet slutar vara värt att ta, och en varning när gapet mot oddset är ovanligt stort."""
    p = float(x.get("p") or 0)
    if p <= 0:
        return ""
    lagsta = float(x.get("lagsta_odds") or 0) or 1.05 / p
    text = f"Värt att ta ned till odds {lagsta:.2f}".replace(".", ",")
    if p - float(x.get("oddschans") or p) >= STORT_GAP:
        text += " · stort gap mot oddset: kolla lagnyheter först"
    return text
