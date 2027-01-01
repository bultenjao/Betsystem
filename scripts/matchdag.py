"""Matchdag: oddsfiler in -> ögonblicksbild, analys, flaggor (förregistrerade), rapport och dashboard.

    python3 scripts/matchdag.py data/odds/2026-11-28/*.json [--dailyfaceoff sparade/*.html] [--malvakter m.json]

--dailyfaceoff: sidor du sparat i webbläsaren från dailyfaceoff.com: starting-goalies (startmålvakter) och
                lagens line-combinations (kedjor, PP, skador). Verktyget hämtar inget därifrån självt.

malvakter.json: {"Washington Capitals": [0.878, 14, 0.872], ...}  (startmålvaktens räddnings-%, matcher, lagets räddnings-%)
skador.json:    {"Colorado Avalanche": 0.93, ...}           (anfallsmultiplikator för frånvaro)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_nhl import load_games  # noqa: E402
from felodds import dashboard, report  # noqa: E402
from felodds import januari as JAN  # noqa: E402
from felodds import modellkoll as MK  # noqa: E402
from felodds.avgorande import load_results  # noqa: E402
from felodds.clv import register_flags  # noqa: E402
from felodds.dailyfaceoff import galler_match, malvakts_indata, offensiv_roll, read_files, rollregel, spelar_ej  # noqa: E402
from felodds.flagging import classify, find_combos  # noqa: E402
from felodds.ingest import read_kambi, save_snapshot  # noqa: E402
from felodds.live import GameInput, evaluate_game  # noqa: E402
from felodds.livemodel import FULLNAME_TO_ABBR, LiveModel  # noqa: E402
from felodds.players import load_params  # noqa: E402
from felodds.spelarlogg import latest_opp_factors, match_names, matchday_players, skater_logs  # noqa: E402
from felodds.spelbok import Spelbok  # noqa: E402
from spelare_nhl import SK_COLS, TM_COLS  # noqa: E402


def load_current_games() -> pd.DataFrame:
    """Alla hämtade säsongsfiler (data/raw/nhl_games_<säsong>.json, uppdateras av hamta_nhl.py --forny).
    Faller tillbaka på backtestets fil om de saknas. Backtestet själv använder alltid sin fasta fil."""
    import json as _json
    from backtest_nhl import TEAMS
    from felodds.ingest import nhl_stats_games
    files = sorted((ROOT / "data" / "raw").glob("nhl_games_2*.json"))
    if not files:
        return load_games()
    rows = [g for f in files for g in _json.loads(f.read_text())]
    g = nhl_stats_games(rows, [{"id": k, "triCode": v} for k, v in TEAMS.items()])
    return g.dropna(subset=["home", "away"]).reset_index(drop=True)


def lag_igar(datum: str | None) -> set:
    """Lagen (förkortningar) som har match dagen före datum enligt NHL:s matchlista; tom mängd om listan saknas."""
    from backtest_nhl import TEAMS
    from felodds.kalibrering import spelade_dagen_fore
    files = sorted((ROOT / "data" / "raw").glob("nhl_games_2???????.json"))
    if not files or not datum:
        return set()
    try:
        return {TEAMS.get(i) for i in spelade_dagen_fore(json.loads(files[-1].read_text()), datum)}
    except (OSError, ValueError, TypeError):
        return set()


def load_goalie_rows() -> list:
    """Målvakt per match för den senaste hämtade säsongen (data/raw/nhl_goalie_starts_<säsong>.json)."""
    files = sorted((ROOT / "data" / "raw").glob("nhl_goalie_starts_*.json"))
    return json.loads(files[-1].read_text()) if files else []


def load_player_logs(today: str):
    """Spelarloggar och motståndarfaktorer ur MoneyPuck (data/raw/moneypuck). Saknas filerna: (None, {})."""
    mp = ROOT / "data" / "raw" / "moneypuck"
    files = sorted(mp.glob("skaters_*.zip"))
    if not files or not (mp / "all_teams.csv").exists():
        print("Inga MoneyPuck-filer: spelarmarknader granskas inte (kör scripts/hamta_nhl.py).")
        return None, {}
    sk = pd.concat([pd.read_csv(f, usecols=SK_COLS) for f in files])
    tm = pd.read_csv(mp / "all_teams.csv", usecols=TM_COLS)
    from felodds import nhl_loggar      # matcher som MoneyPucks fil saknar (efter 2026-12-03), ur NHL
    from felodds.spelarlogg import med_pp      # istid i powerplay (variant 135, modellversion 3)
    logs = med_pp(nhl_loggar.komplettera(skater_logs(sk), ROOT / "data" / "raw"), sk)
    return logs, latest_opp_factors(tm[tm["gameId"] >= 2024_000_000], today)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("oddsfiler", nargs="+")
    ap.add_argument("--malvakter", help="manuella målvaktsuppgifter (överstyr DailyFaceoff)")
    ap.add_argument("--dailyfaceoff", nargs="+", default=[],
                    help="sparade sidor från DailyFaceoff: starting-goalies och/eller lagens line-combinations")
    ap.add_argument("--skador")
    ap.add_argument("--snapshot-bara", nargs="+", default=None,
                    help="spara ögonblicksbild bara för dessa filer (övriga har redan sparats vid en tidigare körning)")
    ap.add_argument("--utan-snapshot", action="store_true", help="spara ingen ögonblicksbild (ny analys av gamla filer)")
    ap.add_argument("--ersatt-oppna", action="store_true",
                    help="ta bort öppna flaggspel (ej startade) som inte längre flaggas när filerna analyseras om")
    ap.add_argument("--speldag", help="datum som resultatet märks med (standard: dagens datum)")
    ap.add_argument("--farska-malvakter", action="store_true",
                    help="använd bara målvaktsbesked som gäller just den här matchen (automatiskt hämtade sidor)")
    ap.add_argument("--rollregel", action="store_true",
                    help="granska spelarspel bara enligt rollregeln (DailyFaceoff: PP/kedja), plan avsnitt 18")
    ap.add_argument("--ingen-registrering", action="store_true", help="registrera inte flaggor (t.ex. efter nedsläpp)")
    ap.add_argument("--ovningsinsats", type=float, help="lägg dagens felodds i övningsspelboken med denna insats")
    ap.add_argument("--utdata", help="mapp för oddsbilder, register, spelbok och rapporter (standard: repot)")
    a = ap.parse_args(argv)
    out_root = Path(a.utdata) if a.utdata else ROOT
    udata = out_root / "data"
    from felodds import kalibrering as _KAL
    _KAL.las_omladdade(udata)          # matcher som laddats upp på nytt efter testperiodens start (2026-12-19)
    MK.nolla()
    goalies = json.loads(Path(a.malvakter).read_text()) if a.malvakter else {}
    inj = json.loads(Path(a.skador).read_text()) if a.skador else {}
    today = datetime.now().strftime("%Y-%m-%d")

    games = load_current_games()
    bp_path = ROOT / "data" / "backtest_prognoser.csv"
    bp = pd.read_csv(bp_path) if bp_path.exists() else None
    model = LiveModel.train(games, today, bp)
    logs, opp_latest = load_player_logs(today)
    player_params = load_params(ROOT / "data" / "spelarkalibrering.json")
    skott_T = None   # modellen för lagens skott på mål (plan avsnitt 33); kräver spelarloggarna
    skott_saknas: list[str] = []     # säsongens spelade matcher som saknas i underlaget (ska vara tom, 2027-01-01)
    if logs is not None and not logs.empty:
        from felodds import skottmodell
        skott_m = skottmodell.skottmatcher(games, logs).sort_values("date", ascending=False)
        skott_T = skottmodell.tillstand_efter(skott_m)
        ar = games["game_id"] // 1_000_000
        skott_saknas = [f"{g.home} - {g.away} {str(g.date)[:10]}" for g in games[(ar == ar.max()) & (
            pd.to_datetime(games["date"]) < pd.Timestamp(today))].itertuples() if g.game_id not in set(skott_m["game_id"])]

        def skott_senaste(lag):     # (lagets skott, matchens skott) i lagets senaste matcher, nyast först
            d = skott_m[(skott_m["home"] == lag) | (skott_m["away"] == lag)].head(10)
            egna = [r.hsog if r.home == lag else r.asog for r in d.itertuples()]
            return egna, [r.hsog + r.asog for r in d.itertuples()]

        def skott_motst(lag):       # [motståndare, h/b, datum] i samma matcher, för brickornas ruta (bara visning)
            d = skott_m[(skott_m["home"] == lag) | (skott_m["away"] == lag)].head(10)
            return [[r.away if r.home == lag else r.home, "h" if r.home == lag else "b",
                     pd.Timestamp(r.date).strftime("%Y-%m-%d")] for r in d.itertuples()]
    pp_lage = None      # spelarens PP-poäng (plan avsnitt 64, variant 149): läget ur NHL:s play-by-play
    if logs is not None and not logs.empty:
        from felodds import ppmodell
        y0 = int(today[:4]) - (1 if int(today[5:7]) < 9 else 0)
        try:
            pp_lage = ppmodell.ladda_lage(ROOT, ROOT / "data" / "raw", [f"{y0 - 1}{y0}", f"{y0}{y0 + 1}"], fore=today)
        except Exception as e:      # utan läget granskas inte marknaden; inget annat påverkas
            MK.fel("PP-poängens läge", e)
    dfo = read_files(a.dailyfaceoff) if a.dailyfaceoff else None
    goalie_rows = load_goalie_rows() if dfo else []
    uppst = dict(filer=len(a.dailyfaceoff), malvakter={}, uteslutna=[], rollregel=[])

    all_bets = []
    koll = dict(pp=[], lag=set(), kedjor=set(), dagar=set())       # vad som faktiskt användes (felodds/modellkoll.py)
    for f in a.oddsfiler:
        try:
            offers = read_kambi(f)
        except Exception as e:      # en trasig fil får aldrig stoppa de andra matcherna
            print(f"Filen {Path(f).name} gick inte att läsa ({type(e).__name__}); den hoppas över.")
            uppst.setdefault("olasta", []).append(Path(f).name)
            continue
        if offers.empty:
            continue
        if not a.utan_snapshot and (a.snapshot_bara is None or str(f) in set(a.snapshot_bara)):
            save_snapshot(offers, udata, "manuell-oddsfil")
        home, away = offers["home"].iloc[0], offers["away"].iloc[0]
        h_ab, a_ab = FULLNAME_TO_ABBR.get(home, home), FULLNAME_TO_ABBR.get(away, away)
        goalie_txt = []
        koll["lag"] |= {h_ab, a_ab}
        koll["dagar"].add(JAN.speldag(offers["start"].iloc[0]))
        koll["kedjor"] |= {t for t in (h_ab, a_ab) if dfo is not None and dfo.har_lag(t)}
        for full, ab in ((home, h_ab), (away, a_ab)):
            if full in goalies or dfo is None:
                continue
            st = dfo.starter(ab)
            if a.farska_malvakter and not galler_match(st, offers["start"].iloc[0]):   # gårdagens besked gäller inte
                st = None
            if st and st["status"] in ("Confirmed", "Likely"):
                ind = malvakts_indata(goalie_rows, ab, st["namn"])
                if ind:
                    goalies[full] = ind
                    goalie_txt.append(f"{ab}: {st['namn']} ({st['status']}, räddning {ind[0]:.3f} på {ind[1]} "
                                      f"matcher, laget {ind[2]:.3f})")
                    uppst["malvakter"][ab] = st["namn"]
            elif st:
                goalie_txt.append(f"{ab}: {st['namn']} ej bekräftad, ingen målvaktsjustering")
        gh, ga = goalies.get(home, [None, 0, None]), goalies.get(away, [None, 0, None])
        gh, ga = (list(gh) + [None])[:3], (list(ga) + [None])[:3]
        m = model.match(home, away, gh[0], gh[1], ga[0], ga[1], inj.get(home, 1.0), inj.get(away, 1.0), gh[2], ga[2])
        players, offensiv = {}, {}
        if logs is not None:
            odds_names = offers["deltagare"].dropna().unique()
            from felodds.spelarlogg import match_names_tva_lag
            lagen = (h_ab, a_ab)
            per_lag = [matchday_players(logs, team, opp, today, opp_latest) for team, opp in ((h_ab, a_ab), (a_ab, h_ab))]
            # båda lagen matchas på en gång: en spelare får aldrig en liknande namnes sannolikheter från motståndarlaget
            for o, (i, mp) in match_names_tva_lag(odds_names, per_lag[0], per_lag[1]).items():
                team = lagen[i]
                pins, roll = per_lag[i][mp]
                koll["pp"].append(float(getattr(pins.get("skott"), "pp_x", 0.0) or 0.0))
                if dfo is not None and dfo.har_lag(team):
                    df_name = match_names([o], list(dfo.spelare(team))).get(o, o)
                    why = spelar_ej(dfo, team, df_name)
                    if why:
                        uppst["uteslutna"].append(f"{o} ({team}): {why}")
                        continue
                    roll = f"{dfo.roll(team, df_name)}; {roll}" if dfo.roll(team, df_name) else roll
                    offensiv[o] = offensiv_roll(dfo, team, df_name)
                if pp_lage is not None:
                    rad = logs[(logs["team"] == team) & (logs["namn"] == mp)]
                    pid = int(rad["playerId"].iloc[-1]) if not rad.empty else None
                    if pid is not None and pp_lage.p(pid) is not None:
                        sen = pp_lage.senaste.get(pid, [])[:10]
                        pins = dict(pins, pppoang=dict(p=pp_lage.p(pid), lam=pp_lage.lam(pid), version=ppmodell.VERSION,
                                                       senaste=[v for _, v, _ in sen],
                                                       motst=[[m, "", d] for d, _, m in sen]))
                players[o] = (pins, roll)
        g = GameInput(home, away, m["lh"], m["la"], rho=m["rho"], tie_boost=m["tie_boost"], provisorisk=False,
                      players=players, player_params=player_params)
        if skott_T is not None and skott_T.n >= skottmodell.MIN_MATCHER:
            g.shots_h, g.shots_a = skott_T.vantat(h_ab, a_ab)
            g.shots_k, g.shots_rho = skott_T.spridning()
            if JAN.PA:          # modellversion 5 (plan avsnitt 70, variant 167): match dagen efter match
                igar = lag_igar(JAN.speldag(offers["start"].iloc[0]))
                bh, ba = h_ab in igar, a_ab in igar
                g.shots_h, g.shots_a = g.shots_h * _KAL.back2back(bh, ba), g.shots_a * _KAL.back2back(ba, bh)
                g.shots_version = _KAL.VERSION5
            (eh, th), (ea, ta) = skott_senaste(h_ab), skott_senaste(a_ab)
            g.shots_senaste = dict(home=eh, away=ea, home_tot=th, away_tot=ta,
                                   home_mot=skott_motst(h_ab), away_mot=skott_motst(a_ab))
        bets = evaluate_game(g, offers)
        if a.rollregel:   # avsnitt 18: tillämpas innan något flaggas
            kvar = []
            for b in bets:
                why = rollregel(b.meta.get("familj", ""), b.meta.get("utfallstyp", ""),
                                offensiv.get(b.meta.get("deltagare")))
                if why:
                    uppst["rollregel"].append(f"{b.meta.get('deltagare')}: {b.val} – {why}")
                else:
                    kvar.append(b)
            bets = kvar
        for b in bets:
            b.skal.append(f"Elo {m['p_elo']:.1%}, målmodell {m['p_goal']:.1%}, kalibrerad {m['p_cal']:.1%}")
            if goalie_txt and not str(b.meta.get("familj", "")).startswith("player"):
                b.skal.append("målvakter: " + "; ".join(goalie_txt) + " (målvaktsjusteringen är inte testad bakåt)")
        all_bets += bets

    if all_bets:
        dagen = min((d for d in koll["dagar"] if d), default=None)
        igar_res = {t for r in games[pd.to_datetime(games["date"]) == pd.Timestamp(dagen) - pd.Timedelta(days=1)].itertuples()
                    for t in (r.home, r.away)} if dagen else set()
        MK.spara(udata, "hockey", MK.hockey(logs, skott_T.n if skott_T is not None else 0, koll["pp"], pp_lage is not None,
                                            (len(lag_igar(dagen)), len(igar_res)) if dagen == today else None,
                                            len(koll["lag"]), len(koll["kedjor"]), len(uppst["malvakter"]), all_bets, saknas=skott_saknas))
    cl = classify(all_bets)
    combo_stats = {}
    combos = find_combos(all_bets, stats=combo_stats)
    out = report.write(out_root / "rapporter" / f"{today}.html",
                       report.render(cl, combos, today, combo_stats=combo_stats))
    rows = [dict(match=b.match, marknad=b.marknad, val=b.val, odds=b.odds, p=b.p, se=b.se, ev=b.ev, niva="felodds",
                 **b.meta) for b in cl["felodds"]]
    if not a.ingen_registrering and rows:
        register_flags(udata / "flaggor.csv", rows)
    sb = Spelbok.load(udata / "spelbok.json")
    if a.ersatt_oppna:
        from datetime import timezone
        from felodds.clv import flagg_nyckel
        n = sb.ta_bort_ej_langre_flaggade({flagg_nyckel(r) for r in rows}, datetime.now(timezone.utc).isoformat())
        if n:
            print(f"Övningsspelbok: {n} öppna flaggspel togs bort eftersom de inte längre flaggas.")
    if a.ovningsinsats and rows:
        added = sb.lagg_till_fran_flaggor(pd.DataFrame(rows).assign(registrerad=today), a.ovningsinsats)
        print(f"Övningsspelbok: {len(added)} spel tillagda med insats {a.ovningsinsats:g} (hypotetiskt).")
    settled = settle_open(sb)
    if settled:
        print(f"Övningsspelbok: {len(settled)} öppna spel avgjorda.")
    from felodds import tips as TIPS      # speltips: värde, hög chans och stöd i statistiken (plan avsnitt 39)
    from felodds import kalibrering as KAL
    from felodds import pappersbok as PB
    kand = [b for b in cl["felodds"] + cl.get("mojliga", [])          # matcher uppladdade före testperioden blir inte tips
            if PB.fore_test(pd.Timestamp.now(tz="UTC")) or KAL.ny_modell3(b.meta.get("event_id"))]
    valda = TIPS.valj(kand, Spelbok.load(udata / FILBOK).spel if (udata / FILBOK).exists() else [])
    tips_id = {id(b) for b in valda}
    tipskombos = TIPS.kombos(kand)      # dagens kombos (plan avsnitt 40 B)
    if (udata / FILBOK).exists():       # högst en kombo per speldag, även över flera hämtningar (januari)
        tipskombos = JAN.nya_kombos(tipskombos, Spelbok.load(udata / FILBOK).spel,
                                    lambda c: [dict(match=b.match, val=b.val, start=b.meta.get("start")) for b in c.ben])
    if a.ovningsinsats:   # filboken (plan avsnitt 30): felodds och möjliga felodds inom användarens odds, en gång per utfall
        from felodds.fynd import inom_odds
        fb = Spelbok.load(udata / FILBOK)
        frows = [dict(match=b.match, marknad=b.marknad, val=b.val, odds=b.odds, p=b.p, se=b.se, ev=b.ev, niva=niva,
                      tips=id(b) in tips_id, **b.meta)
                 for niva, lista in (("felodds", cl["felodds"]), ("mojligt", cl.get("mojliga", []))) for b in lista
                 if inom_odds(float(b.odds))]
        nu_t = pd.Timestamp.now(tz="UTC")
        # en match som laddats upp på nytt efter testperiodens start registreras på nytt (räknas i testperioden)
        fran = JAN.START if JAN.PA else PB.TESTPERIOD_START if not PB.fore_test(nu_t) else None
        nya = fb.lagg_till_fran_flaggor(pd.DataFrame(frows).assign(registrerad=today), a.ovningsinsats, fran=fran,
                                        omladdade=KAL.OMLADDADE, alla=JAN.PA) if frows else []
        # en match ingår i högst en öppen kombo, även över flera uppladdningar (plan avsnitt 40 B); kombos från före
        # testperioden spärrar inte matcher som laddats upp på nytt
        i_kombo = {b.get("match") for x in fb.spel if x.get("niva") == "kombo" and x.get("utfall") is None
                   and not (fran and PB.fore_test(x.get("tid")) and (JAN.PA or any(str(c.get("event_id")) in KAL.OMLADDADE
                                                                                  for c in x.get("ben", []))))
                   for b in x.get("ben", [])}
        for c in tipskombos:      # varje listad kombo läggs en gång med papperspengar och rättas när benen är avgjorda
            namn = "Kombo: " + " + ".join(f"{b.match}: {b.val}" for b in c.ben)
            if {b.match for b in c.ben} & i_kombo:
                continue
            i_kombo |= {b.match for b in c.ben}
            ben = [dict(match=b.match, home=b.match.partition(" - ")[0], away=b.match.partition(" - ")[2], marknad=b.marknad,
                        val=b.val, odds=float(b.odds), p=float(b.p), **b.meta) for b in c.ben]
            try:
                nya.append(fb.lagg_till(namn, c.odds, a.ovningsinsats, c.p, ben=ben, kalla="filkombo", niva="kombo"))
            except ValueError as e:      # t.ex. förlustgränsen
                print(f"Filboken tog inte emot kombon: {e}")
        if JAN.PA:      # en visad kombo finns alltid i boken, som i fotbollen (plan avsnitt 71)
            tipskombos = JAN.i_boken(tipskombos, fb.spel)
        klara = settle_open(fb)
        if nya or klara:
            print(f"Filboken: {len(nya)} spel tillagda, {len(klara)} avgjorda (papperspengar).")
    ft = pd.DataFrame([dict(match=b.match, marknad=b.marknad, val=b.val, odds=b.odds, modell=b.p, ev=b.ev,
                            ev_nedre=b.ev_lag, spelare=b.meta.get("deltagare") or "", start=b.meta.get("start"))
                       for b in cl["felodds"]])
    last = dict(datum=a.speldag or today, antal_granskade=cl["antal_granskade"], antal_bevakning=len(cl["bevakning"]),
                combo_stats=combo_stats, felodds=ft.to_dict("records"), tips=[TIPS.rad(b) for b in valda],
                tipskombos=[TIPS.komborad(c) for c in tipskombos],
                antal_med_varde=len(cl["felodds"]) + len(cl.get("mojliga", [])), uppstallning=uppst,
                matcher=sorted({b.match for b in all_bets}), antal_filer=len(a.oddsfiler),
                tipsformat=TIPS.TIPSFORMAT,                            # gammalt format görs om (inkorg.ej_analyserade)
                filer=sorted(Path(f).stem for f in a.oddsfiler),       # vilka filer som är analyserade (inkorg.ej_analyserade)
                kombos=[dict(odds=c.odds, ev=c.ev, ben=[dict(match=b.match, val=b.val, marknad=b.marknad, odds=b.odds)
                                                       for b in c.ben]) for c in combos[:3]])
    if dfo is not None:
        print(f"DailyFaceoff: {len(a.dailyfaceoff)} filer, startmålvakter använda för {len(uppst['malvakter'])} lag, "
              f"{len(uppst['uteslutna'])} spelare inte granskade (skadade eller utanför uppställningen).")
    udata.mkdir(parents=True, exist_ok=True)
    try:      # kvällens tips ligger kvar när morgondagens filer analyseras (så länge matchen inte har startat)
        gammal = json.loads((udata / "senaste_matchdag.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gammal = None
    if gammal:      # äldre tips rangordnas efter samma mått som de nya (2026-12-20)
        gammal["tips"] = TIPS.fyll_rang(gammal.get("tips"), all_bets)
    last = TIPS.behall_tidigare(gammal, last)
    last["tips"] = TIPS.uppdatera_underlag(last["tips"], all_bets)   # kvarliggande tips får de senaste matcherna
    last["tips"] = TIPS.linjelage(last["tips"], all_bets, last=TIPS.last_tid(udata, "hockey"))     # Unibets pris nu på samma marknad (bara visning)
    if (udata / FILBOK).exists():
        fbl = Spelbok.load(udata / FILBOK)
        andrat = TIPS.spegla_linjer(fbl.spel, last["tips"])
        andrat = TIPS.marka_kvalade(fbl.spel, [TIPS.rad(b) for b in TIPS.kandidater(kand)]) or andrat   # även de som inte visas
        andrat = TIPS.synka_bokflagga(fbl.spel, last["tips"]) or andrat   # bara de tre visade singlarna (2026-12-20)
        andrat = JAN.folj_pris(fbl.spel, all_bets) or andrat              # Unibets pris efter tipset (mätning)
        if andrat:
            fbl.save()
    last["granskad"] = pd.Timestamp.now(tz="UTC").isoformat(timespec="minutes")   # visas som klockslag på sidan
    (udata / "senaste_matchdag.json").write_text(json.dumps(last, ensure_ascii=False, indent=1, default=float))
    dash = dashboard.write(out_root / "rapporter" / "dashboard.html", dashboard.build(ROOT, user_dir=out_root))
    print(f"Granskade {cl['antal_granskade']} marknader; felodds {len(cl['felodds'])}, bevakning {len(cl['bevakning'])}, "
          f"kombos {len(combos)} (av {combo_stats.get('antal_mojliga', 0)} möjliga, efter BH). Rapport: {out}. "
          f"Dashboard: {dash}")


FILBOK = "spelbok_mojliga.json"


def nhl_lagskott(game_id: int) -> tuple[float, float] | None:
    """(hemma, borta) skott på mål ur NHL:s öppna matchstatistik, bara när matchen är officiell (gameState OFF)."""
    import urllib.request
    req = urllib.request.Request(f"https://api-web.nhle.com/v1/gamecenter/{int(game_id)}/boxscore",
                                 headers={"User-Agent": "felodds-privat-analys/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.loads(r.read())
    if d.get("gameState") != "OFF":
        return None
    return float(d["homeTeam"]["sog"]), float(d["awayTeam"]["sog"])


def settle_open(sb: Spelbok) -> list:
    """Avgör öppna övningsspel mot NHL:s resultat, NHL:s matchstatistik (lagens skott) och MoneyPucks spelarloggar."""
    if not sb.oppna():
        return []
    import felodds.avgorande as AV
    AV.BOXSKOTT = nhl_lagskott
    results = load_results(ROOT / "data" / "raw")
    logs, _ = load_player_logs(datetime.now().strftime("%Y-%m-%d")) if (ROOT / "data" / "raw" / "moneypuck").exists() \
        else (None, {})
    return sb.avgor_automatiskt(results, logs)


if __name__ == "__main__":
    main()
