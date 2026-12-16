# Överlämning till ett nytt Claude-konto (2026-12-16)

Theodore flyttar arbetet med Betsystem/felodds till ett annat Claude-konto. Det här dokumentet samlar det som den första sessionen (2026-11-27 – 2026-12-16, cirka 430 meddelanden) visste men som inte redan stod i repot, så att nästa Claude får samma bild från start.

**Läs i den här ordningen:**
1. `CLAUDE.md`: läget, alla beslut och reglerna. Den laddas automatiskt i Claude Code.
2. Det här dokumentet: arbetssätt, verktyg, användarens stil och vad som väntar.
3. `docs/utveckling-plan.md`: alla förregistreringar (avsnitt 1–60).
4. `docs/backtest-resultat.md`: alla prov (version 1–20).
5. `docs/for-testperioden.md`: granskningen inför provet och återställning av data.
6. `docs/live.md`: Render-regeln och Cloudflare-tjänsten.
7. `docs/anvandarens-meddelanden.md`: alla användarens meddelanden i tidsordning. Det är bakgrund, inte en att göra-lista; nästan allt i den är redan byggt.

---

## 1. För Theodore: så flyttar du

Inget i systemet är bundet till det gamla Claude-kontot. Koden, datan, sidan, nycklarna och körningarna ligger hos GitHub, Render, Cloudflare, ntfy och The Odds API och fortsätter som vanligt. Det som behövs:

1. **Koppla GitHub till det nya kontot.** På claude.ai: Inställningar → Connectors → GitHub, och installera Claude-appen på repot `bultenjao/Betsystem`. Den gamla adressen `cnagencyinfo-hue/Betsystem` skickas vidare dit.
2. **Starta en Claude Code-session med repot** (claude.ai/code, välj `bultenjao/Betsystem`).
3. **Valfritt:** lägg in `ODDS_API_KEY` som miljövariabel i den nya molnmiljön. Det behövs bara om Claude ska köra analyser lokalt. Molnkörningarna läser nyckeln från GitHubs hemligheter.
4. **Klistra in det här som första meddelande:**

   > Läs CLAUDE.md och docs/overlamning.md. Det här är samma projekt som jag byggt med Claude på ett annat konto sedan 27 november. Fortsätt i samma stil och med samma arbetssätt (avsnitt 3 i överlämningen). Bekräfta kort att du förstått läget, vad som händer 19 december och vad du får göra själv.

**Följer inte med** (finns bara i det gamla kontot):
- Konversationen själv. Användarens sida av den finns i `docs/anvandarens-meddelanden.md`.
- Artefakten "Daglig rutin provperioden". Den gick inte att läsa vid exporten; rutinen står i avsnitt 5 nedan.
- Schemalagda påminnelser i det gamla kontot. Den enda som fanns (31 december, "Utvärdera 3-veckorstestet") gäller ett annat projekt, market-analys, inte Betsystem.

---

## 2. Karta över systemet

| Del | Var | Anmärkning |
|---|---|---|
| Kod | GitHub `bultenjao/Betsystem`, gren `main` | Privat repo. Claude får själv lägga testat arbete på `main` (se 3.2). |
| Läge och databaser | gren `data` (utan historik) | `felodds.db`, `fotboll.db`, spelböckerna `spelbok*.json` m.m. |
| Säkerhetskopior | grenar `backup/ÅÅÅÅ-MM-DD` | 10 dygn bakåt. Återställning: `docs/for-testperioden.md`. |
| Sidan | gren `dashboard` → Render Static Site | Öppen utan lösenord (användarens beslut). `felodds/server.py` används bara vid Web Service. |
| Livedata NHL | Render-omskrivning `/nhl/*` → `api-web.nhle.com/v1/*` | Inlagd och fungerar. |
| Livedata fotboll, DailyFaceoff | Cloudflare Worker `betsystem-live` (`live/worker.js`) | Användaren driftsätter själv. Repovariabeln `LIVE_URL`. |
| Körningar | `.github/workflows/dagens.yml`, `rattning.yml`, `startelva.yml` | Scheman står i filerna. GitHub startar ofta 1–2 timmar sent. |
| Notiser | ntfy.sh (`NTFY_TOPIC`, `NTFY_TOKEN`) | Fungerar. |

**Hemligheter i GitHub** (bara namnen; värdena ska aldrig synas): `ODDS_API_KEY`, `APIFOOTBALL_KEY`, `API_FOOTBALL_KEY` (API-Football, gratisnivån räcker inte), `NTFY_TOPIC`, `NTFY_TOKEN`.

**Repovariabler:** `LIVE_URL`, `DASHBOARD_URL` och `APIFOOTBALL_LIGOR`. Den sista är tom eller `E1`: bara Championship sedan apifootballs prov tog slut 14 december. Värdet `alla` slår på alla ligor igen efter köp.

**Claude når inte:** Actions-loggarna, Render, Cloudflare och GitHubs fakturering. Användaren skickar skärmbilder när de behövs. Hur körningarna gått syns i stället på grenen `data`: tabellen `hamtningar` i `felodds.db`, `inkorg_status.json`, `fotboll_dag_status.json`, `notistest.json` och commit-tiderna.

**Starta en körning:** ändra första ordet i `kor/lage.txt` till ett läge (`inkorg` bygger bara om sidan utan anrop) och pusha till `main`. Varje körning kostar GitHub-minuter, så starta bara när det behövs och inte när en schemalagd körning ändå kommer snart.

---

## 3. Arbetssätt som fungerat

### 3.1 Språk och ton
- **Allt på svenska.** Det gäller chatten, commits, kod, dokument och sidan.
- **Klockslag alltid i svensk tid**, aldrig UTC, både på sidan och i chatten.
- **Korta, raka svar.**
  - Börja med svaret och visa sedan det som är gjort.
  - Inga långa förklaringar på sidan: användaren vill ha en enkel, visuell design utan förklarande text.
- **Ärlighet före lovande siffror.**
  - Säg när något inte håller eller inte är bevisat, till exempel "prövat mot basnivån, inte mot spelbolaget".
  - Inga ord som "säkert" eller "säkrast".
  - När användaren vill ha något som bryter mot villkor (Flashscore, Unibet-skrapning), säg nej och föreslå det som går.
- **Frågor med alternativ.** Användaren svarar gärna på 2–4 flervalsfrågor (AskUserQuestion) med ett rekommenderat alternativ. Mindre val tar Claude själv och nämner i svaret.

### 3.2 Leveransflödet (användarens tillstånd sedan 2026-11-28)
1. Arbeta på sessionens `claude/...`-gren.
2. Slå ihop `main`: `git fetch -q origin main && git merge -q --no-edit origin/main`.
3. Kör testerna: `env -u ODDS_API_KEY -u NTFY_TOPIC -u LIVE_URL ./run_tests.sh`.
   - Det tar cirka 2 minuter och ska sluta med "CI grönt".
   - Senaste: 484 godkända, 1 överhoppad.
4. Committa. Gör små commits med svenska meddelanden.
5. Pusha grenen och snabbspola sedan `main` med `git push origin HEAD:main`. Aldrig med tvång.
6. Bygg om sidan vid behov via `kor/lage.txt` (`inkorg <tid>`).
7. Lägg alltid till en punkt i `CLAUDE.md` under "Läge", sist före "## Nästa steg".
   - Ange datum, vad som ändrats, om det är "bara visning" eller en regeländring, och testfilen.
   - CLAUDE.md är projektets minne och den viktigaste filen att hålla aktuell.

### 3.3 Regler för ändringar
- **Provperioden och kontrollpunkten 19 december.**
  - Fram till kontrollpunkten rättas bara fel och görs visningsändringar.
  - Regler och urval ändras inte. Det gäller trösklar, BH, 60 % och oddsintervall.
- **Förregistrering.**
  - Varje ny modell eller faktor förregistreras i `docs/utveckling-plan.md` innan den provas, med nästa avsnittsnummer (61) och variantnummer (128).
  - Den provas på data utanför träningen. Testdelen används aldrig för justeringar.
  - Resultatet loggas i `docs/backtest-resultat.md` (version 21) och `data/varianter.json`, och BH tillämpas.
- **Efter kontrollpunkten:** ändringar märks med modellversion, så att före och efter redovisas för sig.

### 3.4 Fallgropar i koden
- **JS-strängar i `felodds/dashboard.py`.**
  - `KASSA_JS`, `ULADDA_JS`, `ULADDA_FOTBOLL_JS` och `CSS` är vanliga Python-strängar, inte raw. Undvik bakvänt snedstreck i dem.
  - `LAG_JS` i `felodds/lagsidor_webb.py` är raw.
- **Mobil-CSS** ligger i block sist i `CSS` (`@media (max-width:640px)`), med senaste blocket "Mobil v3" allra sist. Nya justeringar läggs sist så att de vinner.
- **NHL:s API.**
  - `/now`- och `/current`-adresser skickas vidare och fungerar inte genom Render-regeln. Använd datum eller säsong, t.ex. `/roster/EDM/20262027`.
  - Tabellen kräver en User-Agent.
- **NHL:s speldag** byter kl. 10 UTC. Nattens matcher hör till kvällen före.
- **Starttider.** The Odds API listar NHL-matcher cirka 10 minuter efter NHL:s schema. `felodds/nhl_tider.py` ersätter tiden med den officiella.
- **apifootball.**
  - Nyckeln ligger i adressen och får aldrig skrivas ut, loggas eller sparas.
  - Statistiken kommer i två block. Använd sista raden (fel bollinnehav i det första).
- **Rättning sker i flera steg.**
  - Fotboll: snabbrättning via apifootball (bara Championship nu), därefter football-data som facit efter 1–3 dygn.
  - Hockeyns lagspel: `nhl_snabb` 3 timmar efter nedsläpp.
  - Spelarspel: när NHL satt matchen som officiell, med nattbevakning, och annars vid morgonanalysen mot MoneyPuck.

### 3.5 Verktyg för att granska sidan (`verktyg/skarmbild/`)
- **Bygg sidan lokalt mot riktig data:**
  ```bash
  git worktree add --detach /tmp/dat origin/data
  python3 -c "from felodds import dashboard; open('/tmp/sida/index.html','w').write(dashboard.build('.', user_dir='/tmp/dat'))"
  ```
  Det tar cirka 35 sekunder. Kopiera även `spelare.json` om fliken Spelare ska granskas. Ta bort worktreen efteråt.
- **`skarmbild.js`** tar en helsidesbild i iPhone 15-storlek. Chromium och Playwright finns förinstallerade i molnmiljön.
  ```bash
  NODE_PATH=$(npm root -g) node verktyg/skarmbild/skarmbild.js <mapp> <ut.png> <hockey|fotboll> <flik> '<js>' [extra.css]
  ```
  - Flikarna heter `idag`, `matcher`, `lag`, `historik` och `system` (Statistik).
  - Miljövariabeln `PORT` byter port. `KLOCKA=2026-12-16T03:00:00Z` ställer sidans klocka, vilket behövs för att se livekort och Matchstatistik för spelade matcher.
  - `/nhl/*` skickas vidare till NHL:s API, som Render-regeln gör.
- **`sel.js`** skriver ut layoutträdet under en CSS-väljare. **`matt.js`** mäter kortens storlek och luft.
- **Arbetsgång:** pröva ändrad CSS med den sjätte parametern innan den läggs in i `dashboard.py`. Granska både dator och mobil när något ändras.

---

## 4. Theodore: mål, smak och hur han jobbar

**Mål**
- Spelvärda singlar på odds 1,20–2,00 och dubblar 2,00–2,75, med kvalitet och få spel: 0–3 i veckan är bra.
- Riktiga insatser 100–1 000 kr om provet håller.
- Marknader: i princip hela marknaden, särskilt skott på mål i NHL och hörnor, kort och skott i fotboll.

**Konton:** Unibet, ATG, Svenska Spel och LeoVegas.

**Tider:** sön–tors 10:00–22:30, fre–lör 10:00–24:00. Han tittar ofta sent på natten på NHL.

**Smak på sidan**
- Vill att den ska vara "bättre än Flashscore", live och levande, men lugn: ingen "AI slop".
  - Inga emojier i texten, utom sportväljaren 🏒 ⚽ 📊.
  - Inga toningar eller pulserande glöd, inga versaler med spärrning, ingen förklarande text.
- Trafikljus betyder bara status: grönt, gult och rött används för bedömning, utfall och fynd, allt annat är neutralt.
- Skickar ofta skärmbilder från mobilen (iPhone) med korta kommentarer som "ojämnt och snuskigt" eller "chilla med de tonade färgerna".
- Mobilen är viktig. Stora delar av senaste veckan har gått åt till mobilvyn.

**Hur han jobbar**
- Spelar egna spel och kombinerar ibland själv systemets singlar.
- Vill förstå varför ett tips ges, i formen "oddset säger X, men laget har gjort Y i Z matcher".
- Blir frustrerad när något är segt eller tomt, t.ex. sen rättning eller en tom Matcher-flik. Förklara orsaken kort och rätta.
- Tycker att fotbollssidan blev tråkig när apifootballs prov tog slut 14 december.

**Beslut som inte ska ifrågasättas igen**
- Sidan ska vara öppen utan lösenord och bara visas på Render.
- Min kassa är borttagen, liksom SHL och Liiga.
- Flashscore används inte. Ingen betalnivå hos The Odds API innan "Höll fynden?" har svar.
- Inga notiser under matcherna och inga mål-notiser.
- Fotbollsfilerna granskas bara på matchdagen.
- NHL:s 1X2-rader visar bara 1 och 2.

---

## 5. Daglig rutin under provperioden (användarens sida)
- **NHL:** ladda upp Unibets matchfiler en gång per dag, helst kl. 19–21. Då finns skott på mål och spelarspel, och kedjorna från morgonträningen är kända. Filer sparade strax efter midnatt saknar skott och räknas inte som inne.
- **Fotboll:** ladda upp matchfilerna på matchdagen. En timme före avspark ger bevakningen av startelvan bäst chans (just nu bara Championship).
- **Sidan:** titta på Dagens spel, Pågår och Avgjort.
- **En gång i veckan:** titta på GitHubs förbrukning (Settings → Billing). Gränsen är 2 000 minuter i månaden; den täta skanningen 28–31 december drar mest.

---

## 6. Vad som väntar

### 6.1 Kontrollpunkten 19 december ("kolla datan")
När användaren skriver "kolla datan" efter provperiodens slut (19 december kl. 24:00), läs grenen `data` och redovisa följande med 95 % intervall där det går:

**Böckerna**
- Systemets spel (Dagens spel): kronor, avkastning och CLV, totalt och per nivå.
- Fyndboken (`pappersfynd`) och filboken (`spelbok_mojliga.json`): fynd och möjliga fynd för sig.
- Fotbollsboken (`spelbok_fotboll.json`), per statistik med `fotbollsfiler.sammanfatta`.
- Speltips för sig i alla böcker, liksom kombos.
- Dubblar med fyllnadsben för sig.

**Träff och slutpris**
- "Träffar modellen?": antal som gick in mot modellens väntade antal, per chansintervall och per marknad.
- Över mot under för sig. Kortspelen för sig, med domaren som misstänkt orsak.
- Singlar med stort gap (minst 15 procentenheter) mot övriga.
- "Höll fynden?": CLV från första fyndet till slutpriset, per liga, bolag och tid på dygnet.
- "Stoppade av modellen: hade de hållit?"
- Fynd som bara syntes i de täta skanningarna.
- "Linjen efter tipset": åt vårt håll, mot oss eller oförändrad.

**Förbehåll att säga i redovisningen**
- Linjer i samma match vinner och förlorar ihop, så antalet oberoende utfall är mycket lägre än antalet spel. De tolv spelen den 30 november var i praktiken 3–4 utfall.
- Championship saknas i fotbollsboken före 8 december på grund av cupfilterfelet.
- Antalet omrättade och ogiltiga spel ska redovisas.
- Före och efter matchbilden (`per_modell`) redovisas för sig.
- En första dom över avkastningen kräver cirka 300 avgjorda tips, en säker dom cirka 1 000. Mätningen mot slutpriset ger svar tidigare.

**Därefter**
- Förregistrera förbättringarna. Tidigare nämnda: domaren som faktor i kortmodellen, och live-vinstchans D/F i NHL igen när 2026/27 har fler matcher.
- Pappersböckerna och insamlingen fortsätter efter kontrollpunkten.

### 6.2 Beslut som användaren ska ta vid kontrollpunkten
- **Fotbollens datakälla.**
  - apifootball European kostar 21 dollar i månaden och ger tillbaka startelvor, live, matchstatistik och snabbrättning för alla sex ligorna.
  - football-data.org kostar 12–29 euro i månaden för livescore, mål och startelvor.
- **Automatiska matchodds** för Premier League, Serie A och Bundesliga.
- **Betalnivå hos The Odds API**, beroende på svaret från "Höll fynden?".
- **Turordning för det som är större:** först fler fotbollsligor och NHL:s spelarspel mot Pinnacle, sedan nya sporter. Därefter marknadsutvidgning grupp för grupp (hockeyns perioder, fotbollens halvlekar, fouls, räddningar, dubbelchans, handikapp), varje grupp förregistrerad.

### 6.3 Pågående: mobilvyn
- Mobil v3 är klar (16 december): hockeyns Matcher först, sedan Historik, Pågår/Avgjort, Lag och Statistik.
- Sista frågan till användaren gällde vad som tas härnäst. Förslagen var:
  - **Matchkortens staplar:** raderna modell mot marknad på hockeyns matchkort.
  - **Dagens spel tätare.**
- Kända rester:
  - Fotbollens tidslinje lämnar cirka 48 px tomt till höger på mobilen.
  - I Matchstatistik hamnar "Momentum & Live bet" på en andra rad.
  - Fotbollens Matcher-flik på mobilen är inte granskad med riktiga matcher; nästa matchdag var fredag 18 december.

---

## 7. Siffror att ha i huvudet
- **NHL-modellen v2:** log loss 0,6830 mot basnivån 0,6924 på 1 711 testmatcher. Den slår inte Elo signifikant, och ingen kant mot marknaden är visad.
- **Fotbollsmodellen:** log loss 1,0143 mot basnivån 1,0719. Marknaden ligger på 0,9996, och modellen används bara som kontroll.
- **Prövade varianter:** 127 till och med 7 december. Nästa nummer är 128.
- **Testsviten:** 68 testfiler, cirka 484 tester.
- **GitHub-minuter:** November använde 208 av 2 000. December uppskattas till 1 100–1 800.
