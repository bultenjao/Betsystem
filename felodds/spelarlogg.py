"""Spelarloggar ur MoneyPuck och spelarindata före matchen, byggda på samma sätt i backtest och skarpt läge.

Data: MoneyPuck.com (fritt för icke-kommersiellt bruk, krediteras).

Indata till spelarmodellen (felodds/players.py) för en match bygger bara på spelarens TIDIGARE matcher:
- "säsongen" = spelarens senaste SEASON_WINDOW matcher (rullande, även över säsongsgränsen)
- "senaste"  = de RECENT_N senaste av dessa, nyast först
- väntad istid = tidsviktat snitt av de senaste matchernas istid (players.expected_toi)
- motståndarfaktor = motståndarens tidsviktade tillåtna skott (för skott) eller mål (för poäng,
  assist och mål) före matchen, krympt mot ligasnittet och delat med ligasnittet.
Den faktiska istiden i matchen används aldrig i prognosen.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .ingest import MONEYPUCK_TEAM_CODES
from .players import PlayerInput, PlayerParams, expected_toi, nb_sf

STATS = ("skott", "poang", "assist", "mal")
SEASON_WINDOW = 82
RECENT_N = 10
RECENT_HALF_LIFE = 6.0      # som players.rate_posterior
TOI_N, TOI_HALF_LIFE = 5, 3.0   # som players.expected_toi
OPP_HALF_LIFE = 20          # motståndarens tillåtna skott/mål
OPP_PRIOR_GAMES = 10        # krympning mot ligasnittet

# marknad -> (statistik, k) där händelsen är "minst k" (skott över 1,5 = minst 2)
MARKETS = {
    ("player_shots", 1.5): ("skott", 2), ("player_shots", 2.5): ("skott", 3), ("player_shots", 3.5): ("skott", 4),
    ("player_points", 1): ("poang", 1), ("player_points", 2): ("poang", 2), ("player_points", 3): ("poang", 3),
    ("player_assists", 1): ("assist", 1), ("player_assists", 2): ("assist", 2), ("player_goal", 1): ("mal", 1),
}


def skater_logs(skaters: pd.DataFrame) -> pd.DataFrame:
    """En rad per spelare och match (alla spelsituationer)."""
    s = skaters[skaters["situation"] == "all"]
    out = pd.DataFrame({
        "playerId": s["playerId"].to_numpy(), "namn": s["name"].to_numpy(), "gameId": s["gameId"].to_numpy(),
        "season": s["season"].to_numpy(),
        "date": pd.to_datetime(s["gameDate"].astype(str), format="%Y%m%d").to_numpy(),
        "team": s["playerTeam"].replace(MONEYPUCK_TEAM_CODES).to_numpy(),
        "opp": s["opposingTeam"].replace(MONEYPUCK_TEAM_CODES).to_numpy(),
        "position": np.where(s["position"].to_numpy() == "D", "D", "F"),
        "toi": s["icetime"].to_numpy(float) / 60.0,
        "skott": s["I_F_shotsOnGoal"].to_numpy(float), "poang": s["I_F_points"].to_numpy(float),
        "assist": (s["I_F_primaryAssists"] + s["I_F_secondaryAssists"]).to_numpy(float),
        "mal": s["I_F_goals"].to_numpy(float),
    })
    out = out[out["team"] != out["opp"]].drop_duplicates(["playerId", "gameId"])
    return out.sort_values(["date", "gameId", "playerId"]).reset_index(drop=True)


def opp_factors(all_teams: pd.DataFrame) -> pd.DataFrame:
    """Per (gameId, team): lagets tillåtna skott och mål FÖRE matchen relativt ligasnittet.

    Används för motståndaren: en spelare i match G mot lag O får O:s faktorer i G.
    """
    t = all_teams[all_teams["situation"] == "all"].copy()
    t["team"] = t["playerTeam"].replace(MONEYPUCK_TEAM_CODES)
    t["opp"] = t["opposingTeam"].replace(MONEYPUCK_TEAM_CODES)
    t = t[t["team"] != t["opp"]].drop_duplicates(["gameId", "team"], keep=False)
    t["date"] = pd.to_datetime(t["gameDate"].astype(str), format="%Y%m%d")
    t = t.sort_values(["date", "gameId"]).reset_index(drop=True)
    # ligasnitt före dagens datum (alla lagmatcher tidigare datum)
    daily = t.groupby("date")[["shotsOnGoalAgainst", "goalsAgainst"]].agg(["sum", "count"])
    cum = daily.cumsum().shift(1)
    lg_s = (cum[("shotsOnGoalAgainst", "sum")] / cum[("shotsOnGoalAgainst", "count")]).rename("lg_s")
    lg_g = (cum[("goalsAgainst", "sum")] / cum[("goalsAgainst", "count")]).rename("lg_g")
    t = t.join(lg_s, on="date").join(lg_g, on="date")
    decay = 0.5 ** (1 / OPP_HALF_LIFE)
    parts = []
    for _, d in t.groupby("team", sort=False):
        ss = sg = sw = 0.0
        fs, fg = np.empty(len(d)), np.empty(len(d))
        for i, (sa, ga, ls, lg) in enumerate(zip(d["shotsOnGoalAgainst"], d["goalsAgainst"], d["lg_s"], d["lg_g"])):
            if np.isnan(ls):
                fs[i] = fg[i] = 1.0
            else:
                fs[i] = (ss + OPP_PRIOR_GAMES * ls) / (sw + OPP_PRIOR_GAMES) / ls
                fg[i] = (sg + OPP_PRIOR_GAMES * lg) / (sw + OPP_PRIOR_GAMES) / lg
            ss, sg, sw = decay * ss + sa, decay * sg + ga, decay * sw + 1.0
        parts.append(pd.DataFrame({"opp_skott": fs, "opp_mal": fg}, index=d.index))
    t = t.join(pd.concat(parts))
    return t[["gameId", "team", "opp_skott", "opp_mal"]]


def pregame_inputs(logs: pd.DataFrame, opp: pd.DataFrame | None = None) -> pd.DataFrame:
    """Lägger till indata före varje match (bara tidigare matcher) som kolumner på logs.

    Kolumner: n_prior, exp_toi, win_toi, rec_toi, rec_wtoi och per statistik win_<s>, rec_<s>, rec_w<s>
    (fönstersumma, summa senaste, viktad summa senaste), samt hits20_<s>_<k> för basnivån.
    """
    L = logs.copy()
    n = len(L)
    cols = {c: np.full(n, np.nan) for c in ["n_prior", "exp_toi", "win_toi", "rec_toi", "rec_wtoi"]}
    for st in STATS:
        for pre in ("win_", "rec_", "rec_w"):
            cols[pre + st] = np.full(n, np.nan)
    hit_keys = sorted({(st, k) for st, k in MARKETS.values()})
    for st, k in hit_keys:
        cols[f"hits20_{st}_{k}"] = np.full(n, np.nan)
    cols["n20"] = np.full(n, np.nan)
    for _, idx in L.groupby("playerId", sort=False).indices.items():
        toi = L["toi"].to_numpy()[idx]
        vals = {st: L[st].to_numpy()[idx] for st in STATS}
        for j, row in enumerate(idx):
            lo = max(0, j - SEASON_WINDOW)
            cols["n_prior"][row] = j
            if j == 0:
                continue
            rec = slice(max(0, j - RECENT_N), j)
            nr = j - rec.start
            w = 0.5 ** (np.arange(nr) / RECENT_HALF_LIFE)
            w = (w / w.mean())[::-1]          # nyast sist i arrayen -> störst vikt
            t_rec = toi[rec]
            cols["win_toi"][row] = toi[lo:j].sum()
            cols["rec_toi"][row] = t_rec.sum()
            cols["rec_wtoi"][row] = (w * t_rec).sum()
            tw = 0.5 ** (np.arange(min(TOI_N, j)) / TOI_HALF_LIFE)
            cols["exp_toi"][row] = (tw * toi[j - len(tw):j][::-1]).sum() / tw.sum()
            for st in STATS:
                v = vals[st]
                cols["win_" + st][row] = v[lo:j].sum()
                cols["rec_" + st][row] = v[rec].sum()
                cols["rec_w" + st][row] = (w * v[rec]).sum()
            h = slice(max(0, j - 20), j)
            cols["n20"][row] = j - h.start
            for st, k in hit_keys:
                cols[f"hits20_{st}_{k}"][row] = (vals[st][h] >= k).sum()
    for c, v in cols.items():
        L[c] = v
    if opp is not None:
        o = opp.rename(columns={"team": "opp"})
        L = L.merge(o, on=["gameId", "opp"], how="left")
        L[["opp_skott", "opp_mal"]] = L[["opp_skott", "opp_mal"]].fillna(1.0)
    else:
        L["opp_skott"] = L["opp_mal"] = 1.0
    return L


def model_mean_shape(L: pd.DataFrame, stat: str, params: PlayerParams) -> tuple[np.ndarray, np.ndarray]:
    """Väntat antal och gammaformen (takt-osäkerhet), samma matematik som players.count_distribution."""
    prior = np.where(L["position"] == "D", params.prior_rate60[stat]["D"], params.prior_rate60[stat]["F"]) / 60.0
    m0 = params.prior_minutes[stat]
    a = prior * m0 + (L["win_" + stat] - L["rec_" + stat]).clip(lower=0) + L["rec_w" + stat]
    b = m0 + (L["win_toi"] - L["rec_toi"]).clip(lower=0) + L["rec_wtoi"]
    opp = L["opp_skott"] if stat == "skott" else L["opp_mal"]
    mean = (a / b) * L["exp_toi"] * opp
    return mean.to_numpy(float), a.to_numpy(float)


def model_probs(L: pd.DataFrame, params: PlayerParams) -> pd.DataFrame:
    """P(händelse) per marknad och linje (se MARKETS) för varje rad."""
    out = {}
    cache = {st: model_mean_shape(L, st, params) for st in STATS}
    for (fam, line), (st, k) in MARKETS.items():
        mean, shape = cache[st]
        out[(fam, line)] = nb_sf(mean, shape, params.overdispersion.get(st, 0.0), k - 1)
    return pd.DataFrame(out, index=L.index)


def to_player_input(history: pd.DataFrame, opp_factor: float = 1.0, stat: str = "skott") -> PlayerInput:
    """PlayerInput för nästa match ur spelarens tidigare matcher (sorterade äldst först)."""
    h = history.tail(SEASON_WINDOW)
    r = h.tail(RECENT_N).iloc[::-1]
    return PlayerInput(namn=str(h["namn"].iloc[-1]), position=str(h["position"].iloc[-1]),
                       season_count=float(h[stat].sum()), season_toi_min=float(h["toi"].sum()),
                       recent_counts=r[stat].tolist(), recent_toi_min=r["toi"].tolist(), opp_factor=opp_factor,
                       recent_opp=_motst(r), pp_x=pp_andel_x(history))


def pp_istid(skaters: pd.DataFrame) -> pd.DataFrame:
    """Istid i powerplay (5 mot 4) per spelare och match ur MoneyPucks loggar (plan avsnitt 62, variant 135)."""
    s = skaters[skaters["situation"] == "5on4"]
    return pd.DataFrame({"playerId": s["playerId"].to_numpy(), "gameId": s["gameId"].to_numpy(),
                         "pp_toi": s["icetime"].to_numpy(float) / 60.0}).drop_duplicates(["playerId", "gameId"])


def med_pp(logs: pd.DataFrame, skaters: pd.DataFrame) -> pd.DataFrame:
    """Lägger till kolumnen pp_toi (saknas = NaN, t.ex. matcher som bara finns i NHL:s loggar)."""
    return logs.merge(pp_istid(skaters), on=["playerId", "gameId"], how="left")


def pp_andel_x(history: pd.DataFrame) -> float:
    """x i variant 135: andel istid i powerplay de fem senaste matcherna (tidsviktat som väntad istid) minus andelen i
    säsongsfönstret. Bara matcher där powerplay-istiden är känd (MoneyPuck); saknas den helt blir x 0."""
    if "pp_toi" not in history:
        return 0.0
    h = history[history["pp_toi"].notna()].tail(SEASON_WINDOW)
    if h.empty:
        return 0.0
    toi, pp = h["toi"].to_numpy(float), h["pp_toi"].to_numpy(float)
    tw = 0.5 ** (np.arange(min(TOI_N, len(h))) / TOI_HALF_LIFE)
    t_r, p_r = toi[len(h) - len(tw):][::-1], pp[len(h) - len(tw):][::-1]
    sen = (tw * p_r).sum() / max((tw * t_r).sum(), 1e-9)
    return float(sen - pp.sum() / max(toi.sum(), 1e-9))


def _motst(r: pd.DataFrame) -> list:
    """[motståndare, "", datum] per match (spelarloggarna säger inte hemma eller borta); bara för visningen."""
    if "opp" not in r:
        return []
    d = r["date"] if "date" in r else [None] * len(r)
    return [[str(o), "", pd.Timestamp(t).strftime("%Y-%m-%d") if t is not None and not pd.isna(t) else ""]
            for o, t in zip(r["opp"], d)]


# ------------------------------------------------------------------ kalibrering (bara träningsdata)
def calibrate(train: pd.DataFrame, min_minutes: float = 200.0) -> PlayerParams:
    """Ligasnitt per 60 och priorns styrka (empirisk Bayes) per statistik, från träningsmatcher.

    Priorns styrka m0 (minuter): för spelare med minst min_minutes istid är spridningen i observerad
    takt = tau^2 + mu / t. Gammapriorns varians mu/m0 sätts lika med tau^2, alltså m0 = mu / tau^2.
    Överspridningen skattas separat (calibrate_overdispersion), eftersom den kräver prognoserna.
    """
    rate60, m0 = {}, {}
    for st in STATS:
        rate60[st] = {}
        m0_pos, w_pos = [], []
        for pos in ("F", "D"):
            d = train[train["position"] == pos]
            mu = d[st].sum() / d["toi"].sum()
            rate60[st][pos] = float(mu * 60)
            agg = d.groupby("playerId")[[st, "toi"]].sum()
            agg = agg[agg["toi"] >= min_minutes]
            t, r = agg["toi"].to_numpy(), (agg[st] / agg["toi"]).to_numpy()
            tau2 = ((t * (r - mu) ** 2).sum() - len(t) * mu) / t.sum()
            m0_pos.append(float(np.clip(mu / tau2, 60.0, 5000.0)) if tau2 > 0 else 5000.0)
            w_pos.append(d["toi"].sum())
        m0[st] = float(np.average(m0_pos, weights=w_pos))
    return PlayerParams(rate60, m0, {st: 0.0 for st in STATS}, kalla="kalibrerad på träningsdata")


def calibrate_overdispersion(L: pd.DataFrame, params: PlayerParams) -> PlayerParams:
    """od per statistik: överskottsvarians utöver Poisson och takt-osäkerhet, relativt medel^2."""
    od = {}
    for st in STATS:
        mean, shape = model_mean_shape(L, st, params)
        x = L[st].to_numpy(float)
        num = ((x - mean) ** 2 - mean - mean ** 2 / shape).sum()
        od[st] = float(max(0.0, num / (mean ** 2).sum()))
    return PlayerParams(params.prior_rate60, params.prior_minutes, od, params.kalla)


# ------------------------------------------------------------------ matchdag
def latest_opp_factors(all_teams: pd.DataFrame, as_of) -> dict:
    """Varje lags tillåtna skott/mål relativt ligasnittet efter alla matcher före as_of.

    Samma formel som opp_factors, men tillståndet efter lagets senaste match (inför nästa match).
    """
    t = all_teams[all_teams["situation"] == "all"].copy()
    t["team"] = t["playerTeam"].replace(MONEYPUCK_TEAM_CODES)
    t["opp"] = t["opposingTeam"].replace(MONEYPUCK_TEAM_CODES)
    t = t[t["team"] != t["opp"]].drop_duplicates(["gameId", "team"], keep=False)
    t["date"] = pd.to_datetime(t["gameDate"].astype(str), format="%Y%m%d")
    t = t[t["date"] < pd.Timestamp(as_of)].sort_values(["date", "gameId"])
    if t.empty:
        return {}
    ls, lg = t["shotsOnGoalAgainst"].mean(), t["goalsAgainst"].mean()
    decay = 0.5 ** (1 / OPP_HALF_LIFE)
    out = {}
    for team, d in t.groupby("team"):
        ss = sg = sw = 0.0
        for sa, ga in zip(d["shotsOnGoalAgainst"], d["goalsAgainst"]):
            ss, sg, sw = decay * ss + sa, decay * sg + ga, decay * sw + 1.0
        out[team] = dict(skott=(ss + OPP_PRIOR_GAMES * ls) / (sw + OPP_PRIOR_GAMES) / ls,
                         mal=(sg + OPP_PRIOR_GAMES * lg) / (sw + OPP_PRIOR_GAMES) / lg)
    return out


def matchday_players(logs: pd.DataFrame, team: str, opp: str, as_of, opp_latest: dict | None = None,
                     min_prior: int = 10, max_days: int = 30) -> dict:
    """{namn: ({statistik: PlayerInput}, roll)} för lagets spelare inför en match på as_of.

    Med: spelare vars senaste match före as_of var för laget, spelad inom max_days dagar, och som
    har minst min_prior tidigare matcher (samma population som i valideringen).
    """
    as_of = pd.Timestamp(as_of)
    hist = logs[logs["date"] < as_of]
    last = hist.groupby("playerId").tail(1)
    counts = hist.groupby("playerId").size()
    pick = last[(last["team"] == team) & (last["date"] >= as_of - pd.Timedelta(days=max_days))]
    of = (opp_latest or {}).get(opp, {"skott": 1.0, "mal": 1.0})
    # två spelare med samma namn i laget kan inte skiljas åt i oddsfilen: båda hoppas över
    dup = pick["namn"].duplicated(keep=False)
    pick = pick[~dup]
    out = {}
    for pid in pick["playerId"]:
        if counts.get(pid, 0) < min_prior:
            continue
        h = hist[hist["playerId"] == pid]
        pins = {st: to_player_input(h, of["skott"] if st == "skott" else of["mal"], st) for st in STATS}
        roll = f"väntad istid {expected_toi(pins['skott']):.1f} min, {min(len(h), SEASON_WINDOW)} matcher i underlaget"
        out[str(h["namn"].iloc[-1])] = (pins, roll)
    return out


# ------------------------------------------------------------------ namnmatchning (oddsfil -> MoneyPuck)
def _name_keys(name: str) -> set[str]:
    """Jämförbara former av ett namn. MoneyPuck tar bort tecken utanför ASCII ("Lafrenire"),
    oddsfilen behåller dem ("Lafrenière"); båda varianterna tas fram."""
    import re
    import unicodedata
    base = re.sub(r"\(.*?\)", "", name).strip().lower()
    folded = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    dropped = base.encode("ascii", "ignore").decode()
    clean = lambda s: " ".join(re.sub(r"[^a-z ]", " ", s.replace(".", "").replace("'", "")).split())
    return {clean(folded), clean(dropped)}


def match_names(odds_names, mp_names) -> dict:
    """{namn i oddsfilen: namn i MoneyPuck} för ett lags (eller en matchs) spelare.

    1. exakt efter normalisering (accenter, punkter, apostrofer)
    2. samma efternamn (eller nästan, likhet >= 0,85) och samma förnamnsinitial, och bara en kandidat
    Tvetydiga namn (två spelare med samma namn i MoneyPuck) matchas aldrig.
    """
    from difflib import SequenceMatcher
    from collections import Counter
    counts = Counter(list(mp_names))   # list(): en dict ska räknas på nycklarna, inte värdena
    mp_names = [n for n, c in counts.items() if c == 1]   # samma namn två gånger = tvetydigt
    ambiguous = {k for n, c in counts.items() if c > 1 for k in _name_keys(n)}
    by_key = {}
    for n in mp_names:
        for k in _name_keys(n):
            by_key.setdefault(k, set()).add(n)
    out = {}
    for o in odds_names:
        if _name_keys(o) & ambiguous:
            continue
        hits = set().union(*(by_key.get(k, set()) for k in _name_keys(o)))
        if len(hits) == 1:
            out[o] = next(iter(hits))
            continue
        if len(hits) > 1:
            continue
        ok = sorted(_name_keys(o))[0].split()
        if len(ok) < 2:
            continue
        cands = set()
        for n in mp_names:
            for k in _name_keys(n):
                p = k.split()
                if len(p) >= 2 and p[0][0] == ok[0][0] and SequenceMatcher(None, p[-1], ok[-1]).ratio() >= 0.85:
                    cands.add(n)
        if len(cands) == 1:
            out[o] = next(iter(cands))
    return out


def match_names_tva_lag(odds_names, hemma, borta) -> dict:
    """{namn i oddsfilen: (0 för hemmalaget eller 1 för bortalaget, namn i MoneyPuck)}.

    Båda lagens spelare matchas på en gång. En exakt träff i det ena laget kan då aldrig skrivas över av en
    ungefärlig träff i det andra (Leo Carlsson och Linus Karlsson), och finns två ungefärliga kandidater blir det ingen träff.
    """
    hemma, borta = list(hemma), list(borta)
    hs = set(hemma)
    return {o: (0 if mp in hs else 1, mp) for o, mp in match_names(odds_names, hemma + borta).items()}
