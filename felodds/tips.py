"""Speltips ur uppladdade filer (plan avsnitt 38 E och 39): värde, hög chans och stöd i statistiken.

Ett tips är ett felodds eller möjligt felodds där modellen ger minst 60 %, oddset ligger i 1,20–2,00 och utfallet
har inträffat i minst 60 % av de senaste matcherna. Dagens singlar: högst tre, ett per match, och från
Januarimodellen högst två av olika typ (januari.py). Dagens kombos: högst två, från januari en, två ben från olika
matcher med sammanlagt odds 2,00–2,75 (plan avsnitt 40). Spelarmål ingår aldrig.
Stödet i statistiken bevisar inget värde (spelbolaget ser samma matcher); det gör tipsen färre och begripligare.
"""
from __future__ import annotations

from . import januari as JAN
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
                and har_stod(b.meta.get("traff")) and (not JAN.PA or JAN.far_bli_tips(b)))


def kandidater(bets: list[Bet]) -> list[Bet]:
    """Det bästa spelet per match bland dem som klarar kraven: bäst nedre gräns först, från januari högst värde på den
    sammanvägda chansen (variant 161, plan avsnitt 69)."""
    ut, sedda = [], set()
    matt = JAN.vagt_varde if JAN.PA else (lambda b: b.ev_lag)
    for b in sorted((b for b in bets if ar_tips(b)), key=lambda b: -matt(b)):
        if b.match in sedda:
            continue
        sedda.add(b.match)
        ut.append(b)
    return ut


def valj(bets: list[Bet], bok: list[dict] = ()) -> list[Bet]:
    """Dagens singlar bland bets (som redan ska vara felodds eller möjliga felodds): högst MAX_TOTALT, ett per match och
    från januari högst två per speldag, av olika typ (bok = det som redan tipsats, plan avsnitt 69–70)."""
    return JAN.sprid(kandidater(bets), list(bok))[:MAX_TOTALT]


def kombos(bets: list[Bet]) -> list[Combo]:
    """Dagens kombos: två kandidater från olika matcher, sammanlagt odds inom KOMBO_ODDS; en match i högst en kombo."""
    k = [b for b in kandidater(bets) if not JAN.PA or JAN.far_bli_komboben(b)]
    par = [Combo((a, b)) for i, a in enumerate(k) for b in k[i + 1:]]
    ut, upptagna = [], set()

    def matt(c: Combo) -> float:          # samma mått som singlarna: båda benens sammanvägda chans från januari
        return c.odds * c.ben[0].meta["p_vagd"] * c.ben[1].meta["p_vagd"] - 1 if JAN.PA else c.ev_lag
    for c in sorted((c for c in par if KOMBO_ODDS[0] <= c.odds <= KOMBO_ODDS[1]), key=lambda c: -matt(c)):
        if len(ut) >= (JAN.MAX_KOMBOS if JAN.PA else MAX_KOMBOS):
            break
        m = {x.match for x in c.ben}
        if m & upptagna:
            continue
        ut.append(c)
        upptagna |= m
    return ut


def komborad(c: Combo) -> dict:
    return dict(odds=float(c.odds), p=float(c.p), ev=float(c.ev), ev_lag=float(c.ev_lag), ben=[rad(b) for b in c.ben])


def rang(x: dict) -> float:
    """Rangordningen bland visade tips: nedre gränsen för värdet som i urvalet (valj, kombos); äldre rader utan den
    rangordnas efter värdet. Från januari värdet på den sammanvägda chansen (variant 161)."""
    v = x.get("ev_lag", x.get("ev"))
    try:
        if JAN.PA:
            p = 1.0
            for b in x.get("ben") or [x]:
                p *= float(b["p_vagd"])
            return p * float(x["odds"]) - 1
    except (KeyError, TypeError, ValueError):
        return float("-inf")
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("-inf")


def fyll_rang(rader: list, bets) -> list:
    """Kvarliggande tips från äldre analyser saknar ev_lag: hämta den ur dagens analys (samma match, marknad och val),
    så att alla rangordnas efter samma mått. Kombons ev_lag räknas inte om (den kommer med nästa kombo)."""
    per = {(b.match, b.marknad, b.val): b for b in bets or []}
    ut = []
    for x in rader or []:
        b = per.get(_spel(x))
        ut.append(dict(x, ev_lag=float(b.ev_lag)) if b is not None and "ev_lag" not in x else x)
    return ut


def basta(tips: list, kombos: list) -> tuple[list, list]:
    """Högst MAX_TOTALT singlar och MAX_KOMBOS kombos totalt, de bästa först (användarens beslut 2026-12-20: aldrig fler
    än tre singlar, inte heller när tips från två uppladdningar eller två dagar ligger kvar samtidigt)."""
    return (sorted(tips or [], key=lambda x: -rang(x))[:MAX_TOTALT],
            sorted(kombos or [], key=lambda x: -rang(x))[:JAN.MAX_KOMBOS if JAN.PA else MAX_KOMBOS])


def synka_bokflagga(spel: list, visade: list, nu=None) -> bool:
    """Boken följer det som visas: ett öppet spel som trängts undan av tre bättre singlar märks inte som tips, och ett
    spel som visas (åter) märks som tips, så att historiken och statistiken räknar det som visades. Bara spel vars match
    inte har startat. True om något ändrades."""
    import pandas as pd
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    nu = nu.tz_localize("UTC") if nu.tzinfo is None else nu
    vis = {_spel(x): x for x in visade or []}
    andrat = False
    for x in spel or []:
        if JAN.PA:      # spel från en tidigare period behåller sin märkning
            from . import pappersbok as PB
            if PB.fore_test(x.get("registrerad") or x.get("tid")):
                continue
        if x.get("niva") == "kombo" or bool(x.get("tips")) == (_spel(x) in vis):
            continue
        if JAN.PA and x.get("tips"):      # ett tips som visats räknas alltid (plan avsnitt 70)
            continue
        if (x.get("status") or "oppen") != "oppen" or x.get("utfall") is not None:   # hockeyns öppna spel har status None
            continue
        try:
            t = pd.Timestamp(x.get("start"))
            t = t.tz_localize("UTC") if t.tzinfo is None else t
        except (TypeError, ValueError):
            continue
        if t > nu:
            x["tips"] = _spel(x) in vis
            andrat = True
            if JAN.PA and x["tips"]:
                _blev_tips(x, vis[_spel(x)], nu)
    return andrat


def marka_kvalade(spel: list, kand: list, nu=None) -> bool:
    """Bokens öppna spel som klarar alla krav för tips (det bästa per match) märks "kvalad", även när dagsgränsen gör att
    de inte visas: bakgrundens spel räknas mot låset (användarens beslut 2026-12-30, plan avsnitt 71). kand = rader."""
    import pandas as pd
    from . import pappersbok as PB
    if not JAN.PA:
        return False
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    nu = nu.tz_localize("UTC") if nu.tzinfo is None else nu
    per, andrat = {_spel(r): r for r in kand}, False
    for x in spel:
        r = per.get(_spel(x))
        if (r is None or x.get("niva") == "kombo" or x.get("kvalad") or x.get("utfall") is not None
                or (x.get("status") or "oppen") != "oppen" or PB.fore_test(x.get("registrerad") or x.get("tid"))):
            continue
        if not x.get("tips") and abs(float(x.get("odds") or 0) - float(r["odds"])) > 1e-9:
            _blev_tips(x, r, nu)
        x["kvalad"] = andrat = True
    return andrat


def _blev_tips(x: dict, kort: dict, nu) -> None:
    """Ett spel som låg i boken utan att visas blir tips vid en senare hämtning: resultatet räknas på oddset och chansen
    som står på kortet, inte på dem från den första hämtningen (fel som rättats 2026-12-30, plan avsnitt 71)."""
    if kort.get("odds") is None:
        return
    p = "p_modell" if "p_modell" in x else "p"
    x["tips_sedan"] = nu.isoformat(timespec="minutes")
    x.setdefault("odds_forst", x.get("odds"))
    x.setdefault("p_forst", x.get(p))
    if kort.get("p") is not None:
        x[p] = float(kort["p"])
    for k in ("odds", "ev", "ev_lag", "oddschans", "p_unibet", "p_vagd", "lagsta_odds"):
        if kort.get(k) is not None and (k in x or k in ("odds", "p_unibet", "p_vagd")):
            x[k] = float(kort[k])
    for k in ("p_unibet_sist", "odds_sist", "sist_tid", "linje_nu"):       # mätningen börjar om vid tipset
        x.pop(k, None)


# Tips som visats på sidan men trängdes undan och därför inte räknades i Historik (hittat 2026-12-29, plan avsnitt 70)
UNDANTRANGDA = {("Freiburg - Stuttgart", "Stuttgart under 2.5 kort"), ("Hull - Leeds", "Hull över 2.5 skott på mål"),
                ("Bristol City - Stoke", "Bristol City över 3.5 skott på mål"),
                ("Burnley - Lincoln City", "Burnley över 3.5 skott på mål")}


def aterstall_visade(udata) -> int:
    """Märker de fyra undanträngda fotbollstipsen som tips igen, en gång, från januaristarten. Antalet som ändrades."""
    from .fotbollsfiler import las_bok, spara_bok
    if not JAN.PA:
        return 0
    spel, n = las_bok(udata), 0
    for x in spel:
        if (x.get("match"), x.get("val")) in UNDANTRANGDA and not x.get("tips") and str(x.get("start")) < "2026-12-30":
            x["tips"], x["aterstalld"] = True, True
            n += 1
    if n:
        spara_bok(udata, spel)
    return n


def synka_filbok(user, nu=None) -> int:
    """Hockeyns filbok mot de visade singlarna i senaste_matchdag.json (varje molnkörning). 1 om något ändrades."""
    import json
    from pathlib import Path
    from .spelbok import Spelbok
    user = Path(user)
    if not (user / "senaste_matchdag.json").exists() or not (user / "spelbok_mojliga.json").exists():
        return 0
    visade = json.loads((user / "senaste_matchdag.json").read_text(encoding="utf-8")).get("tips")
    if visade is None:
        return 0
    bok = Spelbok.load(user / "spelbok_mojliga.json")
    if not synka_bokflagga(bok.spel, visade, nu):
        return 0
    bok.save()
    return 1


STORT_GAP = 0.15        # modellen minst så långt över oddsets chans: visa en varning (bara visning)


def rad(b: Bet) -> dict:
    """Det som visas: spelet, oddset, de tre talen och underlaget för motiveringen (senaste matcherna, väntat antal)."""
    from .flagging import FELODDS_EV
    t = b.meta.get("traff") or [0, 0]
    par = [(float(x), m) for x, m in zip(b.meta.get("senaste") or [], list(b.meta.get("motst") or []) + [None] * SENASTE)
           if x == x][:SENASTE]
    sen = [v for v, _ in par]
    mot = [m for _, m in par] if any(m for _, m in par) else []      # motståndaren per bricka (bara visning)
    lagen = {k: [float(v) for v in (b.meta.get("senaste_lag") or {}).get(k, [])[:SENASTE]] for k in ("h", "a")}
    return dict(motst=mot, senaste_lag=lagen if all(lagen.values()) else {},
                motst_lag={k: list((b.meta.get("motst_lag") or {}).get(k, []))[:SENASTE] for k in ("h", "a")}, match=b.match, marknad=b.marknad, val=b.val, odds=float(b.odds), p=float(b.p), ev=float(b.ev),
                traff=int(t[0]), matcher=int(t[1]), oddschans=1 / float(b.odds), start=b.meta.get("start"),
                senaste=sen, vantat=b.meta.get("vantat"), linje=b.meta.get("marknadslinje"),
                deltagare=b.meta.get("deltagare") or "", familj=b.meta.get("familj") or "",
                grans=b.meta.get("grans", b.meta.get("marknadslinje")), over=b.meta.get("utfallstyp") in ("OT_OVER", "OT_YES"),
                p_unibet=b.meta.get("p_unibet"), p_vagd=b.meta.get("p_vagd"),
                lagsta_odds=JAN.lagsta_odds(*(JAN.forsiktig(b) if JAN.forsiktig(b)[0] else (float(b.p), b.meta.get("p_vagd"))), FELODDS_EV),       # under det oddset finns inget värde kvar enligt modellen
                ev_lag=float(b.ev_lag))                           # nedre gränsen: rangordningen (rang)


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
    """Vid vilket odds värdet tar slut enligt modellen."""
    p = float(x.get("p") or 0)
    if p <= 0:
        return ""
    lagsta = float(x.get("lagsta_odds") or 0) or 1.05 / p
    return f"Värt att ta ned till odds {lagsta:.2f}".replace(".", ",")


LANGT_IFRAN = 2.5       # så långt på fel sida om linjen räknas som "långt ifrån" (bara visning)
_ANTAL = {0: "ingen", 1: "en", 2: "två", 3: "tre", 4: "fyra", 5: "fem", 6: "sex", 7: "sju", 8: "åtta", 9: "nio", 10: "tio"}


def _rad_av_tal(v) -> str:
    t = [_tal(x) for x in v]
    return t[0] if len(t) == 1 else ", ".join(t[:-1]) + " och " + t[-1]


def varfor(x: dict, bed: str, elva_osaker: bool = False) -> str:
    """En mening om varför kortet fick sin bedömning (bara visning; bedömningen påverkar inte vilka spel som väljs)."""
    sen, grans = [float(v) for v in (x.get("senaste") or [])], x.get("grans")
    t, n = int(x.get("traff") or 0), int(x.get("matcher") or 0)
    missar, langt = [], []
    if sen and grans is not None and x.get("over") is not None:
        ratt = (lambda v: v > float(grans)) if x["over"] else (lambda v: v < float(grans))
        missar = [v for v in sen if not ratt(v)]
        langt = [v for v in missar if abs(v - float(grans)) >= LANGT_IFRAN]
    sida = "under" if x.get("over") else "över"
    if bed == "Spela inte":
        return "Spela inte: för många ordinarie saknas i startelvan."
    if bed == "Avvakta":
        if elva_osaker:
            return "Avvakta: flera ordinarie spelare saknas i startelvan."
        return f"Avvakta: {_ANTAL[sum(not (v > float(grans) if x['over'] else v < float(grans)) for v in sen[:3])]} av de tre senaste matcherna gick emot spelet."
    if bed == "Svängigt underlag":
        return (f"Svängigt underlag: {_ANTAL.get(len(langt), len(langt))} av missarna ({_rad_av_tal(langt[:4])}) låg minst "
                f"{_tal(LANGT_IFRAN)} {sida} linjen, så utfallen sprider sig mycket.")
    krav = "8 av 10" if n == 10 else f"{-(-4 * n // 5)} av {n}"         # 80 % av matcherna (matchens total räknar båda lagens)
    if bed == "Jämnt underlag":
        return f"Jämnt underlag: {t} av {n} senaste gick in (minst {krav} krävs för den här bedömningen)."
    if not n:
        return "Blandat underlag: för få tidigare matcher för att säga mer."
    rest = f" Missarna: {_rad_av_tal(missar)}." if missar else ""
    if langt:
        rest += f" {_rad_av_tal(langt).capitalize()} låg långt {sida} linjen." if len(langt) > 1 else \
                f" {_tal(langt[0])} låg långt {sida} linjen."
    return f"Blandat underlag: {t} av {n} senaste gick in, och jämnt underlag kräver minst {krav}.{rest}"



def punkter(x: dict, bed: str, elva_osaker: bool = False) -> list[tuple[str, str]]:
    """Varför det här spelet som korta rader med etikett (2026-12-08, användaren: "lite bättre struktur"): samma tal som
    i_ord och varfor, men en sak per rad och ingenting sagt två gånger. Bara visning."""
    sen, grans = [float(v) for v in (x.get("senaste") or [])], x.get("grans")
    t, n = int(x.get("traff") or 0), int(x.get("matcher") or 0)
    ut: list[tuple[str, str]] = []
    krav = "8 av 10" if n == 10 else f"{-(-4 * n // 5)} av {n}"
    missar, langt, emot3, tre = [], [], 0, sen[:3]
    sida = "under" if x.get("over") else "över"
    if sen and grans is not None and x.get("over") is not None:
        ratt = (lambda v: v > float(grans)) if x["over"] else (lambda v: v < float(grans))
        missar = [v for v in sen if not ratt(v)]
        langt = [v for v in missar if abs(v - float(grans)) >= LANGT_IFRAN]
        emot3 = sum(not ratt(v) for v in tre)
    if bed == "Spela inte":        # plan avsnitt 69
        skal = "för många ordinarie saknas i startelvan"
    elif bed == "Avvakta":
        skal = "flera ordinarie saknas i startelvan" if elva_osaker else f"{_ANTAL[emot3]} av de tre senaste gick emot spelet"
    elif bed == "Svängigt underlag":
        skal = f"{_ANTAL.get(len(langt), len(langt))} missar låg minst {_tal(LANGT_IFRAN)} {sida} linjen"
    elif bed == "Jämnt underlag":
        skal = f"minst {krav} har gått in"
    elif n:
        skal = f"jämnt underlag kräver minst {krav}, här {t} av {n}"
    else:
        skal = "för få tidigare matcher"
    ut.append(("Bedömning", skal[:1].upper() + skal[1:]))      # bedömningen själv står redan som etikett överst
    # samma ordning som brickorna på kortet: äldst till vänster, nyast sist (träffen står redan under brickorna)
    if len(tre) == 3 and grans is not None and x.get("over") is not None:
        ut.append(("Tre senaste", f"{_rad_av_tal(tre[::-1])} · " + ("alla på rätt sida" if emot3 == 0 else
                                                                       f"{_ANTAL[emot3]} emot spelet")))
    if missar:
        ut.append(("Missarna", _rad_av_tal(missar[::-1]) + (f" ({_ANTAL.get(len(langt), len(langt))} långt {sida} linjen)" if langt else "")))
    if x.get("vantat") is not None and x.get("linje") is not None:
        ut.append(("Modellen", f"väntar {_tal(round(float(x['vantat']), 1))} mot linjen {_tal(float(x['linje']))}"))
    if float(x.get("p") or 0) - float(x.get("oddschans") or 1) >= STORT_GAP:
        ut.append(("Obs", "modellen ligger långt från oddset; då har spelbolaget oftare rätt"))
    return ut

def i_ord(x: dict) -> tuple[str, str]:
    """(motivering i ord, kort bedömning) ur samma tal som redan visas. Ändrar aldrig vilka spel som väljs.

    Bedömningen: "Avvakta" när minst två av de tre senaste matcherna gick emot spelet, "Svängigt underlag" när minst
    tre av de senaste låg långt på fel sida om linjen, "Jämnt underlag" när minst åtta av tio gått in, annars "Blandat underlag".
    """
    sen, grans = [float(v) for v in (x.get("senaste") or [])], x.get("grans")
    t, n, delar = int(x.get("traff") or 0), int(x.get("matcher") or 0), []
    if n:
        delar.append(f"Har gått in i alla {n} senaste matcherna." if t == n else f"Har gått in i {t} av de {n} senaste matcherna.")
    emot3, langt = 0, []
    if sen and grans is not None and x.get("over") is not None:
        ratt = (lambda v: v > float(grans)) if x["over"] else (lambda v: v < float(grans))
        tre = sen[:3]
        emot3 = sum(not ratt(v) for v in tre)
        if len(tre) == 3:
            if emot3 == 0:
                delar.append(f"De tre senaste ({_rad_av_tal(tre)}) låg alla på rätt sida om linjen.")
            elif emot3 == 1:
                delar.append(f"En av de tre senaste ({_rad_av_tal(tre)}) gick emot spelet.")
            else:
                delar.append(f"Men {_ANTAL[emot3]} av de tre senaste ({_rad_av_tal(tre)}) gick emot spelet.")
        langt = [v for v in sen if not ratt(v) and abs(v - float(grans)) >= LANGT_IFRAN]
        if len(langt) >= 3:
            delar.append(f"{_ANTAL.get(len(langt), len(langt)).capitalize()} av de {len(sen)} senaste låg långt på fel sida "
                         f"({_rad_av_tal(langt[:4])}): det svänger mycket.")
    if x.get("vantat") is not None and x.get("linje") is not None:
        delar.append(f"Modellen väntar {_tal(round(float(x['vantat']), 1))} mot linjen {_tal(float(x['linje']))}.")
    if float(x.get("p") or 0) - float(x.get("oddschans") or 1) >= STORT_GAP:
        delar.append("Modellen ligger ovanligt långt från oddset; i sådana lägen har spelbolaget oftare rätt.")
    if emot3 >= 2:
        bed = "Avvakta"
    elif len(langt) >= 3:
        bed = "Svängigt underlag"
    elif n and t / n >= 0.8:
        bed = "Jämnt underlag"
    else:
        bed = "Blandat underlag"
    return " ".join(delar), bed


# Höjs när tipsraderna får nya fält som sidan visar; en analys med lägre nummer görs om en gång (inkorg.ej_analyserade).
# 2 = motståndarna på brickorna (2026-12-09).
# 3 = senaste matcherna efter 2026-12-03 ur NHL:s matchstatistik (MoneyPucks fil stod still, 2026-12-17).
# 4 = samma sak igen, med statusfilen för NHL-hämtningen (2026-12-17).
# 5 = samma sak, nu när ett fel i ett hämtsteg inte stoppar MoneyPuck (2026-12-17).
# 6 = kvarliggande tips får de senaste matcherna ur den nya analysen (2026-12-17).
# 7 = lagstatistik och målvakter ur api-web när statistik-API:t står still (2026-12-17).
TIPSFORMAT = 7


def _spel(x) -> tuple:
    return (x.get("match"), x.get("marknad"), x.get("val"))


def _benen(c) -> tuple:
    return tuple(sorted(_spel(b) for b in c.get("ben") or []))


# ------------------------------------------------------------------ linjens rörelse (2026-12-10, plan avsnitt 60)
FLYTT_ODDS = 0.08       # oddsförändring på samma linje som räknas som en rörelse i notiserna


def _blinje(b) -> float | None:
    v = b.meta.get("marknadslinje", b.meta.get("linje"))
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def hall(over: bool, linje: float, odds: float, ny_linje: float, nya_odds: float) -> str:
    """Åt vilket håll marknaden rört sig sedan tipset: "vart" (spelbolaget tror mer på vårt spel), "mot" eller "samma".

    Över: högre linje är åt vårt håll; under: lägre. Samma linje: lägre odds på vår sida är åt vårt håll."""
    if abs(ny_linje - linje) > 1e-9:
        return "vart" if (ny_linje > linje) == bool(over) else "mot"
    if nya_odds < odds - 1e-9:
        return "vart"
    if nya_odds > odds + 1e-9:
        return "mot"
    return "samma"


def last_tid(udata, sport: str) -> str | None:
    """När sportens odds senast lästes hos Unibet (hockey eller fotboll). En ombyggnad räknar om gamla filer och får inte
    se ut som en ny avläsning (2026-12-30: korten sade 18:42 om priser från 17:13)."""
    import json
    from pathlib import Path
    try:
        d = json.loads((Path(udata) / "inkorg_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d.get(f"{sport}_last") or d.get("tid")


def linjelage(tips: list[dict] | None, bets: list, nu=None, last: str | None = None) -> list[dict]:
    """Unibets nuvarande linje och odds på samma marknad och sida som varje visat tips, ur en ny analys (bara visning).

    Finns tipsets linje kvar jämförs oddset där; annars tas den linje vars odds ligger närmast 1,90 (huvudlinjen).
    Fältet "nu" sätts bara när något ändrats sedan tipset gavs, eller om det redan fanns; matcher som inte ingick i
    analysen behåller sitt tidigare läge. last: när priserna lästes hos Unibet (last_tid), annars nu."""
    from datetime import datetime, timezone
    tid = last or (nu or datetime.now(timezone.utc)).isoformat(timespec="minutes")
    ut = []
    for t in tips or []:
        t = dict(t)
        try:
            linje, odds = float(t["linje"]), float(t["odds"])
        except (KeyError, TypeError, ValueError):
            ut.append(t)
            continue
        spelare = "deltagare" in t
        kand = [b for b in bets if b.match == t.get("match") and b.marknad == t.get("marknad")
                and (b.meta.get("utfallstyp") in ("OT_OVER", "OT_YES")) == bool(t.get("over")) and _blinje(b) is not None
                and (str(b.meta.get("deltagare") or "") == str(t.get("deltagare") or "") if spelare
                     else not str(b.meta.get("familj") or "").startswith("player"))]
        if kand:
            samma = [b for b in kand if abs(_blinje(b) - linje) < 1e-9]
            b = samma[0] if samma else min(kand, key=lambda b: abs(float(b.odds) - 1.90))
            nl, no = _blinje(b), float(b.odds)
            if "nu" in t or abs(nl - linje) > 1e-9 or abs(no - odds) > 1e-9:
                t["nu"] = dict(linje=nl, odds=no, hall=hall(bool(t.get("over")), linje, odds, nl, no), tid=tid)
        ut.append(t)
    return ut


def spegla_linjer(spel: list[dict], tips: list[dict] | None) -> bool:
    """Lägger tipsens "nu" på motsvarande spel i pappersboken (fältet linje_nu), för statistiken. True om något ändrats."""
    nu = {(t.get("match"), t.get("marknad"), t.get("val")): t["nu"] for t in tips or [] if t.get("nu")}
    andrat = False
    for x in spel:
        k = (x.get("match"), x.get("marknad"), x.get("val"))
        if x.get("tips") and k in nu and x.get("linje_nu") != nu[k]:
            x["linje_nu"] = nu[k]
            andrat = True
    return andrat


def behall_visade(gamla_tips, nya_tips, gamla_kombos, nya_kombos, nu) -> tuple[list, list]:
    """Tidigare visade singlar och kombos vars matcher inte startat ligger kvar; de nya läggs till efter dem.

    Ett tidigare tips byts bara mot samma spel ur den nya analysen (samma match, marknad och val: nyare fält, men
    oddset och värdet när tipset gavs ligger kvar och dagens pris står under "nu").
    Nya tips på en match som redan har ett tips tas inte med (ett per match, det först visade gäller), och inte heller
    nya kombos med en match som redan finns i en kvarvarande kombo. Används för hockeyn och fotbollen (2026-12-09).
    Därefter visas bara de tre bästa singlarna och två bästa kombos totalt (basta, 2026-12-20).
    """
    import pandas as pd
    nu = pd.Timestamp(nu)
    nu = nu.tz_localize("UTC") if nu.tzinfo is None else nu

    def kommande(x) -> bool:
        try:
            t = pd.Timestamp(x.get("start"))
            return (t.tz_localize("UTC") if t.tzinfo is None else t) > nu
        except (ValueError, TypeError):
            return False
    def ersatt(gam: dict, ny: dict | None) -> dict:
        """Samma spel i den nya analysen: nyare fält, men oddset och värdet när tipset gavs ligger kvar; dagens pris
        hamnar under "nu" (2026-12-10)."""
        if ny is None:
            return gam
        x = dict(ny)
        for k in ("odds", "ev", "oddschans", "p", "p_unibet", "p_vagd", "lagsta_odds"):      # alla tal ur samma räkning
            if k in gam:
                x[k] = gam[k]
        if gam.get("nu"):
            x["nu"] = gam["nu"]
        try:
            linje, o_gam, o_ny = float(gam["linje"]), float(gam["odds"]), float(ny["odds"])
            if abs(o_ny - o_gam) > 1e-9 or "nu" in x:
                x["nu"] = dict(linje=linje, odds=o_ny, hall=hall(bool(gam.get("over")), linje, o_gam, linje, o_ny),
                               tid=nu.isoformat(timespec="minutes"))
        except (KeyError, TypeError, ValueError):
            pass
        return x
    nya_tips, nya_kombos = list(nya_tips or []), list(nya_kombos or [])
    per_spel = {_spel(x): x for x in nya_tips}
    tips = [ersatt(x, per_spel.get(_spel(x))) for x in gamla_tips or [] if kommande(x)]
    upptagna, sedda = {x.get("match") for x in tips}, {_spel(x) for x in tips}
    tips += [x for x in nya_tips if x.get("match") not in upptagna and _spel(x) not in sedda]
    per_kombo = {_benen(c): c for c in nya_kombos}
    kombos = [per_kombo.get(_benen(c), c) for c in gamla_kombos or []
              if c.get("ben") and all(kommande(b) for b in c["ben"])]
    i_kombo, sedda = {b.get("match") for c in kombos for b in c["ben"]}, {_benen(c) for c in kombos}
    kombos += [c for c in nya_kombos if _benen(c) not in sedda and not any(b.get("match") in i_kombo for b in c.get("ben") or [])]
    return basta(tips, kombos)


UNDERLAG = ("senaste", "motst", "senaste_lag", "motst_lag", "traff", "matcher", "vantat")
RAKNING = ("p", "p_unibet", "p_vagd", "lagsta_odds")      # hör ihop: byts tillsammans, aldrig var för sig


def uppdatera_underlag(tips: list[dict], bets) -> list[dict]:
    """Ett kvarliggande tips får de senaste matcherna ur den nya analysen (samma match, marknad och val), även när
    spelet inte längre är ett tips där. Oddset när tipset gavs ligger kvar; från januari räknas chansen, värdet och
    "Ta inte under" om ihop med dagens underlag (2026-12-30: ett kort blandade tal från två räkningar, modellen 70 %
    och sammanvägt 55 %). Boken har kvar talen från när spelet registrerades.

    Utan det visade Edmonton- och Bostontipsen 2026-12-17 brickor som slutade 3 december, fast analysen hade
    matcher till och med 16 december (MoneyPucks fil hade stått still). Bara visning."""
    per = {(b.match, b.marknad, b.val): b for b in bets or []}
    ut = []
    for x in tips or []:
        b = per.get(_spel(x))
        if b is None:
            ut.append(x)
            continue
        ny = rad(b)
        if b.meta.get("senaste") or b.meta.get("senaste_lag"):      # matchens totaler har en rad per lag
            x = dict(x, **{k: ny[k] for k in UNDERLAG})
        if JAN.PA and ny.get("p_vagd") is not None:
            x.update({k: ny[k] for k in RAKNING}, ev=ny["p"] * float(x["odds"]) - 1)
        ut.append(x)
    return ut


def behall_tidigare(gammal: dict | None, ny: dict, nu=None) -> dict:
    """Singlar och kombos som en gång visats ligger kvar tills matchen startar, även om en ny analys ger något annat.

    Utan det försvann kvällens tips från sidan när morgondagens filer laddades upp (2026-12-02, Pittsburgh), och ett
    tips vars linje Unibet flyttat försvann när matchens fil laddades upp igen (2026-12-09, New Jersey över 27,5).
    Reglerna står i behall_visade. Bara visning: urvalet i varje analys är oförändrat, och spelen ligger redan i
    filboken.
    """
    import pandas as pd
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    analyserade = {k: v for k, v in ((gammal or {}).get("analyserade") or {}).items()}
    if (gammal or {}).get("datum") and (gammal or {}).get("filer") is not None:
        analyserade.setdefault(gammal["datum"], gammal["filer"])
    if ny.get("datum"):
        analyserade[ny["datum"]] = sorted(set(ny.get("filer") or []))
    ny = dict(ny, analyserade={k: analyserade[k] for k in sorted(analyserade)[-4:]})   # analyserade filer per speldag
    from . import pappersbok as PB
    if not gammal or (PB.fore_test(gammal.get("granskad")) and not PB.fore_test(nu)):
        return ny                  # tips från före testperiodens start ligger bara i historiken (2026-12-19)
    tips, kombos = behall_visade(gammal.get("tips"), ny.get("tips"), gammal.get("tipskombos"), ny.get("tipskombos"), nu)
    return dict(ny, tips=tips, tipskombos=kombos)


# ---- kombo av två visade singlar (användarens beslut 2026-12-19) -------------------------------------------------------
def _spelnyckel(x: dict) -> tuple[str, str]:
    return str(x.get("match") or "").strip(), str(x.get("val") or "").strip()


def _per(x: dict) -> str:
    """Perioden spelet registrerades i. En singel och en kombo hör bara ihop inom samma period: annars räknades
    testperiodens Real Sociedad över 2,5 hörnor (#t, 2026-12-19) inte, för att provperiodens kombo med samma ben fanns."""
    from . import pappersbok as PB
    return PB.period_av(x, x.get("registrerad") or x.get("tid"))


def visade_singlar(bok: list[dict]) -> set[tuple[str, str, str]]:
    """(match, val, period) för singlar som visats som tips i boken."""
    return {_spelnyckel(x) + (_per(x),) for x in bok or [] if x.get("niva") != "kombo" and x.get("tips")}


def ar_dubbel(kombo: dict, singlar: set[tuple[str, str, str]]) -> bool:
    """En kombo vars alla ben också visades som singlar i samma period."""
    ben = kombo.get("ben") or []
    per = _per(kombo)
    return kombo.get("niva") == "kombo" and bool(ben) and all(_spelnyckel(b) + (per,) in singlar for b in ben)


def tackta_singlar(bok: list[dict]) -> set[tuple[str, str, str]]:
    """(match, val, period) för visade singlar som ingår i en kombo där alla ben visades som singlar."""
    singlar = visade_singlar(bok)
    ut: set[tuple[str, str, str]] = set()
    for x in bok or []:
        if ar_dubbel(x, singlar):
            per = _per(x)
            ut |= {_spelnyckel(b) + (per,) for b in x.get("ben") or []}
    return ut


def raknas_ej(x: dict, tackta: set[tuple[str, str]]) -> bool:
    """Användarens beslut 2026-12-19 (andra svaret): man spelar kombon, inte två singlar. Visas två singlar som också
    bildar en visad kombo räknas kombon i totalerna och singlarna inte. Är bara ett ben en visad singel räknas både
    singeln och kombon. Singlarna står kvar i listan och i singelraden."""
    return x.get("niva") != "kombo" and bool(x.get("tips")) and _spelnyckel(x) + (_per(x),) in tackta
