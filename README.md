# felodds

Privat övningsprojekt för en enda person. Ofärdigt, odokumenterat för andra och ändras utan förvarning. Det fungerar inte utan privata nycklar, filer och inställningar som inte finns här, och det har inte visat någon fördel mot spelbolagen. Ingen licens ges: all rätt förbehållen. Frågor, ärenden och bidrag tas inte emot.

## För ägaren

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

## Dagens spel (varje dag, papperspengar)
Kräver en gratis nyckel från the-odds-api.com i filen `.env` i repots rot: `ODDS_API_KEY=...` (filen är gitignorerad; skicka aldrig nyckeln till någon).

```bash
python3 scripts/spelbok.py granser --forlustgrans 3000     # en gång: gräns för papperspengarna
python3 scripts/dagens.py                                    # eftermiddag: analys, högst 3 spel, 100 kr var (2 anrop)
python3 scripts/dagens.py --stangning                        # nära första nedsläpp: stängningsodds och CLV (2 anrop)
```

Så går det till: Pinnacles odds utan marginal används som marknadens rättvisa pris. Ett utfall blir ett fynd om bästa odds hos de svenska bolagen (Unibet, ATG, Betsson, BetMGM, Nya Expekt, LeoVegas och Svenska Spel) ger minst +3 % mot det, om det klarar korrigeringen för multipla tester och om vår egen modell inte säger emot (för vinnare och 1X2). Utfall som klarar allt utom korrigeringen visas som möjliga fynd och mäts för sig, men blir inte spel. Av fynden bildas högst 3 spel: singel med odds 1,20–2,00 eller dubbel med odds 2,00–2,75. En dubbel består av två fynd, eller av ett fynd och en klar favorit (odds 1,20–1,45) nära rättvist pris i en annan match; favoriten tillför inget värde, och dubbelns sammanlagda värde ska ändå vara minst +3 %. Varje ben ska dessutom ha minst 60 % sannolikhet att gå in (speltips = värde och hög chans, avsnitt 38). Många dagar blir det 0 spel, och det är avsiktligt. Spelen läggs med papperspengar i övningsspelboken och avgörs automatiskt. Dashboarden (`rapporter/dashboard.html`) visar dagens spel, resultat och CLV mot Pinnacles stängning. Reglerna är förregistrerade i `docs/utveckling-plan.md`, avsnitt 11, 14–15 och 25.

Kostnad: 1 anrop per hämtning av gratisnivåns 500 per månad; budgetvakten (`felodds/budget.py`) fördelar dem över månaden. Hämtningen stoppas om färre än 10 anrop återstår. Bet365 och spelarmarknader från Unibet och ATG finns inte i tjänsten.

## Dashboarden
Starta den som en webbsida med `python3 scripts/webb.py` och gå till **http://localhost:8765** (bokmärk adressen). Sidan byggs om från dina data varje gång du laddar den. Med `--lan` når du den från mobilen på samma wifi. Du kan också dubbelklicka på `rapporter/dashboard.html`, eller köra `python3 scripts/dagens.py --visa`. Den fungerar utan nät och följer datorns ljusa eller mörka läge. Innehåll:
- **Dagens spel:** högst 3 spel med varje ben, bolag, odds, Pinnacles rättvisa pris och väntevärde.
- **Dagens matcher:** diagram över vår modell mot marknaden och dagens högsta väntevärden. Klicka på en match för hela uträkningen: väntade mål, sannolikheter, målvakter, alla bolags odds och varför varje utfall godkändes eller stoppades.
- **Papperskassa:** kassa över tid, resultat per dag, träffprocent, förlustgräns och de senaste spelen.
- **Mätning:** CLV mot Pinnacles stängning, löpande med osäkerhetsband och som fördelning.
- **Datakontroll:** om NHL-resultat, MoneyPuck, odds, stängningsodds och startmålvakter är färska och kompletta.
- **Modellen** och **Hur vi räknar:** kalibrering, jämförelse mot Elo och formlerna i klartext.

**Länk som fungerar överallt:** din privata sida på claude.ai: https://claude.ai/artifact/LMhnRCwao5pTi7GPGeJUkn (bara du kan öppna den, i webbläsaren eller Claude-appen). Lägg till `--publicera` när du kör, t.ex. `python3 scripts/dagens.py --publicera`, så laddas dashboarden upp till grenen `dashboard` i ditt privata repo. Därifrån uppdateras sidan, antingen av en schemalagd uppgift eller när du ber Claude "uppdatera dashboard-länken". Sidan innehåller dina övningsspel men aldrig nycklar.

Alla diagram visar värden när du håller musen över dem och kan visas som tabell. Startkassan sätts med `python3 scripts/spelbok.py granser --startkassa 10000`.

## Webbplats med lösenord (GitHub Actions + Render, gratis)
GitHub Actions kör 14 gånger per dygn à 1 anrop: **07:30** analys (dagens spel), **18:00** uppdatering (ny analys efter uppställningarna; ersätter dagens spel) och 12 skanningar som loggar värdet under dygnet och uppdaterar CLV. Budgetvakten ser till att 500 anrop räcker månaden ut. Tiderna gäller svensk vintertid. Render visar dashboarden bakom ett lösenord.

1. **Nyckeln som hemlighet i GitHub:** repot → Settings → Secrets and variables → Actions → New repository secret. Namn `ODDS_API_KEY`, värde = din nyckel.
2. **Koden på `main`:** GitHub kör schemalagda körningar bara från huvudgrenen.
3. **Privat repo:** Settings → General → längst ner "Danger Zone" → Change visibility → Make private. GitHubs gratisminuter för privata repon räcker (cirka 650 av 2 000 per månad).
4. **Render (Web Service):** New → Web Service → välj repot → Branch: `dashboard` → Language: Python 3 → Build Command: `echo klart` → Start Command: `python3 server.py` → Instance Type: Free.
   Under Environment, lägg till `LOSENORD` (ditt lösenord) och `SESSION_SECRET` (tryck "Generate"). Health Check Path: `/healthz`. Render startar om automatiskt när dashboarden uppdateras.
5. Gratisnivån somnar efter 15 minuter utan besök. Första sidvisningen tar då 30–60 sekunder.

Utan `LOSENORD` och `SESSION_SECRET` visar servern ingenting. Nycklar finns aldrig på sidan. DailyFaceoff hämtas automatiskt och varsamt vid analys, uppdatering och uppladdning (`felodds/dfo_hamta.py`, plan avsnitt 16).

## Uppställningar från DailyFaceoff (sparade sidor)
I molnet hämtas sidorna automatiskt (`--dfo-auto`). Vid lokal körning går det också att spara dem för hand, nära nedsläpp:
1. Öppna dailyfaceoff.com/starting-goalies och spara sidan (Ctrl+S eller Cmd+S, "Webbsida, endast HTML").
2. För lag vars spelarmarknader du vill granska: öppna lagets "Line Combinations" och spara på samma sätt.
3. Lägg filerna i en mapp och kör matchdagen med `--dailyfaceoff mappen/*.html`.

Startmålvakter med status Confirmed eller Likely används, och deras räddningsprocent räknas ur NHL:s målvaktsdata (`--malvakter` behövs inte, men överstyr om den anges). Spelare som är skadade eller saknas i uppställningen granskas inte, och kedja och PP-enhet visas som skäl. Målvaktsjusteringen och rollerna är inte testade bakåt och påverkar inte väntad istid.

## Data och villkor
- NHL:s öppna API: används med låg frekvens för privat bruk.
- DailyFaceoff.com: läses bara från sidor du själv sparat (användarvillkoren har inte gått att hitta).
- Flashscore: används inte som datakälla; villkoren förbjuder skrapning och utdrag ur deras databas.
- MoneyPuck.com: fritt för icke-kommersiellt bruk, MoneyPuck ska krediteras. Bara filerna på moneypuck.com/data.htm hämtas (all_teams.csv samt målvakter/utespelare per match 2024–2026).
- Odds: bara filer du själv laddat ner. Undantag sedan 2026-12-27: Unibets matchfiler hämtas automatiskt kl. 10, 12 och 19, efter att användaren uppgett att Unibet tillåter det. Verktyget loggar aldrig in och automatiserar inget mot spelkonton.
- API-nycklar läses från miljövariabler och skrivs aldrig i kod, loggar eller dokument. Inga affiliatelänkar.

## Fotboll: hörnor, kort och skott från Unibet-filer

På fotbollssidan finns länkar till Unibets översikter för Championship, Ligue 1, La Liga, Premier League, Serie A och Bundesliga (de tre sista bara för uppladdade filer; valideringen körs med `--extra`). Du sparar översikterna, väljer filerna på sidan, sparar de matchfiler du vill ha och laddar upp dem i `inkorg/`. Systemet hämtar aldrig något från Unibet. Marknaderna jämförs med modellerna i `felodds/antalsmodell.py` (validering: `python3 scripts/fotboll_antal.py`, resultat i `data/fotboll_antal.json` och version 13 i `docs/backtest-resultat.md`). Godkända linjer är prövade mot en enkel basnivå, inte mot spelbolaget; mål föll i provet mot riktiga odds och bevakas bara. Spel med värde läggs med 100 kr papperspengar i `data/spelbok_fotboll.json` och rättas mot football-data.co.uk.
