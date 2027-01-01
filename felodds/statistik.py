"""Statistiksidan (2026-12-06, användarens val): träffar modellen, och uppdelningar per marknad, över/under och liga.

Bara visning: läser pappersböckerna och räknar, ändrar inget. Spelen räknas från provperiodens start
(`pappersbok.PROVPERIOD_START`), och båda sporterna redovisas var för sig.

Träffbilden jämför hur många singlar som gick in med hur många modellen väntade sig (summan av modellens chans) och hur
många oddset väntade sig (summan av 1/odds, med spelbolagets marginal kvar). Flera linjer i samma match räknas var för
sig och vinner ofta ihop, så den verkliga osäkerheten är större än intervallet visar.
"""
from __future__ import annotations

import json
import math
from html import escape as E
from pathlib import Path

import pandas as pd

from . import pappersbok

KLASSER = ((0.0, 0.65, "under 65 %"), (0.65, 0.70, "65–70 %"), (0.70, 0.75, "70–75 %"), (0.75, 0.80, "75–80 %"),
           (0.80, 1.01, "80 % och mer"))
HOCKEYMARKNAD = {"shots_total": "Skott på mål i matchen", "shots_team": "Lagets skott på mål",
                 "player_shots": "Spelarens skott", "player_points": "Spelarens poäng", "player_assists": "Spelarens assist",
                 "player_goal": "Spelarmål", "player_pppoints": "Spelarens PP-poäng", "ml": "Vinnare", "reg_1x2": "1X2", "dnb_reg": "Insatsen tillbaka vid oavgjort"}
FOTBOLLSTAT = {"hornor": "Hörnor", "kort": "Kort", "skott": "Skott", "sot": "Skott på mål", "mal": "Mål",
               "raddn": "Räddningar"}


def _period(period: str | None = None) -> tuple[pd.Timestamp, pd.Timestamp]:
    """"prov", "test" (standard: den pågående, pappersbok.AKTIV) eller "alla" (från provperiodens start)."""
    if period == "alla":
        return pd.Timestamp(pappersbok.PROVPERIOD_START), max(pappersbok.granser(n)[1] for n in pappersbok.PERIODER)
    return pappersbok.granser(period)


def _med(x: dict, t, period: str | None) -> bool:
    if period == "alla":
        t0, t1 = _period("alla")
        return t is not None and t0 <= t < t1
    return pappersbok.i_period(x, t, period) if t is not None else False


def _utc(x) -> pd.Timestamp | None:
    try:
        t = pd.Timestamp(x)
    except (ValueError, TypeError):
        return None
    if pd.isna(t):
        return None
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _sida(val: str, utfallstyp: str = "") -> bool | None:
    v, u = str(val or "").lower(), str(utfallstyp or "").upper()
    if "OVER" in u or v.startswith("över") or " över " in f" {v} ":
        return True
    if "UNDER" in u or v.startswith("under") or " under " in f" {v} ":
        return False
    return None


def _visning(x: dict, kombo: bool, sport: str) -> dict:
    """Fält för veckosammanfattningen: matchens start, rubrik, faktiskt antal och linje (bara visning)."""
    from .dashboard import _rubrik
    from .livelage import ENHET, HOCKEYTYP, hockey_faktiskt
    ben = x.get("ben") or [x]
    start = min((t for t in (_utc(b.get("start")) for b in ben) if t is not None), default=None)
    if sport == "hockey":
        fakt, enhet = (None if kombo else hockey_faktiskt(x.get("forklaring"))), ENHET.get(HOCKEYTYP.get(str(x.get("familj") or ""), ""), "")
    else:
        fakt, enhet = (None if kombo else x.get("faktiskt")), ENHET.get(str(x.get("stat") or ""), "")
    try:
        linje = None if kombo or x.get("linje") is None else float(x["linje"])
    except (TypeError, ValueError):
        linje = None
    return dict(start=start or _utc(x.get("tid") or x.get("registrerad")), titel=" + ".join(_rubrik(b) for b in ben),
                faktiskt=float(fakt) if fakt is not None else None, linje=linje, enhet=enhet,
                flytt=(x.get("linje_nu") or {}).get("hall") if x.get("tips") and not kombo else None)


def _priser(x: dict) -> dict:
    """Sammanvägd chans och Unibets chans utan marginal vid tipset och vid sista hämtningen före start (plan avsnitt 68)."""
    return dict(pv=x.get("p_vagd"), pu=x.get("p_unibet"), pu_sist=x.get("p_unibet_sist"))


def prisrorelse(rader: list[dict]) -> dict | None:
    """Hur mycket Unibets chans rört sig åt vårt håll efter tipset, i procentenheter (snitt), och antal åt varje håll."""
    d = [(float(r["pu_sist"]) - float(r["pu"])) * 100 for r in rader if r.get("pu_sist") is not None and r.get("pu") is not None]
    if not d:
        return None
    return dict(n=len(d), snitt=sum(d) / len(d), vart=sum(v > 0.05 for v in d), mot=sum(v < -0.05 for v in d))


def prisrorelse_html(rader: list[dict]) -> str:
    alla, tips = prisrorelse(rader), prisrorelse([r for r in rader if r.get("tips")])
    if not alla:
        return ""
    rad = "".join(f"<tr><td>{namn}</td><td class='num'>{x['n']}</td><td class='num'>{x['vart']}</td><td class='num'>{x['mot']}</td>"
                  f"<td class='num'><b>{x['snitt']:+.1f} pe</b></td></tr>".replace("-", "−").replace(".", ",")
                  for namn, x in (("Alla spel", alla), ("Dagens singlar", tips)) if x)
    return ("<div class='panel stdel'><h3>Unibets pris efter tipset</h3><table><tr><th></th><th class='num'>Mätta</th>"
            f"<th class='num'>Med oss</th><th class='num'>Mot oss</th><th class='num'>Snitt</th></tr>{rad}</table></div>")


def hockeyrader(udata: Path, period: str | None = None) -> list[dict]:
    """Hockeyns pappersböcker (filboken och systemets spel) som enhetliga rader."""
    import json
    from .tips import raknas_ej, tackta_singlar
    ut = []
    for fil, bok in (("spelbok_mojliga.json", "Unibet-filerna"), ("spelbok.json", "Systemets spel")):
        try:
            d = json.loads((Path(udata) / fil).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        alla = (d.get("spel") if isinstance(d, dict) else d) or []
        singlar = tackta_singlar(alla)
        for x in alla:
            t = _utc(x.get("tid"))
            if not _med(x, t, period):
                continue
            st = x.get("status") or "oppen"
            p = x.get("p_modell", x.get("p"))
            fam = str(x.get("familj") or "")
            kombo = x.get("niva") == "kombo"
            ut.append(dict(sport="hockey", bok=bok, kombo=kombo, tips=bool(x.get("tips")), dubbel=raknas_ej(x, singlar),
                           p=float(p) if p is not None else None, odds=float(x.get("odds") or 0), status=st,
                           kr=float(x["utfall"]) if x.get("utfall") is not None else None,
                           marknad="Kombos" if kombo else HOCKEYMARKNAD.get(fam, str(x.get("marknad") or "Övrigt").split(" - ")[0]),
                           over=None if kombo else _sida(x.get("val"), x.get("utfallstyp")), liga=None if kombo else "NHL",
                           **_priser(x),
                           **_visning(x, kombo, "hockey")))
    return ut


def fotbollsrader(udata: Path, period: str | None = None) -> list[dict]:
    """Fotbollsfilernas bok som enhetliga rader."""
    from . import fotbollsfiler as FF
    from .fotbollsfiler import LIGANAMN   # även borttagna ligor, så att äldre spel behåller sitt liganamn
    from .tips import raknas_ej, tackta_singlar
    ut = []
    alla = FF.las_bok(udata)
    singlar = tackta_singlar(alla)
    for x in alla:
        t = _utc(x.get("registrerad"))
        if not _med(x, t, period):
            continue
        kombo = x.get("niva") == "kombo"
        stat = FOTBOLLSTAT.get(str(x.get("stat") or ""), "Övrigt")
        typ = "i matchen" if str(x.get("familj") or "").endswith("_total") else "för laget"
        over = x.get("over") if x.get("over") is not None else _sida(x.get("val"), x.get("utfallstyp"))
        ut.append(dict(sport="fotboll", bok="Fotbollsfilerna", kombo=kombo, tips=bool(x.get("tips")), dubbel=raknas_ej(x, singlar),
                       p=float(x["p"]) if x.get("p") is not None else None, odds=float(x.get("odds") or 0),
                       status=x.get("status") or "oppen", kr=float(x["vinst"]) if x.get("vinst") is not None else None,
                       marknad="Kombos" if kombo else f"{stat} {typ}", over=None if kombo else over,
                       **_priser(x),
                       elva=bool(x["elva_stopp"]) if x.get("elva_stopp") is not None else None,
                       liga=None if kombo else LIGANAMN.get(x.get("liga"), x.get("liga") or "Okänd liga"),
                       **_visning(x, kombo, "fotboll")))
    return ut


def visade(rader: list[dict]) -> list[dict]:
    """Bara det som visats som tips: singlarna på Dagens spel och kombosarna, samma urval som Historik (användaren 2027-01-02)."""
    return [r for r in rader if r.get("kombo") or r.get("tips")]


def bakom(rader: list[dict]) -> list[dict]:
    """Spelen som räknats men aldrig visats; redovisas under Bakom kulisserna på Sammanfattning (2027-01-02)."""
    return [r for r in rader if not (r.get("kombo") or r.get("tips"))]


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 1.0
    p = k / n
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    return max(0.0, c - m), min(1.0, c + m)


def _avgjorda(rader: list[dict]) -> list[dict]:
    return [r for r in rader if r["status"] in ("vann", "forlorade")]


def traffbild(rader: list[dict]) -> dict:
    """Avgjorda singlar: faktiskt antal träffar mot modellens och oddsets väntade antal, totalt och per chansklass."""
    s = [r for r in _avgjorda(rader) if not r["kombo"] and r["p"] is not None and r["odds"] > 1]
    n, k = len(s), sum(r["status"] == "vann" for r in s)
    lo, hi = _wilson(k, n)
    klasser = []
    for a, b, namn in KLASSER:
        d = [r for r in s if a <= r["p"] < b]
        if d:
            klasser.append(dict(namn=namn, n=len(d), vunna=sum(r["status"] == "vann" for r in d),
                                modell=sum(r["p"] for r in d) / len(d), odds=sum(1 / r["odds"] for r in d) / len(d)))
    return dict(n=n, vunna=k, modell=sum(r["p"] for r in s), odds=sum(1 / r["odds"] for r in s), lag=lo, hog=hi,
                klasser=klasser, vagd=sum(float(r["pv"]) for r in s) if s and all(r.get("pv") for r in s) else None)


def uppdelning(rader: list[dict], nyckel) -> list[dict]:
    """Per grupp: antal, avgjorda, vunna, modellens väntade träff, kronor och avkastning. Störst först."""
    grupper: dict = {}
    for r in rader:
        g = nyckel(r)
        if g is not None:
            grupper.setdefault(g, []).append(r)
    ut = []
    for g, d in grupper.items():
        a = _avgjorda(d)
        kr = sum(r["kr"] or 0 for r in a)
        mp = [r["p"] for r in a if r["p"] is not None]
        ut.append(dict(namn=g, spel=len(d), avgjorda=len(a), vunna=sum(r["status"] == "vann" for r in a), kr=kr,
                       roi=kr / (100 * len(a)) if a else None, modell=sum(mp) / len(mp) if mp else None))
    return sorted(ut, key=lambda x: (-x["avgjorda"], -x["spel"], str(x["namn"])))


# ---- visning -----------------------------------------------------------------------------------------------------------

FA_SPEL = 10           # färre avgjorda än så tonas ned i tabellerna: 1 av 1 är inget resultat (2026-12-30)
MIN_FOR_DOM = 30       # färre avgjorda singlar än så: ingen dom, bara siffrorna
SIDA = {True: "Över", False: "Under"}


def _pct(x: float) -> str:
    return f"{x * 100:.0f} %"


def _kr(x: float) -> str:
    return "0" if abs(x) < 0.5 else f"{x:+,.0f}".replace(",", " ").replace("-", "−")


def _stapel(namn: str, andel: float, klass: str, band: tuple[float, float] | None = None) -> str:
    b = "" if band is None else (f"<i class='stband' style='left:{band[0] * 100:.1f}%;width:{(band[1] - band[0]) * 100:.1f}%'>"
                                 "</i>")
    return (f"<div class='strad'><span>{E(namn)}</span><div class='kbar stbar'>{b}"
            f"<i class='stfyll {klass}' style='width:{min(max(andel, 0), 1) * 100:.1f}%'></i></div>"
            f"<b>{_pct(andel)}</b></div>")


def dom(t: dict) -> tuple[str, str, str]:
    """(etikett, färgklass, kort mening) för träffbilden. Ingen dom under MIN_FOR_DOM avgjorda singlar."""
    n = t["n"]
    if not n:
        return "Inget avgjort än", "neutral", ""
    mod = t["modell"] / n
    if n < MIN_FOR_DOM:
        return "För tidigt", "neutral", f"{n} avgjorda, en första dom kräver {MIN_FOR_DOM}."
    if t["lag"] <= mod <= t["hog"]:
        return "I linje med modellen", "gron", "Skillnaden ryms inom slumpen."
    if mod > t["hog"]:
        return "Modellen för optimistisk", "rod", "Färre gick in än slumpen brukar förklara."
    return "Fler gick in än väntat", "gul", "Fler gick in än slumpen brukar förklara."


def traff_html(rader: list[dict]) -> str:
    t = traffbild(rader)
    etikett, farg, mening = dom(t)
    ut = ["<section class='blk'><div class='blkh'><h2 class='blkrub'>Träffar modellen?</h2></div><div class='panel sttraff'>"]
    ut.append(f"<div class='sttopp'><div class='sttal'><b>{t['vunna']}</b> av {t['n']} gick in</div>"
              f"<span class='dom {farg}'>{E(etikett)}</span></div>" if t["n"] else "<p class='sub'>Inga avgjorda spel än.</p>")
    if t["n"]:
        n = t["n"]
        ut.append(_stapel("Gick in", t["vunna"] / n, "fakt", (t["lag"], t["hog"]))
                  + _stapel("Modellen väntade", t["modell"] / n, "mod")
                  + (_stapel("Sammanvägt", t["vagd"] / n, "mod") if t["vagd"] else "")
                  + _stapel("Oddset väntade", t["odds"] / n, "odds"))
        if mening:
            ut.append(f"<p class='sub'>{E(mening)}</p>")
        tips = traffbild([r for r in rader if r["tips"]])
        if tips["n"] and tips["n"] < n:
            vantat = f"{tips['modell']:.1f}".replace(".", ",")
            ut.append(f"<p class='sub'>Dagens singlar: {tips['vunna']} av {tips['n']} (modellen {vantat})</p>")
        if t["klasser"]:
            rad = "".join(f"<tr{'' if k['n'] >= FA_SPEL else ' class=fa'}><td>{E(k['namn'])}</td><td class='num'>{k['n']}</td>"
                          f"<td class='num'><b>{_pct(k['vunna'] / k['n'])}</b></td><td class='num'>{_pct(k['modell'])}</td>"
                          f"<td class='num'>{_pct(k['odds'])}</td></tr>" for k in t["klasser"])
            ut.append("<details class='tkmer stklass'><summary>Per chans enligt modellen</summary><table><tr><th>Modellens chans</th>"
                      "<th class='num'>Spel</th><th class='num'>Gick in</th><th class='num'>Modellen</th>"
                      f"<th class='num'>Oddset</th></tr>{rad}</table></details>")
    ut.append("</div></section>")
    return "".join(ut)


def resultat_html(rader: list[dict]) -> str:
    """Kronorna bredvid träffen på Statistik, räknade som i Historik (100 kr per spel)."""
    klara = [r for r in _avgjorda(rader) if not r.get("dubbel")]
    kr = sum(float(r["kr"] or 0) for r in klara)
    vantar = sum(r["status"] == "oppen" for r in rader if not r.get("dubbel"))
    odds = [r["odds"] for r in klara if r["odds"] > 1]
    kl = "pos" if kr > 0 else "neg" if kr < 0 else ""
    celler = "".join(f"<div class='vkrad'><span>{n}</span><b></b><i>{v}</i></div>" for n, v in (
        ("Avkastning", f"{kr / len(klara):+.0f} %".replace("-", "−") if klara else "–"), ("Avgjorda", str(len(klara))),
        ("Snittodds", f"{sum(odds) / len(odds):.2f}" if odds else "–"), ("Väntar", str(vantar))))
    return ("<section class='blk'><div class='blkh'><h2 class='blkrub'>Resultat</h2></div><div class='panel'>"
            f"<div class='sttal'><b class='{kl}'>{_kr(kr)} kr</b></div><div class='vkrader'>{celler}</div></div></section>")


def lasraknare(udata: Path) -> dict:
    """Avgjorda spel i Januari mot låset (plan avsnitt 71): visade singlar, kombos och bakgrunden, det vill säga spel som
    klarade alla krav men inte visades på grund av dagsgränsen (ett per match, bara matcher utan visat tips)."""
    from . import fotbollsfiler as FF
    from .januari import speldag
    try:
        hockey = json.loads((Path(udata) / "spelbok_mojliga.json").read_text(encoding="utf-8")).get("spel") or []
    except (OSError, ValueError, AttributeError):
        hockey = []
    ut = dict(singlar=0, kombos=0, bakgrund=0, bakgrund_in=0)
    for spel in (hockey, FF.las_bok(udata)):
        spel = [x for x in spel if _med(x, _utc(x.get("registrerad") or x.get("tid")), "jan")]
        nyckel = lambda x: (x.get("match"), speldag(x.get("start")))      # noqa: E731
        klar = lambda x: x.get("status") in ("vann", "forlorade")          # noqa: E731
        ut["kombos"] += sum(klar(x) for x in spel if x.get("niva") == "kombo")
        tips = [x for x in spel if x.get("tips") and x.get("niva") != "kombo"]
        ut["singlar"] += sum(map(klar, tips))
        sedda = {nyckel(x) for x in tips}
        for x in spel:
            if x.get("kvalad") and not x.get("tips") and nyckel(x) not in sedda:
                sedda.add(nyckel(x))
                ut["bakgrund"] += klar(x)
                ut["bakgrund_in"] += x.get("status") == "vann"
    ut["totalt"] = ut["singlar"] + ut["kombos"] + ut["bakgrund"]
    return ut


def las_html(udata: Path) -> str:
    """Rutan om låset på Statistik (båda sporterna ihop). Tom före januaristarten."""
    from . import januari as JAN
    if not JAN.PA:
        return ""
    r = lasraknare(udata)
    bakgrund = f"i bakgrunden {r['bakgrund']}" + (f" ({r['bakgrund_in']} gick in)" if r["bakgrund"] else "")
    return ("<section class='blk'><div class='blkh'><h2 class='blkrub'>Låset</h2></div><div class='panel sttraff'>"
            f"<div class='sttopp'><div class='sttal'><b>{r['totalt']}</b> av {JAN.LASMAL} avgjorda</div></div>"
            f"{_stapel('Båda sporterna', r['totalt'] / JAN.LASMAL, 'fakt')}"
            f"<p class='sub'>Singlar {r['singlar']} · kombos {r['kombos']} · {bakgrund}</p></div></section>")


def _tabell(titel: str, grupper: list[dict], namn=lambda g: str(g)) -> str:
    if not grupper:
        return ""
    rad = []
    for g in (g for g in grupper if g["avgjorda"]):
        n, fa = g["avgjorda"], g["avgjorda"] < FA_SPEL
        kl = "" if fa else "pos" if g["kr"] > 0 else "neg" if g["kr"] < 0 else ""
        roi = "få spel" if fa else f"{g['roi'] * 100:+.0f} %".replace("-", "−")
        oppna = f"<small>{g['spel'] - n} öppna</small>" if g["spel"] > n else ""
        rad.append(f"<tr{' class=fa' if fa else ''}><td>{E(namn(g['namn']))}{oppna}</td>"
                   f"<td class='num'>{g['vunna']} av {n}<small>{'' if fa else _pct(g['vunna'] / n)}</small></td>"
                   f"<td class='num'>{'–' if g['modell'] is None else _pct(g['modell'])}</td>"
                   f"<td class='num {kl}'>{_kr(g['kr'])} kr<small>{roi}</small></td></tr>")
    oavgjorda = ", ".join(f"{namn(g['namn'])} ({g['spel']})" for g in grupper if not g["avgjorda"])
    fot = f"<p class='sub'>Väntar: {E(oavgjorda)}</p>" if oavgjorda else ""
    if not rad:
        return f"<div class='panel stdel'><h3>{E(titel)}</h3>{fot}</div>"
    return (f"<div class='panel stdel'><h3>{E(titel)}</h3><table><tr><th></th><th class='num'>Gick in</th>"
            f"<th class='num'>Modellen</th><th class='num'>Resultat</th></tr>{''.join(rad)}</table>{fot}</div>")


FLYTT = {"vart": "Med oss", "mot": "Mot oss", "samma": "Oförändrad"}


ODDSKLASSER = ((0.0, 1.5, "Under 1.50"), (1.5, 1.7, "1.50–1.69"), (1.7, 1.85, "1.70–1.84"), (1.85, 2.0001, "1.85–2.00"),
               (2.0001, 99.0, "Över 2.00"))
VARDEKLASSER = ((-9.0, 0.05, "Under 5 %"), (0.05, 0.10, "5–9 %"), (0.10, 9.0, "10 % eller mer"))


def _klass(v: float | None, klasser) -> str | None:
    return None if v is None else next((namn for a, b, namn in klasser if a <= v < b), None)


def _varde(r: dict) -> float | None:
    """Värdet när tipset gavs, samma mått som på kortet: den sammanvägda chansen när den finns, annars modellens."""
    p = r.get("pv") or r.get("p")
    return float(p) * r["odds"] - 1 if p and r.get("odds") else None


def uppdelning_html(rader: list[dict]) -> str:
    if not _avgjorda(rader) and not any(r.get("elva") for r in rader):       # tabeller med bara streck säger ingenting (2026-12-30)
        return ""
    delar = [_tabell("Per marknad", uppdelning(rader, lambda r: r["marknad"])),
             _tabell("Över mot under", uppdelning([r for r in rader if r["over"] is not None], lambda r: r["over"]),
                     lambda g: SIDA.get(g, str(g)))]
    elva = uppdelning([r for r in rader if r.get("elva")], lambda r: "Märkta Spela inte")
    if elva:         # plan avsnitt 69: hade de gått in ändå?
        delar.append(_tabell("Startelvan", elva))
    ligor = uppdelning([r for r in rader if r["liga"]], lambda r: r["liga"])
    if len(ligor) > 1:
        delar.append(_tabell("Per liga", ligor))
    singlar = [r for r in rader if not r["kombo"]]
    if len(singlar) < len(rader):
        delar.append(_tabell("Singlar mot kombos", uppdelning(rader, lambda r: "Kombos" if r["kombo"] else "Singlar")))
    for titel, klasser, matt in (("Per odds", ODDSKLASSER, lambda r: r["odds"]), ("Per värde", VARDEKLASSER, _varde)):
        g = uppdelning(singlar, lambda r, k=klasser, m=matt: _klass(m(r), k))
        i_ordning = [namn for _, _, namn in klasser]
        delar.append(_tabell(titel, sorted(g, key=lambda x: i_ordning.index(x["namn"]))))
    return ("<section class='blk'><div class='blkh'><h2 class='blkrub'>Uppdelat</h2></div>"
            f"<div class='stgrid'>{''.join(delar)}</div></section>")


def rorelse_html(rader: list[dict]) -> str:
    """Vad Unibet gjorde efter tipset: linjen med eller mot oss och prisets rörelse. Bara under Teknik (2026-12-30)."""
    flytt = uppdelning([r for r in rader if r.get("flytt") in FLYTT], lambda r: r["flytt"])
    delar = (_tabell("Linjen efter tipset", flytt, lambda g: FLYTT.get(g, str(g))) if flytt else "") + prisrorelse_html(rader)
    return f"<div class='stgrid'>{delar}</div>" if delar else ""


def kompakt_html(rader: list[dict], namn: str, ikon: str, sport: str) -> str:
    """En rad per sport på Sammanfattning: träff mot modellen sedan provperiodens start och kronorna (100 kr per spel)."""
    t = traffbild(rader)
    klara = [r for r in _avgjorda(rader) if not r.get("dubbel")]      # som du spelar (2026-12-19)
    kr = sum(float(r["kr"] or 0) for r in klara)
    etikett, farg, _ = dom(t)
    kl = "pos" if kr > 0 else "neg" if kr < 0 else ""
    if t["n"]:
        stapel = (f"<div class='kbar vkbar' role='img' aria-label='{t['vunna'] / t['n']:.0%} gick in, modellen väntade "
                  f"{t['modell'] / t['n']:.0%}'><i style='width:{t['vunna'] / t['n']:.1%}'></i>"
                  f"<s style='left:{t['modell'] / t['n']:.1%}'></s></div>"
                  f"<div class='vkleg'><span>Modellen väntade <b>{_tal1(t['modell'])}</b></span></div>")
    else:
        stapel = ""
    return (f"<div class='panel skomp'><div class='skh'><h3>{E((ikon + ' ') if ikon else '')}{E(namn)}</h3><span class='dom {farg}'>{E(etikett)}</span></div>"
            f"<div class='vkmitt'><div><div class='sttal'>{'<b>' + str(t['vunna']) + '</b> av ' + str(t['n']) + ' gick in' if t['n'] else 'Inga avgjorda singlar'}</div>{stapel}</div>"
            f"<div class='vkkr {kl}'><b>{_kr(kr)} kr</b><small>{len(klara)} avgjorda</small></div></div>"
            f"<button type='button' class='tillsport' data-tillsport='{E(sport)}'>Visa {E(namn.lower())}</button></div>")


def _tal1(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")
