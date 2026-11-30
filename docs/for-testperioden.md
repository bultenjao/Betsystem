# Inför provperioden: dubbelkontroll, fynd och go/no-go

Skriven 2026-11-30 (natten före start). Provperioden: **2026-11-30 kl. 12:00 till 2026-12-19 kl. 24:00 svensk tid**, bara papperspengar. Systemet lägger aldrig spel och har ingen koppling till spelkonton.

## Sammanfattning och go/no-go

**GO för en provperiod med papperspengar.** De två frågor som stod öppna är avgjorda av ägaren 2026-11-30:

1. **Anropsbudgeten (B1):** SHL och Liiga är borttagna och budgeten är omlagd (plan avsnitt 42). En simulering av december genom vakterna visar att kvoten räcker: analys och uppdatering alla dagar, åtta NHL-skanningar per dag hela provperioden och fotboll alla dagar. Jämförelsen mot Pinnacle vid uppladdning får bara plats enstaka dagar.
2. **Sidan (S1):** ägaren har valt att låta den vara öppen utan lösenord.

Fyra oberoende granskningar är gjorda: kvällens nya kod, säkerhet, robusthet och datakällor, modellernas riktighet. De hittade inga läckta hemligheter, ingen HTML-injektion, inget dataläckage i någon modell och ingen kod som kan lägga spel. Nyckelresultaten gick att återskapa från grunden. De hittade 4 blockerande fel (3 i driften, 1 i spelarspelen) och 8 fel i kvällens kod; alla utom budgeten är rättade och har tester.

Det viktigaste förbehållet gäller inte koden utan modellerna: **inget i systemet har visat att det slår spelbolaget.** Modellerna är prövade mot enkla basnivåer. Det enda provet mot riktiga odds (mål i fotboll) föll, och på hörnor ligger modellen inom en procentenhet från Unibets pris. Provperioden är mätningen, inte ett kvitto.

## Checklista

| Område | Punkt | Status |
|---|---|---|
| Modell | Dataläckage i fotbollens antalsmodeller (walk-forward, basnivå, "senaste 10") | Kontrollerat med störningstest på riktig historik: inget läckage |
| Modell | Godkända linjer stämmer mot omräkning (43 av 57 och 52 av 62) | Kontrollerat |
| Modell | Sida, linje och över/under i fotbollsläsaren och i hockeyns träffstatistik | Kontrollerat mot riktig fil; ett fel i derbyn rättat (K1) |
| Modell | Dataläckage i NHL-modellen, spelarmodellen, skottmodellen och 1X2-modellen | Kontrollerat med störningstest: ändrade utfall ger 0,0 ändring i tidigare prognoser |
| Modell | Marginalborttagning (9 000 slumpade böcker), härledd 1X2, jämförelsen mot Pinnacle | Kontrollerat; härledningen ligger högst 0,7 pe från Pinnacles direkta pris |
| Modell | Rättning: förlängning, straffar, ordinarie tid, pengarna tillbaka | Kontrollerat i konstruerade fall |
| Modell | Spelarnamn matchas mot rätt spelare | Ett fel rättat (B4) |
| Modell | Nyckelresultaten återskapade från grunden | Sex skript omkörda: skott 20 av 22, fotbollens antal 43 av 57 och 52 av 62, 1X2-modellen 6 264 matcher, spelare 9 av 9, NHL 1 711 matcher. Avvikelse bara i två gamla resultatfiler (M2) |
| Data | Hårt stopp för anropskvoten | Finns (stopp under 6 kvar); kvoten kan inte övertrasseras |
| Data | Budgeten räcker hela månaden | Ja efter omläggningen (simulerad december, test finns) |
| Data | Gamla odds, saknade bolag, orimliga värden | Orimliga odds och trasiga erbjudanden hoppas över (rättat); tidsgräns ger kontrollerat fel (rättat) |
| Data | Avbrott hos NHL eller MoneyPuck | Stoppar inte längre oddsloggningen (B2, rättat) |
| Data | Inget automatiskt mot spelbolag | Bekräftat: bara länkar som ägaren själv öppnar |
| Säkerhet | Hemligheter i kod, historik, grenar, loggar | Alla 915 filversioner på alla grenar genomsökta: inga fynd |
| Säkerhet | Nyckelskanning i testkörningen | Utökad (tilldelning, adress, JSON, .env, fler filtyper) |
| Säkerhet | Beroenden | Låsta versioner; pip-audit utan kända sårbarheter |
| Säkerhet | Uppladdade filer | Storleksgräns, inga sökvägar ur filen, trasiga filer stoppar inte körningen |
| Säkerhet | HTML-injektion från filer och API-svar | Prövat med 255 nyttolaster: allt escapat |
| Säkerhet | Åtkomst till sidan | Öppen för alla med adressen (S1); ägarens val |
| Säkerhet | Inget kan lägga spel; 18+, Spelpaus och Stödlinjen finns | Bekräftat |
| Säkerhet | Språk om säkra spel | En otillåten formulering borttagen; test bevakar hela koden |
| Robusthet | Dubbelkörning | En körning i taget; dubbel analys kan ske men ger inga dubbla spel |
| Robusthet | Säkerhetskopia och återställning | Daglig kopia `backup/ÅÅÅÅ-MM-DD` (10 dygn); rutin nedan |
| Robusthet | Skadad databas | Kontrolleras före sparning; skadat läge sparas inte |
| Robusthet | Diskutrymme över tre veckor | Loggfilen som växte utan gräns rensas nu (B3) |
| Robusthet | Larm när data slutar uppdateras | Pillret "Uppdaterad" blir gult efter 10 timmar och rött efter ett dygn; ingen notis vid fel (R2) |
| Robusthet | GitHub Actions-minuter | Cirka 600–900 till 19 december mot gränsen 2 000 |

## Fynd

### Blockerande

| Nr | Fynd | Status |
|---|---|---|
| B1 | **Anropsbudgeten räcker inte.** Behovet är cirka 29 anrop per dag (NHL 11, Pinnacles direkta 1X2 cirka 5, fotboll 5, SHL/Liiga 5, uppladdning 3), alltså cirka 900 per månad mot 500. Med en uppladdning per dag stoppar budgetvakten fotboll, SHL och Liiga runt 9 december och tunnar ut NHL-skanningarna. | Löst: SHL och Liiga borttagna, budgeten omlagd och simulerad (plan avsnitt 42) |
| B2 | Ett avbrott hos NHL:s API eller MoneyPuck fick analysen att krascha innan odds hämtats, och varje senare körning kraschade på samma ställe. | Rättat: oddsen loggas ändå och analysen görs vid nästa körning |
| B3 | `data/odds_snapshots.csv` växte utan gräns (5,7 MB på två dagar) mot GitHubs filgräns på 100 MB; därefter hade inget läge kunnat sparas. | Rättat: rader äldre än 10 dagar tas bort |
| B4 | **Fel spelare kunde ge sannolikheterna i spelarspel.** En spelare i hemmalaget fick data från en spelare med liknande namn i bortalaget (Leo Carlsson fick Linus Karlssons: poäng 1+ blev 42,6 % i stället för 63,0 %). Fyra sådana namnpar finns i dagens trupper. | Rättat: båda lagen matchas på en gång och en exakt träff skrivs aldrig över |

### Fel i kvällens kod (alla rättade, med tester)

| Nr | Fynd |
|---|---|
| K1 | I ett Manchesterderby räknades bortalagets marknader som hemmalagets (lagnamnen jämfördes efter att "City" och "United" strukits). Fel sannolikhet, fel text och fel rättning. |
| K2 | När sidan byggdes om kunde nya kombos läggas i boken med gamla odds, och en match kunde hamna i två kombos över flera uppladdningar. Nu läggs inget i boken utan ny uppladdning, bara dagens filer granskas och en match ingår i högst en öppen kombo. |
| K3 | Samma hockeykombo kunde läggas två gånger om benens ordning ändrades. |
| K4 | Matchlänkarna för fotboll försvann inom en minut efter att översikten valts. |
| K5 | Hockeyns filbok rättades bara när en ny NHL-fil laddades upp. Nu rättas den vid varje analys. |
| K6 | En cupmatch mellan två ligalag togs emot som ligamatch och kunde aldrig rättas. Nu avvisas den. |
| K7 | Kortet "Unibet-filerna" räknade spel från före provperioden och blandade kombos med singlar. |
| K8 | Listorna visade spel vars match redan startat. |

### Bör fixas

| Nr | Fynd | Status |
|---|---|---|
| S1 | **Sidan är öppen för alla med adressen** (Render Static Site utan lösenord). Där syns pappersspel, analyser, repots namn och källkoden till lösenordsservern. Inga nycklar eller personuppgifter. | Ägaren har valt att låta den vara öppen |
| S2 | Otillåten formulering ("det säkraste tecknet") på sidan. | Rättat |
| S3 | En trasig NHL-fil stoppade hela dagens analys utan varning. | Rättat |
| S4 | Nyckelskanningen hittade bara en av nio provade läckformer. | Rättat |
| S5 | Olåsta beroenden i jobbet som har hemligheterna. | Rättat |
| S6 | Notisämnet fick vara 6 tecken (ämnen på ntfy.sh är öppna). | Rättat: minst 20 tecken krävs |
| R1 | Ingen säkerhetskopia av grenen `data`, som saknar historik. | Rättat |
| R2 | Ingen notis när körningar misslyckas; `NTFY_TOPIC` är inte inlagd. | Öppen (kräver att ägaren lägger in ämnet) |
| R3 | Inkorgen kunde behandlas två gånger när `main` rörde sig under körningen (kostade 6 anrop 29 november). | Rättat: tömningen görs ovanpå det aktuella `main` |
| R4 | Jämförelsen mot Pinnacle kostar 3 anrop per uppladdning utan tak per dag. | Rättat: högst en per speldag och bara när budgeten ligger före planen |
| R5 | Fotbollsresultaten uppdateras bara när fotbollsodds hämtas. Stoppas fotbollen av budgeten rättas inte fotbollsböckerna. | Öppen: hör ihop med B1 |
| R6 | Rådata rensades efter 14 dagar, före uppföljningen. | Rättat: 35 dagar |
| R7 | Varje analys laddar ner 137 MB från MoneyPuck (cirka 1 GB den 29 november). Avviker från "låg frekvens" i planen. | Öppen: bör cachas per dygn |

### Modellfynd som inte är rättade (kräver ägarens beslut eller ny förregistrering)

| Nr | Fynd |
|---|---|
| M1 | **Modellen som körs är inte exakt den som dokumenten kallar v2.** Live används målmodell plus Elo. Lagret med vila, resor och målform används bara i backtestet. Backtest för det som faktiskt körs: log loss 0,6839 (mot 0,6830 för v2 med alla lager); slår basnivån (−0,0086, intervall −0,0157 till −0,0009) men inte Elo (−0,0011, intervall −0,0051 till +0,0035). Slutsatsen är densamma. Inget ändras under provperioden; dokumenten ska säga vad som körs. |
| M2 | Två incheckade resultatfiler (`data/backtest_sammanfattning.json`, `backtest_prognoser.csv`) skapades före kapningen av sannolikheter till 2–98 %. Rubriktalet 0,6830 håller; live läser bara kolumner som är oförändrade. |
| M3 | Korrigeringen för multipla tester i filanalysen räknas över alla granskade marknader, även de som inte är godkända. Små p-värden från icke godkända marknader kan då göra ett godkänt "möjligt" spel till "felodds". På de 13 riktiga filerna (3 477 marknader) hände det inte. Regeln är förregistrerad så och ändras inte under provet. |
| M4 | Marginalborttagningen kastar fel vid marginal över cirka 38 % (marknaden hoppas då över); heltalslinjer räknar oavgjort mot linjen som vinst för "under" (inga sådana linjer finns i Unibets filer för dessa marknader). |

### Kan vänta

- Lösenordsservern (`felodds/server.py`, används bara om sidan byts till Web Service): 50 fel låser inloggningen för alla i 15 minuter; ingen minimilängd på lösenordet.
- Några fält som i praktiken är tal eller datum skrivs oescapade i matchrapporten.
- Slutpriset är inte alltid ett slutpris: sista NHL-skanningen går 01:45 UTC, så matcher som börjar 03:00–03:30 mäts 75–105 minuter före start.
- Fotbollsanalysen 08:00 och SHL/Liiga har ingen eftersyn om GitHub hoppar över körningen.
- Ingen rimlighetsspärr på mycket stora värden (t.ex. +21 % på en favorit). Sådana ska redovisas för sig; en spärr vore en regeländring och kräver förregistrering.
- README har föråldrade siffror ("14 körningar", "stopp under 10 anrop").
- Hemligheter ges till alla lägen i arbetsflödet, och actions är låsta på tagg, inte på commit.

## Vad som inte är kontrollerat

- Översiktslänkar och lagnamn för Championship, Ligue 1, Premier League, Serie A och Bundesliga är inte provade mot riktiga filer (La Liga är provad).
- Rättningen av kombos är provad mot påhittade resultat, inte mot en spelad match.
- Om Unibet räknar ett rött kort som ett eller två kort.
- Säkerhetsverktyget HawkScan har inte körts (nyckel saknas, och det finns ingen körande webbtjänst att skanna).

## Återställningsrutin

Grenen `data` innehåller allt läge (databaser, pappersböcker, uppladdade filer) och skrivs över vid varje körning. En kopia per dygn sparas som `backup/ÅÅÅÅ-MM-DD` i tio dygn.

1. Stäng av arbetsflödet: GitHub → Actions → "dagens" → Disable workflow.
2. Hämta kopian och lägg tillbaka den:

```bash
git fetch origin backup/2026-12-05
```

```bash
git push --force-with-lease origin FETCH_HEAD:refs/heads/data
```

3. Slå på arbetsflödet igen. Nästa körning läser det återställda läget.

Det som gått förlorat är hämtningarna mellan kopian och felet (högst ett dygn).

## Det här bör ägaren kontrollera själv före start

1. **Actions-fliken på GitHub:** att de senaste körningarna är gröna. Röda körningar är det enda säkra tecknet på att något står still.
2. **Pillret "Uppdaterad"** överst på sidan: grönt och med dagens tid.
3. **Notiser:** lägg in `NTFY_TOPIC` (minst 20 slumpade tecken) om notiser önskas. Skriv aldrig ämnet i chatten.
4. **Uppladdning:** en per dag räcker (19–21 svensk tid). Jämförelsen mot Pinnacle görs högst en gång per speldag och bara när anropen räcker.

## Marknadstäckning i dag

Mätt på riktiga filer 2026-11-29:

| | Hockey (333 erbjudanden i en match) | Fotboll (730 erbjudanden i en match) |
|---|---|---|
| Kan ge spel (godkända linjer) | 38 % | 9 % |
| Bara bevakning (modellen klarade inte kraven) | 12 % | 2 % |
| Granskas inte | 50 % | 89 % |

Ägaren har beslutat (2026-11-30) att systemet behålls som det är under provperioden: inga nya marknader byggs eller aktiveras före 19 december (plan avsnitt 43). Därefter utvidgas täckningen grupp för grupp, med egen förregistrering och bakom flagga tills varje grupp klarat valideringen.
