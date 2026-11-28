# felodds – instruktioner för Claude Code

Privat analysverktyg för att hitta felprissatta odds (felodds) i ishockey, främst NHL, senare SHL. Ägare: Theodore. Allt skrivs på svenska.

## Läs först
- `docs/utveckling-plan.md` – plan, beslut och i förväg skrivna flaggningsnivåer.
- `docs/backtest-resultat.md` – backtest och verifiering, inklusive tillägget om totalmål och marknadsgrinden.
- `README.md` – körning och skyddsräcken.

## Läge (2026-11-28)
- Backtest på 1 711 NHL-matcher utanför träningsdata: den kalibrerade ensemblen slår en konstant basnivå (log loss 0,6830 mot 0,6924) men inte Elo signifikant. Någon kant mot marknaden är inte visad. Det kräver historiska odds eller CLV framåt.
- Marknaderna `ml`, `reg_1x2` och `dnb_reg` (`VALIDATED`) och nio spelarlinjer (`VALIDATED_PLAYER`: skott 1,5/2,5/3,5, poäng 1+/2+/3+, assist 1+/2+, mål 1+) får flaggas, allt i `felodds/flagging.py`. Spelarlinjerna är validerade mot en enkel basnivå, inte mot spelbolaget. Modellen för totalmål saknar träffsäkerhet och ligger för lågt (54,4 % mot 57,9 % över 5,5).
- Kvällens körning gav 0 felodds av 747 marknader. "Inget hittat idag" är ett giltigt svar.
- Steg 1 och 2 klara. Data hämtas med `python3 scripts/hamta_nhl.py` (NHL, målvaktsstarter, MoneyPuck) till `data/raw/`. Ablation av alla faktorer (`scripts/ablation_nhl.py`, se `docs/backtest-resultat.md`, version 3): **ingen ny faktor klarade kriteriet** och PP/BP gjorde modellen sämre. Modellen är oförändrad v2.
- Steg 3 klart: spelarmodellen är kalibrerad mot MoneyPucks matchloggar (`scripts/spelare_nhl.py`, version 4 i `docs/backtest-resultat.md`) och inkopplad i `scripts/matchdag.py`. Torrkörning på kvällens oddsfil: 0 felodds. Antal provade varianter: 22 (nr 19 = härledd 1X2, nr 20 = Dagens spel v2, nr 21 = direkt 1X2 från Pinnacle, nr 22 = rollregeln för spelarspel, avsnitt 14–18).
- Användaren har beslutat att behålla v2:s egna faktorer (vila, resor, målform), trots att de inte klarade ablationen en och en.
- Kombos kräver nu Benjamini–Hochberg (FDR 0,20) över alla kombinationer regeln kan bilda (användarens beslut). Kvällens oddsfil: 759 miljoner möjliga, 256 klarade EV-kraven, 0 efter BH.
- Steg 4 klart: övningsspelbok (`scripts/spelbok.py`) med automatiskt avgörande, förlustgräns räknad på värsta utfallet, ROI och CLV; dashboard (`rapporter/dashboard.html`) med framåttest, senaste matchdag, resultatkurva och modellstatus. `matchdag.py --ovningsinsats X` lägger dagens felodds i spelboken.
- Källor (användarens önskemål 2026-11-27): odds från Unibet och ATG, bara manuellt nedladdade filer (ATG-formatet är inte kontrollerat än). DailyFaceoff hämtas sedan 2026-11-28 automatiskt och varsamt vid analys och uppdatering (`--dfo-auto`, `felodds/dfo_hamta.py`; användarens beslut, robots.txt tillåter sidorna, villkoren har inte gått att hitta, plan avsnitt 16). Sparade sidor fungerar fortfarande (`--dailyfaceoff`). Unibet/ATG hämtas aldrig automatiskt. Engångstestet `moln.py spelartest` (3 anrop) visar om The Odds API har spelarspel hos våra bolag. Flashscore används inte: villkoren förbjuder skrapning. NHL.com via det öppna API:et.
- Dagens spel (`scripts/dagens.py`, `felodds/dagens.py`, förregistrerat i avsnitt 11): odds från The Odds API (nyckel i användarens `.env`, aldrig i chatten), Pinnacle utan marginal som rättvist pris, ben kräver +3 % hos Unibet SE/ATG SE, BH och att vår modell inte säger emot. Högst 3 spel per dag (0 är giltigt), 100 kr papperspengar, CLV mot Pinnacles stängning (`--stangning`). Data i SQLite `data/felodds.db` (gitignorerad). Unibet/ATG ger bara 1X2 i ordinarie tid (i API:t under nyckeln `h2h`, med "Draw"); den jämförs med 1X2 härledd ur Pinnacles vinnarmarknad (avsnitt 14), aldrig direkt med Pinnacles `h2h`. Första skarpa körningen jämförde fel marknader och gav två falska spel.
- Dashboard-länk (privat artefakt, slug 9cc1a4b5-57ac-465b-b0b5-66995fec080f, https://claude.ai/artifact/LMhnRCwao5pTi7GPGeJUkn). Användarens dator laddar upp med `--publicera` till grenen `dashboard` (`felodds/publicera.py`). "Uppdatera dashboard-länken" = `git fetch origin dashboard`, skriv `git show FETCH_HEAD:dashboard.html` till fil, lägg `<meta name="felodds-commit" content="SHA">` efter `<!DOCTYPE html>` och publicera med publish_files till sluggen (label = kort SHA). Ingen schemalagd uppgift finns: skapandet nekades av behörighetskontrollen. Användaren kan skapa den i claude.ai.
- Webbsidan (2026-11-28): "Betsystem dashboard", mörkt tema, Render Web Service som kör `felodds/server.py` (följer med till grenen `dashboard`) med lösenord (`LOSENORD`, `SESSION_SECRET` i Render). Användarens kassa visar plus/minus från 0 med 100 kr per spel (localStorage `betsystem-kassa-v2`). Användaren vill ha enkel, visuell design utan förklarande text och källhänvisningar (MoneyPuck-krediteringen och 18+/Spelpaus/Stödlinjen ligger kvar i sidfoten).
- Molnkörning: `.github/workflows/dagens.yml` kör `scripts/moln.py analys|uppdatering|skanning`, 11 gånger per dag à 1 anrop (analys 06:30 UTC, uppdatering 17:00 UTC som ersätter dagens spel, 9 skanningar som loggar jämförelser och uppdaterar CLV) plus Pinnacles direkta 1X2 per match när ett 1X2-ben ser lovande ut eller närmar sig nedsläpp (avsnitt 17; spelartestet visade att inget av våra bolag har spelarspel i The Odds API). Budgetvakten `felodds/budget.py` ser till att 500 anrop räcker månaden ut. Referenser: Pinnacle plus börserna Betfair och Matchbook (medelvärde, avsnitt 15). Spel: singel 1,75–2,50 eller dubbel 2,25–3,00. Läget sparas på grenen `data` och dashboarden på grenen `dashboard`, båda utan historik.
- Matchrapport (`felodds/matchrapport.py`, `felodds/dashboard_matcher.py`): lagstatistik säsong/senaste 10 (NHL:s lagrapporter per match), form, vila, målvakter och byten, spelare, skador/kedjor (DailyFaceoff). Bara information; påverkar inte sannolikheterna.
- Inkorgen (2026-11-28, plan avsnitt 18): användaren sparar själv Unibets filer (översikt + en fil per match) och laddar upp dem i `inkorg/` på `main`. Uppladdningen startar `scripts/moln.py inkorg` (`scripts/inkorg.py` → `matchdag.py --rollregel --farska-malvakter --ovningsinsats 100`), som analyserar hela marknaden, visar resultatet under "Hela marknaden från Unibet" på dashboarden och tömmer inkorgen. Rollregeln: över-spel bara för spelare i PP/kedja 1–2/backpar 1 enligt DailyFaceoff, under-spel bara för övriga, okänd roll granskas inte. Översiktslänken (Kambi listView) är inte provad mot riktig fil än.
- Oberoende kodgranskning 2026-11-28 hittade 9 fel som är rättade (bl.a. dubblerade CLV-rader och att en ny analys raderade spel innan oddsen hämtats). En match används i högst ett spel per dag; spel vars match startat ersätts aldrig. Kör gärna en ny oberoende granskning efter större ändringar.
- Sidan visas just nu som Render Static Site (användarens val): inget lösenord, men repot är privat. `felodds/server.py` används först om användaren byter till Web Service.
- Att bevaka: spelarmodellen överskattar systematiskt med upp till 0,9 pe. Osäkerheten per spelarspel (`se` i live.py) är en tumregel.

## Nästa steg (beslutade av användaren)
1. (Klart) Hämta data direkt: kör `python scripts/hamta_nhl.py`. Ladda ner MoneyPucks filer, som är fria för icke-kommersiellt bruk med källangivelse: all_teams.csv samt filerna för målvakter och utespelare 2024–2026. Lägg dem i `data/raw/`.
2. (Klart, inga nya faktorer klarade ablationen) Lägg in alla faktorer: skott och PP/BP per match, xG, målvakter samt skador viktade efter spelarvärde. Varje faktor behålls bara om ablation ger en nedre CI-gräns > 0 (`felodds/backtest.py::ablation`). Logga varje variant i `data/varianter.json`.
3. (Klart, alla 9 linjer godkända mot basnivån) Kalibrera spelarmarknaderna (skott, poäng) mot riktiga matchloggar innan de får flaggas.
4. (Klart) Bygg ut dashboarden och spelboken (övningsläge).
5. Oddsen kommer som Kambi-JSON som användaren laddar ner manuellt. Kör `python scripts/matchdag.py <filer> --malvakter m.json`. Varje fil sparas som snapshot för CLV.
6. Senare: rätta totalmålsmodellen och lägg till SHL.

## Regler som inte får brytas
- Korrekthet och ärlighet går före lovande siffror. Inga garantier och inget språk om "säkra spel" eller "säkrast".
- Skrapa aldrig spelbolagens sidor, logga aldrig in och automatisera aldrig något mot spelkonton. Verktyget lägger aldrig spel.
- Hypotetiska insatser bara i spelboken. Fraktionell Kelly endast i simulering och med varning. 18+, Spelpaus.se och Stödlinjen 020-81 91 00.
- API-nycklar i miljövariabler (`.env`, gitignorerad), aldrig i kod, loggar eller dokument.
- Ingen läckage: features beräknas bara från tidigare matcher, och walk-forward-testet tar bort utfallskolumner.
- Små commits. Kör `./run_tests.sh` (pytest plus nyckelskanning) innan varje commit. CI ska vara grönt.
- Räkna testade varianter och korrigera för multipla tester (Benjamini–Hochberg, FDR 0,20).
