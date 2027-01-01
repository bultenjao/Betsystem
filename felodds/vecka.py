"""Veckosammanfattningen (2026-12-06, användarens önskemål; bara visning).

Varje måndag summeras förra veckan (måndag–söndag, svensk tid, efter matchens start) ur samma pappersböcker som
"Träffar modellen?" (`statistik.hockeyrader`, `fotbollsrader`): hur många singlar som gick in mot modellens väntade antal,
kronorna (100 kr per spel, papperspengar), bästa och sämsta marknad och hur nära det var (spelet som missade med minst
marginal). En vecka är för kort för att säga något om modellen; det står på kortet.
"""
from __future__ import annotations

import html
from datetime import datetime, timezone

import pandas as pd

from .tips import _tal

E = html.escape
STHLM = "Europe/Stockholm"


def veckostart(nu: datetime | None = None, bakat: int = 1) -> pd.Timestamp:
    """Måndag kl. 00 svensk tid för veckan `bakat` veckor före den pågående (1 = förra veckan, 0 = den här)."""
    t = pd.Timestamp(nu or datetime.now(timezone.utc))
    t = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert(STHLM)
    mandag = t.normalize() - pd.Timedelta(days=t.weekday())
    return mandag - pd.Timedelta(weeks=bakat)


def sammanfatta(rader: list[dict], fran: pd.Timestamp, till: pd.Timestamp) -> dict:
    """Singlar och kombos med match i [fran, till): träff mot modellen, kronor, marknader och närmaste missen."""
    d = [r for r in rader if r.get("start") is not None and fran <= r["start"] < till]
    singlar = [r for r in d if not r["kombo"] and r["status"] in ("vann", "forlorade") and r.get("p") is not None]
    klara = [r for r in d if r["status"] in ("vann", "forlorade") and not r.get("dubbel")]   # som du spelar (2026-12-19)
    kr = sum(float(r["kr"] or 0) for r in klara)
    marknad: dict = {}
    for r in klara:
        m = marknad.setdefault(r["marknad"], dict(namn=r["marknad"], n=0, vunna=0, kr=0.0))
        m["n"] += 1
        m["vunna"] += r["status"] == "vann"
        m["kr"] += float(r["kr"] or 0)
    mk = sorted((m for m in marknad.values() if m["n"] >= 2), key=lambda m: m["kr"], reverse=True)
    nara = []
    for r in singlar:
        if r.get("faktiskt") is not None and r.get("linje") is not None:
            nara.append((abs(r["faktiskt"] - r["linje"]), r))
    nara = [x for x in nara if x[0] <= max(1.5, 0.1 * x[1]["linje"])]      # "närmast" bara när det var nära (2026-12-21)
    missar = sorted((x for x in nara if x[1]["status"] == "forlorade"), key=lambda x: x[0])
    traffar = sorted((x for x in nara if x[1]["status"] == "vann"), key=lambda x: x[0])
    return dict(fran=fran, till=till, spel=len(d), avgjorda=len(klara), oppna=sum(r["status"] == "oppen" for r in d),
                n=len(singlar), vunna=sum(r["status"] == "vann" for r in singlar), modell=sum(r["p"] for r in singlar),
                tips_n=sum(1 for r in singlar if r.get("tips")), tips_vunna=sum(1 for r in singlar if r.get("tips") and r["status"] == "vann"),
                kr=kr, roi=kr / (100 * len(klara)) if klara else 0.0,
                basta=mk[0] if mk and mk[0]["kr"] > 0 else None,      # en förlust är aldrig "bäst" (2027-01-02)
                samsta=mk[-1] if mk and mk[-1]["kr"] < 0 else None,
                narmast_miss=missar[0][1] if missar else None, narmast_traff=traffar[0][1] if traffar else None)


def _kr(x: float) -> str:
    return "0 kr" if round(x) == 0 else f"{x:+,.0f} kr".replace(",", " ").replace("-", "−")


def _nara(r: dict, miss: bool) -> str:
    f, l = r["faktiskt"], r["linje"]
    avst = abs(f - l)
    steg = "en" if avst <= 0.5 else _tal(avst + 0.5)
    enhet = r.get("enhet") or ""
    if miss:
        return f"<b>{E(r['titel'])}</b> slutade {_tal(f)} {E(enhet)}: {steg} från att gå in."
    return f"<b>{E(r['titel'])}</b> slutade {_tal(f)} {E(enhet)}: {steg} från att missa."


def kort_html(s: dict, titel: str, sport: str = "", klass: str = "") -> str:
    """Veckokortet. Tomt om veckan inte hade något spel."""
    if not s["spel"]:
        return ""
    vecka = s["fran"].isocalendar()[1]
    slut = s["till"] - pd.Timedelta(days=1)
    man = "jan feb mar apr maj jun jul aug sep okt nov dec".split()
    datum = (f"{s['fran'].day}–{slut.day} {man[slut.month - 1]}" if s["fran"].month == slut.month
             else f"{s['fran'].day} {man[s['fran'].month - 1]}–{slut.day} {man[slut.month - 1]}")
    under = f"v. {vecka} · {datum}" + (f" · {E(sport[:1].upper() + sport[1:])}" if sport else "")
    if s["n"]:
        andel, mod = s["vunna"] / s["n"], s["modell"] / s["n"]
        tal = (f"<div class='sttal'><b>{s['vunna']}</b> av {s['n']} gick in</div>"
               f"<div class='kbar vkbar' role='img' aria-label='{andel:.0%} gick in, modellen väntade {mod:.0%}'>"
               f"<i style='width:{andel:.1%}'></i><s style='left:{mod:.1%}'></s></div>"
               f"<div class='vkleg'><span>Modellen väntade <b>{_tal(round(s['modell'], 1))}</b></span>"
               + (f"<span>Dagens singlar: <b>{s['tips_vunna']} av {s['tips_n']}</b></span>" if 0 < s["tips_n"] < s["n"] else "") + "</div>")
    else:
        tal = "<div class='sttal'>Inga avgjorda singlar</div>"
    krk = "pos" if s["kr"] > 0 else "neg" if s["kr"] < 0 else ""
    rader = []
    if s["basta"]:
        rader.append(f"<div class='vkrad'><span>Bäst</span><b>{E(s['basta']['namn'])}</b>"
                     f"<i class='{'pos' if s['basta']['kr'] > 0 else 'neg' if s['basta']['kr'] < 0 else ''}'>{_kr(s['basta']['kr'])}</i></div>")
    if s["samsta"]:
        rader.append(f"<div class='vkrad'><span>Sämst</span><b>{E(s['samsta']['namn'])}</b>"
                     f"<i class='{'pos' if s['samsta']['kr'] > 0 else 'neg' if s['samsta']['kr'] < 0 else ''}'>{_kr(s['samsta']['kr'])}</i></div>")
    if s["narmast_miss"]:
        rader.append(f"<div class='vknara'><span>Närmast</span><p>{_nara(s['narmast_miss'], True)}</p></div>")
    elif s["narmast_traff"]:
        rader.append(f"<div class='vknara'><span>Närmast</span><p>{_nara(s['narmast_traff'], False)}</p></div>")
    oppna = f" · {s['oppna']} väntar" if s["oppna"] else ""
    return (f"<article class='vk {E(klass)}'><div class='vkh'><h3>{E(titel)}</h3><span class='sub'>{under}</span></div>"
            f"<div class='vkmitt'><div>{tal}</div><div class='vkkr {krk}'><b>{_kr(s['kr'])}</b>"
            f"<small>{s['avgjorda']} avgjorda{oppna}</small></div></div>{"<div class='vkrader'>" + ''.join(rader) + "</div>" if rader else ""}</article>")


def veckokort(rader: list[dict], sport: str = "", nu: datetime | None = None, bada: bool = False) -> str:
    """Förra veckans kort; finns inget förra veckan visas veckan hittills. bada=True: båda om de finns."""
    forra, denna, nasta = veckostart(nu, 1), veckostart(nu, 0), veckostart(nu, -1)
    ut = kort_html(sammanfatta(rader, forra, denna), "Förra veckan", sport)
    if bada or not ut:
        ut += kort_html(sammanfatta(rader, denna, nasta), "Veckan hittills", sport, "hittills")
    return ut


def veckoval(rader: list[dict], sport: str = "", nu: datetime | None = None, fran: str | None = None) -> str:
    """Veckoknappar (2026-12-07, användarens val): v. 49, v. 50 … och ett veckokort i taget.

    En knapp per vecka med spel sedan `fran` (provperiodens start om inget anges). Förvald är den senaste veckan med
    avgjorda spel, annars den senaste veckan. Tomt om ingen vecka har spel.
    """
    if fran is None:
        from .pappersbok import PROVPERIOD_START
        fran = PROVPERIOD_START
    forsta = veckostart(pd.Timestamp(fran).to_pydatetime(), 0)
    denna = veckostart(nu, 0)
    veckor = []
    v = forsta
    while v <= denna:
        s = sammanfatta(rader, v, v + pd.Timedelta(weeks=1))
        if s["spel"]:
            titel = ("Veckan hittills" if v == denna else "Förra veckan" if v == denna - pd.Timedelta(weeks=1)
                     else f"Vecka {v.isocalendar()[1]}")
            veckor.append((v, s, titel))
        v += pd.Timedelta(weeks=1)
    if not veckor:
        return ""
    med_avgjorda = [i for i, (_, s, _) in enumerate(veckor) if s["avgjorda"]]
    vald = med_avgjorda[-1] if med_avgjorda else len(veckor) - 1
    knappar, kort = [], []
    for i, (v, s, titel) in enumerate(veckor):
        nr = v.isocalendar()[1]
        ar = i == vald
        knappar.append(f"<button type='button' class='vkknapp{' vald' if ar else ''}' data-v='{nr}' "
                       f"aria-pressed='{'true' if ar else 'false'}'>v. {nr}</button>")
        k = kort_html(s, titel, sport, "hittills" if titel == "Veckan hittills" else "")
        kort.append(k.replace("<article class='vk", f"<article data-v='{nr}'{'' if ar else ' hidden'} class='vk", 1))
    val = f"<div class='vkval' role='group' aria-label='Välj vecka'>{''.join(knappar)}</div>" if len(knappar) > 1 else ""
    return f"<div class='vkv'>{val}{''.join(kort)}</div>"
