"""Unibets matchfiler för fotboll mot antalsmodellerna (plan avsnitt 38 F).

Användaren sparar själv filerna och laddar upp dem; inget hämtas från spelbolaget. Varje över/under-marknad för hela
matchen i hörnor, kort, skott, skott på mål och mål (och "båda lagen gör mål") jämförs med modellen. Godkända linjer
kan bli felodds eller möjliga felodds, som läggs med papperspengar i en egen bok. Verktyget lägger aldrig spel.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import antalsmodell as A
from . import kalibrering as KAL
from . import fotbollsmodell as M
from . import januari as JAN
from . import modellkoll as MK
from .flagging import Bet, classify
from .fynd import inom_odds
from .tips import kombos as tipskombos, traff, valj

BOK = "spelbok_fotboll.json"
RESULTAT = "fotboll_marknad.json"
OGILTIGA = "fotboll_ogiltiga.json"   # framflyttade och inställda matcher (snabbrattning skriver, avgor läser)
VANTA_RESULTAT = timedelta(days=5)   # inget resultat så här länge efter avspark: matchen räknas som inte spelad
INSATS = 100.0
MIN_LAGMATCHER = 5          # båda lagen ska ha så många matcher i datan
LIGANAMN = {"E1": "Championship", "F1": "Ligue 1", "SP1": "La Liga", "E0": "Premier League", "I1": "Serie A", "D1": "Bundesliga"}
ALLA_LIGOR = (*M.LIGOR, *A.EXTRA_LIGOR)
# Ligor som inte granskas och inte visas (användarens beslut 2026-12-19: Serie A skrotas helt). Historiken och
# modellerna läser fortfarande ALLA_LIGOR, så att lag och resultat känns igen och gamla spel kan rättas.
BORTTAGNA = ("I1",)
_STAT = {"goals": "mal", "corners": "hornor", "cards": "kort", "shots on target": "sot", "shots": "skott",
         "goalkeeper saves": "raddn"}   # fouls läses inte: stoppade i avsnitt 64 (Opta räknar fler än football-data)
_RX = re.compile(r"^total (goals|corners|cards|shots on target|shots)(?:\s+(?:by|for|-)\s+(.+?))?(?:\s*\(.*\))?$", re.I)
# målvaktsräddningar (plan avsnitt 64): "Goalkeeper Saves (Settled using Opta data)" och "Goalkeeper Saves - Osasuna (...)"
_RX_RADDN = re.compile(r"^(goalkeeper saves)(?:\s+-\s+(.+?))?(?:\s*\(.*\))?$", re.I)
_RX_BTTS = re.compile(r"^both teams to score(?:\s*\(.*\))?$", re.I)
_DELTID = re.compile(r"half|minute|period|interval|extra time|1st|2nd|first|second", re.I)


def _tid(x) -> datetime:
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _enkelt(namn: str) -> str:
    """Namn utan accenter, skiljetecken och extra blanksteg. Inga ord stryks: "Manchester City" är inte "Manchester United"."""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(namn)).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())


def _lika(a: str, b: str) -> bool:
    return _enkelt(a) == _enkelt(b)


# Hela ord: "champions" fick tidigare träff inuti "The Championship" och alla Championship-filer avvisades (rättat 2026-12-08)
CUPORD = ("cup", "copa", "coupe", "pokal", "coppa", "trophy", "trophee", "shield", "supercopa", "champions league",
          "europa", "conference", "friendly", "friendlies", "play-off", "play-offs", "playoff", "playoffs")
_RX_CUP = re.compile(r"(?<![a-z])(" + "|".join(re.escape(o) for o in CUPORD) + r")(?![a-z])")


def tolka_marknad(kriterium: dict, home: str, away: str) -> tuple[str, str, str | None] | None:
    """(familj, statistik, sida) för en marknad vi har modell för, annars None. sida: None, "home" eller "away"."""
    namn = str(kriterium.get("englishLabel") or kriterium.get("label") or "").strip()
    if str(kriterium.get("lifetime") or "FULL_TIME").upper() != "FULL_TIME":
        return None
    if _RX_BTTS.match(namn):
        return "fb_mal_btts", "mal", None
    m = _RX.match(namn) or _RX_RADDN.match(namn)
    if not m:
        return None
    stat, lag = _STAT[m.group(1).lower()], m.group(2)
    if lag is None:
        return f"fb_{stat}_total", stat, None
    if _DELTID.search(lag):
        return None
    h, a = _lika(lag, home), _lika(lag, away)
    sida = "home" if h and not a else "away" if a and not h else None       # tvetydigt namn granskas inte
    return (f"fb_{stat}_lag", stat, sida) if sida else None


def las_fil(path: Path) -> dict | None:
    """Matchen och dess marknader ur en Kambi-fil, eller None om filen inte är en fotbollsmatch."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8-sig", errors="ignore"))
        e = d["events"][0]
        if str(e.get("sport", "")).upper() != "FOOTBALL" or not isinstance(d.get("betOffers"), list):
            return None
        eng = str(e.get("englishName") or "")          # engelska namn stämmer bäst med marknadernas engelska namn
        home, away = eng.split(" - ", 1) if eng.count(" - ") == 1 else (e["homeName"], e["awayName"])
        turnering = " ".join([str(e.get("group") or "")] + [str(x.get("englishName") or x.get("name") or "")
                                                             for x in (e.get("path") or []) if isinstance(x, dict)]).lower()
        return dict(id=int(e["id"]), home=home.strip(), away=away.strip(), hemma=str(e["homeName"]).strip(),
                    borta=str(e["awayName"]).strip(), start=e["start"], cup=bool(_RX_CUP.search(turnering)),
                    state=str(e.get("state", "NOT_STARTED")).upper(), offers=d["betOffers"])
    except Exception:
        return None


class Modeller:
    """Antalsmodellernas tillstånd efter all historik, för kommande matcher."""

    def __init__(self, root: Path, historik: pd.DataFrame):
        res = A.las_resultat(root)
        v4 = A.las_resultat_v4(root).get("statistik") or {}
        d = A.las_statistik(historik)
        self.T = {}
        for stat in A.STATISTIK:
            if stat in A.V4 and f"{stat}_bas" not in v4:
                continue                     # fouls och räddningar bara när avsnitt 64 är räknat
            par = (res.get("statistik") or {}).get(stat) or v4.get(f"{stat}_bas") or {}
            self.T[stat] = A.tillstand_efter(d.dropna(subset=list(A.STATISTIK[stat])), stat,
                                             float(par.get("halvering", 15.0)), float(par.get("prior", 10.0)),
                                             KAL.LIGA_HALV5.get(stat) if JAN.PA else None,
                                             norm=JAN.PA and stat in KAL.NIVA5)       # varianterna 170 och 172
        nu = d[d["sasong"] == d["sasong"].max()]       # bara lag som spelar i ligan den pågående säsongen
        self.lag = {liga: set(nu.loc[nu["liga"] == liga, "home"]) | set(nu.loc[nu["liga"] == liga, "away"]) for liga in ALLA_LIGOR}
        self.d = d.sort_values("datum", ascending=False)
        self.matchbild, self.matchbild_bort = matchbild_parametrar(root)

    def senaste(self, stat: str, liga: str, lag: str) -> tuple[list, list]:
        """(lagets antal, matchens antal) i lagets senaste matcher, nyast först (stöd i statistiken, plan avsnitt 39)."""
        from .tips import SENASTE
        kh, ka = A.STATISTIK[stat]
        d = self.d[(self.d["liga"] == liga) & ((self.d["home"] == lag) | (self.d["away"] == lag))].dropna(subset=[kh, ka])
        d = d.head(SENASTE)
        egna = [getattr(r, kh) if r.home == lag else getattr(r, ka) for r in d.itertuples()]
        return egna, [getattr(r, kh) + getattr(r, ka) for r in d.itertuples()]

    def motst(self, stat: str, liga: str, lag: str) -> list:
        """[motståndare, h/b, datum] i samma matcher som senaste(), nyast först; bara för brickornas ruta."""
        from .tips import SENASTE
        kh, ka = A.STATISTIK[stat]
        d = self.d[(self.d["liga"] == liga) & ((self.d["home"] == lag) | (self.d["away"] == lag))].dropna(subset=[kh, ka])
        return [[r.away if r.home == lag else r.home, "h" if r.home == lag else "b",
                 pd.Timestamp(r.datum).strftime("%Y-%m-%d") if not pd.isna(r.datum) else ""] for r in d.head(SENASTE).itertuples()]

    def liga_och_lag(self, home: str, away: str) -> tuple[str, str, str] | None:
        """(liga, hemmalag, bortalag) med football-datas namn; None om lagen inte hittas entydigt i någon av ligorna."""
        for liga, lag in self.lag.items():
            h, a = M.fd_namn(home, lag), M.fd_namn(away, lag)
            if h and a:
                return liga, h, a
        return None

    def vantat(self, stat: str, liga: str, home: str, away: str) -> tuple[float, float, float, float] | None:
        if stat not in self.T:
            return None
        L = self.T[stat].get(liga)
        if L is None or min(L.matcher(home), L.matcher(away)) < MIN_LAGMATCHER:
            return None
        return (*L.vantat(home, away), *L.spridning())


MATCHBILD = "fotboll_matchbild.json"     # varianterna 102–105 (plan avsnitt 51)


def matchbild_parametrar(root: Path) -> tuple[dict, set]:
    """({statistik: (beta_hemma, beta_borta, gamma)}, {(familj, linje)} som tas bort) för de matchbilder som klarade kraven."""
    try:
        res = json.loads((Path(root) / "data" / MATCHBILD).read_text(encoding="utf-8")).get("varianter") or []
    except (OSError, ValueError):
        return {}, set()
    par, bort = {}, set()
    for r in res:
        if r.get("del_") != "A" or not r.get("klarar_krav"):
            continue
        p = r["parametrar"]
        par[r["statistik"]] = (float(p["beta_hemma"]), float(p["beta_borta"]), float(p["gamma"]))
        behalls = {(f, float(x)) for f, x in r.get("linjer_som_behalls") or []}
        bort |= {(x["familj"], float(x["linje"])) for x in r.get("linjer") or [] if (x["familj"], float(x["linje"])) not in behalls}
    return par, bort


def matchbild(fil: dict) -> dict | None:
    """Dominans och öppenhet ur filens egna odds, utan marginal: 1X2 (Full Time) och över/under 2,5 mål (Total Goals).

    None om någon av marknaderna saknas; då används dagens modell för matchen (plan avsnitt 51).
    """
    x12 = ou = None
    for o in fil.get("offers") or []:
        krit = str((o.get("criterion") or {}).get("englishLabel") or "")
        ut = {x.get("type"): x for x in o.get("outcomes") or [] if x.get("status", "OPEN") == "OPEN" and x.get("odds")}
        if krit == "Full Time" and {"OT_ONE", "OT_CROSS", "OT_TWO"} <= set(ut) and all(ut[t].get("line") is None for t in ut):
            x12 = [ut["OT_ONE"]["odds"] / 1000, ut["OT_CROSS"]["odds"] / 1000, ut["OT_TWO"]["odds"] / 1000]
        elif krit == "Total Goals" and {"OT_OVER", "OT_UNDER"} <= set(ut) and ut["OT_OVER"].get("line") == 2500 \
                and ut["OT_UNDER"].get("line") == 2500:
            ou = [ut["OT_OVER"]["odds"] / 1000, ut["OT_UNDER"]["odds"] / 1000]
    if not x12 or not ou or min(x12 + ou) <= 1.0:
        return None
    inv = [1 / v for v in x12]
    ph, pa = inv[0] / sum(inv), inv[2] / sum(inv)
    po = (1 / ou[0]) / (1 / ou[0] + 1 / ou[1])
    return dict(ph=ph, pa=pa, po=po, d=ph - pa, o=po - 0.5)


def granska(fil: dict, mod: Modeller, okanda: dict | None = None) -> tuple[list[Bet], str | None]:
    """Bets för filens marknader. Andra värdet är ett skäl om matchen inte gick att granska."""
    ll = mod.liga_och_lag(fil["home"], fil["away"]) or mod.liga_och_lag(fil["hemma"], fil["borta"])
    if ll is None:
        return [], f"{fil['hemma']} - {fil['borta']}: lagen hittas inte i någon av de sex ligorna"
    liga, h, a = ll
    if liga in BORTTAGNA:
        return [], f"{fil['hemma']} - {fil['borta']}: {LIGANAMN.get(liga, liga)} granskas inte längre"
    match = f"{fil['hemma']} - {fil['borta']}"
    bets = []
    mb = matchbild(fil) if mod.matchbild else None          # matchbilden ur filens egna odds (plan avsnitt 51)
    for o in fil["offers"]:
        try:
            krit = o.get("criterion") or {}
            ut = [x for x in o.get("outcomes", []) if x.get("status", "OPEN") == "OPEN" and "odds" in x]
            typer = {x.get("type") for x in ut}
            t = tolka_marknad(krit, fil["home"], fil["away"]) or tolka_marknad(krit, fil["hemma"], fil["borta"])
            if t is None:
                if okanda is not None and typer and typer <= {"OT_OVER", "OT_UNDER"}:
                    namn = str(krit.get("englishLabel") or krit.get("label"))
                    okanda[namn] = okanda.get(namn, 0) + 1
                continue
            familj, stat, sida = t
            if stat in A.V4 and not KAL.ny_modell(fil["id"]):
                continue            # fouls och räddningar (modellversion 4) bara för nya filer
            v = mod.vantat(stat, liga, h, a)
            if v is None:
                continue
            mu_h, mu_a, k, rho = v
            modell = "v1"
            if mb is not None and stat in mod.matchbild:
                bh, bb, g = mod.matchbild[stat]
                mu_h, mu_a = mu_h * math.exp(bh * mb["d"] + g * mb["o"]), mu_a * math.exp(-bb * mb["d"] + g * mb["o"])
                modell = "matchbild"
            v2 = KAL.ny_modell(fil["id"])     # version 2 bara för matcher som inte var uppladdade när den infördes
            domare = None
            if v2 and stat == "kort" and liga in KAL.DOMARLIGOR and getattr(mod, "domare", None) is not None:
                domare = mod.domare.faktor(liga, h, a)       # variant 133: domarens kort per match
                if domare:
                    mu_h, mu_a = mu_h * domare[0], mu_a * domare[0]
            if familj == "fb_mal_btts":
                if typer != {"OT_YES", "OT_NO"} or len(ut) != 2:
                    continue
                linje, po = 0.5, A.p_bada_gor_mal(mu_h, mu_a, k)
                skal = [f"väntade mål {mu_h:.2f}–{mu_a:.2f}"]
            else:
                # Unibet erbjuder skott och skott på mål bara som "över" (ett utfall per linje); då granskas bara det
                if not typer or not typer <= {"OT_OVER", "OT_UNDER"} or len(ut) != len(typer):
                    continue
                linje = ut[0]["line"] / 1000
                if abs(linje % 1 - 0.5) > 1e-9 or any(x.get("line") != ut[0]["line"] for x in ut):
                    continue        # bara halva linjer: inga pengarna-tillbaka-utfall
                if modell == "matchbild" and (familj, float(linje)) in mod.matchbild_bort:
                    continue        # linjen klarade inte kalibreringen med matchbilden (plan avsnitt 51)
                if sida is None:
                    mu, po = mu_h + mu_a, A.p_over_total(mu_h, mu_a, k, rho, linje)
                else:
                    mu = mu_h if sida == "home" else mu_a
                    po = A.p_over(mu, k, linje)
                skal = [f"väntat {mu:.1f} {A.NAMN[stat]}" + ("" if sida is None else f" för {h if sida == 'home' else a}")]
                po_h = None
                if stat == "kort":           # chansen om modellen höjs: kravet för kort under (variant 173, plan avsnitt 72)
                    c = JAN.KORTLYFT
                    po_h = A.p_over_total(mu_h + c, mu_a + c, k, rho, linje) if sida is None else A.p_over(mu + c, k, linje)
                if JAN.PA and familj in KAL.FOTBOLL5:       # modellversion 5 (variant 170)
                    po = KAL.kalibrera(po, KAL.FOTBOLL5[familj])
                elif v2 and domare and familj in KAL.DOMARE:
                    po = KAL.kalibrera(po, KAL.DOMARE[familj])
                    po_h = KAL.kalibrera(po_h, KAL.DOMARE[familj])
                    skal.append(f"domare {domare[1]}")
                elif v2 and familj in KAL.FOTBOLL:
                    po = KAL.kalibrera(po, KAL.FOTBOLL[familj])
                    po_h = None if po_h is None else KAL.kalibrera(po_h, KAL.FOTBOLL[familj])
            for x in ut:
                ja = x["type"] in ("OT_OVER", "OT_YES")
                p = po if ja else 1 - po
                if not 0.01 < p < 0.99:
                    continue
                if familj == "fb_mal_btts":
                    val = f"Båda lagen gör mål: {'ja' if ja else 'nej'}"
                else:       # t.ex. "Getafe över 1.5 kort" eller "Över 22.5 skott i matchen"
                    vem = "" if sida is None else (fil["hemma"] if sida == "home" else fil["borta"]) + " "
                    val = f"{vem}{'över' if ja else 'under'} {linje:g} {A.NAMN[stat]}" + (" i matchen" if sida is None else "")
                    val = val[0].upper() + val[1:]
                meta = dict(familj=familj, marknadslinje=float(linje), stat=stat, sida=sida, liga=liga, home=h, away=a,
                            event_id=fil["id"], start=fil["start"], utfallstyp=x["type"], offer_id=o.get("id"), modell=modell,
                            modellversion=(KAL.VERSION5 if JAN.PA and (familj in KAL.FOTBOLL5 or stat in KAL.NIVA5) else KAL.VERSION4 if stat in A.V4 else KAL.VERSION if v2 else "v1"), domare=domare[1] if domare else None,
                            matchbild=None if modell != "matchbild" else {k_: round(mb[k_], 4) for k_ in ("ph", "pa", "po")})
                if familj != "fb_mal_btts":
                    if po_h is not None and not ja:
                        meta["p_hojd"] = round(1 - po_h, 4)
                    if sida is None:      # matchens total: båda lagens senaste matcher räknas ihop
                        tot = {s_: mod.senaste(stat, liga, lag_)[1] for s_, lag_ in (("h", h), ("a", a))}
                        t1, t2 = (traff(tot[s_], linje, ja) for s_ in ("h", "a"))
                        meta["traff"] = [t1[0] + t2[0], t1[1] + t2[1]]
                        meta["senaste_lag"] = {s_: [float(v) for v in tot[s_]] for s_ in tot}      # bara visning
                        try:
                            meta["motst_lag"] = {s_: mod.motst(stat, liga, lag_) for s_, lag_ in (("h", h), ("a", a))}
                        except Exception:
                            meta["motst_lag"] = {}
                    else:
                        egna = mod.senaste(stat, liga, h if sida == "home" else a)[0]
                        meta["traff"], meta["senaste"] = traff(egna, linje, ja), [float(v) for v in egna]
                        try:
                            meta["motst"] = mod.motst(stat, liga, h if sida == "home" else a)
                        except Exception:       # bara visning: får aldrig stoppa granskningen
                            meta["motst"] = []
                    meta["vantat"] = float(mu)
                bets.append(Bet(match, str(krit.get("label")), val, x["odds"] / 1000, float(p), A.SE, list(skal), meta=meta))
        except Exception as e:      # en trasig marknad får aldrig stoppa resten, men felet ska synas (modellkoll)
            MK.fel("fotbollens marknader", e)
            continue
    return JAN.satt_pris(bets), None


def _rad(b: Bet, niva: str, tips: bool = False) -> dict:
    m = b.meta
    t = m.get("traff") or [0, 0]
    return dict(id=f"{m['event_id']}|{m['familj']}|{m['marknadslinje']:g}|{m['sida'] or ''}|{m['utfallstyp']}", niva=niva,
                tips=bool(tips), match=b.match, liga=m["liga"],
                home=m["home"], away=m["away"], start=m["start"], familj=m["familj"], stat=m["stat"], sida=m["sida"],
                linje=m["marknadslinje"], utfallstyp=m["utfallstyp"], marknad=b.marknad, val=b.val, odds=float(b.odds),
                p=float(b.p), ev=float(b.ev), ev_lag=float(b.ev_lag), traff=int(t[0]), matcher=int(t[1]), oddschans=1 / float(b.odds), skal=b.skal,
                senaste=m.get("senaste") or [], motst=m.get("motst") or [],
                senaste_lag=m.get("senaste_lag") or {}, motst_lag=m.get("motst_lag") or {}, vantat=m.get("vantat"),
                p_unibet=m.get("p_unibet"), p_vagd=m.get("p_vagd"), lagsta_odds=JAN.lagsta_odds(float(b.p), m.get("p_vagd")),
                grans=m["marknadslinje"], over=m["utfallstyp"] in ("OT_OVER", "OT_YES"), modell=m.get("modell", "v1"),
                modellversion=m.get("modellversion", "v1"), domare=m.get("domare"),
                matchbild=m.get("matchbild"))


def las_bok(udata: Path) -> list[dict]:
    try:
        return list(json.loads((Path(udata) / BOK).read_text(encoding="utf-8")).get("spel", []))
    except (OSError, ValueError):
        return []


def spara_bok(udata: Path, spel: list[dict]) -> None:
    (Path(udata) / BOK).write_text(json.dumps(dict(
        varning="Övningsläge: inga riktiga pengar. Prövat mot en enkel basnivå, inte mot spelbolaget.", spel=spel),
        ensure_ascii=False, indent=1), encoding="utf-8")


def _matchvarden(rad: dict, historik: pd.DataFrame) -> tuple[float, float] | None:
    """(hemma, borta) för spelets statistik i den spelade matchen; None om matchen eller statistiken saknas än."""
    d = historik[(historik["liga"] == rad["liga"]) & (historik["home"] == rad["home"]) & (historik["away"] == rad["away"])]
    if d.empty:
        return None
    t = pd.Timestamp(_tid(rad["start"])).tz_convert(None).normalize()
    d = d[(d["datum"] - t).abs() <= pd.Timedelta(days=2)]
    if d.empty:
        return None
    r = d.iloc[-1]
    kh, ka = A.STATISTIK[rad["stat"]]
    yh, ya = r.get(kh), r.get(ka)
    if yh is None or ya is None or not (yh == yh and ya == ya):
        return None
    return float(yh), float(ya)


def _raknade_raddningar(rad: dict, historik: pd.DataFrame) -> bool:
    """Har källan själv räknat matchens räddningar (apifootball)? football-data saknar dem: där räknas de som skott på
    mål minus mål, vilket skiljer med en räddning i ungefär var femte match (kontrollerat 2026-12-30)."""
    if not {"rd_h", "rd_a"} <= set(historik.columns):
        return False
    d = historik[(historik["liga"] == rad["liga"]) & (historik["home"] == rad["home"]) & (historik["away"] == rad["away"])]
    return bool(len(d) and d.iloc[-1][["rd_h", "rd_a"]].notna().all())


def faktiskt(rad: dict, historik: pd.DataFrame) -> float | None:
    """Det faktiska antalet som spelet gällde (lagets eller matchens); bara för visning i historiken."""
    if rad.get("raddn_raknade") and rad.get("faktiskt") is not None:      # den riktiga räkningen gäller före uträkningen
        return float(rad["faktiskt"])
    v = _matchvarden(rad, historik)
    if v is None or rad["familj"] == "fb_mal_btts":
        return None
    return v[0] + v[1] if rad["sida"] is None else (v[0] if rad["sida"] == "home" else v[1])


def utfall(rad: dict, historik: pd.DataFrame) -> bool | None:
    """Om spelet gick in enligt football-datas matchstatistik; None om matchen eller statistiken saknas än."""
    if rad.get("raddn_raknade") and rad.get("faktiskt") is not None:
        return (float(rad["faktiskt"]) > rad["linje"]) == (rad["utfallstyp"] in ("OT_OVER", "OT_YES"))
    v = _matchvarden(rad, historik)
    if v is None:
        return None
    yh, ya = v
    if rad["familj"] == "fb_mal_btts":
        over = min(yh, ya) > 0.5
    else:
        varde = yh + ya if rad["sida"] is None else (yh if rad["sida"] == "home" else ya)
        over = varde > rad["linje"]
    return bool(over) if rad["utfallstyp"] in ("OT_OVER", "OT_YES") else not bool(over)


def las_ogiltiga(udata: Path) -> list[dict]:
    try:
        d = json.loads((Path(udata) / OGILTIGA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []


def _ogiltig(rad: dict, h: pd.DataFrame, ogiltiga: list[dict], nu: datetime, facit: bool) -> tuple[bool | str | None, str]:
    """Spelets (eller benets) läge: True/False när det är avgjort, None när det väntar, "ogiltig" när matchen inte spelades.

    En match som källan anger som framflyttad eller inställd räknas som inte spelad, som hos spelbolagen (insatsen
    tillbaka). Har football-data (facit) inget resultat VANTA_RESULTAT efter avspark gäller samma sak.
    """
    dag = str(rad.get("start", ""))[:10]
    for o in ogiltiga:
        if (o.get("liga"), o.get("home"), o.get("away"), o.get("dag")) == (rad.get("liga"), rad.get("home"), rad.get("away"), dag):
            return "ogiltig", str(o.get("orsak") or "matchen spelades inte")
    u = utfall(rad, h)
    if u is None and facit:
        try:
            if _tid(rad["start"]) < nu - VANTA_RESULTAT:
                return "ogiltig", "inget resultat fem dygn efter avspark"
        except (KeyError, ValueError, TypeError):
            pass
    return u, ""


def _har_kort(s: dict) -> bool:
    return any(b.get("stat") == "kort" for b in (s.get("ben") or [s]))


def _med_kortratt(udata: Path, historik: pd.DataFrame) -> pd.DataFrame:
    """Lägger in kort räknade spelare för spelare (`kr_h`, `kr_a`, ur snabbrättningen) för matcher där någon fått två
    gula och rött. football-data räknar dem som 4 kort, eller 2 i England, mot 3 hos Unibet."""
    try:
        rader = json.loads((Path(udata) / "fotboll_snabbresultat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return historik
    rader = [r for r in rader if isinstance(r, dict) and (r.get("kr_h") is not None or r.get("kr_a") is not None)]
    if not rader or historik is None or historik.empty:
        return historik
    h = historik.copy()
    for kol in ("kr_h", "kr_a"):
        if kol not in h.columns:
            h[kol] = float("nan")
    for r in rader:
        dag = pd.Timestamp(str(r.get("datum"))[:10])
        m = ((h["liga"] == r.get("liga")) & (h["home"] == r.get("home")) & (h["away"] == r.get("away"))
             & ((h["datum"] - dag).abs() <= pd.Timedelta(days=1)))
        for kol in ("kr_h", "kr_a"):
            if r.get(kol) is not None:
                h.loc[m, kol] = float(r[kol])
    return h


def avgor(udata: Path, historik: pd.DataFrame, nu: datetime | None = None, kalla: str = "football-data") -> int:
    """Rättar bokens öppna spel mot historiken. Returnerar antal nyrättade (och omrättade).

    `kalla="apifootball"` är den snabba rättningen direkt efter matchen (`snabbrattning`). football-data är facit: när
    dess statistik finns kontrolleras snabbrättade spel en gång, och skiljer sig utfallet rättas spelet om (`omrattad`).
    Framflyttade och inställda matcher (`OGILTIGA`) ger "ogiltigt" och insatsen tillbaka; i en kombo stryks benet och
    oddset räknas på resten, som hos spelbolagen.
    """
    spel = las_bok(udata)
    if not spel:
        return 0
    nu = nu or datetime.now(timezone.utc)
    ogiltiga, facit = las_ogiltiga(udata), kalla == "football-data"
    h, n, andrat = A.las_statistik(_med_kortratt(udata, historik) if facit else historik), 0, False
    tid = nu.isoformat(timespec="seconds")
    for s in spel:
        avgjord = s.get("status", "oppen") not in ("oppen", "ogiltigt")
        kontroll = (avgjord and facit and s.get("kalla") in ("apifootball", "manuell") and not s.get("kontrollerad"))
        # kortspel rättade innan ett rött kort räknades som 2 kort (2026-12-19) kontrolleras om en gång
        kortkoll = avgjord and _har_kort(s) and s.get("kortregel") != A.KORTREGEL
        kontroll = kontroll or kortkoll
        if s.get("status", "oppen") != "oppen" and not kontroll:
            continue
        odds = float(s["odds"])
        if s.get("ben"):           # kombo: ett förlorat ben avgör direkt, annars väntar den på alla ben
            lagen = [_ogiltig(b, h, ogiltiga, nu, facit) for b in s["ben"]]
            for b, (u, orsak) in zip(s["ben"], lagen):
                if u == "ogiltig" and b.get("status") != "ogiltigt":
                    b["status"], b["ogiltig_orsak"], andrat = "ogiltigt", orsak, True
            delar = [u for u, _ in lagen if u != "ogiltig"]
            if not delar:
                res = "ogiltig"
            else:
                res = False if any(x is False for x in delar) else None if any(x is None for x in delar) else True
            if kontroll and any(x is None for x in delar):
                continue           # facit ska ha alla ben innan kontrollen räknas
            for b in s["ben"]:     # det faktiska antalet per ben, bara för visning i historiken
                f = faktiskt(b, h)
                if f is not None or not kontroll:
                    b["faktiskt"] = f
            if len(delar) < len(s["ben"]) and delar:
                odds = math.prod(float(b["odds"]) for b, (u, _) in zip(s["ben"], lagen) if u != "ogiltig")
                s["odds_eff"] = round(odds, 4)
        else:
            res, orsak = _ogiltig(s, h, ogiltiga, nu, facit)
            f = faktiskt(s, h)
            if f is not None or not kontroll:
                s["faktiskt"] = f
        if res is None:
            continue
        if res == "ogiltig":       # matchen spelades inte: insatsen tillbaka
            if kontroll:
                continue
            s.update(status="ogiltigt", vinst=0.0, avgjord=tid, kalla="ogiltig")
            if not s.get("ben"):
                s["ogiltig_orsak"] = orsak
            n += 1
            continue
        status = "vann" if res else "forlorade"
        if _har_kort(s):
            s["kortregel"] = A.KORTREGEL
        if kontroll:
            if facit:
                s["kontrollerad"] = True
            if status == s["status"]:
                n += 1             # bokförs (kontrollen sparas), men räknas inte som ändrad i notiserna
                continue
            s["omrattad"] = tid    # football-data gav ett annat utfall än den snabba rättningen
        else:
            s["kalla"] = kalla
            for b in s.get("ben") or [s]:
                if b.get("stat") == "raddn" and b.get("faktiskt") is not None and _raknade_raddningar(b, historik):
                    b["raddn_raknade"] = True
        s["status"] = status
        s["vinst"] = s["insats"] * (odds - 1) if res else -s["insats"]
        s["avgjord"] = tid
        n += 1
    if n or andrat:
        spara_bok(udata, spel)
    return n


def svensk_dag(t: datetime) -> str:
    """Datumet i svensk tid (ÅÅÅÅ-MM-DD)."""
    from zoneinfo import ZoneInfo
    return t.astimezone(ZoneInfo("Europe/Stockholm")).strftime("%Y-%m-%d")


def _saknad_historik(udata: Path, historik: pd.DataFrame, now: datetime) -> list[str]:
    """Matcher vi själva rättat för minst fyra dygn sedan som football-datas filer borde ha men saknar."""
    try:
        rader = json.loads((Path(udata) / "fotboll_snabbresultat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    grans = (now - timedelta(days=4)).strftime("%Y-%m-%d")
    if historik is None or historik.empty:
        return []
    finns = set(zip(historik["liga"], historik["home"], historik["away"], historik["datum"].dt.strftime("%Y")))
    return [f"{r.get('home')} - {r.get('away')}" for r in rader if str(r.get("datum")) < grans
            and not {(r.get("liga"), r.get("home"), r.get("away"), str(r.get("datum"))[:4])} & finns]


def analysera(root: Path, udata: Path, filer: list[Path], historik: pd.DataFrame, now: datetime | None = None,
              lagg_i_bok: bool = True) -> dict:
    """Granskar filerna, lägger nya spel i pappersboken och skriver resultatet för dashboarden.

    lagg_i_bok=False: sidan byggs om utan ny uppladdning. Då läggs inget i boken, eftersom oddsen i filerna kan vara gamla.
    """
    now = now or datetime.now(timezone.utc)
    KAL.las_omladdade(udata)       # matcher som laddats upp på nytt efter testperiodens start (2026-12-19)
    mod = Modeller(root, historik)
    MK.nolla()
    try:     # domaren i Premier League och Championship (variant 133); saknas den räknas korten utan domare
        mod.domare = KAL.Domare(Path(udata) / "fotboll_historik")
    except Exception as e:
        MK.fel("domaren", e)
    bets, avvisade, okanda, matcher, annan_dag = [], [], {}, [], 0
    for f in filer:
        fil = las_fil(f)
        if fil is None or fil["state"] != "NOT_STARTED" or _tid(fil["start"]) <= now:
            continue                       # liveodds får aldrig bli spel
        if svensk_dag(_tid(fil["start"])) != svensk_dag(now):      # bara på matchdagen (användaren 2026-12-29)
            annan_dag += 1
            continue
        if fil.get("cup"):                 # ligan avgörs av lagnamnen; en cupmatch mellan två ligalag kan inte rättas
            avvisade.append(f"{fil['hemma']} - {fil['borta']}: cupmatch eller annan turnering, granskas inte")
            continue
        b, skal = granska(fil, mod, okanda)
        if skal:
            avvisade.append(skal)
            continue
        mb = matchbild(fil)            # marknadens bild före matchen, även till vinstchansen live (plan avsnitt 58)
        matcher.append(dict(match=f"{fil['hemma']} - {fil['borta']}", start=fil["start"], marknader=len(b),
                            **({"odds": {k_: round(mb[k_], 4) for k_ in ("ph", "pa", "po")}} if mb else {})))
        bets += b
    if annan_dag:
        avvisade.append(f"{annan_dag} {'match' if annan_dag == 1 else 'matcher'} en annan dag: granskas på matchdagen.")
    if matcher:      # vad som faktiskt räknades in, läst ur spelen själva
        kort = [b for b in bets if b.meta.get("stat") == "kort" and b.meta.get("liga") in KAL.DOMARLIGOR]
        MK.spara(udata, "fotboll", MK.fotboll(matcher, len({b.match for b in kort}),
                                              len({b.match for b in kort if b.meta.get("domare")}), _saknad_historik(udata, historik, now),
                                              str(historik["datum"].max())[:10] if historik is not None and len(historik) else "–", bets,
                                              [A.NAMN[s] for s in ("hornor", "kort", "skott", "sot", "raddn")
                                               if s not in {b.meta.get("stat") for b in bets}]), now)
    cl = classify(bets)
    valda = {id(b) for b in valj(cl["felodds"] + cl["mojliga"], las_bok(udata))}     # högst ett tips per match och fem per uppladdning
    nya_rader = [_rad(b, niva, id(b) in valda) for niva, lista in (("felodds", cl["felodds"]), ("mojligt", cl["mojliga"]))
                 for b in lista]
    komborader = []
    dagens_kombos = JAN.nya_kombos(tipskombos(cl["felodds"] + cl["mojliga"]), las_bok(udata),      # högst en per dag (januari)
                                   lambda c: [dict(match=b.match, val=b.val, start=b.meta.get("start")) for b in c.ben])
    for c in dagens_kombos:      # dagens kombos (plan avsnitt 40 B)
        ben = [_rad(b, "ben") for b in c.ben]
        komborader.append(dict(id="kombo|" + "|".join(sorted(x["id"] for x in ben)), niva="kombo", tips=False,
                               match=" + ".join(x["match"] for x in ben), val=" + ".join(x["val"] for x in ben),
                               start=min(x["start"] for x in ben), odds=float(c.odds), p=float(c.p), ev=float(c.ev),
                               ev_lag=float(c.ev_lag), ben=ben))
    spel = las_bok(udata)
    from . import pappersbok as PB
    reg = {s["id"]: s.get("registrerad") for s in spel}
    if lagg_i_bok:       # registrerat före testperiodens start: registreras på nytt i testperioden (#t)
        for r in nya_rader + komborader:
            r["id"] = PB.test_id(r, reg.get(r["id"]), now)
            for b in r.get("ben") or []:
                b["id"] = PB.test_id(b, reg.get(b["id"]), now)
        for c in komborader:
            c["id"] = "kombo|" + "|".join(sorted(x["id"] for x in c["ben"]))
    finns = {s["id"] for s in spel}
    # en match ingår i högst en öppen kombo, även över flera uppladdningar (plan avsnitt 40 B)
    i_kombo = {b["id"].split("|")[0] for s in spel if s.get("niva") == "kombo" and s.get("status", "oppen") == "oppen"
               and not (JAN.PA and PB.fore_test(s.get("registrerad")))      # kombos från en tidigare period spärrar inte
               for b in s.get("ben", [])}
    nya = 0
    for r in (nya_rader + komborader) if lagg_i_bok else []:
        if r["id"] in finns or (r["niva"] != "kombo" and inom_odds(r["odds"]) is None):
            continue
        if r["niva"] == "kombo":
            matcher_i = {b["id"].split("|")[0] for b in r["ben"]}
            if matcher_i & i_kombo:
                continue
            i_kombo |= matcher_i
        spel.append(dict(r, registrerad=now.isoformat(timespec="seconds"), insats=INSATS, status="oppen", vinst=None))
        finns.add(r["id"])
        nya += 1
    if nya:
        spara_bok(udata, spel)
    per_stat: dict[str, int] = {}
    for b in bets:
        per_stat[b.meta["stat"]] = per_stat.get(b.meta["stat"], 0) + 1
    ut = dict(datum=now.strftime("%Y-%m-%d"), tid=now.isoformat(timespec="minutes"), matcher=matcher, granskade=len(bets),
              per_statistik=per_stat, felodds=[r for r in nya_rader if r["niva"] == "felodds"],
              mojliga=[r for r in nya_rader if r["niva"] == "mojligt"], nya_i_boken=nya,
              tips=sorted((r for r in nya_rader if r["tips"]), key=lambda r: -r["ev"]), kombos=komborader,
              bevakning=[dict(match=b.match, marknad=b.marknad, val=b.val, odds=float(b.odds), p=float(b.p), ev=float(b.ev))
                         for b in cl["bevakning"][:8]],
              avvisade=avvisade, okanda=sorted(okanda, key=lambda k: -okanda[k])[:25])
    try:     # tidigare visade singlar och kombos ligger kvar tills avspark, även om linjen flyttats (2026-12-09)
        gammal = json.loads((Path(udata) / RESULTAT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gammal = {}
    from .tips import behall_visade, uppdatera_underlag

    def i_dag(x) -> bool:          # tips för en senare dag visas först på matchdagen (användaren 2026-12-29)
        return svensk_dag(_tid(x["start"])) == svensk_dag(now)
    if PB.fore_test(gammal.get("tid")) and not PB.fore_test(now):
        gammal = {}                # tips från före testperiodens start ligger bara i historiken
    from .tips import fyll_rang
    if JAN.PA and not lagg_i_bok:      # ombyggnad: bara spel som redan är tips i boken visas, annars räknas de aldrig (avsnitt 71)
        i_boken = {(x.get("match"), x.get("marknad"), x.get("val")) for x in spel
                   if x.get("tips") and not PB.fore_test(x.get("registrerad"))}
        ut["tips"] = [r for r in ut["tips"] if (r["match"], r["marknad"], r["val"]) in i_boken]
    g_tips = fyll_rang([x for x in gammal.get("tips") or [] if i_dag(x)], bets)
    g_kombos = [c for c in gammal.get("kombos") or [] if all(i_dag(b) for b in c.get("ben") or [c])]
    ut["tips"], ut["kombos"] = behall_visade(g_tips, ut["tips"], g_kombos, ut["kombos"], now)
    ut["kombos"] = [c for c in ut["kombos"] if c.get("id") in finns]    # en visad kombo finns alltid i boken
    from .tips import kandidater, marka_kvalade, synka_bokflagga
    if lagg_i_bok and marka_kvalade(spel, [_rad(b, "") for b in kandidater(cl["felodds"] + cl["mojliga"])], now):
        spara_bok(udata, spel)
    if synka_bokflagga(spel, ut["tips"], now):     # bara de tre visade singlarna räknas som tips (2026-12-20)
        spara_bok(udata, spel)
    from .tips import last_tid, linjelage, spegla_linjer
    ut["tips"] = uppdatera_underlag(ut["tips"], bets)      # chansen, värdet och gränsen ur samma räkning
    ut["tips"] = linjelage(ut["tips"], bets, now, last_tid(udata, "fotboll"))          # Unibets pris nu på samma marknad (bara visning)
    foljt = JAN.folj_pris(spel, bets, now) if lagg_i_bok else False       # Unibets pris efter tipset (mätning)
    if lagg_i_bok and spegla_linjer(spel, ut["tips"]) or foljt:
        spara_bok(udata, spel)
    (Path(udata) / RESULTAT).write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    return ut


def sammanfatta(spel: list[dict], fran: str | None = None, till: str | None = None) -> dict:
    """Antal, resultat och avkastning för bokens spel registrerade i [fran, till), plus speltipsen för sig."""
    def inom(x):
        t = pd.Timestamp(x.get("registrerad"))
        t = t.tz_localize("UTC") if t.tzinfo is None else t
        return (fran is None or t >= pd.Timestamp(fran)) and (till is None or t < pd.Timestamp(till))

    def del_(rader):
        klara = [x for x in rader if x.get("status") in ("vann", "forlorade")]
        insatt = sum(float(x["insats"]) for x in klara)
        res = sum(float(x["vinst"]) for x in klara)
        return dict(spel=len(rader), avgjorda=len(klara), vunna=sum(x["status"] == "vann" for x in klara), resultat=res,
                    insatt=insatt, roi=res / insatt if insatt else None,
                    ogiltiga=sum(x.get("status") == "ogiltigt" for x in rader))
    alla = [x for x in spel if inom(x)]
    urval = [x for x in alla if x.get("niva") != "kombo"]      # kombos redovisas för sig
    ut = del_(urval)
    ut["tips"] = del_([x for x in urval if x.get("tips")])
    ut["kombos"] = del_([x for x in alla if x.get("niva") == "kombo"])
    ut["per_modell"] = {m: del_([x for x in urval if x.get("modell", "v1") == m]) for m in ("v1", "matchbild")
                        if any(x.get("modell", "v1") == m for x in urval)}     # före och efter matchbilden (plan avsnitt 51)
    ut["per_statistik"] = {st: del_([x for x in urval if x.get("stat") == st]) for st in A.STATISTIK
                           if any(x.get("stat") == st for x in urval)}
    return ut
