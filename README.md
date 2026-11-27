# felodds – privat analysverktyg för ishockeyodds

Verktyget räknar fram sannolikheter för NHL-matcher (SHL senare), jämför dem med odds som du själv laddat ner och flaggar spel bara när de klarar förregistrerade trösklar. Det lägger **aldrig** spel och har ingen koppling till spelkonton.

> **Viktigt.** Inga garantier. Spelbolagen tar en marginal på varje odds och de flesta spelstrategier förlorar pengar över tid. Systemet har ännu inte visat någon edge mot stängningsodds, så alla flaggor är märkta "obevisad". 18+. Stäng av dig från allt licensierat spel i Sverige via **Spelpaus.se**. Stöd för spelare och anhöriga: **Stödlinjen 020-81 91 00**, stodlinjen.se.

## Innehåll
| Modul | Vad den gör |
|---|---|
| `felodds/odds.py` | Oddskonvertering, marginalborttagning (proportionell, power, Shin), väntevärde, CLV, kombinationsodds med korrelation, fraktionell Kelly (endast simulering) |
| `felodds/goals.py` | Tidsviktad Dixon-Coles-målmodell, oavgjort-faktor, förlängning/straffar, alla matchmarknader (1X2, moneyline, totals, lagtotals, puck line, perioder, båda lagen gör mål) |
| `felodds/elo.py` | Elo med marginal, hemmafördel och säsongsregression |
| `felodds/features.py` | Vila, back-to-back, matchtäthet, resor, tidsviktad form (mål, xG, skott), PP/BP, målvakt, skador |
| `felodds/ensemble.py` | ML-lager, prestandaviktad ensemble, kalibrering och osäkerhetsintervall, allt walk-forward utan läckage |
| `felodds/evaluate.py`, `calibrate.py`, `backtest.py` | Brier, log loss, kalibrering, bootstrap-KI, ROI/CLV, Benjamini–Hochberg, reality check, ablation |
| `felodds/players.py` | Spelarmodeller (skott, poäng, assist, mål) med istid och krympning mot positionssnitt |
| `felodds/flagging.py` | Förregistrerade nivåer: felodds, bevakning, kombos |
| `felodds/live.py`, `report.py` | Matchdagsanalys mot oddsfiler och HTML-rapport |
| `felodds/spelbok.py`, `felodds/avgorande.py` | Spelbok i övningsläge: budget och förlustgräns (räknad på värsta utfallet), import från flaggregistret, automatiskt avgörande mot NHL:s resultat och MoneyPucks spelarloggar, ROI, CLV, Kelly endast som simulering |
| `felodds/dashboard.py` | Statisk dashboard: framåttest (CLV mot förregistrerat kriterium), senaste matchdag, spelbok med resultatkurva, modellens status |
| `felodds/ingest.py` | Läser manuellt nedladdade oddsfiler (Kambi-JSON), NHL-data och MoneyPuck |
| `felodds/spelarlogg.py` | Spelarloggar ur MoneyPuck, spelarindata före matchen (samma i backtest och matchdag), kalibrering och namnmatchning mot oddsfiler |
| `felodds/moneypuck.py` | Faktorer ur MoneyPucks matchfiler utan läckage: xG, skott, PP/BP, startmålvaktens värde, frånvaro viktad efter spelarvärde |

## Köra
```bash
./run_tests.sh                      # tester (lokal CI)
python3 scripts/hamta_nhl.py        # hämtar NHL-resultat + MoneyPuck-filer till data/raw/ (--forny för pågående säsong)
python3 scripts/backtest_nhl.py     # walk-forward-backtest
python3 scripts/spelare_nhl.py      # kalibrering och validering av spelarmarknader (förregistrerat)
python3 scripts/matchdag.py data/odds/2026-11-28/*.json --dailyfaceoff data/dfo/2026-11-28/*.html [--ovningsinsats 50]
python3 scripts/spelbok.py visa     # övningsspelbok: visa | granser | lagg-till | fran-flaggor | avgor | avgor-manuellt | kelly
python3 scripts/dashboard.py        # bygg om rapporter/dashboard.html
python3 scripts/ablation_nhl.py     # ablation av alla faktorer (BH, FDR 0,20), loggas i data/varianter.json
python3 scripts/verifiera.py        # läckage, kalibrering, reproducerbarhet, nycklar
```
Resultat: `docs/backtest-resultat.md`. Plan och förregistrerade kriterier: `docs/utveckling-plan.md`.

## Uppställningar från DailyFaceoff (sparade sidor)
Verktyget hämtar inget från DailyFaceoff självt. Gör så här på matchdagen, nära nedsläpp:
1. Öppna dailyfaceoff.com/starting-goalies och spara sidan (Ctrl+S eller Cmd+S, "Webbsida, endast HTML").
2. För lag vars spelarmarknader du vill granska: öppna lagets "Line Combinations" och spara på samma sätt.
3. Lägg filerna i en mapp och kör matchdagen med `--dailyfaceoff mappen/*.html`.

Startmålvakter med status Confirmed eller Likely används, och deras räddningsprocent räknas ur NHL:s målvaktsdata (`--malvakter` behövs inte, men överstyr om den anges). Spelare som är skadade eller saknas i uppställningen granskas inte, och kedja och PP-enhet visas som skäl. Målvaktsjusteringen och rollerna är inte testade bakåt och påverkar inte väntad istid.

## Data och villkor
- NHL:s öppna API: används med låg frekvens för privat bruk.
- DailyFaceoff.com: läses bara från sidor du själv sparat (användarvillkoren har inte gått att hitta).
- Flashscore: används inte som datakälla; villkoren förbjuder skrapning och utdrag ur deras databas.
- MoneyPuck.com: fritt för icke-kommersiellt bruk, MoneyPuck ska krediteras. Bara filerna på moneypuck.com/data.htm hämtas (all_teams.csv samt målvakter/utespelare per match 2024–2026).
- Odds: bara filer du själv laddat ner. Verktyget skrapar aldrig spelbolagens sidor, loggar aldrig in och automatiserar inget mot spelkonton.
- API-nycklar läses från miljövariabler och skrivs aldrig i kod, loggar eller dokument. Inga affiliatelänkar.
