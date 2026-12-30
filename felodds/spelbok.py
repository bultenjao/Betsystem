"""Spelbok i övningsläge: hypotetiska insatser, aldrig riktiga spel.

- Frivillig budget (max total insats) och förlustgräns. Förlustgränsen räknar med det värsta utfallet:
  redan förlorat plus alla öppna insatser plus det nya spelet får inte överstiga gränsen.
- Spel kan läggas till för hand eller från flaggregistret (data/flaggor.csv) och avgöras automatiskt
  mot NHL:s resultat och MoneyPucks spelarloggar (felodds/avgorande.py).
- Fraktionell Kelly finns bara som simulering, med varning.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .evaluate import bootstrap_ci
from .odds import kelly_fraction

VARNING = ("Övningsläge: inga riktiga pengar. Spelbolagen tar en marginal på varje odds och de flesta "
           "spelstrategier förlorar över tid. 18+. Stäng av dig från allt licensierat spel via Spelpaus.se. "
           "Stöd för spelare och anhöriga: Stödlinjen 020-81 91 00, stodlinjen.se.")
KELLY_VARNING = ("Simulering: Kelly förutsätter exakt rätt sannolikhet. Modellens sannolikheter är osäkra och "
                 "ingen edge är bevisad; använd inte detta för riktiga spel.")
MIN_FOR_KI = 10  # konfidensintervall för ROI visas först från så många avgjorda spel
META_KEYS = ("match", "home", "away", "start", "familj", "marknad", "val", "utfallstyp", "deltagare", "linje",
             "marknadslinje", "offer_id", "event_id", "niva", "ev", "kalla", "ben", "bolag", "dagens_spel_id", "lag", "tips", "modellversion", "p_unibet", "p_vagd", "p_hojd")


def _key(d: dict) -> tuple:
    linje = d.get("linje")
    linje = None if linje is None or (isinstance(linje, float) and np.isnan(linje)) else float(linje)
    return (str(d.get("offer_id")), d.get("utfallstyp"), d.get("deltagare") or "", linje)


@dataclass
class Spelbok:
    path: Path
    budget: float | None = None        # max total insats (frivillig)
    forlustgrans: float | None = None  # max förlust, räknat på värsta utfallet (frivillig)
    spel: list = field(default_factory=list)
    startkassa: float = 10000.0        # hypotetisk startkassa för papperskassan

    def __post_init__(self):
        self.path = Path(self.path)

    @classmethod
    def load(cls, path: Path, **kw) -> "Spelbok":
        path = Path(path)
        sb = cls(path, **kw)
        if path.exists():
            d = json.loads(path.read_text())
            sb.spel = d.get("spel", [])
            sb.budget = d.get("budget", sb.budget)
            sb.forlustgrans = d.get("forlustgrans", sb.forlustgrans)
            sb.startkassa = d.get("startkassa", sb.startkassa)
        return sb

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"budget": self.budget, "forlustgrans": self.forlustgrans,
                                         "startkassa": self.startkassa, "spel": self.spel},
                                        ensure_ascii=False, indent=1, default=str))

    # ---------------------------------------------------------------- belopp
    def resultat(self) -> float:
        return sum(s["utfall"] for s in self.spel if s.get("utfall") is not None)

    def total_insats(self) -> float:
        return sum(s["insats"] for s in self.spel)

    def oppna(self) -> list:
        return [s for s in self.spel if s.get("utfall") is None]

    def varsta_forlust(self, ny_insats: float = 0.0) -> float:
        return -self.resultat() + sum(s["insats"] for s in self.oppna()) + ny_insats

    # ---------------------------------------------------------------- ändra
    def lagg_till(self, beskrivning: str, odds: float, insats: float, p_modell: float | None = None, **meta) -> dict:
        if odds <= 1.0 or insats <= 0:
            raise ValueError("Odds måste vara över 1 och insatsen positiv.")
        if self.forlustgrans is not None and self.varsta_forlust(insats) > self.forlustgrans + 1e-9:
            raise ValueError("Förlustgränsen skulle kunna överskridas (förlorat + öppna insatser + nytt spel). "
                             "Övningsspelboken tar inte emot spelet.")
        if self.budget is not None and self.total_insats() + insats > self.budget + 1e-9:
            raise ValueError("Budgeten skulle överskridas.")
        s = dict(tid=datetime.now().isoformat(timespec="minutes"), beskrivning=beskrivning, odds=float(odds),
                 insats=float(insats), p_modell=None if p_modell is None else float(p_modell), utfall=None, status=None,
                 **{k: meta[k] for k in META_KEYS if k in meta and meta[k] is not None})
        self.spel.append(s)
        self.save()
        return s

    def avgor(self, index: int, vann: bool | None, status: str | None = None, forklaring: str = "",
              odds: float | None = None):
        """vann=True/False, eller status="ogiltigt" (insatsen tillbaka). odds: faktiska odds om ett
        ben i en kombo blev ogiltigt (standard: spelets odds)."""
        s = self.spel[index]
        status = status or ("vann" if vann else "forlorade")
        o = s["odds"] if odds is None else odds
        s["status"] = status
        s["utfall"] = {"vann": s["insats"] * (o - 1), "forlorade": -s["insats"], "ogiltigt": 0.0}[status]
        s["avgjord"] = datetime.now().isoformat(timespec="minutes")
        if forklaring:
            s["forklaring"] = forklaring
        self.save()

    def avgor_automatiskt(self, results: pd.DataFrame, player_logs: pd.DataFrame | None = None) -> list[tuple[int, str, str]]:
        """Avgör öppna spel som går att avgöra. Returnerar [(index, status, förklaring)]."""
        from .avgorande import settle, settle_combo
        done = []
        for i, s in enumerate(self.spel):
            if s.get("utfall") is not None:
                continue
            if s.get("ben"):
                status, odds, why = settle_combo(s, results, player_logs)
            else:
                (status, why), odds = settle(s, results, player_logs), None
            if status is not None:
                self.avgor(i, status == "vann", status=status, forklaring=why, odds=odds)
                done.append((i, status, why))
        return done

    def ta_bort_oppna(self, kalla: str, datum: str) -> int:
        """Tar bort ännu inte avgjorda spel från en källa som lades till ett visst datum (vid ny analys)."""
        fore = len(self.spel)
        self.spel = [x for x in self.spel if not (x.get("kalla") == kalla and x.get("utfall") is None
                                                   and str(x.get("tid", ""))[:10] == datum)]
        if len(self.spel) != fore:
            self.save()
        return fore - len(self.spel)

    def ta_bort_ej_langre_flaggade(self, nycklar, nu: str) -> int:
        """Tar bort öppna flaggspel vars match inte startat och som inte längre flaggas (vid ny analys av filer)."""
        from .clv import flagg_nyckel
        nycklar, fore = set(nycklar), len(self.spel)

        def bort(x) -> bool:
            if x.get("kalla") != "flaggregister" or x.get("utfall") is not None or not x.get("start"):
                return False
            try:
                startat = pd.Timestamp(x["start"]) <= pd.Timestamp(nu)
            except (ValueError, TypeError):
                return False
            return not startat and flagg_nyckel(x) not in nycklar
        self.spel = [x for x in self.spel if not bort(x)]
        if len(self.spel) != fore:
            self.save()
        return fore - len(self.spel)

    def ta_bort_dagens_spel(self, ids) -> int:
        """Tar bort ännu inte avgjorda övningsspel som hör till de givna dagens-spel-id:na (vid ny analys)."""
        ids, fore = set(ids), len(self.spel)
        self.spel = [x for x in self.spel if not (x.get("dagens_spel_id") in ids and x.get("utfall") is None)]
        if len(self.spel) != fore:
            self.save()
        return fore - len(self.spel)

    def lagg_till_fran_flaggor(self, ledger: pd.DataFrame, insats: float, datum: str | None = None,
                               fran: str | None = None, omladdade=(), alla: bool = False) -> list[dict]:
        """Lägger till registrerade flaggor (felodds) som övningsspel med fast insats. Dubbletter hoppas över.

        fran/omladdade: för matcher som laddats upp på nytt efter testperiodens start (fran) räknas bara spel
        registrerade därefter som dubbletter, så att spelet registreras på nytt i testperioden (2026-12-19).
        alla=True: gäller alla matcher, så att ett spel från före januaristarten registreras på nytt efter den."""
        if ledger is None or ledger.empty:
            return []
        L = ledger.copy()
        if datum:
            L = L[L["registrerad"].astype(str).str[:10] == datum]
        om = {str(x) for x in omladdade}

        def fore(s) -> bool:
            try:
                t = pd.Timestamp(s.get("tid"))
                t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
                return bool(t < pd.Timestamp(fran))
            except (ValueError, TypeError):
                return False
        have = {_key(s) for s in self.spel
                if not (fran and (alla or str(s.get("event_id")) in om) and fore(s))}
        added = []
        for r in L.to_dict("records"):
            r = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()}
            if _key(r) in have:
                continue
            match = r.get("match") or ""
            home, _, away = match.partition(" - ")
            added.append(self.lagg_till(f"{match}: {r.get('marknad')} {r.get('val')}", float(r["odds"]), insats,
                                        r.get("p"), home=home, away=away, kalla="flaggregister",
                                        **{k: r.get(k) for k in META_KEYS if k not in ("home", "away", "kalla")}))
            have.add(_key(r))
        return added

    # ---------------------------------------------------------------- sammanfattning
    def kurva(self) -> list[tuple[str, float]]:
        """Kumulativt resultat per avgjort spel, i ordning efter avgörandetid (sedan tillagd)."""
        avg = [s for s in self.spel if s.get("utfall") is not None]
        avg.sort(key=lambda s: (s.get("avgjord") or s["tid"], s["tid"]))
        tot, out = 0.0, []
        for s in avg:
            tot += s["utfall"]
            out.append(((s.get("avgjord") or s["tid"])[:10], round(tot, 2)))
        return out

    def per_dag(self) -> list[dict]:
        """Resultat per avgörandedag med ackumulerad kassa."""
        avg = [s for s in self.spel if s.get("utfall") is not None]
        dagar = {}
        for s in avg:
            d = (s.get("avgjord") or s["tid"])[:10]
            x = dagar.setdefault(d, dict(datum=d, spel=0, vunna=0, insats=0.0, resultat=0.0))
            x["spel"] += 1
            x["vunna"] += s.get("status") == "vann"
            x["insats"] += s["insats"] if s.get("status") != "ogiltigt" else 0.0
            x["resultat"] += s["utfall"]
        kassa, out = self.startkassa, []
        for d in sorted(dagar):
            kassa += dagar[d]["resultat"]
            out.append({**dagar[d], "kassa": kassa})
        return out

    def sammanfattning(self, closing: pd.DataFrame | None = None) -> dict:
        avg = [s for s in self.spel if s.get("utfall") is not None and s.get("status") != "ogiltigt"]
        ins = sum(s["insats"] for s in avg)
        out = dict(antal=len(self.spel), avgjorda=len([s for s in self.spel if s.get("utfall") is not None]),
                   oppna=len(self.oppna()), ogiltiga=len([s for s in self.spel if s.get("status") == "ogiltigt"]),
                   vunna=len([s for s in avg if s.get("status") == "vann" or s["utfall"] > 0]),
                   resultat=self.resultat(), insats_avgjorda=ins, roi=(self.resultat() / ins) if ins else 0.0,
                   budget=self.budget, forlustgrans=self.forlustgrans, total_insats=self.total_insats(),
                   varsta_forlust=max(0.0, self.varsta_forlust()), startkassa=self.startkassa,
                   kassa=self.startkassa + self.resultat(), varning=VARNING)
        if len(avg) >= MIN_FOR_KI:
            r = np.array([s["utfall"] / s["insats"] for s in avg])
            out["roi_ki"] = bootstrap_ci(r)[1:]
        if closing is not None and not closing.empty:
            out.update(self._clv(closing))
        out["kelly"] = kelly_simulering(self.spel)
        return out

    def _clv(self, closing: pd.DataFrame) -> dict:
        from .clv import ledger_clv
        rows = [dict(offer_id=s.get("offer_id"), utfallstyp=s.get("utfallstyp"), deltagare=s.get("deltagare") or "",
                     linje=s.get("linje"), odds=s["odds"]) for s in self.spel if s.get("offer_id") is not None]
        if not rows:
            return {}
        L = pd.DataFrame(rows)
        c = closing.copy()
        L["offer_id"] = L["offer_id"].astype(str)
        c["offer_id"] = c["offer_id"].astype(str)
        m = ledger_clv(L, c)
        if m.empty:
            return {}
        mean, lo, hi = bootstrap_ci(m["clv"].to_numpy())
        return dict(clv_antal=len(m), clv=mean, clv_ki=(lo, hi))


def kelly_simulering(spel: list, bank: float = 1000.0, fraktion: float = 0.25) -> dict:
    """Endast simulering: hur en bank hade utvecklats med fraktionell Kelly på de avgjorda spelen
    (i tidsordning, med modellens sannolikhet). Ogiltiga spel och spel utan sannolikhet hoppas över."""
    avg = [s for s in spel if s.get("utfall") is not None and s.get("p_modell") and s.get("status") != "ogiltigt"]
    avg.sort(key=lambda s: (s.get("avgjord") or s["tid"], s["tid"]))
    b = bank
    for s in avg:
        stake = b * kelly_fraction(s["p_modell"], s["odds"], fraktion)
        b += stake * (s["odds"] - 1) if s["utfall"] > 0 else -stake
    return dict(startbank=bank, slutbank=round(b, 2), antal=len(avg), fraktion=fraktion, varning=KELLY_VARNING)


def simulerad_kelly_insats(bank: float, p: float, odds: float, fraktion: float = 0.25) -> tuple[float, str]:
    """Endast simulering. Returnerar (insats, varning)."""
    return bank * kelly_fraction(p, odds, fraktion), KELLY_VARNING
