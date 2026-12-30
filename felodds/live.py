"""Matchdagsanalys: modellens sannolikheter mot oddsfiler, med osäkerhet, skäl och flaggning.

Lagens väntade mål kommer antingen från den anpassade målmodellen/ensemblen (när historik finns)
eller från lagstatistik via lambdas_from_team_stats (provisoriskt, märks så i rapporten).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.stats import norm

from . import kalibrering as KAL
from .flagging import Bet
from .goals import MatchProbs
from .ingest import classify_market
from .players import PlayerInput, PlayerParams, count_distribution, hit_rate, p_at_least, p_over

LEAGUE_GOALS = 3.13
LEAGUE_SHOTS = 27.3
GOALIE_SV = 0.897


@dataclass
class TeamStats:
    gp: int
    gf: float      # mål per match
    ga: float
    sf: float      # skott per match
    sa: float
    l10_gf: float | None = None
    l10_ga: float | None = None
    goalie_sv: float | None = None
    goalie_gp: int = 0
    injury_mult: float = 1.0  # anfallsmultiplikator för frånvaro som inte redan syns i statistiken


def lambdas_from_team_stats(home: TeamStats, away: TeamStats, shoot_regress: float = 0.35, form_w: float = 0.3,
                            home_adv: float = 1.02) -> tuple[float, float, float, float]:
    """Provisorisk: väntade mål och skott från lagstatistik (används tills målmodellen har tränats på historik)."""
    out = []
    for t, o, h in ((home, away, True), (away, home, False)):
        shots = LEAGUE_SHOTS * (t.sf / LEAGUE_SHOTS) * (o.sa / LEAGUE_SHOTS) * (1.01 if h else 0.99)
        lsh = LEAGUE_GOALS / LEAGUE_SHOTS
        sh = lsh * (1 + ((t.gf / t.sf) / lsh - 1) * shoot_regress)
        gf = 1.0
        if o.goalie_sv is not None:
            w = o.goalie_gp / (o.goalie_gp + 20)
            sv = GOALIE_SV + (o.goalie_sv - GOALIE_SV) * w
            gf = (1 - sv) / (1 - GOALIE_SV)
        form = 1.0
        if t.l10_gf is not None:
            form = (1 - form_w) + form_w * t.l10_gf / t.gf
        lam = shots * sh * gf * form * t.injury_mult * (home_adv if h else 2 - home_adv)
        out.append((lam, shots))
    return out[0][0], out[1][0], out[0][1], out[1][1]


@dataclass
class GameInput:
    home: str
    away: str
    lh: float
    la: float
    shots_h: float | None = None      # väntade skott på mål (felodds/skottmodell.py, plan avsnitt 33)
    shots_a: float | None = None
    shots_k: float = 60.0
    shots_rho: float = 0.0
    shots_version: str | None = None  # "v5" när vilan ingår (plan avsnitt 70, variant 167)
    shots_senaste: dict = field(default_factory=dict)   # {"home": [...], "away": [...]}: lagens skott, nyast först
    rho: float = 0.0
    tie_boost: float = 1.35
    lam_rel_se: float = 0.08          # relativ osäkerhet i väntade mål (från kalibrering/ensemble när den finns)
    provisorisk: bool = True
    players: dict = field(default_factory=dict)  # namn -> ({statistik: PlayerInput} eller PlayerInput, roll-text)
    player_params: PlayerParams | None = None    # kalibrerade konstanter (players.load_params); None = v1


def _se_by_perturb(f, lh, la, rel, tb=1.35):
    vals = [f(MatchProbs(lh * a, la * b, tie_boost=tb)) for a, b in ((1 + rel, 1), (1 - rel, 1), (1, 1 + rel), (1, 1 - rel))]
    return float(np.std(vals) * np.sqrt(2))


def evaluate_game(g: GameInput, offers: pd.DataFrame) -> list[Bet]:
    """offers: rader från ingest.read_kambi för just den här matchen."""
    bets = []
    mp = MatchProbs(g.lh, g.la, g.rho, tie_boost=g.tie_boost)
    status = "provisorisk modell" if g.provisorisk else "tränad modell"
    match = f"{g.home} - {g.away}"
    for r in offers.itertuples():
        meta = dict(offer_id=r.offer_id, utfallstyp=r.utfallstyp, deltagare=r.deltagare, linje=r.linje,
                    event_id=r.event_id, start=r.start)
        key, who = classify_market(r.kriterium_en)
        if key is None:
            continue
        meta["familj"] = key
        side_home = r.utfallstyp in ("OT_ONE",) or r.deltagare == g.home
        f = None
        skal = [f"väntade mål {g.lh:.2f}–{g.la:.2f} ({status})"]
        line = r.linje
        if key == "reg_1x2":
            k = {"OT_ONE": "1", "OT_CROSS": "X", "OT_TWO": "2"}.get(r.utfallstyp)
            f = (lambda m, k=k: m.reg_1x2()[k]) if k else None
        elif key == "ml":
            f = (lambda m: m.moneyline()["1"]) if side_home else (lambda m: m.moneyline()["2"])
        elif key == "dnb_reg":
            f = (lambda m: m.draw_no_bet_reg()["1"]) if side_home else (lambda m: m.draw_no_bet_reg()["2"])
        elif key in ("total_reg", "total_ot"):
            fn = MatchProbs.total_reg if key == "total_reg" else MatchProbs.total_incl_ot
            ov = r.utfallstyp == "OT_OVER"
            f = lambda m, fn=fn, ov=ov, l=line: fn(m, l)["over" if ov else "under"]
        elif key in ("team_total_reg", "team_total_ot"):
            side = "home" if who == g.home else ("away" if who == g.away else None)
            if side:
                fn = MatchProbs.team_total_reg if key == "team_total_reg" else MatchProbs.team_total_incl_ot
                ov = r.utfallstyp == "OT_OVER"
                f = lambda m, fn=fn, s=side, ov=ov, l=line: fn(m, s, l)["over" if ov else "under"]
        elif key in ("handicap_reg", "handicap_ot"):
            skal = skal + ["obs: tommålseffekten är inte kalibrerad än (påverkar ±1.5)"]
            fn = MatchProbs.handicap_reg if key == "handicap_reg" else MatchProbs.handicap_incl_ot
            hl = line if side_home else -line
            f = (lambda m, fn=fn, l=hl: fn(m, l)["1"]) if side_home else (lambda m, fn=fn, l=hl: fn(m, l)["2"])
        elif key == "btts_reg":
            yes = r.utfallstyp == "OT_YES"
            f = lambda m, y=yes: m.btts_reg()["ja" if y else "nej"]
        elif key == "to_ot":
            yes = r.utfallstyp == "OT_YES"
            f = lambda m, y=yes: m.goes_to_ot()["ja" if y else "nej"]
        elif key in ("shots_total", "shots_team") and g.shots_h:
            from . import skottmodell as SM
            from .avgorande import FULLNAME_TO_ABBR as _AB    # "New York Islanders" och "NY Islanders" är samma lag
            kod = lambda x: _AB.get(x, x)
            lag = None if key == "shots_total" else ("home" if kod(who) == kod(g.home) else
                                                     "away" if kod(who) == kod(g.away) else None)
            if key == "shots_total":
                mu, po = g.shots_h + g.shots_a, SM.p_over_total(g.shots_h, g.shots_a, g.shots_k, g.shots_rho, line)
            elif lag:
                mu = g.shots_h if lag == "home" else g.shots_a
                po = SM.p_over(mu, g.shots_k, line)
            else:
                continue
            meta["marknadslinje"], meta["lag"] = float(line), lag
            if g.shots_version:
                meta["modellversion"] = g.shots_version
            p = po if r.utfallstyp == "OT_OVER" else 1 - po
            if r.utfallstyp == "OT_UNDER":        # chansen om modellen höjs (kravet för skott under, plan avsnitt 71)
                from .januari import SKOTTLYFT
                h = SKOTTLYFT / 2
                meta["p_hojd"] = round(float(1 - (SM.p_over_total(g.shots_h + h, g.shots_a + h, g.shots_k, g.shots_rho, line)
                                                  if key == "shots_total" else SM.p_over(mu + h, g.shots_k, line))), 4)
            from .tips import traff as _traff                 # stöd i statistiken (plan avsnitt 39)
            sen = g.shots_senaste or {}
            meta["vantat"] = float(mu)
            if lag:
                meta["senaste"] = [float(v) for v in list(sen.get(lag, []))[:10]]
                meta["motst"] = list(sen.get(lag + "_mot", []))[:10]
                meta["traff"] = _traff(sen.get(lag, []), line, r.utfallstyp == "OT_OVER")
            elif sen.get("home_tot") and sen.get("away_tot"):
                a_, b_ = (_traff(sen[k], line, r.utfallstyp == "OT_OVER") for k in ("home_tot", "away_tot"))
                meta["traff"] = [a_[0] + b_[0], a_[1] + b_[1]]
                # båda lagens senaste matcher (matchens total) som två rader brickor; bara visning, ändrar inte bedömningen
                meta["senaste_lag"] = dict(h=[float(v) for v in sen["home_tot"]][:10], a=[float(v) for v in sen["away_tot"]][:10])
                meta["motst_lag"] = dict(h=list(sen.get("home_mot", []))[:10], a=list(sen.get("away_mot", []))[:10])
            bets.append(Bet(match, r.kriterium, f"{r.val_sv} {line}", r.odds, p, SM.SE,
                            [f"väntade skott på mål {mu:.1f} (modellen för skott, avsnitt 33)"], meta=meta))
            continue
        elif key == "player_pppoints":       # spelarens PP-poäng (plan avsnitt 64, variant 149), bara nya matcher
            pl = g.players.get(r.deltagare)
            pin = (pl[0].get("pppoang") if pl and isinstance(pl[0], dict) else None)
            if pin is None or not KAL.ny_modell3(r.event_id):
                continue
            pk = float(pin["p"])
            yes = r.utfallstyp == "OT_YES" or r.val == "Yes"
            p = pk if yes else 1 - pk
            if not 0.01 < p < 0.99:
                continue
            sen = [int(v) for v in pin["senaste"]][:10]
            h10 = sum(1 for v in sen if v >= 1)
            meta.update(marknadslinje=0.5, modellversion=pin.get("version", "v4"), grans=0.5,
                        traff=[h10 if yes else len(sen) - h10, len(sen)], vantat=float(pin["lam"]),
                        senaste=[float(v) for v in sen], motst=list(pin.get("motst") or [])[:10])
            se = float(np.clip(0.25 * np.sqrt(p * (1 - p)), 0.02, 0.12))
            bets.append(Bet(match, r.kriterium, f"{r.deltagare} minst 1 PP-poäng {'Ja' if yes else 'Nej'}", r.odds, p, se,
                            [f"väntat {pin['lam']:.2f} PP-poäng", f"roll: {pl[1]}", "spelarmarknad: obevisad"], meta=meta))
            continue
        elif key in ("player_shots", "player_points", "player_assists", "player_goal"):
            pl = g.players.get(r.deltagare)
            if pl is None:
                continue
            pins, roll = pl
            stat = {"player_shots": "skott", "player_points": "poang", "player_assists": "assist", "player_goal": "mal"}[key]
            pin = pins.get(stat) if isinstance(pins, dict) else pins
            if pin is None:
                continue
            pp = g.player_params
            if key == "player_shots":
                po = p_over(pin, line, "skott", params=pp)
                if KAL.ny_modell3(r.event_id):     # modellversion 3 (variant 135: istid i powerplay), bara för nya matcher
                    po = KAL.kalibrera3(po, getattr(pin, "pp_x", 0.0), KAL.PP_SKOTT)
                    meta["modellversion"] = KAL.VERSION3
                elif KAL.ny_modell(r.event_id):    # modellversion 2 (variant 132), bara för nya matcher
                    po = KAL.kalibrera(po, KAL.SPELARE["player_shots"])
                    meta["modellversion"] = KAL.VERSION
                meta["marknadslinje"] = float(line)
                yes = r.utfallstyp == "OT_OVER"
                p = po if yes else 1 - po
                hits, n = hit_rate(pin.recent_counts, line, over=yes)
                meta["traff"] = list(hit_rate(pin.recent_counts, line, over=yes, n=10))
                txt = f"{r.deltagare} skott {r.val_sv} {line}"
            else:
                k = int(who) if who else 1
                pk = p_at_least(pin, k, stat, params=pp)
                meta["marknadslinje"] = float(k)
                yes = r.utfallstyp in ("OT_YES",) or r.val in ("Yes",)
                p = pk if yes else 1 - pk
                hits, n = 0, 0
                h10, n10 = hit_rate(pin.recent_counts, k - 0.5, over=True, n=10)       # minst k = över k − 0,5
                meta["traff"], meta["grans"] = [h10 if yes else n10 - h10, n10], k - 0.5
                txt = f"{r.deltagare} {r.kriterium} {r.val_sv}"
            _, mean = count_distribution(pin, stat, params=pp)
            meta["vantat"], meta["senaste"] = float(mean), [float(v) for v in list(pin.recent_counts)[:10]]
            meta["motst"] = list(getattr(pin, "recent_opp", None) or [])[:10]
            se = float(np.clip(0.25 * np.sqrt(p * (1 - p)), 0.02, 0.12))
            sk = [f"väntat {mean:.2f} ({stat})", f"roll: {roll}"] + ([f"träff senaste {n}: {hits}/{n}"] if n else [])
            bets.append(Bet(match, r.kriterium, txt, r.odds, p, se, sk + ["spelarmarknad: obevisad"], meta=meta))
            continue
        if f is None:
            continue
        p = float(f(mp))
        if not 0.01 < p < 0.99:
            continue
        se = max(_se_by_perturb(f, g.lh, g.la, g.lam_rel_se, g.tie_boost), 0.015)
        bets.append(Bet(match, r.kriterium, f"{r.val_sv} {'' if np.isnan(line) else line}".strip(), r.odds, p, se, skal))
        bets[-1].meta = meta
    from .januari import satt_pris
    return satt_pris(bets)          # Unibets chans utan marginal och den sammanvägda (plan avsnitt 68)
