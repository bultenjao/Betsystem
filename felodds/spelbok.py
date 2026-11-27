"""Spelbok i övningsläge: hypotetiska insatser, aldrig riktiga spel.

Frivillig budget- och förlustgräns. Fraktionell Kelly finns bara som simulering, med varning.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .odds import kelly_fraction

VARNING = ("Övningsläge: inga riktiga pengar. Spelbolagen tar en marginal på varje odds och de flesta "
           "spelstrategier förlorar över tid. 18+. Stäng av dig från allt licensierat spel via Spelpaus.se. "
           "Stöd för spelare och anhöriga: Stödlinjen 020-81 91 00, stodlinjen.se.")


@dataclass
class Spelbok:
    path: Path
    budget: float | None = None        # max total insats (frivillig)
    forlustgrans: float | None = None  # stopp när förlusten når detta (frivillig)
    spel: list = field(default_factory=list)

    @classmethod
    def load(cls, path: Path, **kw) -> "Spelbok":
        path = Path(path)
        sb = cls(path, **kw)
        if path.exists():
            d = json.loads(path.read_text())
            sb.spel = d.get("spel", [])
            sb.budget = d.get("budget", sb.budget)
            sb.forlustgrans = d.get("forlustgrans", sb.forlustgrans)
        return sb

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"budget": self.budget, "forlustgrans": self.forlustgrans, "spel": self.spel},
                                        ensure_ascii=False, indent=1))

    def resultat(self) -> float:
        return sum(s["utfall"] for s in self.spel if s.get("utfall") is not None)

    def total_insats(self) -> float:
        return sum(s["insats"] for s in self.spel)

    def lagg_till(self, beskrivning: str, odds: float, insats: float, p_modell: float | None = None) -> dict:
        if self.forlustgrans is not None and -self.resultat() >= self.forlustgrans:
            raise ValueError("Förlustgränsen är nådd. Övningsspelboken tar inte emot fler spel.")
        if self.budget is not None and self.total_insats() + insats > self.budget:
            raise ValueError("Budgeten skulle överskridas.")
        s = dict(tid=datetime.now().isoformat(timespec="minutes"), beskrivning=beskrivning, odds=odds, insats=insats,
                 p_modell=p_modell, utfall=None)
        self.spel.append(s)
        self.save()
        return s

    def avgor(self, index: int, vann: bool):
        s = self.spel[index]
        s["utfall"] = s["insats"] * (s["odds"] - 1) if vann else -s["insats"]
        self.save()

    def sammanfattning(self) -> dict:
        avg = [s for s in self.spel if s.get("utfall") is not None]
        ins = sum(s["insats"] for s in avg)
        return dict(antal=len(self.spel), avgjorda=len(avg), resultat=self.resultat(),
                    roi=(self.resultat() / ins) if ins else 0.0, varning=VARNING)


def simulerad_kelly_insats(bank: float, p: float, odds: float, fraktion: float = 0.25) -> tuple[float, str]:
    """Endast simulering. Returnerar (insats, varning)."""
    return bank * kelly_fraction(p, odds, fraktion), ("Simulering: Kelly förutsätter exakt rätt sannolikhet. "
                                                      "Modellens sannolikheter är osäkra; använd inte detta för riktiga spel.")
