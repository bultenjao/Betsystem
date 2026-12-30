# Utvecklingsplan: felodds-verktyg för ishockey (NHL först, SHL sedan)

Version 2, 2026-11-27. Status: **väntar på godkännande**. Dina svar är inarbetade i avsnitt 0. Inget i steg 2 byggs innan planen är godkänd. Tröskeln för flaggade spel och kriteriet för "edge" (avsnitt 8) skrivs in här i förväg och ändras inte efter att testdata har öppnats.

Verktyget är privat. Det lägger aldrig spel, har ingen koppling till spelkonton och lovar inga vinster. De flesta spelstrategier förlorar pengar över tid, eftersom spelbolagen tar en marginal på varje odds.

---

## 0. Beslut efter frågorna (2026-11-27)

| Område | Ditt svar | Så tolkas det |
|---|---|---|
| Körmiljö och data | Din dator + här i chatten, gratis data | Koden skrivs så att den körs likadant på båda ställena. På din dator hämtas NHL API och MoneyPuck direkt; här laddar du upp filer. Inga betalda källor. **Följd:** utan historiska stängningsodds kan CLV och ROI inte mätas bakåt, bara modellens kalibrering mot utfall. CLV mäts i stället framåt från de oddsögonblicksbilder vi samlar från och med nu. |
| Marknader | Allt på en match | Byggs i denna ordning: (1) 1X2 ordinarie tid och vinnare inkl. förlängning, (2) över/under och lagets mål, (3) puck line, (4) perioder, (5) spelarmarknader (skott, poäng, mål). Allt härleds ur samma målmodell respektive spelarmodell. Spelarmarknader saknar historiska odds och märks därför "obevisad" tills tillräckligt med egna ögonblicksbilder finns. |
| Funktioner | Mitt val | (a) Kombinationsanalys av 2–3 singlar med korrelation, eftersom du uttryckligen vill ha bra kombos. (b) Spelbok i övningsläge med frivillig budget- och förlustgräns. (c) En enkel rapport per matchdag (HTML) med flaggor, skäl och osäkerhet. SHL inventeras efter NHL. Live/inplay byggs inte nu: störst insats, minst bevisbar nytta. |
| Tröskel | Flagga felodds och väldigt bra kombos | Tre nivåer, förregistrerade nedan. |

**Beslut fas 2 (efter backtest v1):** odds kommer som manuellt nedladdade JSON-filer per matchdag och sparas som tidsstämplade ögonblicksbilder (CLV mäts framåt; senaste filen före nedsläpp räknas som stängningsodds). Alla faktorer ska in (skott, PP/BP, xG, målvakter, skador viktade efter spelarvärde), var och en prövad med ablation. Därefter kalibrering av spelarmarknader mot matchloggar samt dashboard och spelbok i övningsläge.

**Förregistrerade nivåer för flaggning**
- **Felodds (singel):** väntevärde minst +5 % och nedre gräns i 80 %-osäkerhetsintervallet över 0, efter korrigering för antalet marknader som granskats den dagen.
- **Bevakning (singel):** väntevärde minst +3 %, visas men flaggas inte.
- **Kombo:** 2–3 singlar där varje ben minst klarar Bevakning, kombinerad sannolikhet räknas med korrelation (samma match/kedja), och kombinerat väntevärde minst +10 % med nedre gräns över 0. Kombos från samma match flaggas bara om korrelationen kan skattas. **Tillägg 2026-11-27 (användarens beslut):** kombos ska också klara Benjamini–Hochberg (FDR 0,20) över alla kombinationer som regeln kan bilda den dagen: 2–3 ben från olika matcher bland validerade marknader, räknat kombinatoriskt. Kombinationer som inte beräknas räknas som p = 1.
- Alla flaggor märks "obevisad" så länge systemets edge inte är bekräftad enligt avsnitt 8.

---

## 1. Nuläge (granskning)

### 1.1 Repot från tidigare
Det tidigare repot finns inte i den här arbetsytan. Det skapades i en annan chatts arbetsyta och har aldrig legat på GitHub. Enligt den chatten bestod det av en plan för fas 1 (fotboll, `docs/plan.md`). **Ingen kod kördes och inget backtest genomfördes**, eftersom arbetsytan blockerade datakällorna. Slutsatsen är enkel: systemet har aldrig visat en edge efter marginal, för det har aldrig testats.

### 1.2 Det som byggdes ikväll (arkiverat i `prototyp_2026-11-27/`)
Under kvällen byggdes ad hoc-skript för NHL-matcherna 2026-11-27:

| Del | Vad den gör | Bedömning |
|---|---|---|
| Målmodell (`evalall.py`, `v2/model_v2.py`) | Poisson med anfall/försvar mot ligasnitt, 50 % dragning mot snittet, hemmafördel, uppräkning av oavgjort, i v2 även målvakt och skador | Rimlig struktur, men alla konstanter är handsatta och aldrig testade mot utfall |
| Skottmodell (lag) | Normalfördelning kring SF×SA/ligasnitt | Spridningen (±5,3) är gissad |
| PP-modell | PP-tillfällen × PP % × motståndarens BP | v1 hade ett fel som rättades; ingen validering |
| Spelarskott (`props_all.py`, `form.py`, v2) | Negativ binomial, säsong 60 % / senaste 10 40 %, i v2 skott per 60 × istid | Förnuftigt, men ingen kalibrering |
| Filter | Kedja/PP-regel, träffprocent senaste 10/5 | Oprövat; träffprocent på 5–10 matcher är mycket brusig |

**Ärlig bedömning av kvällens resultat:** De kanter som rapporterades (15–46 %) är med stor sannolikhet kraftigt överskattade. Skälen: konstanterna är inte kalibrerade, modellen gynnar systematiskt underdogs (följd av dragningen mot snittet), ingen jämförelse mot stängningsodds gjordes, inget backtest finns, och många varianter provades under kvällen utan korrigering för multipla tester. Ett par formuleringar ikväll ("säkrast", "säkraste kupongen") bryter mot projektets skyddsräcken och används inte framöver.

**Vad som håller och tas vidare:** inläsning av manuellt nedladdade oddsfiler (Kambi-JSON), uppdelningen per marknadstyp, idén att väga in istid och målvakt, och arbetsflödet "statistik → sannolikhet → jämförelse mot avmarginaliserat odds".

---

## 2. Ärlig förväntan

Utgångshypotesen är att **det inte finns någon edge**. NHL:s matchmarknader (moneyline, över/under) hos skarpa bolag är välprissatta, och publik statistik som xG finns redan i marknaden. Där en edge realistiskt kan finnas:
- **Mjuka bolag mot skarp konsensus**: ett bolag som ligger efter de skarpaste priserna.
- **Spelarmarknader** (skott, poäng): högre marginal men också sämre prissättning hos vissa bolag.
- **Sena nyheter**: målvaktsbyten och kedjor som inte hunnit in i oddset.
- **SHL**: mindre likviditet och sämre prissättning, men också mycket sämre data.

Även om en edge hittas begränsar spelbolag ofta konton som vinner, så nyttan blir i bästa fall kortvarig och med små belopp.

---

## 3. Modell och sannolikhetsvärdering

1. **Basmodell (förklarbar):**
   - Elo med marginal och hemmafördel, regression mot medel mellan säsonger.
   - Målmodell för ordinarie tid: tidsviktad Poisson med Dixon-Coles-korrektion för låga resultat, anfall/försvar justerade för motstånd. Förlängning (3 mot 3) och straffar modelleras separat, så att både "1X2 ordinarie tid" och "vinnare inkl. förlängning" blir korrekta.
2. **ML-lager:** regulariserad logistisk regression (förklarbar) och gradientboostade träd på faktorerna i avsnitt 4.
3. **Ensemble** viktad efter walk-forward log loss.
4. **Kalibrering:** isotonisk och Platt, där bäst på osedd data väljs. Osäkerhetsintervall via bootstrap av modellen.
5. **Marknaden:** avmarginaliserad sannolikhet med proportionell metod, power-metod och Shin; jämförelse av vilken som kalibrerar bäst mot utfall.
6. **Utvärdering:** walk-forward utan läckage, Brier, log loss, kalibreringskurvor, CLV mot stängningsodds och ROI efter marginal med bootstrap-konfidensintervall.
7. **Multipla tester:** varje provad variant loggas och räknas. Resultaten korrigeras (Benjamini–Hochberg för faktorval, och en bootstrap-baserad "reality check" för strategier), så att den bästa av många varianter inte ser bättre ut än den är.
8. **Ablation:** varje faktor behålls bara om den förbättrar log loss på osedd data.

---

## 4. Faktorer, prioriterade

| Prio | Faktor | Data | Kommentar |
|---|---|---|---|
| P1 | xG, skott, skottkvalitet, motståndsjustering | MoneyPuck (lag per match) | Grunden i modellen |
| P1 | Målvakt (GSAx, räddnings-% dragen mot snitt) | MoneyPuck (målvakter per match) + bekräftad starter | Störst enskild nyhetseffekt |
| P1 | Power play och boxplay (tillfällen, %), tempo | NHL API, MoneyPuck | Vikt mot motståndarens disciplin |
| P1 | Hemma/borta, vila, back-to-back, resor, matchtäthet | Spelschema + arenornas koordinater | Billigt och ofta mätbart |
| P1 | Tidsviktad form | Härleds ur matchdata | Exponentiell viktning, halveringstid testas |
| P2 | Skador och lineups viktade efter spelarvärde | Spelarstatistik (on-ice xG, istid) + manuell inmatning av frånvaro | Automatisk inhämtning bara från källor vars villkor tillåter |
| P3 | Oddsrörelser, konsensus, skarpa vs mjuka bolag | The Odds API (betald historik) eller egna tidsstämplade ögonblicksbilder framåt | Kräver data från flera bolag över tid |
| P4 | Inbördes möten, motivation, derby | Härleds | Låg vikt, bara om ablation visar nytta |

---

## 5. Funktioner (beslut behövs, se frågorna)
- Marknader: 1X2 ordinarie tid och vinnare inkl. förlängning (bas), över/under, puck line, spelarmarknader.
- Kombinationsanalys av 2–3 singlar med korrelation (t.ex. samma match eller samma kedja).
- Live/inplay-analys.
- Dashboard och spelbok i övningsläge (hypotetiska insatser, fraktionell Kelly endast i simulering, med varning).
- SHL efter NHL.

---

## 6. Datakällor, villkor och kostnad

| Källa | Innehåll | Villkor | Kostnad |
|---|---|---|---|
| NHL:s öppna API (api-web.nhle.com, api.nhle.com/stats) | Schema, resultat, lag- och spelarstatistik, matchloggar | Inofficiellt och odokumenterat; används med låg frekvens för privat bruk. Kan ändras utan förvarning. | 0 kr |
| MoneyPuck | xG, lag/spelare/målvakter per match sedan 2008, skottdata | Fritt för icke-kommersiellt bruk, MoneyPuck ska krediteras, skrapning utöver nedladdningsfilerna är inte tillåten | 0 kr |
| The Odds API | Aktuella odds för NHL och SHL från flera bolag (bl.a. Unibet och Pinnacle i EU-regionen); historik från mitten av 2020 | Gratisnivå 500 krediter/mån utan historik; historik från 30 USD/mån (20 000 krediter) | 0 kr eller ca 300–350 kr i en månad |
| Princeton DSS Historical Sports Odds | NHL 2008–2023, öppnings- och stängningsodds | Troligen begränsad till universitetets användare; åtkomst måste verifieras | Okänt |
| DailyFaceoff | Startmålvakter (status), kedjor, PP-enheter, skadelista | Användarvillkoren har inte gått att hitta (2026-11-27); robots.txt stänger bara /api/. Läses därför bara från sidor användaren sparat i webbläsaren, aldrig automatiskt | 0 kr |
| Flashscore | Resultat och statistik | Villkoren förbjuder skrapning och utdrag ur databasen utan tillstånd. Används inte; NHL.com och MoneyPuck täcker NHL. Prövas igen för SHL | 0 kr |
| Manuellt nedladdade oddsfiler (t.ex. Kambi-JSON) | Ögonblicksbilder av ett bolags odds | Du laddar ner själv; verktyget automatiserar aldrig något mot spelbolagens sidor | 0 kr |
| SHL | Resultat och grundstatistik | Öppna källor och villkor måste inventeras; ingen känd öppen xG-källa | Okänt |

Uteslutet: skrapning av spelbolag eller oddsaggregatorer, inloggning hos spelbolag, all automatisering mot spelkonton.

**Praktiskt hinder:** arbetsytan här blockerar NHL:s API, MoneyPuck och The Odds API. Antingen körs koden på din dator via Claude-appen (där nätet inte är spärrat) eller så laddar du upp filer. Historiska stängningsodds är den svåraste delen: utan dem går det inte att mäta CLV eller ROI efter marginal, bara modellens kalibrering mot utfall.

---

## 7. Risker
- Marginalen (3–8 % i matchmarknader, ofta mer i spelarmarknader) äter upp de flesta skattade edges.
- Kontobegränsning hos bolag som förlorar mot dig.
- Överanpassning: många faktorer och få säsonger ger lätt falska fynd. Motmedel: walk-forward, ablation, multipeltest-korrigering, förregistrerad tröskel.
- Datagap: historiska odds för spelarmarknader och SHL finns knappt gratis.
- NHL:s API kan ändras; MoneyPuck kan ändra villkor.
- Juridik/skatt: verktyget är ingen spelverksamhet; spel bör bara ske hos bolag med svensk licens.

---

## 8. Förregistrerade kriterier

**Edge för systemet som helhet** (krävs innan några flaggor tas på allvar): på minst 300 osedda spel i walk-forward ska genomsnittlig CLV mot stängningsodds vara positiv med 95 % konfidensintervall över noll, efter korrigering för antalet provade strategier. ROI efter marginal redovisas med konfidensintervall men används inte ensam som bevis.

**Flaggning av enskilda spel** (nivå väljs i frågorna): modellens väntevärde måste klara tröskeln även i den nedre delen av osäkerhetsintervallet, och skälen visas alltid. "Inget hittat idag" är ett giltigt svar.

---

## 9. Skyddsräcken
- 18+. Inga garantier, inget "säkra spel"-språk. Marginal och osäkerhet visas alltid.
- Spelpaus.se (Spelinspektionen): självavstängning från allt licensierat spel i Sverige, 10 dagar, 1, 3, 6 månader eller tills vidare.
- Stödlinjen för spelare och anhöriga: 020-81 91 00, stodlinjen.se, kostnadsfritt och anonymt.
- Frivillig budget- och förlustgräns i spelboken.
- Inga affiliatelänkar. API-nycklar i miljövariabler, aldrig i kod, loggar eller dokument.
- Allt på svenska, privat bruk, ingen delning.

---

## 10. Steg framåt
1. **Steg 1 (nu):** denna plan och frågor. Väntar på godkännande.
2. **Steg 2:** bygg i små commits med tester (marginalborttagning, sannolikheter, CLV, kombinationsodds), testsviten som CI.
3. **Steg 3:** verifiera att läckage saknas, att kalibreringen håller på osedd data, att siffrorna går att återskapa och att inga nycklar läckt.
4. **Steg 4:** ärlig rapport med backtestresultat, begränsningar och nästa steg.

Data: MoneyPuck.com (krediteras enligt villkoren), NHL.com.

---

## 10. Förregistrering steg 3: spelarmarknader (2026-11-27, skrivet innan testresultaten setts)

**Mål:** spelarmarknader får flaggas bara om modellen är kalibrerad mot riktiga matchloggar och slår en enkel basnivå på osedda matcher.

**Data:** MoneyPucks matchfiler för utespelare 2024–2026 (skott på mål, poäng, assist och mål per match, inklusive förlängning). Motståndarens tillåtna skott och mål kommer från MoneyPucks lagfil.

**Indata:** spelarens indata byggs på samma sätt i backtestet och på matchdagen (`felodds/spelarlogg.py`). Bara matcher före matchdagen används: säsongen hittills, de 10 senaste matcherna och väntad istid från de senaste matcherna. Den faktiska istiden i matchen används aldrig.

**Kalibrering (bara på träningsdata, matcher före 2025-10-01):**
- Ligasnitt per 60 minuter per position och statistik.
- Priorns styrka skattas med empirisk Bayes (spridningen mellan spelare utöver Poisson).
- Överspridningen mellan matcher skattas per statistik ur modellens prognoser på träningssäsongen.
- Motståndarfaktorn hålls som i v1.

**Testperiod:** 2025-10-01 till 2026-11-25. Population: alla utespelarmatcher där spelaren har minst 10 tidigare matcher i datan.

**Marknader och linjer (9 st):** skott över 1,5, 2,5 och 3,5; minst 1, 2 och 3 poäng; minst 1 och 2 assist; minst 1 mål.

**Basnivå:** spelarens träffandel i de 20 senaste matcherna, krympt mot positionens andel på träningsdatan med 5 låtsasmatcher.

**Kriterium per marknad och linje** (alla fyra måste klaras):
1. Den kalibrerade modellens log loss är lägre än basnivåns. Övre gränsen i 95 % KI för skillnaden är < 0. KI tas fram med bootstrap där hela matcher dras, eftersom spelare i samma match beror av varandra.
2. Klarar Benjamini–Hochberg med FDR 0,20 över de 9 linjerna (ensidiga p-värden från samma bootstrap).
3. Snittprognosen avviker högst 1,0 procentenhet från den faktiska andelen.
4. ECE (10 fack) ≤ 0,02.

**Följd:** endast de linjer som klarar kriteriet får flaggas (`VALIDATED_PLAYER` i `felodds/flagging.py`). Spelarflaggor märks fortsatt "obevisad". Att slå en enkel basnivå är inte detsamma som att slå spelbolaget: marginalen på spelarmarknader är ofta 8–15 %.

---

## 11. Förregistrering: Dagens spel med oddsjämförelse (2026-11-27, innan något körts)

**Användarens beslut:** varje dag analyseras dagens matcher. Högst 3 spel per dag; 0 är ett giltigt svar. Spelen läggs med 100 kr i papperspengar i övningsspelboken och följs över tid. Odds hämtas från The Odds API (gratisnivå, 500 anrop per månad, nyckeln i `.env` på användarens dator).

**Odds:** Pinnacle (referens), Unibet SE och ATG SE (de bolag där spel kan läggas), samt Betsson och andra svenska bolag som visas men inte används. Marknader: vinnare inklusive förlängning (`h2h`), 1X2 i ordinarie tid (`h2h_3_way`) och totalmål (`totals`). Två hämtningar per dag: en för analysen och en nära första nedsläpp (stängningsodds för CLV). Kostnad 3 anrop per hämtning.

**Rättvis sannolikhet:** Pinnacles odds med marginalen borttagen (Shin). Pinnacle används för att deras priser i praktiken är marknadens bästa skattning; det är en etablerad metod, men den är inte prövad i det här projektet. Osäkerheten i den rättvisa sannolikheten sätts till 1,5 procentenheter.

**Ett ben godkänns om alla gäller:**
1. Bästa odds hos Unibet SE eller ATG SE ger väntevärde minst +3 % mot Pinnacles rättvisa sannolikhet.
2. Klarar Benjamini–Hochberg (FDR 0,20) över dagens alla jämförda utfall (ensidigt p-värde med osäkerheten ovan).
3. För vinnare och 1X2: vår egen modell säger inte emot (modellens sannolikhet är högst 3 procentenheter lägre än Pinnacles). För totalmål görs ingen modellkontroll, eftersom vår totalmålsmodell saknar träffsäkerhet.
4. Pinnacles och bolagets odds kommer från samma hämtning.

**Dagens spel bildas av godkända ben (aldrig samma ben två gånger, aldrig två ben från samma match):**
- singel eller dubbel med totalodds 2,25–3,00
- högst ett "volatilt" spel (dubbel eller trippel) med totalodds 5–6
- rangordnas efter väntevärdets nedre gräns (80 %); högst 3 spel totalt

**Uppföljning:** varje ben jämförs med Pinnacles rättvisa stängningsodds (CLV). Resultat och CLV redovisas med konfidensintervall. Kriteriet för att kalla metoden lönsam är detsamma som i avsnitt 8: positiv CLV med 95 % KI över noll på minst 300 ben.

**Ärlig förväntan:** med de här kraven blir det troligen få spel, många dagar inga alls. Det är avsiktligt.

---

## 12. Tillägg till avsnitt 11 (2026-11-28, innan någon skarp körning gjorts)

**Inga resultat har setts:** Dagens spel har ännu inte körts mot riktiga odds. Tillägget räknas som en del av samma variant.

**Färskhetskrav:** ett utfall jämförs bara om Pinnacles pris för marknaden uppdaterats högst 60 minuter före hämtningen och det spelbara bolagets pris högst 120 minuter före. Ett gammalt referenspris kan annars se ut som value när marknaden redan har rört sig.

**Marknadens marginal visas:** för varje marknad och bolag visas bolagets marginal (summan av 1/odds − 1). Det är information och ingen regel.

**Användarens egna val:** systemet föreslår högst 3 spel per dag. Användaren väljer själv vilka och med vilken insats i papperskassan på sidan (sparas i webbläsaren). Systemets egen mätning (alla spel à 100 kr och CLV) påverkas inte av användarens val och är fortsatt det som avgör om metoden fungerar.

---

## 13. Tillägg till avsnitt 11 (2026-11-28, innan någon lyckad skarp körning)

**1X2 i ordinarie tid utgår ur Dagens spel.** The Odds API räknar `h2h_3_way` som en tilläggsmarknad som bara kan hämtas per match (ett anrop per match och dag), vilket gratiskvoten inte räcker till. Första molnkörningen avbröts därför (svar 422). Dagens spel jämför nu vinnare inklusive förlängning (`h2h`) och totalmål (`totals`), 2 anrop per hämtning. Inga resultat har setts; ändringen räknas inte som en ny variant.

---

## 14. Tillägg till avsnitt 11 (2026-11-28, efter första skarpa körningen)

**Fel som upptäcktes:** i första skarpa körningen (2026-11-28, 00:11 UTC) gav The Odds API Unibet SE, ATG SE, BetMGM SE och Expekt SE marknaden `h2h` med tre utfall (hemma, oavgjort, borta). Det är alltså 1X2 i ordinarie tid och inte vinnare inklusive förlängning. Pinnacles `h2h` har två utfall. Systemet jämförde de två som om de vore samma marknad. Därför såg Seattle (3,95, ordinarie tid) ut att ha +33 % mot Pinnacles 2,97 (inklusive förlängning). Båda spelen som godkändes den natten var felaktiga. De svenska bolagen gav inga totalmålsodds alls.

**Vad som har setts:** oddsen från den körningen (17 matcher). Regeln nedan är bestämd utifrån NHL-historik (säsongerna 2023/24–2026/27 i `data/raw`), inte utifrån utfall i Dagens spel, eftersom inga spel har avgjorts.

**Rättning:**
1. En `h2h`-marknad med utfallet "Draw" behandlas som 1X2 i ordinarie tid (`h2h_3_way`). Den jämförs aldrig med Pinnacles `h2h`.
2. Pinnacle ger ingen 1X2 i de marknader som gratiskvoten räcker till. Rättvis 1X2 härleds därför ur Pinnacles vinnarmarknad (Shin):
   - D = sannolikhet för oavgjort efter 60 minuter, från vår modell (Dixon–Coles med oavgjortfaktor, marknaden `reg_1x2` som är validerad), begränsad till 0,18–0,26. Historiskt slutar 22,0 % av NHL-matcherna oavgjort efter ordinarie tid (4 335 matcher), 20–24 % beroende på styrkeskillnad.
   - q = hemmalagets chans att vinna förlängning/straffar = 0,5 + 0,4 × (Pinnacles hemmasannolikhet − 0,5). Historiskt är förlängningen mycket jämnare än ordinarie tid: hemmalagets vinstandel i förlängning går från 48 % till 56 % över samma styrkeintervall där ordinarie tid går från 41 % till 65 %.
   - Hemma i ordinarie tid = p_hemma − D·q, borta = p_borta − D·(1 − q).
   - Oavgjort jämförs inte: det priset skulle vara vår modells och inte marknadens.
3. Osäkerheten i ett härlett pris sätts till 2,0 procentenheter (mot 1,5 för ett direkt Pinnacle-pris). Ett fel på 0,02 i D ger ungefär 0,01 i det härledda priset.
4. Övriga regler i avsnitt 11 gäller oförändrade (+3 %, BH, modellkontroll, färskhet, högst 3 spel).
5. CLV för ett härlett ben räknas på samma sätt mot Pinnacles stängningspris, med samma D som vid analysen.

**Ärlig bedömning:** metoden blandar marknadens pris med vår modells skattning av oavgjort. Den är svagare än en direkt jämförelse och räknas som en ny variant (nummer 19). Om Pinnacles 1X2 senare blir tillgänglig ersätter den härledningen.

---

## 15. Version 2 av Dagens spel (2026-11-28, användarens beslut; inga spel har avgjorts)

**Vad som har setts:** två hämtningar natten till 2026-11-28 (0 godkända ben efter rättningen i avsnitt 14). Inga utfall. Ändringarna nedan bygger på matematik och på hur oddsmarknaden fungerar, inte på resultat. De räknas som variant 20.

**1. Fler skarpa referenser, samma kostnad.** Hämtningen tar 8 bolag (högst 10 kostar en region): Pinnacle, Betfair Exchange och Matchbook (skarpa referenser), Unibet SE och ATG SE (spelbara), samt Betsson, BetMGM SE och Expekt SE (visas). Totalmål hämtas inte längre: de svenska bolagen gav inga totalmålsodds, så marknaden kostade ett anrop utan att kunna ge spel. En hämtning kostar nu 1 anrop.

**2. Rättvist pris = medel av de skarpa referenserna.**
- Varje skarp referens ger en skattning per utfall: direkt (marginalen borttagen med Shin) om bolaget har samma marknad, annars härledd 1X2 ur dess vinnarmarknad enligt avsnitt 14.
- En börs (Betfair, Matchbook) används bara om summan av 1/odds är högst 1,05 (annars är marknaden för tunn) och priset är högst 60 minuter gammalt.
- Pinnacle måste finnas med. Skattningarna medelvärdesbildas.
- Skiljer sig referenserna åt med mer än 3 procentenheter godkänns utfallet inte ("referenserna är oense").
- Osäkerhet: 1,5 procentenheter om minst en direkt skattning ingår, annars 2,0.
- Oavgjort jämförs fortfarande inte.

**3. Spelen (användarens beslut):** singel med odds 1,75–2,50 eller dubbel (två ben från olika matcher) med totalodds 2,25–3,00. Volatila spel (5–6) och tripplar utgår. Högst 3 spel per dag, 0 är giltigt. Rangordning efter väntevärdets nedre gräns (80 %). Vid lika väljs singeln, eftersom den har lägre varians.

Matematik för dubbeln: väntevärdet blir (1 + EV₁)(1 + EV₂) − 1, ungefär EV₁ + EV₂. Båda benen måste vara godkända var för sig. Ett ben utan värde blir aldrig bättre av att kombineras, eftersom marginalen då multipliceras.

**4. Skanning under dygnet.** 14 hämtningar per dag (UTC): analys 06:30, uppdatering 17:00 (ersätter dagens spel), och skanningar 10:00, 13:00, 15:00, 16:00, 18:00, 19:30, 21:00, 22:00, 23:00, 23:45, 00:45, 01:45.
- En skanning sparar alla jämförelser (tid, utfall, bästa odds, rättvist pris, EV, godkänt) men skapar inga spel.
- Varje hämtning uppdaterar CLV för ben som ännu inte startat. Det sista priset före nedsläpp räknas som stängningspris.
- Syfte: mäta när på dygnet avvikelser uppstår och om de håller (CLV). Efter minst 30 dagar får tidpunkten för dagens spel ändras. Det räknas då som en ny variant.

**5. Budget:** 500 anrop per månad. Analys och uppdatering prioriteras. En skanning hoppas över om (kvarvarande anrop − 10) / dagar kvar i månaden inte räcker. De minst viktiga skanningarna (morgon) hoppas över först, de närmast nedsläpp sist. Med 14 per dag går en 31-dagarsmånad åt 434 anrop.

**6. Vad formen och vår modell gör:** form, vila, resor, målvakter och skador ingår i vår modell. Ablationen (version 3) visade att de inte förbättrar prognosen utöver Elo och målmodellen, och marknaden prisar redan in dem. Modellen används därför som kontroll: den får inte säga emot med mer än 3 procentenheter. Den används aldrig för att skapa ett spel på egen hand. Värdet hittas där Unibet eller ATG ligger efter de skarpa referenserna.

---

## 16. Automatisering av DailyFaceoff och test av spelarspel (2026-11-28, användarens beslut)

**DailyFaceoff hämtas automatiskt.** Användaren har beslutat det. Deras användarvillkor har inte gått att hitta. Deras robots.txt tillåter sidorna för startmålvakter och kedjor (bara `/api/` och `/cms/` är spärrade). Hämtningen är varsam:
- bara kvällens lag,
- en sida i taget med 3 sekunders paus,
- ett namn som visar vem som hämtar,
- bara vid analys och uppdatering (två gånger per dag).

Målvaktsbesked äldre än 12 timmar används inte, eftersom sidan på morgonen kan visa gårdagens matcher. Sidorna sparas i 7 dagar. Påverkan på sannolikheterna är oförändrad: bekräftade målvakter justerar vår modell, som bara används som kontroll. Ändringen räknas inte som en ny variant.

**Unibet och ATG hämtas aldrig automatiskt.** Regeln om skrapning av spelbolag gäller oförändrad, även med AI-verktyg.

**Engångstest av spelarspel:** körningen `spelartest` (3 anrop) visar vilka av våra 8 bolag som har spelarspel (skott, poäng) och om Pinnacle har 1X2 i ordinarie tid (`h2h_3_way`) i The Odds API. Inga spel skapas. Om spelarspel finns hos Unibet eller ATG skrivs en egen förregistrering innan de används. Den ska ange vilka linjer som jämförs, vilket rättvist pris som används och hur din regel om kedja och powerplay tillämpas.

---

## 17. Pinnacles 1X2 direkt där det spelar roll (2026-11-28, innan något spel avgjorts)

**Vad som har setts:** spelartestet (en match, Vegas–Montréal). Inget av våra 8 bolag har spelarspel i The Odds API. Pinnacle har 1X2 i ordinarie tid (`h2h_3_way`) per match, och det kostar 1 anrop per match.

**Regel:**
1. **Vid analys och uppdatering:** för de matcher (högst 4) där ett ben i 1X2 visar minst +1,5 % mot det härledda priset hämtas 1X2 direkt från alla våra bolag (1 anrop per match). Jämförelsen görs om med Pinnacles direkta 1X2 (Shin), osäkerhet 1,5 procentenheter. Oavgjort får då jämföras, eftersom priset kommer från marknaden.
2. **Vid skanningarna:** för matcher där dagens spel har ett 1X2-ben och som startar inom 75 minuter hämtas 1X2 direkt (högst 4 per skanning). CLV räknas då mot Pinnacles direkta pris.
3. **Budget:** skanningarna minskas från 12 till 9 per dag (10:00, 13:00 och 15:00 UTC utgår). Det blir 11 körningar à 1 anrop per dag (cirka 341 per månad), plus direkta 1X2-hämtningar. Direkta hämtningar görs bara om (anrop kvar − 10) räcker till minst 2 körningar per återstående dag.
4. Allt annat i avsnitt 11–15 gäller. Räknas som variant 21.

---

## 18. Inkorgen för Unibet-filer och rollregeln för spelarspel (2026-11-28, innan något körts)

**Flöde (användarens beslut):** användaren öppnar själv Unibets länkar, sparar filerna och laddar upp dem i mappen `inkorg/` i repot. Uppladdningen startar analysen automatiskt. Verktyget hämtar aldrig något från Unibet eller ATG.
- En översiktsfil (alla kvällens matcher) ger match-id, så att dashboarden kan visa en länk per match.
- En matchfil (hela marknaden för en match) analyseras med matchdagens förregistrerade regler (avsnitt 8 och 10): bara validerade marknader flaggas, med Benjamini–Hochberg över allt som granskas.
- Felodds från filerna läggs i systemets övningsbok med 100 kr och följs som övriga spel. De redovisas skilt från Dagens spel, eftersom de bygger på vår modell mot Unibet och inte på marknad mot marknad.

**Rollregel för spelarspel (användarens regel, bestämd i förväg):**
- En spelare har offensiv roll om DailyFaceoff visar spelaren i en powerplayformation (PP1 eller PP2), i kedja 1 eller 2, eller i första backparet.
- Över-spel och "minst"-spel (skott över, poäng, assist, mål) granskas bara för spelare med offensiv roll.
- Under-spel granskas bara för spelare utan offensiv roll.
- Finns inte spelaren eller laget hos DailyFaceoff granskas inget spelarspel för den spelaren ("roll okänd").
- Regeln tillämpas innan något flaggas. Spel som faller på regeln räknas inte med i familjen för multipla tester.

**Ärlig bedömning:** regeln är inte testad bakåt. Spelarmodellen är validerad mot en enkel basnivå, inte mot spelbolaget. Räknas som variant 22.

**Rättningar efter oberoende kodgranskning (2026-11-28, inga spel avgjorda):**
- En match används i högst ett av dagens spel. Tidigare kunde två spel ta motsatta utfall i samma match.
- En ny analys ersätter aldrig spel vars match redan har startat, och inget raderas om oddshämtningen misslyckas.
- CLV använder samma färskhetskrav som analysen. CLV för "alla godkända ben" sparades flera gånger per ben; nu finns bara det sista priset före nedsläpp.
- Ett målvaktsbesked används bara om det gäller just den matchen (matchtid inom 6 timmar).
- En 1X2 där oavgjort tillfälligt saknas tas inte för en vinnarmarknad.
- När Pinnacles direkta 1X2 hämtas används bara odds från samma hämtning för den matchen (regel 4 i avsnitt 11).

Rättningarna gör reglerna striktare och räknas inte som en ny variant.

**Rättningar efter en andra oberoende granskning (2026-11-28, inga spel avgjorda):**
- Inkorgen analyserar aldrig en fil vars match har startat (liveodds), som inte är NHL eller som inte går att läsa. En trasig fil stoppar inte nästa uppladdning.
- När dagens filer analyseras om registreras ett flaggat utfall bara en gång, ögonblicksbilden sparas bara för nya filer, och öppna flaggspel som inte längre flaggas tas bort (om matchen inte har startat).
- Rollregeln räknar "nej"-spel som under-spel.
- Inkorgen läses i alla körningar. En analys eller uppdatering som trängts undan i GitHubs kö körs av nästa körning.
- Ett spel-id återanvänds aldrig, och ett val i papperskassan gäller bara spelet det gjordes på.
- CLV för "alla godkända ben" gäller benen i dagens senaste analys; ben som inte längre är godkända räknas inte.
- NHL-speldagen räknas från 10:00 UTC, så att nattens matcher hör till kvällen före.

---

## 19. Förregistrering: målmarknader (totalmål, lagens mål, handikapp m.fl.) (2026-11-28, innan något test körts)

**Bakgrund:** målmarknaderna får i dag bara bevakas. Totalmålsmodellen låg för lågt i backtestet (54,4 % mot 57,9 % över 5,5). Användaren vill att de ska kunna flaggas. Det får de bara om de klarar samma krav som spelarmarknaderna (avsnitt 10).

**Data:** de 1 711 matcherna i `data/backtest_prognoser.csv` (2025-10-07 till 2026-11-25). Väntade mål och den kalibrerade vinstchansen kommer från walk-forward-prognoser som aldrig sett matchen.

**Modell som testas ("målmarknadsmodellen"):** väntade mål multipliceras med en nivåfaktor k, förhållandet mellan lagen ställs in så att vinstchansen matchar den kalibrerade, och andelen oavgjorda styrs av en oavgjortfaktor. Samma funktion används i testet och på matchdagen. k och oavgjortfaktorn skattas bara på kalibreringsdelen.

**Uppdelning i tid:** kalibreringsdel = de första 60 % av matcherna, testdel = de sista 40 %. Allt nedan mäts på testdelen.

**Linjer (22 st):**
- totalmål i ordinarie tid: över 4,5, 5,5 och 6,5
- totalmål inklusive förlängning: över 5,5, 6,5 och 7,5
- lagets mål i ordinarie tid, hemma och borta: över 2,5 och 3,5
- lagets mål inklusive förlängning, hemma och borta: över 2,5 och 3,5
- handikapp: hemmalaget vinner med minst 2 i ordinarie tid, bortalaget vinner med minst 2 (täcker ±1,5 både i ordinarie tid och inklusive förlängning, eftersom en förlängningsseger alltid är med ett mål)
- båda lagen gör mål i ordinarie tid
- matchen går till förlängning
- dubbelchans 1X och X2

**Basnivå:** händelsens andel i kalibreringsdelen (en konstant).

**Kriterium per linje (alla fyra måste klaras, samma som avsnitt 10):**
1. Modellens log loss är lägre än basnivåns, och övre gränsen i 95 % KI för skillnaden är under 0 (bootstrap över matcher).
2. Klarar Benjamini–Hochberg med FDR 0,20 över de 22 linjerna.
3. Snittprognosen avviker högst 1,0 procentenhet från den faktiska andelen.
4. ECE (10 fack) högst 0,02.

**Följd:** bara linjer som klarar kriteriet får flaggas. För lagets mål och handikapp krävs att både hemma- och bortatestet klaras på linjen. Flaggor på målmarknader bygger på vår modell mot spelbolaget, inte på marknad mot marknad, och märks så. Räknas som variant 23.

**Ärlig förväntan:** totalmål varierar lite mellan matcher, så en konstant basnivå är svår att slå. Det är troligt att flera linjer inte klarar kriterium 1. Lagskott och powerplaymål testas inte här; de kräver annan data.

**Resultat av första testet (2026-11-28):** 1 av 20 händelser klarade alla fyra kraven (hemmalagets mål över 3,5 i ordinarie tid), och eftersom bortalagets motsvarande test föll godkänns ingen marknad. Flera linjer slog basnivån i log loss (lagens mål, handikapp, dubbelchans, förlängning) men föll på kalibreringen: målnivån och andelen oavgjorda i testdelen skilde sig från kalibreringsdelen (t.ex. över 4,5 mål 74,7 % mot prognosen 70,4 %, oavgjort 21,6 % mot 25,2 %).

**Variant 24, bestämd efter att resultatet ovan setts (ärligt redovisat):** nivåfaktorn och oavgjortfaktorn räknas om löpande. För varje match används bara de 400 närmast föregående matcherna: k = gjorda mål / väntade mål, och oavgjortfaktorn ställs in så att modellens andel oavgjorda träffar andelen i de 400 matcherna. Samma testdel (de sista 40 %), samma 20 händelser och samma fyra krav. Eftersom testdelen nu har använts två gånger korrigeras för multipla tester över båda varianterna tillsammans (40 tester, FDR 0,20). Ett godkännande här är därför svagare bevis än ett godkännande i första försöket, och det ska sägas när sådana spel visas.

**Resultat av variant 24 (2026-11-28):** 0 av 20 händelser godkända. Målmarknaderna får alltså fortsatt bara bevakas.

**Vad felet beror på:** modellen underskattar segrar med två mål eller fler, särskilt för bortalaget (prognos 21,9 % mot faktiskt 29,1 %), och därmed också totalmål över 4,5. Den räknar målen som oberoende, men i verkligheten avgörs många matcher med mål i tom kasse i slutet. Att rätta det kräver en egen modell för matchens slutskede, och den ska testas på nya matcher eftersom testdelen nu är använd två gånger. Inga fler justeringar görs mot den här testdelen.

**Bättre väg för de här marknaderna:** jämför Unibets odds i de uppladdade filerna med Pinnacles rättvisa pris för totalmål och handikapp (marknad mot marknad, som Dagens spel), i stället för med vår egen modell. Det kräver en egen förregistrering.

---

## 20. Förregistrering: fotboll, första versionen (2026-11-28, innan något hämtats)

**Användarens beslut:** börja med fotboll. Tre ligor, var för sig på fotbollssidan: Championship (England), Ligue 1 (Frankrike) och La Liga (Spanien). Anropen delas mellan sporterna.

**Odds:** The Odds API, marknaden 1X2 (`h2h`, som i fotboll har tre utfall hos alla bolag). Samma 8 bolag som hockeyn: Pinnacle, Betfair och Matchbook (skarpa referenser), Unibet SE och ATG SE (spelbara), Betsson, BetMGM SE och Expekt SE (visas). 1 anrop per liga och hämtning.

**Rättvist pris:** medel av de skarpa referensernas 1X2 utan marginal (Shin), enligt avsnitt 15. Pinnacle måste finnas med. Eftersom priset är direkt (ingen härledning) jämförs alla tre utfall, även oavgjort. Osäkerhet 1,5 procentenheter.

**Ett ben godkänns om alla gäller:**
1. Bästa odds hos Unibet SE eller ATG SE ger minst +3 % mot det rättvisa priset.
2. Klarar Benjamini–Hochberg (FDR 0,20) över dagens alla jämförda utfall i alla tre ligorna tillsammans.
3. Referenserna skiljer sig åt med högst 3 procentenheter.
4. Färskhetskravet i avsnitt 12 (skarpa priser högst 60 minuter gamla, övriga högst 120).

**Ingen modellkontroll.** Vi har ingen egen fotbollsmodell. Skyddet "vår modell får inte säga emot" saknas alltså, och det ska synas på sidan. En egen modell byggs och testas senare, med egen förregistrering.

**Spel:** som i avsnitt 15: singel 1,75–2,50 eller dubbel 2,25–3,00, högst 3 fotbollsspel per dag (räknas skilt från hockeyn), en match i högst ett spel, 100 kr papperspengar. Matcher som startar inom 24 timmar från analysen.

**Körningar (UTC):** analys 08:00 (dagens spel), skanning 12:00 och 17:30 (loggar jämförelser och uppdaterar CLV). En liga hämtas bara om den har match inom 36 timmar; den kontrollen kostar inga anrop. Har analysen uteblivit kör nästa skanning den.

**Budget:** hockeyn går före. Fotbollen hämtar bara om anropen som blir kvar räcker till hockeyns 11 körningar per återstående dag plus reserven på 10.

**Uppföljning:** CLV mot det rättvisa priset vid sista hämtningen före avspark, samma kriterium som hockeyn (positiv CLV med 95 % KI över noll på minst 300 ben, räknat per sport). Automatisk rättning av spelen (vinst/förlust) byggs i nästa steg.

Räknas som variant 25.

---

## 21. Förregistrering: prövning av principen på historiska fotbollsodds (2026-11-28, innan datan analyserats)

**Fråga:** håller principen bakom Dagens spel? Alltså: när ett vanligt spelbolag ger minst 3 % mer än Pinnacles rättvisa pris, slår spelet då slutpriset och ger det plus över tid?

**Data:** football-data.co.uk (fritt för privat bruk, anges som källa). Championship (E1), Ligue 1 (F1) och La Liga (SP1), säsongerna 2019/20–2025/26. Filerna har matchresultat och odds insamlade vid samma tidpunkt före matchen för flera bolag, samt slutodds. Unibet och ATG finns inte i datan. Som vanliga bolag används Bet365 och Bwin, som är stora bolag av samma typ. Resultatet säger alltså något om principen, inte om just Unibet och ATG.

**Regel som prövas (samma som avsnitt 20):**
- Rättvist pris = Pinnacles odds före match (PSH/PSD/PSA) utan marginal (Shin).
- Spelbart pris = bästa odds av Bet365 och Bwin före match.
- Ett utfall godkänns om väntevärdet är minst +3 % och det klarar Benjamini–Hochberg (FDR 0,20, osäkerhet 1,5 procentenheter) över den matchdagens alla utfall i de tre ligorna.
- Varje godkänt utfall spelas med en enhet.

**Det som mäts:**
1. CLV: spelat odds × Pinnacles rättvisa slutsannolikhet − 1 (PSCH/PSCD/PSCA, Shin). Medel med 95 % KI (bootstrap över matchdagar).
2. Avkastning (ROI) med samma KI.
3. Samma två mått för utfall med odds 1,75–2,50 (det intervall singlarna i Dagens spel använder), och per liga. De räknas som sekundära och korrigeras inte var för sig.

**Tolkning, bestämd i förväg:**
- Principen får stöd om CLV är positiv med nedre KI-gräns över 0.
- Den får starkt stöd om även ROI har nedre KI-gräns över 0.
- Är CLV inte skild från 0 håller principen inte i den här datan.

Räknas som variant 26. Samma data används senare för att bygga och testa en egen fotbollsmodell, med egen förregistrering.

---

## 22. Förregistrering: egen fotbollsmodell (2026-11-28, innan modellen byggts eller testats)

**Mål:** en lagmodell för 1X2 i Championship, Ligue 1 och La Liga som (a) är kalibrerad på matcher den inte sett och (b) prövas ärligt mot marknaden. Modellen ska användas som kontroll i Dagens spel för fotboll ("modellen får inte säga emot"), på samma sätt som i hockeyn.

**Data:** football-data.co.uk, säsongerna 2015/16–2025/26. Per match: mål, skott, skott på mål, hörnor och Pinnacles odds före match och vid stängning.

**Indata per match (bara från tidigare matcher, aldrig matchen själv):**
- Elo-rating per lag med hemmafördel och målskillnadsvikt. Ratingen följer med mellan säsonger; nya lag i ligan börjar på nivån för ligans svagaste lag.
- Form: tidsviktade snitt per lag (senaste matcherna väger tyngst) av målskillnad, skott på mål för och emot, skott för och emot samt hörnor för och emot.
- Liga.

**Modell:** multinomial logistisk regression på skillnaden hemma minus borta i indata. Walk-forward: inför varje testsäsong tränas modellen om på alla tidigare säsonger.

**Testperiod:** säsongerna 2021/22–2025/26. De första sex säsongerna används bara för träning.

**Det som mäts på testperioden:**
1. Log loss mot en basnivå (ligans andelar 1/X/2 i träningsdatan). Krav: övre gränsen i 95 % KI för skillnaden under 0, snittprognosen per utfall inom 1,0 procentenhet och ECE högst 0,02. Klaras det får modellen användas som kontroll.
2. Log loss mot Pinnacles rättvisa slutpris. Det redovisas rakt. Ingen förväntan om att modellen slår marknaden.
3. Tillför modellen något utöver marknaden? En blandning av marknadens pris före match och modellens prognos, med vikt skattad på tidigare säsonger, jämförs med marknaden ensam. Bara om blandningen är bättre med övre KI-gräns under 0 får modellen användas till mer än kontroll.
4. Ablation per statistikgrupp (skott på mål, skott, hörnor, målform): en grupp behålls bara om modellen blir bättre med den, med nedre KI-gräns över 0 för förbättringen och Benjamini–Hochberg (FDR 0,20) över grupperna. Annars används Elo ensam plus de grupper som klarat sig.

KI tas fram med bootstrap över matchdagar. Räknas som variant 27 (plus en per ablation).

**Resultat (2026-11-28, 6 264 testmatcher, säsongerna 2021/22–2025/26):**
- Ablation: skott på mål och skott behålls (förbättring +0,0038 och +0,0036 i log loss, KI över 0). Målform och hörnor behålls inte.
- Slutlig modell (Elo + skott på mål + skott): log loss 1,0143 mot basnivåns 1,0719, största avvikelse 0,4 procentenheter, ECE 0,007. Godkänd som kontroll.
- Mot marknaden: modellen 1,0130, Pinnacle före match 1,0005, Pinnacle vid stängning 0,9996. Marknaden är klart bättre (KI för skillnaden +0,009 till +0,017).
- Blandning marknad + modell: bästa vikt för modellen blev 0 varje säsong. Modellen tillför inget utöver marknaden.

**Följd:** modellen används bara som kontroll i fotbollens Dagens spel: ett ben godkänns inte om modellens sannolikhet ligger mer än 3 procentenheter under det rättvisa priset, och inte heller om modellen saknas för matchen. Det ersätter "ingen modellkontroll" i avsnitt 20. Lagnamn paras ihop mellan källorna med en fast lista och en strikt normalisering; går ett lag inte att avgöra entydigt får matchen ingen prognos.

---

## 23. SHL och Liiga som bevakning, fynd i realtid och notiser (2026-11-28, innan något hämtats)

**Användarens beslut:** lägg till SHL och Liiga på hockeysidan på samma sätt som fotbollsligorna, och visa fynd så snabbt som möjligt.

**SHL och Liiga (bevakning, inga spel):**
- Odds från The Odds API, marknaden `h2h`, samma 8 bolag. En liga hämtas bara om den har match inom 36 timmar. Två hämtningar per dag (12:30 och 16:30 UTC). NHL går före i anropsbudgeten.
- Bara direkta jämförelser: Unibet/ATG:s 1X2 jämförs med de skarpa referensernas 1X2 om de har samma marknad. Ingen härledning ur vinnarmarknaden, eftersom vi saknar modell för andelen oavgjorda i de ligorna.
- Vi har ingen egen modell för SHL och Liiga. Därför skapas inga spel där. Utfall som klarar +3 %, Benjamini–Hochberg, färskhet och referensernas spridning visas som "fynd" och mäts, men räknas inte som Dagens spel.

**Fynd vid skanningar ("Just nu"), alla sporter:**
- Varje hämtning (analys, uppdatering, skanning) sparar alla jämförelser. Utfall som klarar kraven vid den senaste hämtningen och vars match inte har startat visas överst på sidan som "Just nu".
- Mätning: för varje utfall som någon gång klarat kraven räknas CLV = oddset första gången det klarade kraven × det rättvisa priset vid sista hämtningen före matchstart − 1. Bara fynd med minst en senare hämtning före start räknas. Samma kriterium som tidigare: positiv CLV med 95 % KI över noll på minst 300 fynd.
- Fynd är information. Systemets egna spel väljs fortfarande bara vid analys och uppdatering (avsnitt 15 och 20). Om fynden visar positiv CLV efter minst 30 dagar får reglerna för när spel väljs ändras, som en ny variant.

**Notiser:** om hemligheten `NTFY_TOPIC` finns skickas en pushnotis (via ntfy.sh) första gången ett utfall klarar kraven. Notisen innehåller match, spel, bolag, odds och värde, inga personuppgifter.

**Fotbollens hämtningar** minskas till två per dag (08:00 analys, 17:30 skanning) för att rymma SHL och Liiga.

Räknas som variant 28.

**Tillägg efter första hämtningen för SHL och Liiga (2026-11-28, inga fynd har setts):** Pinnacle ger bara vinnarmarknaden (inklusive förlängning) för SHL och Liiga i den vanliga hämtningen, medan de svenska bolagen ger 1X2. Ingenting gick därför att jämföra. Ändring:
- Kandidater tas fram med härledningen i avsnitt 14 och en antagen andel oavgjorda på 24 % (ett antagande; vi har ingen egen data för de ligorna).
- För högst två matcher per hämtning där ett utfall visar minst +1,5 % mot det härledda priset hämtas Pinnacles 1X2 direkt (1 anrop per match), om budgeten tillåter.
- Ett utfall räknas som fynd bara om det klarar kraven mot Pinnacles direkta pris. Härledda priser visas men godkänns aldrig i de här ligorna.

---

## 24. Unibet-filerna mot Pinnacle: vinnare, totalmål och handikapp (2026-11-28, innan något jämförts)

**Bakgrund:** Unibets matchfiler innehåller vinnare inklusive förlängning, totalmål inklusive förlängning och handikapp (puck line) inklusive förlängning. Det är samma marknader som Pinnacle har i The Odds API (`h2h`, `totals`, `spreads`). De kan alltså jämföras marknad mot marknad, utan vår egen modell. Målmarknadsmodellen klarade inte kraven (avsnitt 19), så det här är den väg som återstår för de marknaderna.

**Regel:**
- När matchfiler laddas upp hämtas Pinnacle, Betfair och Matchbook för NHL med marknaderna `h2h`, `totals` och `spreads` (3 anrop), om budgeten tillåter.
- Rättvist pris = medel av de skarpa referenserna utan marginal (Shin), enligt avsnitt 15. Bara linjer som finns hos både Unibet och Pinnacle jämförs (samma totalmålslinje, samma handikapp).
- Ett utfall är ett fynd om Unibets odds ger minst +3 % och det klarar Benjamini–Hochberg (FDR 0,20) över alla utfall som jämförs i uppladdningen, och referenserna inte är oense (avsnitt 15).
- Vinnare: vår NHL-modell får inte säga emot (som i avsnitt 11). Totalmål och handikapp: ingen modellkontroll, eftersom våra modeller för dem inte är godkända.
- Fynden visas under "Hela marknaden från Unibet". De läggs inte i systemets pappersbok i den här versionen och mäts inte mot slutpriset än; det byggs om jämförelsen visar sig ge fynd.

**Förbehåll:** Unibets odds är från ögonblicket filen sparades, Pinnacles från uppladdningen. Ligger det lång tid emellan kan ett fynd bero på att marknaden har rört sig. Ladda upp direkt efter att filerna sparats.

Räknas som variant 29.

**Tillägg till avsnitt 21 (2026-11-28, innan något räknats): fler bolag.** Samma data och samma regel, men det spelbara priset är marknadens högsta odds före match (kolumnerna MaxH/MaxD/MaxA, det bästa priset bland alla bolag källan följer) i stället för det bästa av Bet365 och Bwin. Frågan är om fler bolag ger fler fynd och om de håller mot slutpriset. Förbehåll: i "högsta odds" ingår bolag som inte går att spela hos från Sverige och troligen Pinnacle självt, så resultatet är en övre gräns. Datan har nu använts tre gånger; resultatet redovisas som vägledning och räknas som variant 30.

**Resultat av tillägget (2026-11-28, 8 213 matcher med alla odds, 24 639 utfall):**
- Med marknadens högsta odds hade 1 124 utfall (4,6 %) minst +3 % mot Pinnacles rättvisa pris, mot 0,6 % med bara Bet365 och Bwin. De slog slutpriset: CLV +3,3 % (KI +2,5 till +4,0 %). ROI −2,0 % (KI −13,8 till +10,7 %), alltså ingen slutsats om vinst. Snittoddset var 5,2, så de flesta var skrällar.
- Med hela regeln (BH per matchdag): 18 utfall, CLV +6,7 % (KI +3,3 till +9,4 %), ROI utan slutsats.
- Utforskande, inte förregistrerat: i oddsintervallet 2,00–2,75 fanns 126 utfall med minst +3 % (0,5 % av utfallen, ungefär 18 per säsong i de tre ligorna), CLV +5,2 % (KI +3,7 till +6,7 %), ROI +2,4 % (KI −17 till +23 %). Med bara två bolag fanns 8 sådana utfall på elva säsonger.
- Antalet fynd minskar över tid (266 säsongen 2021/22, 50 säsongen 2025/26).

**Tolkning:** antalet bolag är den avgörande spaken. Med två bolag finns nästan inga fynd; med många bolag finns fynd som slår slutpriset. Att de också ger vinst är inte visat (för få spel), och "högsta odds" innehåller bolag som inte går att spela hos från Sverige.

---

## 25. Fler spelbara bolag, nya oddsintervall och två nivåer (2026-11-28, användarens beslut; inga spel har avgjorts)

**Bakgrund:** tillägget till avsnitt 21 visade att antalet bolag är den avgörande spaken. Användaren kan spela hos alla svenska bolag.

**1. Spelbara bolag:** Unibet, ATG, Betsson, BetMGM, Nya Expekt, LeoVegas och Svenska Spel (de svenska bolag som ryms i en hämtning tillsammans med Pinnacle, Betfair och Matchbook; högst 10 bolag kostar ett anrop). Bästa odds bland dem jämförs med det rättvisa priset. Bet365 finns inte som svenskt bolag i tjänsten. Om tjänsten avvisar ett bolagsnamn görs hämtningen om med den tidigare listan.

**2. Oddsintervall för systemets spel:** singel 1,20–2,00 och dubbel (två ben från olika matcher) 2,00–2,75. Ersätter intervallen i avsnitt 15. Gäller hockey och fotboll.

**3. Två nivåer:**
- **Fynd (strikt):** som förut: minst +3 %, Benjamini–Hochberg, färska odds, referenserna överens och modellen säger inte emot. Systemets spel väljs bara bland dessa.
- **Möjliga fynd:** samma krav utom Benjamini–Hochberg. De visas och mäts för sig (CLV från första gången utfallet klarade nivån till sista hämtningen före start) men blir inte systemets spel.
- Efter datainsamlingen avgör mätningen om möjliga fynd håller. En ändring av vad som blir spel kräver ny förregistrering.

**4. Notiser** skickas för båda nivåerna och anger vilken nivå det gäller.

**Följd för mätningen:** jämförelserna före den här ändringen gjordes med två bolag. Datainsamlingen på 2–3 veckor räknas från den första hämtningen med den nya bolagslistan.

Räknas som variant 31.

---

## 26. Tät skanning med månadens överskott (2026-11-28; skrivet innan någon tät skanning körts)

**Bakgrund:** kvoten hos The Odds API nollställs vid månadsskiftet, och anrop som inte använts går förlorade. Användaren vill ha fynd inom minuter, vilket annars kräver betalnivån. Överskottet ger ett gratis prov på hur mycket tätare hämtningar ger.

**Regel:**
- Överskott = anrop kvar − reserven (10) − 30 anrop per återstående dag i månaden (dagens inräknad). De 30 täcker allt som redan är planerat: NHL, fotboll, SHL och Liiga. Den täta skanningen får aldrig använda mer än överskottet.
- Körs bara mellan 12:00 och 04:00 UTC, och bara de sista dagarna i månaden (schemat går dag 28–31).
- Takten anpassas så att överskottet räcker månaden ut: minsta avstånd mellan två hämtningar = fönstrets återstående minuter × uppskattad kostnad per runda (4 anrop) ÷ överskottet, dock minst 15 minuter.
- En runda hämtar bara sporter och ligor som har en match inom 8 timmar.
- Är kvoten okänd hämtas ingenting.

**Vad som inte ändras:** kraven för fynd och möjliga fynd, valet av spel och alla intervall. Den täta skanningen skapar inga spel; den loggar jämförelser, uppdaterar CLV och aviserar, precis som en vanlig skanning.

**Vad som mäts:** samma som i avsnitt 23 och 25 ("Höll fynden?" för båda nivåerna). Vid uppföljningen redovisas dessutom, för sig, hur många fynd som bara syntes i de täta hämtningarna (alltså inte vid de ordinarie tiderna) och hur länge ett fynd låg kvar. Det är underlaget för beslutet om betalnivån.

**Begränsning att komma ihåg:** provet omfattar några få dagar i slutet av varje månad. Det är ett litet urval, och resultatet ska läsas med osäkerhetsintervall.

Räknas inte som en ny variant: inga regler för vad som godkänns ändras.

---

## 27. Faktorbank för fotbollsmodellen (2026-11-28; skrivet innan någon ny faktor beräknats eller testats)

**Användarens beslut:** all statistik som går att få fram gratis ska in i modellerna, för NHL och de tre fotbollsligorna, och varje faktor ska prövas. Statistiken används bara i modellerna, inte som nya vyer.

**Kartläggning av gratiskällor (2026-11-28):**
- football-data.co.uk (har vi): utöver mål, skott, skott på mål och hörnor finns fouls, gula och röda kort, domare (bara Championship) och avsparkstid. xG finns bara för säsongen 2026/27; det är för lite för att validera och prövas när minst två hela säsonger finns.
- football-data.org gratis: bara spelschema och tabeller. Startelvor, trupper och matchstatistik kostar från 29 euro per månad. Används inte nu.
- Startelvor, skador och spelarstatistik för fotboll finns inte i någon gratiskälla som vi får använda automatiskt. FBref begränsar robotar hårt, Understat svarade inte, och API-Footballs gratisnivå saknar pågående säsong.
- NHL: det öppna API:et har spelhändelser, byten och spelarloggar. Prövas i ett eget avsnitt.

**Faktorer som prövas (var och en som tillägg till dagens modell: Elo + skott på mål + skott).** Allt räknas bara från tidigare matcher. Om inget annat sägs är faktorn hemmalagets värde minus bortalagets, och formen är tidsviktad med halveringstid 8 matcher som förut.
1. `kort`: form i kort (gula + 2 × röda), netto mot motståndaren.
2. `fouls`: form i fouls, netto.
3. `vila`: dagar sedan förra ligamatchen, högst 14.
4. `tabell`: poäng per match den här säsongen (0 innan laget spelat 3 matcher).
5. `hemmaborta`: hemmalagets form i poäng på hemmaplan minus bortalagets form i poäng på bortaplan.
6. `kortform`: form i poäng med halveringstid 3 matcher.
7. `effektivitet`: mål minus förväntade mål ur skott på mål (ligans löpande utdelning per skott på mål), netto för och emot. Mäter tur eller skicklighet i avsluten.
8. `anfall_forsvar`: skott på mål framåt och skott på mål emot som två separata faktorer i stället för ett netto.
9. `nykomling`: laget fanns inte i ligan säsongen innan.
10. `inbordes`: tidigare möten mellan lagen (krympt mot noll när mötena är få).
11. `jamnhet`: avståndet i Elo oavsett riktning, och dess kvadrat. Ska fånga att jämna matcher oftare slutar oavgjort.
12. `oavgjort`: lagens sammanlagda andel oavgjorda matcher (form).
13. `malsnitt`: lagens sammanlagda antal mål per match (form).

**Krav (samma som avsnitt 22, punkt 4):** en faktor behålls bara om log loss blir bättre med den än med dagens modell, med nedre gränsen i 95 % KI över 0 (bootstrap över matchdagar) och Benjamini–Hochberg (FDR 0,20) över alla 13. Den nya modellen = dagens modell plus de faktorer som klarar sig. Den måste sedan klara samma kalibreringskrav som förut (övre KI-gräns mot basnivån under 0, snittprognos inom 1,0 procentenhet, ECE högst 0,02), annars behålls dagens modell.

**Redovisas rakt, oavsett utfall:** log loss mot Pinnacles pris före match och vid stängning, och om en blandning av marknad och modell slår marknaden ensam (samma metod som förut).

**Svaghet som ska stå med:** testsäsongerna 2021/22–2025/26 har redan använts en gång för att välja faktorer. En andra omgång på samma data ökar risken att något klarar sig av slump. Därför (a) räknas alla 13 som egna varianter med BH över hela omgången, och (b) redovisas den nya modellen mot den gamla även på säsongen 2026/27, som inte använts i något tidigare test. Den säsongen är kort, så det är en rimlighetskontroll och inget bevis.

**Vad som inte ändras:** reglerna för fynd och spel. Modellen fortsätter att användas bara som kontroll, om inte blandningstestet visar något annat.

Räknas som varianterna 32–44.

**Resultat (2026-11-28, 6 264 testmatcher):** ingen av de 13 faktorerna klarade kravet. Störst var inbördes möten (+0,0010 i log loss, KI −0,0002 till +0,0020, p 0,045), som inte klarar Benjamini–Hochberg. Modellen är oförändrad (Elo + skott på mål + skott). Blandningsvikten mot marknaden är fortfarande 0. Eftersom ingen faktor behölls finns inget att kontrollera på den orörda säsongen. Tabell i `docs/backtest-resultat.md`, version 8.

**Följd:** den fria lagstatistiken är uttömd för fotbollen. Avståndet till marknaden (0,0125 i log loss) är mer än tio gånger större än den största enskilda faktorn. Nästa möjliga steg kräver data vi inte har gratis: startelvor, skador och spelarstatistik (football-data.org från 29 euro per månad, eller API-Footballs betalnivå). Det beslutet är användarens.

---

## 28. Faktorbank för NHL-modellen (2026-11-28; skrivet innan någon ny faktor beräknats eller testats)

**Bakgrund:** samma beslut som avsnitt 27. Ablationen i steg 2 prövade form i xG, skott, PP/BP, målvakt och skador; ingen klarade kravet. MoneyPucks matchfil har mycket mer statistik per lag och match som aldrig prövats.

**Faktorer som prövas (var och en som tillägg till dagens modell v2: vila, resor, målform, med kalibrering).** Allt räknas bara från lagets tidigare matcher, tidsviktat med halveringstid 10 matcher som övriga formmått, och går in som hemmalagets värde minus bortalagets.
1. `xg_5v5`: xG framåt och bakåt i spel fem mot fem, justerat för ställning och hemmaplan.
2. `farliga_lagen`: xG framåt och bakåt från farliga lägen.
3. `puckinnehav`: skottförsök framåt och bakåt, justerade för ställning.
4. `tekningar`: andel vunna tekningar.
5. `utvisningar`: utvisningar för och emot.
6. `fysiskt`: tacklingar för och emot.
7. `puckvard`: brytningar och puckförluster.
8. `avslutstur`: mål minus xG framåt, och insläppta mål minus xG bakåt.
9. `returer`: xG på returer framåt och bakåt.
10. `blockerade`: blockerade skott för och emot.
11. `stallning`: andel tagna poäng den här säsongen (0 innan laget spelat 5 matcher).
12. `hemmaborta`: hemmalagets form i hemmamatcher mot bortalagets form i bortamatcher (vinst = 1).
13. `svit_plats`: hemmalagets antal raka hemmamatcher plus bortalagets antal raka bortamatcher före matchen.
14. `tidszon`: tidszoner laget rest österut respektive västerut sedan förra matchen (0 om mer än 4 dagar gått).

**Krav (samma som steg 2):** log loss för den kalibrerade sannolikheten på samma osedda matcher som förut (från 2025-10-01), parvis test. En faktor behålls bara om förbättringen har nedre KI-gräns över 0 och klarar Benjamini–Hochberg (FDR 0,20) över alla 14. Den nya modellen = v2 plus de faktorer som klarar sig.

**Svaghet som ska stå med:** testperioden har använts flera gånger förut (v1, v2, ablationen i steg 2 och målmarknaderna). Det finns ingen orörd NHL-period av någon storlek. Klarar en faktor kravet ska den därför först följas framåt på nya matcher innan modellen på matchdagen byts; den här omgången kan bara peka ut kandidater.

Räknas som varianterna 45–58.

**Resultat (2026-11-28, 1 711 testmatcher):** ingen av de 14 faktorerna klarade kravet, och det finns inga kandidater att följa framåt. Störst var puckinnehav (+0,0026 i log loss, KI −0,0017 till +0,0066, p 0,12). Tio av fjorton gjorde modellen något sämre. Modellen är oförändrad v2. Tabell i `docs/backtest-resultat.md`, version 9.

**Följd för avsnitt 27 och 28 tillsammans:** 27 nya faktorer ur fri lagstatistik är prövade i två sporter, och ingen gav en mätbar förbättring. Mer lagstatistik är inte vägen till felodds. Det som återstår att pröva är sådant marknaden kan vara långsam på: (a) sena besked om målvakt, kedjor och startelva (tidpunkten, inte statistiken), (b) spelarmarknader, där priserna är mjukare och där vår modell hittills bara är validerad mot en enkel basnivå, och (c) bolag som hänger efter, vilket skanningarna redan mäter.

---

## 29. Systemets upplägg inför provperioden (2026-11-28, användarens svar på tolv frågor; skrivet innan något av det byggts)

**Användarens svar:**
- Mål: både strikta systemspel och underlag för egna spel.
- Insats med riktiga pengar: 100–1 000 kr beroende på spelet. Antal spel: få men starka, 0–3 per vecka.
- Provperiod: 2,5 veckor med papperspengar, som börjar först när systemet är helt klart. Användaren kan lägga små egna spel under tiden. Ser provet bra ut följer en testperiod med riktiga pengar. Systemet lägger aldrig spel.
- Marknader: i princip hela marknaden: vinnare och 1X2, spelarspel, totalmål och handikapp, dubblar, och särskilt skott på mål i match (hockey).
- Bolag: konto hos Unibet, ATG, Svenska Spel och LeoVegas; Betsson, BetMGM och Nya Expekt ordnas. Alla sju räknas som spelbara.
- Fler ligor: bara om kvaliteten och träffsäkerheten är densamma eller bättre.
- Tider då användaren kan agera: söndag–torsdag 10:00–22:30, fredag–lördag 10:00–24:00 (svensk tid).
- Uppladdning av Unibets filer: varje dag, om det går på högst 2–3 minuter för alla ligor.
- Möjliga fynd: egen pappersbok, skild från systemets spel.
- Modellens spärr: mät först, bestäm sedan. Spel som modellen stoppar loggas för sig.
- Visning och notiser: bara spel inom användarens odds, förslag på insats, kort motivering och lägsta odds att acceptera.

**Regler som följer av svaren (förregistrerade):**
1. **Visning och notiser** gäller bara utfall inom användarens odds: 1,20–2,00 (singel) eller över 2,00 till 2,29 (kan bara ingå i en dubbel; 2,29 = 2,75 ÷ 1,20). Utfall utanför sparas och mäts som förut men visas inte under "Just nu" och aviseras inte.
2. **Notiser skickas bara under användarens tider.** Ett utfall som klarar kraven utanför tiderna aviseras vid första hämtningen inom tiderna om det fortfarande klarar kraven.
3. **Lägsta odds att acceptera** = 1,03 ÷ den rättvisa sannolikheten, alltså det odds där värdet är precis +3 %.
4. **Förslag på insats (papperspengar):** möjligt fynd 100 kr, fynd 200 kr, fynd med minst +8 % 300 kr. Det är en enkel trappa och ingen Kelly-beräkning. Ingen kant är visad än, och trappan ska utvärderas efter provperioden. Verkliga insatser bestämmer användaren själv.
5. **Stoppade av modellen:** utfall som klarar +3 %, Benjamini–Hochberg och referenskravet men faller på modellkontrollen sparas med egen markering och mäts mot slutpriset på samma sätt som fynden. Är deras CLV lika bra som fyndens har spärren inget stöd; det avgörs efter provperioden och kräver då ny förregistrering.
6. Kraven för fynd och valet av systemets spel ändras inte.

**Återstår innan provperioden kan börja:**
- (a) Pappersbok för möjliga fynd, med rättning.
- (b) Skott på mål i match och per lag (NHL): egen modell, validerad på samma sätt som spelarlinjerna.
- (c) Spelarspel mot ett skarpt marknadspris: engångstest av vilka bolag som har spelarspel för NHL i The Odds API.
- (d) Uppladdning på 2–3 minuter: en översiktsfil per liga varje dag, plus matchfiler bara för de matcher systemet pekar ut. Kräver att översiktsfilen prövas mot en riktig fil.
- (e) Fler ligor: prövas på historiken liga för liga (andel fynd och CLV mot slutpriset). En liga läggs bara till om den är minst lika bra som dagens tre.

---

## 30. Provperiodens pappersböcker (2026-11-28, användarens beslut; skrivet innan boken byggts)

**Användarens beslut:** under provperioden läggs 100 kr papperspengar automatiskt på varje spel systemet hittar, så att resultatet i procent kan läsas av efter 2,5 veckor. Det ersätter trappan 100/200/300 kr i avsnitt 29, punkt 4: insatsen är 100 kr rakt av.

**Två böcker, redovisade var för sig:**
- **Systemets spel:** som förut. Dagens spel (högst 3 per dag och sport, singel 1,20–2,00 eller dubbel 2,00–2,75, bara fynd) med 100 kr per spel.
- **Fyndboken:** varje utfall läggs som en singel på 100 kr första gången det klarar nivån möjligt fynd (dit hör också fynden) inom användarens odds 1,20–2,29, till oddset och hos bolaget vid den hämtningen. Ett utfall läggs bara en gång. Matchen får inte ha startat. Boken redovisas totalt och uppdelad på nivån vid första tillfället (fynd eller möjligt fynd).

**Rättning:** NHL mot NHL:s resultat (vinnare inklusive förlängning respektive 1X2 i ordinarie tid). Fotboll mot football-datas resultat. SHL och Liiga har ingen resultatkälla; de spelen står kvar som öppna och mäts bara mot slutpriset.

**Mått efter provperioden:** antal spel, resultat i kronor, avkastning i procent av insatt belopp och CLV, med 95 % KI (bootstrap över dagar). Med så få spel som 2,5 veckor ger kommer intervallet att vara brett; CLV är det mått som går att läsa först.

**Provperioden** börjar dagen efter att delarna i avsnitt 29 är klara och pågår i 18 dagar. Startdatumet står i `felodds/pappersbok.py`.

## 31. Engångstest: spelarspel för NHL hos andra bolag i The Odds API (2026-11-28, före hämtningen)

Syfte: se om det finns ett skarpt jämförpris för spelarspel, så att Unibets spelarodds kan jämföras med marknaden och inte bara med vår modell. En kommande NHL-match hämtas med marknaderna `player_shots_on_goal`, `player_points`, `player_goals` och `player_assists` hos Pinnacle och nio amerikanska bolag (högst 10 bolag = 4 anrop). Inga spel skapas. Resultatet avgör bara om en jämförelse går att bygga; hur den i så fall ska se ut förregistreras för sig.

## 32. Fler fotbollsligor: prövning liga för liga (2026-11-28, före körningen)

**Användarens krav:** en liga läggs bara till om kvaliteten är minst lika bra som i dagens ligor.

**Data:** football-data.co.uk, säsongerna 2019/20–2024/25 (Pinnacles odds i källan är opålitliga från juli 2025). 17 ligor: dagens tre (Championship, Ligue 1, La Liga) och 14 kandidater (Premier League, Bundesliga, Serie A, Eredivisie, Primeira Liga, La Liga 2, 2. Bundesliga, Serie B, Ligue 2, League One, skotska Premiership, Belgien, Turkiet, Grekland). Allsvenskan finns bara med slutodds i källan och går därför inte att pröva.

**Mått per liga:** utfall där marknadens högsta odds ger minst +3 % mot Pinnacles rättvisa pris före match, inom användarens odds 1,20–2,29. Andel sådana utfall, CLV mot Pinnacles slutpris med 95 % KI (bootstrap över matchdagar) och ROI.

**Krav för att en liga ska räknas som minst lika bra:** nedre KI-gränsen för CLV över 0, och CLV i punkt minst lika hög som dagens tre ligor tillsammans. Ligorna rangordnas; inget läggs till utan att anropsbudgeten räcker (varje liga kostar ett anrop per hämtning). Samma förbehåll som i avsnitt 21: "högsta odds" omfattar bolag som inte går att nå från Sverige och är en övre gräns.

Räknas som variant 59.

## 33. Skott på mål i match och per lag, NHL (2026-11-28, före modellen)

**Mål:** en modell för lagens skott på mål i ordinarie tid plus förlängning, som får flagga Unibets linjer för skott på mål (per lag och totalt) först när den klarat samma sorts krav som spelarlinjerna.

**Modell:** förväntade skott för ett lag = ligasnitt × lagets skottstyrka framåt × motståndarens skottstyrka bakåt × hemmafaktor, där styrkorna är tidsviktade snitt av tidigare matcher (halveringstid 15 matcher, krympta mot ligasnittet med 5 matchers vikt). Antalet skott antas följa en negativ binomialfördelning vars spridning skattas på träningsdelen. Matchens total = summan av lagens, med korrelationen skattad på träningsdelen.

**Test:** walk-forward på samma matcher som övriga NHL-test (från 2025-10-01), modellen ser bara tidigare matcher. Linjer: per lag 26,5–32,5 och totalt 54,5–62,5 (heltalssteg).

**Krav per linje (som för spelarlinjerna):** log loss bättre än basnivån (ligans andel över linjen i träningsdelen) med övre KI-gräns under 0, och kalibrering: snittprognosen inom 2,0 procentenheter från utfallet. Benjamini–Hochberg (FDR 0,20) över alla linjer. Bara linjer som klarar sig får flaggas, och bara mot Unibets odds i uppladdade filer.

**Svaghet:** basnivån är enkel. Att slå den visar att modellen är användbar, inte att den slår spelbolagets linje. Det mäts framåt med CLV.

Räknas som variant 60 (plus en per linje).

**Tillägg till avsnitt 33 (2026-11-28, innan modellen körts):** Unibets riktiga filer visar att linjerna per lag ligger mellan 22,5 och 32,5 och matchens total kring 52,5, allt inklusive förlängning. Testet omfattar därför linjerna 22,5–32,5 per lag och 50,5–60,5 för totalen (11 + 11 linjer), i stället för de intervall som stod ovan.

**Resultat avsnitt 33 (2026-11-28, 1 711 testmatcher):** alla 11 linjer per lag och 9 av 11 linjer för matchens total klarade kraven; 51,5 och 54,5 föll på kalibreringen. Modellen är inkopplad i `matchdag.py` (familjerna `shots_team` och `shots_total`, `flagging.VALIDATED_SKOTT`) och rättas automatiskt mot summan av spelarnas skott. Osäkerheten per spel sätts till 5 procentenheter som tumregel. Första provet mot Unibets riktiga filer visade stora skillnader mot Unibets linjer (15 av 66 utfall med minst +3 %); om det är värde eller information vi saknar avgörs av provperioden. Tabell i `docs/backtest-resultat.md`, version 10.

**Resultat avsnitt 31 (2026-11-28 23:59 UTC, NY Rangers–Calgary, 4 anrop, 450 kvar):** Pinnacle har spelarspel för NHL i tjänsten: skott på mål (16 spelare), poäng (15) och assist (15), men inte mål. DraftKings, BetOnline, ESPN Bet, BetMGM, FanDuel, BetRivers och Bovada har också spelarspel. Det finns alltså ett skarpt jämförpris för Unibets spelarodds. Kostnad: ett anrop per marknad och match, alltså 3 anrop per match för Pinnacles tre marknader. Tio matcher en kväll kostar 30 anrop, vilket inte ryms i gratiskvoten vid sidan av det övriga; en eller två matcher per dag ryms. Hur jämförelsen ska byggas förregistreras för sig.

**Resultat avsnitt 32 (2026-11-29, 35 871 matcher):** dagens tre ligor tillsammans gav 127 utfall inom användarens odds på sex säsonger, CLV +4,5 % (KI +3,3 % till +5,7 %). Fem kandidater klarar kravet: Serie A (+5,5 %, 52 utfall), Eredivisie (+5,5 %, 26), skotska Premiership (+5,2 %, bara 10 utfall), Bundesliga (+5,0 %, 57) och Turkiet (+4,8 %, 48). Premier League klarar inte kravet (+3,6 %). Skillnaderna mellan ligorna ryms inom osäkerheten. Tabell i `docs/backtest-resultat.md`, version 11.

**Följd:** inget läggs till nu, enligt förbehållet om anropsbudgeten: varje liga kostar ett anrop per hämtning, och gratiskvoten räcker inte till fler utan att dagens ligor blir lidande. Dessutom är fotbollsmodellen bara validerad för dagens tre ligor, så nya ligor skulle bara kunna bevakas (som SHL och Liiga) tills modellen prövats även där. Serie A och Bundesliga står först i tur om användaren går över till betalnivån.

**Provperioden (avsnitt 30)** börjar 2026-11-30 och pågår till och med 2026-12-17. Klart: fyndboken med rättning (a), skott på mål (b), spelartestet (c), snabbflödet för uppladdning (d) och ligaprövningen (e). Inte verifierat mot riktig data än: översiktsfilens format (snabbflödet tål avvikelser, men det är inte provat mot en riktig fil) och skottmarknadernas flaggor mot verkliga utfall. Inte byggt: jämförelsen av Unibets spelarodds mot Pinnacles (möjlig enligt spelartestet, kräver 3 anrop per match).

---

## 34. Andra kartläggningen av gratiskällor (2026-11-29)

Användaren bad om en kontroll av om det finns mer statistik, uppställningar och startelvor att få gratis. Prövat genom att läsa källornas egna sidor och, där en öppen nyckel finns, med några få anrop.

**Går att använda:**
- **NHL:s öppna API** (har vi redan): `gamecenter/{id}/right-rail` ger strukna spelare och domare per match, `landing` ger målvakts- och spelarjämförelser inför matchen, och `boxscore` ger istid, skott, tacklingar och byten per spelare. Strukna spelare fylls i först nära nedsläpp (tom lista 16 timmar före, ifylld efter matchen). Inte inkopplat än.
- **apifootball.com, gratisplanen:** gäller Championship (och Ligue 2), med uppställningar, matchstatistik och spelare, 180 anrop per timme. Kräver en gratis nyckel som användaren registrerar. Inte provat: om den pågående säsongen ingår.
- **BALLDONTLIE, gratisnivån:** en liga, 5 anrop per minut. Ligue 1 och La Liga finns, inte Championship. Vad gratisnivån innehåller för fotboll står inte på sidorna. Kräver nyckel. Inte provat.

**Går inte att använda:**
- TheSportsDB (öppen nyckel, provad): visar en match per liga, inga uppställningar och högst fem statistikrader. För tunt.
- Sportmonks gratis: bara danska Superligaen och skotska Premiership.
- football-data.org gratis: bara spelschema och tabeller (avsnitt 27). API-Football gratis: inte den pågående säsongen.
- ESPN: Disneys villkor förbjuder automatisk hämtning. Natural Stat Trick: robots.txt stänger ute automatiska verktyg. FBref: hård begränsning av robotar. Flashscore: förbjudet.
- SHL och Liiga: ingen dokumenterad öppen källa hittad, och villkoren gick inte att läsa. Används inte.
- Understat och ClubElos API svarade inte vid kontrollen.

**Slutsats:** för NHL har vi i praktiken allt som finns öppet. För fotboll finns ingen gratiskälla som täcker alla tre ligorna med startelvor och skador. Det närmaste är apifootball.com för Championship, om användaren skaffar en gratis nyckel och ett prov visar att säsongen ingår.

**Resultat av provet mot apifootball.com (2026-11-29, hemligheten `APIFOOTBALL_KEY`, 8 anrop):** gratisplanen ger den pågående säsongen 2026/27 för **alla tre ligorna**, inte bara Championship. Startelva (22 spelare) och matchstatistik fanns för varje spelad match den senaste veckan: Championship 35 av 35, La Liga 14 av 14, Ligue 1 14 av 14. Med följer formation, målskyttar, kort, byten, domare, bollinnehav, skott på och utanför mål, hörnor och farliga anfall. Historik: startelvor finns för 2021, 2023 och 2025 men inte för 2019. Kommande matcher hade ingen startelva vid provet (36 timmar till 8 timmar före avspark); när den läggs in är inte känt. Ett anrop med datumintervall ger alla matcher i intervallet, så en hel säsong ryms i ett tiotal anrop (gräns: 180 per timme).

---

## 35. Startelvor i fotbollsmodellen (2026-11-29; skrivet innan historiken hämtats eller något beräknats)

**Bakgrund:** avsnitt 27 visade att fri lagstatistik inte gör fotbollsmodellen bättre, och att det marknaden vet och vi saknat främst är uppställningar. Nu finns startelvor från säsongen 2021/22 och framåt.

**Data:** apifootball.com, de tre ligorna, säsongerna 2021/22–2026/27: startelva, byten, formation och matchstatistik per match. Matcherna paras ihop med football-datas matcher på datum och lag.

**Faktorer som prövas (var och en som tillägg till dagens modell, Elo + skott på mål + skott).** Allt om en spelare räknas bara från lagets tidigare matcher. Faktorerna beskriver matchens startelva, som är känd ungefär en timme före avspark; testet mäter alltså vad modellen kan veta då, inte dagen innan.
1. `ordinarie`: andel av lagets ordinarie startspelare som startar. Ordinarie = startat minst 6 av lagets 10 senaste matcher. Hemma minus borta.
2. `rutin`: startelvans genomsnittliga antal starter under lagets 10 senaste matcher. Hemma minus borta.
3. `kontinuitet`: antal spelare i startelvan som också startade förra matchen. Hemma minus borta.
4. `malvakt`: startar lagets ordinarie målvakt (flest starter de 10 senaste)? Hemma minus borta.
5. `malskyttar`: andel av lagets mål de 10 senaste matcherna som gjorts av spelare i startelvan. Hemma minus borta.

**Krav:** samma som avsnitt 22 och 27: förbättring i log loss mot dagens modell med nedre KI-gräns över 0 (bootstrap över matchdagar) och Benjamini–Hochberg (FDR 0,20) över de fem. Test på säsongerna 2022/23–2025/26; 2021/22 används bara för att bygga upp spelarnas historik. Klarar någon faktor sig redovisas den nya modellen också mot Pinnacle (före match och vid stängning) och i blandningstestet.

**Förbehåll som ska stå med:**
- Pinnacles odds före match i football-data är tagna innan startelvan är känd, medan faktorerna förutsätter att den är känd. Jämförelsen mot priset före match gynnar därför modellen; jämförelsen mot slutpriset är den rättvisa.
- Testsäsongerna har använts förut (avsnitt 22 och 27).
- Även om en faktor klarar kravet byts modellen inte under provperioden (till och med 2026-12-17). Efteråt krävs att startelvan faktiskt går att hämta i tid före avspark, vilket inte är visat.

Räknas som varianterna 83–87.

---

## 36. Härledd 1X2 kalibreras mot Pinnacles egna 1X2-priser (2026-11-29, före provperiodens start; variant 88)

**Bakgrund:** användaren påpekade att underdogen ofta markeras i 1X2. Kontrollen av insamlad data (2026-11-28 till 2026-11-29, 684 NHL-utfall) visade:
- Andelen utfall med plusvärde stiger brant med oddset: 0,8 % vid odds 1,5–2,0, 17 % vid 2,3–3,0 och 34 % vid 3,0–4,5. Det är brus som förstärks av höga odds: samma osäkerhet i sannolikheten ger nästan dubbelt så stort utslag i värdet vid odds 3,3 som vid 1,8, och bästa odds av sju bolag drar uppåt. Benjamini–Hochberg har stoppat alla sådana utfall; inget har blivit spel.
- Härledningen (avsnitt 14) använder vår modells chans för oavgjort efter ordinarie tid, i snitt 23,9 %. Pinnacles direkta 1X2 (9 par av vinnarmarknad och 1X2 för 6 matcher) ger 21,5 % (spann 20,1–22,4 %). Härledda priser har därför legat cirka 1,2 procentenheter för lågt för båda lagens vinst i ordinarie tid, vilket underskattar värdet hos favoriter med cirka 2,5 %. Favoriter har alltså sällan nått gränsen +1,5 % som utlöser hämtning av det direkta priset.
- Marknadens lutning (hur mycket oftare favoriten vinner efter oavgjort) är 0,62 i de nio paren, mot antagna 0,4.
- Mot faktiska resultat (1 711 matcher) är härledningen med modellens egna tal välkalibrerad. Felet är alltså inte att den räknar fel mot utfallen utan att den inte efterliknar det pris den ska ersätta.

**Ändring i härledningen:** när det finns direkta par från minst 6 olika matcher de senaste 45 dagarna skattas två samband ur dem och används i stället för modellens tal:
- oavgjort D = d0 − d1 × |p − 0,5|, där p är hemmalagets chans i vinnarmarknaden (minsta kvadrat; d1 begränsas till 0–0,2);
- favoritens chans efter oavgjort q = 0,5 + k × (p − 0,5) (genom origo; k begränsas till 0,2–0,9).
D begränsas som förut till 18–26 %. Finns färre par gäller avsnitt 14 oförändrat. Paren fylls på av de direkta hämtningar som ändå görs för kandidater.

**Oförändrat:** kraven för fynd och möjliga fynd, osäkerheten för härledda priser (2,0 procentenheter) och att kandidater kontrolleras mot Pinnacles direkta pris.

**Visning och mätning (ingen regeländring):**
- I 1X2-raderna markeras bara fynd (grönt) och möjliga fynd (gult) inom användarens odds 1,20–2,29. Markeringen "plusvärde" för alla utfall med värde över noll tas bort; det var den som ringade in underdogar.
- Rutorna "Höll fynden?", "Höll de möjliga fynden?" och "Stoppade av modellen" mäter utfall inom användarens odds. Utfall utanför sparas som förut och redovisas för sig vid uppföljningen.

**Provperioden** börjar när användaren laddar upp första filerna, 2026-11-29 kl. 18:00 svensk tid, och pågår i 18 dygn till 2026-12-17 kl. 18:00. Det ersätter datumen i avsnitt 30.

**Tillägg till avsnitt 30 (2026-11-29, före provperiodens start): filboken.** Marknaderna i Unibets uppladdade filer (spelarspel, skott på mål, vinnare och 1X2 mot vår modell) hade bara den strikta nivån. En genomkörning av tolv riktiga filer gav 1 044 granskade marknader och 0 felodds; inget av de 15 skottspel som visade minst +3 % klarade Benjamini–Hochberg över alla marknader. Då ger provperioden inget svar på om skottmodellen och spelarmodellen håller mot Unibets linjer. Därför förs en tredje pappersbok:
- **Filboken** (`spelbok_mojliga.json`): varje utfall i en uppladdad fil läggs som singel på 100 kr första gången det uppfyller allt utom Benjamini–Hochberg, alltså validerad marknad och linje, minst +5 % mot vår modell och nedre gränsen för värdet över noll, inom oddsen 1,20–2,29. Nivån vid första tillfället sparas (felodds eller möjligt). Rättas automatiskt som övriga spel.
- Systemets spel ändras inte: bara felodds (med Benjamini–Hochberg) läggs i den ordinarie spelboken.
- Filboken mäter modellerna mot Unibets odds. Ett plus där visar inte en bevisad kant; det säger om modellerna är värda att pröva vidare mot ett skarpt pris.

**Resultat avsnitt 35 (2026-11-29, 4 898 testmatcher med startelva, säsongerna 2022/23–2025/26):** ingen av de fem faktorerna klarade kravet. Andel ordinarie −0,0003, rutin +0,00004, kontinuitet −0,0005, ordinarie målvakt −0,0004 och målskyttar i startelvan −0,0004 i log loss; alla intervall täcker noll eller ligger under. Fotbollsmodellen är oförändrad. Tabell i `docs/backtest-resultat.md`, version 12. Startelvorna (6 853 matcher) ligger kvar på grenen `data` under `data/fotboll_lineups/` och kan användas för en spelarviktad faktor senare; den kräver ny förregistrering.

---

## 37. Dubbel med ett fynd och en klar favorit; märkning av starka fynd (2026-11-29, före provperiodens start; användarens beslut)

**Användarens svar (2026-11-29):** spelarspel mot Pinnacle väntar. En dubbel får bestå av ett fynd och en klar favorit till rättvist pris. Bland spel med värde väljs det med högst värde först. Spel visas från +3 % och de med minst +5 % märks som starka.

**Dubbelregeln (tillägg till avsnitt 25):** utöver dubblar av två fynd får en dubbel bestå av
- ett **fynd** (alla krav, som förut), och
- ett **fyllnadsben**: ett utfall i en annan match med odds 1,20–1,45 hos ett spelbart bolag, där oddset ligger högst 1,0 % under det rättvisa priset (värde minst −1,0 %), referenserna är överens och vår modell inte säger emot.
Dubbelns sammanlagda odds ska ligga i 2,00–2,75 och dess sammanlagda värde vara minst +3 %. Fyllnadsbenet behöver inte klara Benjamini–Hochberg, eftersom det inte påstås ha värde.

**Det som ska stå med:** fyllnadsbenet tillför inget värde, bara risk. Dubbelns värde kommer helt från fyndet och blir något lägre än fyndets eget när fyllnadsbenet ligger under rättvist pris. Dubbeln har lägre träffchans än fyndet som singel. Den väljs därför i praktiken bara när fyndet inte ryms som singel (odds över 2,00) eller när ingen singel finns, eftersom valet går efter högst värde.

**Val bland kandidater (oförändrat):** högst nedre gräns för värdet först; vid lika går singeln före. En match används i högst ett spel per dag.

**Märkning:** fynd och möjliga fynd med minst +5 % mot det rättvisa priset märks "starkt" under "Just nu" och i notiserna. Märkningen ändrar inget i vad som blir spel; provperioden visar om nivån +5 % håller bättre än +3 %.

**Mätning:** dubblar med fyllnadsben redovisas för sig efter provperioden (antal, resultat och CLV per ben), så att det går att se vad fyllnadsbenet kostade.

Räknas som variant 89.

## 38. Fotbollens antalsmarknader, speltips med hög chans och nya provdatum (2026-11-29, användarens beslut; skrivet innan någon modell byggts eller testats)

Användarens svar 2026-11-29: (1) ett speltips ska ha både värde och hög chans att gå in; (2) fotbollen ska få samma bredd som hockeyn: hörnor, kort, skott, skott på mål och mål; (3) provet räknas 2026-11-30 till och med 2026-12-19 och bygget görs kvällen före; (4) alla matcher i de tre ligorna ska gå att ladda upp, användaren väljer själv vilka.

**A. Modell (varianterna 90–94, en per statistik: hörnor, kort, skott, skott på mål, mål).** Samma uppbyggnad som hockeyns skottmodell (avsnitt 33), en uppsättning per liga: lagets väntade antal = ligans snitt (hemma respektive borta) × lagets styrka framåt × motståndarens styrka bakåt. Styrkorna är tidsviktade snitt av tidigare matcher, krympta mot 1; nya lag börjar på 1. Antalet antas negativt binomialfördelat; spridningen k och korrelationen mellan lagen skattas ur tidigare matcher. Kort = gula plus röda enligt football-data. Halveringstid (8, 15 eller 30 matcher) och krympning (5 eller 10 matcher) väljs per statistik på säsongerna 2015/16–2020/21 efter lägst log loss för antalet; testsäsongerna används inte i valet, så valet räknas inte som varianter. Data: football-data.co.uk.

**B. Linjer.** Matchens total och per lag, alla halva linjer där andelen över i träningssäsongerna ligger mellan 15 och 85 %. För mål dessutom "båda lagen gör mål" (oberoende lag antas).

**C. Krav per linje (som avsnitt 33).** Testsäsonger 2021/22–2026/27. Linjen godkänns om modellen har lägre log loss än basnivån (ligans andel över i tidigare matcher) med nedre gräns över noll, klarar Benjamini–Hochberg (FDR 0,20) över alla linjer i alla fem statistikerna tillsammans, och snittprognosen avviker högst 2 procentenheter från utfallet. Bara godkända linjer får ge spel; övriga visas som bevakning.

**D. Extra prov för mål, mot riktiga odds.** För över/under 2,5 mål finns historiska odds. På testsäsongerna simuleras regeln i F mot Bet365:s odds före match (ett vanligt bolag, som Unibet): avkastning med bootstrap-intervall, med och utan kravet på 60 %, och modellens log loss mot Pinnacles pris. **Mållinjerna får ge spel bara om avkastningen med kravet på 60 % har nedre gräns över noll och minst 100 spel**; annars är mål bara bevakning. För hörnor, kort och skott finns inga historiska odds. De är alltså prövade mot en enkel basnivå, inte mot spelbolaget; pappersboken blir det första provet mot riktiga odds. Det ska stå på sidan.

**E. Speltips = värde och hög chans (`dagens.MIN_CHANS = 0,60`).** Ett spel räknas som speltips först när sannolikheten som värdet räknas mot (det rättvisa priset för matchodds, modellen för uppladdade marknader) är minst 60 %. Systemets spel (Dagens spel, hockey och fotboll) kräver det för varje ben, även fyllnadsbenet. "Just nu" och notiserna märker sådana rader "speltips". Pappersböckerna fortsätter samla allt inom oddsen 1,20–2,29 som förut, och speltipsen redovisas som egen rad. Hög chans ensam räcker aldrig: värdekraven är oförändrade. Följd: singlar hamnar i praktiken på odds 1,20–1,72.

**F. Fotbollsfilerna.** Inkorgen tar emot Unibets matchfiler för Championship, Ligue 1 och La Liga (ligan avgörs av lagnamnen). Varje över/under-marknad för hela matchen i de fem statistikerna, och "båda lagen gör mål", jämförs med modellen. Felodds: värde minst +5 %, nedre gräns över noll (osäkerhet 0,05 per spel, tumregel som för hockeyns skott), BH (FDR 0,20) över uppladdningens alla granskade marknader och godkänd linje. Möjligt felodds: allt utom BH. Båda nivåerna läggs med 100 kr papperspengar i en egen bok (`data/spelbok_fotboll.json`) första gången de syns inom oddsen 1,20–2,29; speltips är de med minst 60 % och odds högst 2,00. Rättas mot football-datas matchstatistik. Kända brister: (1) Unibets marknadsnamn för fotboll är inte kontrollerade mot en riktig fil, okända marknader listas efter första uppladdningen; (2) football-data räknar inte alltid kort som spelbolaget (andra gula kortet i England), och skott kan skilja mellan statistikleverantörer, så enstaka spel kan rättas fel; (3) ingen jämförelse mot Pinnacle för dessa marknader.

**G. Provperioden** räknas för alla böcker från 2026-11-30 kl. 00:00 till 2026-12-19 kl. 24:00 svensk tid (ersätter avsnitt 36). Spel före starten räknas inte.

**H. Uppföljning.** Fotbollsfilernas bok redovisas för sig, per statistik och nivå, med kronor, avkastning och intervall. Speltipsen (minst 60 %) redovisas för sig i alla böcker.

**Resultat (2026-11-29, version 13 i `docs/backtest-resultat.md`).** 43 av 57 linjer godkända: lagens hörnor, lagens och matchens kort, lagens och matchens skott och skott på mål. Matchens hörnor klarade inte kraven. Mål klarade kraven mot basnivån men föll i provet mot riktiga odds (avkastning -11,3 % på 197 spel med minst 60 %, intervall -24,1 % till +0,9 %; träff 48,7 % där modellen trodde på minst 60 %), så mål får bara bevakas. Följd av E som upptäcktes vid bygget: ett fynd med minst 60 % chans har odds under ungefär 1,75 och ryms alltid som singel, så dubbeln med fyllnadsben (avsnitt 37) väljs i praktiken inte längre. Regeln finns kvar men är overksam så länge E gäller.

## 39. Speltips ur filerna: stöd i statistiken, högst ett per match och fem per uppladdning (2026-11-29, före provperiodens start; användarens beslut; variant 95)

Bakgrund: användaren laddade upp två NHL-matcher och uppfattade listan "Mot Pinnacle" (de sex närmaste utfallen, fem med minusvärde) som fyra–fem spel. Systemet gav 0 spel. Användarens krav: 0–2 spel på två matcher, 3–5 på fjorton, och varje tips ska gå att förstå som "oddset säger så här, men laget eller spelaren har gjort så här i så här många matcher".

**A. Rättning av visningen (ingen regeländring).** Listan "Mot Pinnacle" visar bara fynd. Utfall som inte klarar kraven listas inte.

**B. Speltips ur uppladdade filer (hockey och fotboll)** kräver allt detta: (1) felodds eller möjligt felodds som förut (godkänd linje, värde minst +5 % mot modellen, nedre gräns över noll); (2) modellens sannolikhet minst 60 %; (3) odds 1,20–2,00; (4) **stöd i statistiken**: utfallet har inträffat i minst 60 % av de senaste 10 matcherna för laget eller spelaren (minst 8 matcher ska finnas; för matchens total räknas båda lagens senaste 10 matcher ihop). Marknader utan sådan statistik (vinnare, 1X2) kan inte bli speltips ur filerna; de hanteras av Dagens spel.

**C. Urval.** Tipsen sorteras efter värdets nedre gräns. Högst ett tips per match och högst fem per uppladdning (`felodds/tips.py`).

**D. Visning.** Varje tips visar tre tal: hur ofta utfallet gått in i de senaste matcherna, modellens chans och den chans oddset motsvarar (1 ÷ odds).

**E. Mätning.** Pappersböckerna samlar som förut allt med värde inom oddsen 1,20–2,29. Speltipsen märks i böckerna och redovisas för sig. Förbehåll som ska sägas: spelbolaget ser samma senaste matcher, så kravet i B4 bevisar inget värde. Det gör tipsen färre och begripligare; om de håller visar provperioden.

**Genomkörning på riktiga filer (2026-11-29, före start).** Gårdagens 13 NHL-filer: 2 359 marknader, 0 felodds, 9 med värde, **2 speltips** (ett spelarskott under 1,5 till odds 1,53: 10 av 10 senaste, modellen 88 %, oddset 65 %; ett lags skott under 27,5 till odds 1,73: 7 av 10, modellen 68 %, oddset 58 %). Kvällens 2 filer: 386 marknader, 0 med värde, 0 speltips. Antalet ligger inom det användaren väntar sig. När modellen ligger 20 procentenheter över oddset är den troligaste förklaringen att modellen saknar något, inte att spelbolaget har fel; det avgör provperioden.

## 40. Dagens singlar och dagens kombos ur filerna (2026-11-29, före provperiodens start; användarens beslut; variant 96)

Användarens önskemål: efter en uppladdning ska sidan lista de bästa singlarna och kombosarna ur hela den uppladdade marknaden (lagens och spelarnas skott, hörnor, kort m.m.; inte spelarmål), och användaren väljer själv. Svar på fyra frågor: bara spel som klarar kraven visas (listan får vara tom), rankning med krav först och sedan värde, kombos med två ben från olika matcher och sammanlagt odds 2,00–2,75, en lista per sport.

**A. Dagens singlar: högst 3 per sport och uppladdning** (ersätter taket fem i avsnitt 39 C). Kraven är de i avsnitt 39 B, oförändrade: godkänd linje, värde minst +5 % med nedre gräns över noll, modellen minst 60 %, odds 1,20–2,00 och minst 60 % träff i de senaste 10 matcherna. Högst ett spel per match, bäst nedre gräns först. Spelarmål ("gör mål") ingår aldrig i listorna.

**B. Dagens kombos: högst 2 per sport och uppladdning.** Två ben från olika matcher. Varje ben ska självt klara kraven i A (kandidaterna är det bästa spelet per match, även utanför de tre singlarna). Sammanlagt odds 2,00–2,75. Sannolikheten är produkten av benens (olika matcher antas oberoende). Bäst nedre gräns först; en match ingår i högst en kombo. Ben från samma match tillåts inte.

**C. Mätning.** Singlarna märks som förut i filböckerna. Varje listad kombo läggs med 100 kr papperspengar i samma bok som sportens filspel (nivå "kombo") och rättas när båda benen är avgjorda. Kombos redovisas för sig vid uppföljningen.

**D. Förbehåll som ska sägas.** En kombo av två ben med 60–70 % chans går in ungefär fyra gånger av tio. Är modellens sannolikheter för höga förstärks felet i en kombo: två ben som i verkligheten har 55 % ger 30 %, inte 42 %.

**Genomkörning på riktiga filer (2026-11-29, före start).** Gårdagens 13 NHL-filer (2 359 marknader): 2 singlar och 1 kombo (de två singlarna ihop, odds 2,65, modellen 60 %). Kvällens 8 filer (1 014 marknader): 0 singlar och 0 kombos. Listorna är alltså ofta tomma eller korta, vilket är avsikten.

**Första riktiga fotbollsfilen (2026-11-29 kl. 21:24 UTC, Espanyol–Getafe; tillägg till avsnitt 38 F, ingen regeländring).** Läsaren kände igen hörnor, kort och mål direkt (100 marknader). Skott och skott på mål missades: Unibet erbjuder dem bara som "över", ett utfall per linje, och läsaren krävde både över och under. Rättat: ensidiga över-marknader granskas (128 marknader lästa). Unibet rättar skott efter Opta; vi rättar efter football-data, så skottspel kan rättas fel i enstaka matcher. Resultat: inget utfall utanför mål hade plusvärde. På hörnor ligger modellen inom en procentenhet från Unibets pris (medianvärde −8 %, alltså ungefär marginalen); på skott ligger Unibets över-odds 14–24 % under modellens pris. Spelarmarknaderna i fotbollsfilen (spelares skott, skott på mål, fouls, kort) granskas inte: modell saknas.

## 41. Fotbollsfilerna utökas med Premier League, Serie A och Bundesliga (2026-11-29, före provperiodens start; användarens önskemål; skrivet innan någon siffra för de nya ligorna tagits fram; varianterna 97–101)

Användaren vill ha fler ligor (inte Allsvenskan, som har uppehåll). Två delar:

**A. Uppladdade filer (hörnor, kort, skott, skott på mål): läggs till om modellerna klarar provet.** Det kostar inga anrop. Antalsmodellerna (avsnitt 38) körs på Premier League, Serie A och Bundesliga med **samma parametrar** som valdes för de tre första ligorna (inget nytt val) och samma testsäsonger (2021/22–2026/27). En linje får ge spel i de nya ligorna bara om den klarar kraven i avsnitt 38 C **på de nya ligornas egna testmatcher** (lägre log loss än basnivån med nedre gräns över noll, BH med FDR 0,20 över alla linjer i körningen, avvikelse högst 2 procentenheter). Mål får inte ge spel (provet mot riktiga odds i avsnitt 38 D föll). Reglerna för singlar och kombos (avsnitt 39–40) gäller oförändrade, och spelen läggs i samma pappersbok som övriga fotbollsfiler, märkta med liga.

**B. Automatiska matchodds (1X2 mot Pinnacle) läggs inte till nu.** Varje liga kostar ett anrop per hämtning och gratiskvoten räcker inte; fotbollsmodellen som används som kontroll är dessutom bara prövad för de tre första ligorna. Beslutet tas vid uppföljningen tillsammans med betalnivån (avsnitt 32: Serie A och Bundesliga står först i tur).

**Resultat (2026-11-29, version 14 i `docs/backtest-resultat.md`).** 5649 testmatcher. 52 av 62 linjer godkända i de nya ligorna, bland dem matchens hörnor 7,5–12,5 (som inte klarade kraven i de tre första ligorna). Del A är inkopplad: inkorgen tar emot matchfiler för sex ligor, och varje liga använder sina egna godkända linjer (`flagging.VALIDATED_FOTBOLL_EXTRA`).

**Ändrad starttid (2026-11-29 kl. 23:15 svensk tid, användarens beslut, före start).** Provperioden börjar 2026-11-30 kl. 12:00 svensk tid i stället för kl. 00:00, så att dubbelkontrollen hinner bli klar. Slutet är oförändrat: 2026-12-19 kl. 24:00. Spel som registrerats före kl. 12:00 räknas inte.

## 42. SHL och Liiga tas bort; anropsbudgeten läggs om (2026-11-30, före provperiodens start; användarens beslut)

Granskningen inför provperioden visade att behovet var cirka 29 anrop per dag (cirka 900 per månad) mot gratisnivåns 500. Användarens beslut: **SHL och Liiga tas bort helt**, och budgeten läggs efter det. Inga regler för vad som blir spel ändras.

**Borttaget:** de schemalagda körningarna för SHL och Liiga, deras del av den täta skanningen, ligaväljaren och delarna på hockeysidan, och deras rader i "Just nu" och i provperiodens fyndbok. Koden för bevakningen (`scripts/fotboll.py --hockeyligor`) ligger kvar oanvänd och kan tas bort efter provperioden.

**Budget per månad (31 dagar, 500 anrop, 10 i reserv):**

| Del | Per dag | Per månad | Vakt |
|---|---|---|---|
| NHL: analys och uppdatering | 2 | 62 | körs alltid (hårt stopp under 5 kvar) |
| NHL: skanningar | upp till 9 | upp till 279 | `budget.far_hamta`: det som återstår efter fotbollens planerade del, minst viktiga tider stryks först |
| Fotboll (tre ligor, 1X2) | cirka 5 | cirka 155 | `fotboll.far_hamta`: hockeyns analys, uppdatering och sex skanningar per dag går före |
| Pinnacles direkta 1X2 | det som blir över | cirka 30 | `budget.direkt_tillatet`: bara när förbrukningen ligger före den raka linjen från 500 ned till reserven vid månadens slut |
| Jämförelsen mot Pinnacle vid uppladdning (3 anrop) | högst en per speldag | 2–10 | samma linje, och högst en gång per speldag |

Simulering av december genom vakterna (värsta fallet: fotbollen hämtar fem gånger varje dag, `tests/test_granskning_2026_11_29.py`): analys och uppdatering alla dagar, åtta NHL-skanningar per dag till och med 25 december (skanningen kl. 16:00 UTC stryks), fotboll alla dagar, ungefär en direkt 1X2-hämtning per dag, och kvoten tar inte slut. Jämförelsen mot Pinnacle vid uppladdning får plats bara de dagar något blir över (2 gånger i värsta fallet, cirka 10 om inga direkta hämtningar görs); övriga dagar hoppas den över med ett tydligt meddelande. Tät skanning (avsnitt 26) räknar överskottet mot 16 planerade anrop per dag.

## 43. Inga nya marknader under provperioden (2026-11-30, användarens beslut före start)

Användaren bad först om en utvidgning till alla marknader hos spelbolagen och valde sedan att **behålla systemet som det är** under provperioden. Inga nya marknader byggs eller aktiveras före 2026-12-19; reglerna för vad som blir spel ligger fast. Kartläggningen av vad som täcks i dag och vad som saknas står i `docs/for-testperioden.md`. Efter provperioden: utvidgning i prioritetsordning efter datatillgång (hockeyns perioder, fotbollens halvlekar, fouls och räddningar, dubbelchans och handikapp), varje grupp med egen förregistrering, bakom flagga tills den klarat valideringen. För de flesta av dessa marknader finns inga historiska odds, så valideringen kan bara göras mot en basnivå.

**Visning av dagens singlar (2026-11-30, användarens önskemål; ingen regeländring).** Singlarna numreras 1–3 i den ordning de redan väljs (bäst nedre gräns först) och får två rader till: de senaste matchernas värden med snitt och modellens väntade antal, och vid vilket odds värdet tar slut (1,05 ÷ modellens sannolikhet). Ligger modellen minst 15 procentenheter över oddsets chans visas en uppmaning att kolla lagnyheter först. Vilka spel som väljs och vad som läggs i pappersböckerna är oförändrat.

## 44. Startelvan vägs in som information för fotbollens singlar (2026-11-30; användaren öppnade provperioden för den här ändringen)

Användaren påpekade att fotbollens startelva alltid kommer 1–2 timmar före avspark och att fotbollssidan därför måste byggas kring den sista timmen, till skillnad från hockeyn där förmiddagsträningen räcker. Användarens besked: bygg det nu, klart före första avspark kl. 18:30 svensk tid.

**Vad som byggs (bara information; urvalet och pappersböckerna är oförändrade):**
- Varje molnkörning (alla lägen) kontrollerar de fotbollssinglar vars match börjar inom två timmar och hämtar då lagens startelvor från apifootball.com (gratisplanen, nyckeln `APIFOOTBALL_KEY`): ett anrop per liga för säsongens matcher, som också ger vilka som brukar starta.
- "Ordinarie" = spelare som startat i minst 60 % av lagets åtta senaste ligamatcher med känd startelva (minst fyra matcher krävs).
- Bredvid singeln visas en av tre rader: "Startelvan inte ute än", "Startelva: 9 av 10 ordinarie startar" eller "Osäker: bara 6 av 10 ordinarie startar" (färre än 70 % av de ordinarie) med namnen på dem som saknas.
- Gäller laget som spelet handlar om; för spel på matchens total båda lagen.

**Vad det inte är.** Startelvan ändrar inte modellens sannolikhet och stoppar inget spel. När startelvor prövades i 1X2-modellen gav de ingen mätbar förbättring (avsnitt 35), och mot hörnor och kort är de inte prövade. Raden är ett underlag för användarens eget beslut. Om den senare ska bli en spärr krävs förregistrering och en egen prövning.

**Okänt vid bygget:** om gratiskällan lägger ut startelvan före avspark, och om den har Serie A, Premier League och Bundesliga. Saknas uppgiften visas det som det är ("källan har ingen startelva").

**Motivering i ord och bedömning (2026-11-30, användarens önskemål; bara visning).** Varje singel får en motivering i ord ur samma tal som redan visas (hur ofta utfallet gått in, de tre senaste matcherna, matcher långt på fel sida om linjen, modellens väntade antal mot linjen, och en mening när modellen ligger ovanligt långt från oddset) samt en kort bedömning: "Avvakta" när minst två av de tre senaste matcherna gick emot spelet eller startelvan är osäker, "Svängigt underlag" när minst tre av de senaste låg minst 2,5 på fel sida om linjen, "Jämnt underlag" när minst åtta av tio gått in, annars "Blandat underlag". Bedömningen ändrar inte vilka spel som väljs eller vad som läggs i pappersböckerna.

**Första avläsningen mot riktig match (2026-11-30).** Lecce–Atalanta, avspark 17:30 UTC: gratiskällan hade ingen startelva kl. 16:43 UTC och hade den kl. 16:57 UTC, alltså ungefär en halvtimme före avspark. Raden visade "Osäker: bara 7 av 11 ordinarie startar" och bedömningen blev "Avvakta". Källan har alla sex ligorna.

**De ordinarie visas i förväg (2026-11-30 kväll; användaren bad om Flashscore för startelvorna).** Andra avläsningen, Cagliari–Milan (avspark 19:45 UTC): ingen elva hos gratiskällan 19:15 UTC, ute 19:20 UTC. Källan ligger alltså 25–30 minuter före avspark, medan klubbarna släpper elvan ungefär en timme före och användaren såg den tidigare på Flashscore. Flashscore byggs inte in: deras villkor förbjuder automatisk hämtning (se källistan i avsnitt 27 och 34). I stället hämtas lagets ordinarie spelare en gång, upp till 36 timmar före avspark (`startelva_live.FORVAG_H`), och visas på singelkortet som "Brukar starta: …". Användaren kan då jämföra med elvan där han ser den först. När källan har elvan ersätts raden som förut av "8 av 10 ordinarie startar (saknas: …)". Bara information; urvalet är oförändrat. Möjligt senare: en betalkälla med tidigare startelvor (inte beslutat).

## 45. Sidans ordning och utseende (2026-11-30, användarens val i fyra frågor; bara visning)

Inget här ändrar vilka spel som väljs, sannolikheterna eller pappersböckerna. Användaren valde:

- **Dagens spel först.** Systemets spel och dagens singlar och kombos ur filerna ligger överst på både hockey- och fotbollssidan, och rubriken räknar det som visas ("2 singlar och 1 kombo idag"; tidigare stod "Inget fotbollsspel idag" ovanför tre singlar). Uppladdningen ligger sist och fälls ihop till en rad ("Filerna är inne · 4 matcher · 517 spel granskade") när dagens filer är inne: för hockeyn när filerna gäller pågående speldag, för fotbollen så länge någon analyserad match inte har startat.
- **Singelkort med allt synligt.** Bedömningen är en färgad etikett överst (grön "Jämnt underlag", gul "Blandat" eller "Svängigt underlag", röd "Avvakta"), oddset står till höger, och de senaste matchernas värden visas som brickor (grön = gick in, röd = gick emot; äldst till vänster). Texten får kortets hela bredd. De tre talen (träff, modellen, oddset), lägsta odds och startelvan står kvar.
- **Tomma mätrutor döljs tills det finns data.** "Slår vi marknaden?", "Höll fynden?", "Höll de möjliga fynden?", "Stoppade av modellen", "Värde under dygnet" (när inget ben godkänts) och "Systemets spel" (när boken är tom) visas först när de har något att visa. Tills dess står en rad: "Mätningen mot slutpriset visas här när de första spelen har stängt." Mätningen i sig är oförändrad.
- **Historik på båda sporterna.** En ny flik visar hur de singlar och kombos som sidan har tipsat om gick (bara de som visats som tips, inte allt i pappersböckerna) och systemets egna spel: gick in, gick inte in eller väntar, odds, kronor med 100 kr per spel och det faktiska antalet när det finns ("slutade 3 hörnor"; sparas i fältet `faktiskt` vid rättningen). Under 30 avgjorda spel står "För få avgjorda spel för att säga något än".
- **Dagens tidslinje.** En rad överst med det närmaste dygnets händelser i svensk tid: nedsläpp och avspark (matcher som börjar inom 20 minuter från varandra samlas), när startelvan väntas (en timme före avspark för matcher med spel), när det är dags att ladda upp filer (NHL 19–21; fotboll 75 minuter före första matchen som inte är uppladdad) och dagens körningar. Det som passerat tonas ned och nästa händelse markeras i webbläsaren.

Inte valt och därför inte byggt: kompakta kort som fälls ut, samma flikar i fotboll som i hockey, kortare förklaringar.

## 46. Bevakning av startelvan inför matcher med singlar (2026-11-30 kväll; användarens önskemål; bara information)

Användaren frågade om systemet kan läsa av vilka matcher det gett speltips på och skapa en körning inför varje match. GitHub kan inte starta en körning vid ett valt klockslag, men en körning kan vänta. Byggt:

- **Eget arbetsflöde** `.github/workflows/startelva.yml` (`scripts/startelva_vakt.py`): startar varje timme 10:05–20:05 UTC och när en vanlig körning ser en singel med avspark inom 80 minuter som saknar startelva (`startelva_vakt.be_om_vakt`, anropas i `moln.py`).
- Finns ingen sådan singel avslutas körningen på några sekunder. Annars väntar den till 32 minuter före avspark och frågar sedan källan var fjärde minut tills elvan finns eller två minuter återstår.
- När elvan finns startar den den vanliga körningen i läget `inkorg` (inga oddsanrop), som sparar elvan och bygger om sidan. Bevakningen skriver själv ingenting till grenarna `data` och `dashboard`, så de två flödena kan inte skriva över varandra.
- Hämtar inga odds, lägger inga spel och ändrar inte urvalet. Rättigheter: läsa repot och starta körningar.

**Kostnad.** GitHubs gratisminuter (2 000 per månad för privata repon): elva korta starter per dag (cirka 11 minuter) plus väntetiden de dagar det finns en singel (upp till ungefär en timme per avsparkstid). Förbrukningen går inte att se härifrån; användaren ser den under Settings → Billing.

**Inte prövat mot riktig match vid bygget.** Första provet blir Coventry–Ipswich 2026-12-01 kl. 20:00 UTC. GitHubs schema kan vara sent; då kan elvan missas.

## 47. Färger, stapeln på singelkortet och ny ikon (2026-11-30 kväll; användarens val; bara visning)

- **Trafikljus med lugn bas.** Grönt, gult och rött betyder bara bedömning ("Jämnt underlag", "Avvakta"), utfall (gick in, gick emot), fynd eller status (sidan uppdaterad). Knappar, numreringar, vald flik, vald liga och nästa händelse i tidslinjen är neutralt ljusa; staplar som visar en mängd är blå.
- **En stapel för oddset mot modellen.** De tre talen på singelkortet står kvar, men oddsets chans och modellens chans visas på samma stapel så att gapet syns, och träffen står som text vid brickorna ("10 av 10 senaste gick in"). Saknas något av talen visas den gamla textraden.
- **Matchlistorna** ligger kvar öppna under spelen (användarens val).
- **Ikon.** Användaren valde förslag C av sex: en grön kurva som går uppåt med en ljus punkt, på mörk botten (`felodds/webb/ikon-*.png`; samma bild som märke i sidhuvudet).

Inget av detta ändrar urvalet, sannolikheterna eller pappersböckerna.

## 48. Matchkortet på fliken Matcher (2026-11-30 kväll; användarens önskemål; bara visning)

Användaren tyckte att kortet var otydligt. Ändrat:

- **Vem vinner?** Vår modell och marknaden visas som två staplar under varandra med procenten utskrivna vid båda ändar, i stället för en stapel med en gul markering som måste förklaras. Skillnaden står i ord under: "Modellen tror mer på NSH än marknaden (7 procentenheter)" eller "Modellen och marknaden är nästan överens" (under 2 procentenheter).
- **En ruta per lag** med samma tre rader: form (senaste tio, nyast till höger), vila och målvakt. Målvakten står en gång, med läget som etikett (bekräftad, trolig, obekräftad), räddningsprocent och vem som stod förra matchen. De fyra gula brickorna om målvaktsbyten är borta; kvar under "Att notera" finns bara det som inte gäller målvakten (spelade igår, tongivande spelare borta).
- Matcher som har börjat märks "startad". På smal skärm visas bara rekordet i huvudet.

Sannolikheterna och urvalet är oförändrade.
- **Matchrapporten har en meny** (användarens önskemål samma kväll): Lagen, Målvakter, Spelare, Odds och Så räknade vi visas en del i taget i stället för allt under varandra. Knappen heter "Matchrapport" och är neutral.

## 49. Mjuka övergångar (2026-11-30 kväll; användarens önskemål; bara visning)

Det som visas tonas in (flikar, sporter, matchrapportens delar, utfällda rutor), höjden glider när matchrapporten byter del, utfällbara rutor öppnas med en glidning där webbläsaren klarar det, och knappar byter färg mjukt och trycks in lätt. Allt stängs av för den som valt mindre rörelse i telefonen eller datorn (`prefers-reduced-motion`).

## 50. Att ladda upp, nedräkning, ny data, historikfilter, kassans fördelning och svep (2026-11-30 kväll; användarens val; bara visning)

- **Att ladda upp** (användarens önskemål: se om det finns nya matcher att lägga in, och i fotbollen i vilken liga). `felodds/kommande.py` hämtar The Odds API:s lista över kommande matcher för NHL och fotbollens sex ligor. Listan kostar inga anrop ur kvoten (kontrollerat: kostnad 0 för alla sju) och hämtas högst varannan timme i molnkörningarna. En match räknas som inne när en uppladdad Unibet-fil har samma två lag inom ett dygn (NHL jämförs med lagens förkortningar). Kortet visar NHL per speldag (ikväll, i morgon) och fotbollen per liga, med en bock på det som är inne; webbläsaren räknar bort matcher som har startat. Knappen "Till uppladdningen" öppnar uppladdningen.
- **Nedräkning** på singlar, kombons ben och systemets spel: "om 1 h 20 min", gul den sista halvtimmen.
- **Ny data:** sidan frågar var femte minut, och när appen öppnas igen, om en nyare version finns, och visar då en knapp som laddar om.
- **Historiken** får filter (Alla, Singlar, Kombos, Systemspel; bara de sorter som finns) och en rad per vecka med hur många som gick in och plus/minus.
- **Min kassa:** egna spel får sport och bolag, och kassan visar resultat per sport och per bolag. Systemets spel räknas till den sport de gäller och till bolaget med bäst odds när spelet föreslogs.
- **Svep** åt sidan på telefonen byter flik.

## 51. Matchbild och rikare matchdata i fotbollens antalsmodeller (2026-11-30 kväll; förregistrerat innan någon siffra räknats; varianterna 102–109)

**Bakgrund.** Milan under 5,5 hörnor förlorade (6 hörnor efter 60 minuter) trots att modellen sa 76 % mot oddsets 58 %. Modellen ser bara lagens snitt i hörnor, skott och kort, inte hur matchen väntas se ut eller hur lagen anfaller. Användaren vill att detta tas in under provperioden (beslut 2026-11-30, undantag från avsnitt 43 för just den här prövningen). Ingenting går in i det levande systemet om det inte klarar kraven nedan.

**A. Matchbild (varianterna 102–105: hörnor, skott, skott på mål, kort).**
- Indata före avspark: Bet365:s odds före matchen ur football-datas filer (finns för alla sex ligor och alla säsonger). 1X2 utan marginal ger dominansen d = P(hemmaseger) − P(bortaseger). Över/under 2,5 mål utan marginal ger öppenheten o = P(över 2,5) − 0,5 (Bet365, äldre säsonger snittet `BbAv`).
- Justering: hemmalagets väntade antal × exp(β_h · d + γ · o), bortalagets × exp(−β_b · d + γ · o). β_h, β_b och γ skattas per statistik på träningssäsongerna 2015/16–2020/21 (största sannolikhet med den negativa binomialfördelningen och dagens spridning) och låses därefter.
- Prövning på testsäsongerna 2021/22–2026/27, alla sex ligorna, matcher där odds finns och lagen har tillräckligt många tidigare matcher (samma krav som i dag).
- Mått per statistik: medelvärdet av log loss över statistikens godkända linjer (lag och match), nya mot dagens modell, med bootstrap där hela matcher dras. Krav: nedre gränsen i 95 % konfidensintervallet över noll, Benjamini–Hochberg (FDR 0,20) över alla varianter i det här avsnittet, och varje linje ska fortsatt ha högst 2 procentenheters avvikelse mellan prognos och utfall (en linje som inte klarar det tas bort, övriga påverkas inte).

**B. Rikare matchdata (varianterna 106–108: hörnor, skott, skott på mål).**
- Indata: apifootball.coms matchstatistik (farliga anfall) i den redan hämtade historiken för Championship, La Liga och Ligue 1 från 2021/22. Inlägg finns inte i någon gratiskälla.
- Faktor: varje lags tidsviktade andel farliga anfall, egna ÷ (egna + motståndarens), halveringstid 8 matcher, bara från tidigare matcher (minst 4). Justering: hemmalagets väntade antal × exp(δ · (andel hemma − andel borta)), bortalagets × exp(−δ · (andel hemma − andel borta)).
- Prövas mot dagens modell (inte ovanpå A). Träning 2021/22–2023/24 (δ skattas), test 2024/25–2026/27. Samma mått och krav som A.
- Variant 109: klarar både A och B kraven prövas kombinationen på B:s testsäsonger och används bara om den också klarar kraven.

**Om något klarar kraven.** Levande körning: A använder Unibets 1X2 och över/under 2,5 mål ur samma uppladdade fil (utan marginal); saknas de används dagens modell för den matchen. B kräver apifootball-statistik för lagens senaste matcher (ett anrop per liga, gratisnivån) och gäller bara de tre ligorna. Pappersböckerna får fältet `modell` så att provperiodens resultat redovisas för sig före och efter bytet. Kortet visar matchbilden i ord. Klarar inget kraven ändras inget, och det sägs rakt ut.

## 52. Uppladdade filer analyseras direkt, och görs om om något går fel (2026-12-01; fel som rättas)

Nio NHL-filer som laddades upp kl. 09:10 svensk tid analyserades aldrig: körningen sparade dem men hämtningen av NHL-datan (troligen MoneyPuck) gick inte, och inget försökte igen. Dessutom sparades filerna under gårdagens speldag (speldagen räknades från uppladdningen, och den byter först kl. 10 UTC), så att de efter kl. 11 svensk tid inte heller hade visats. Användaren vill att allt analyseras direkt när det skickas in. Rättat:

- **Speldagen** för en NHL-fil avgörs av matchens start, inte av när filen laddades upp (`inkorg.behandla`). Filer som redan ligger fel flyttas (`inkorg.ordna_speldagar`).
- **Nytt försök:** varje körning letar efter kommande NHL-filer som inte ingår i den senaste analysen (`inkorg.ej_analyserade`; analysen sparar nu vilka filer den gjorde, fältet `filer`) och analyserar dem.
- **Reserv för NHL-datan:** GitHubs cache sparar NHL-datan från dagens första körning (`actions/cache` i `dagens.yml`). Går hämtningen fel analyseras Unibet-filerna med den (`moln.har_sparad_nhl_data`).
- **Sidan** visar analysen för den kommande speldagen även före kl. 10 UTC.

Ingen regel för vilka spel som väljs ändras.


## 53. Enklare sida och notiser till telefonen (2026-12-01; användarens val; bara visning och information)

Användaren valde fyra ändringar av utseendet och tre automatiseringar. Inget av det ändrar vilka spel som väljs eller hur de räknas.

- **Tydliga rubriker på singlarna** (`dashboard._rubrik`): lagets eller spelarens namn, sida, linje med decimalkomma och statistik, t.ex. "Minnesota Wild under 27,5 skott på mål" i stället för "Under 27.5" under marknadens långa namn. Används på singel- och kombokorten, i historiken och i notiserna.
- **Kortare startelva-rad** (`dashboard._elvarad`): "startelvan inte ute än · brukar starta 11 spelare", där namnen fälls ut vid tryck. Varningar ("Osäker: …") visas som förut.
- **Ligor som inte används är borta** (Allsvenskan, och chippen för ligor utan automatiska odds), och **ligor utan match döljs** på fotbollssidan. Ligaväljaren visas bara när fler än en liga har match.
- **Notiser till telefonen** (`felodds/notiser.py`, via ntfy och hemligheten `NTFY_TOPIC`, som förut bara användes för fynd): nya singlar och kombos efter en uppladdning (med lägsta odds), startelvan ute för en fotbollssingel, ett tips avgjort (papperspengar), påminnelse kl. 19 svensk tid om kvällens NHL-matcher inte är uppladdade, och en morgonsammanfattning efter kl. 10 (gårdagens tips, kvällens matcher, fotboll att ladda upp). Flera händelser i samma körning blir en notis. Bara under användarens tider (`fynd.notistid`); det som uppstår utanför väntar. Första körningen bokför det som redan finns utan att skicka. Utan ämne bokförs händelserna, så att en senare inkoppling inte skickar gamla. Titlar med å, ä, ö skickas kodade (RFC 2047).
- **Påminnelse och morgonrad på sidan:** "Att ladda upp" blir markerat ("Dags att ladda upp") efter kl. 18 för NHL och två timmar före avspark för fotboll; överst på båda sporterna står gårdagens tips i en rad ("I går: 2 av 3 tips gick in · +41 kr").

Kända gränser: notiserna kommer bara när en körning går (schemat, en uppladdning eller bevakningen av startelvan), så de kan komma upp till en timme efter händelsen. En notis kostar inga anrop hos The Odds API.

## 54. Fotbollsspelen rättas direkt efter matchen (2026-12-01; användarens önskemål; rättningens källa, inga regler)

Spelen ur de uppladdade fotbollsfilerna rättades mot football-data, som publicerar matchstatistiken först dagen efter (de första spelen rättades kl. 11:23 dagen efter). apifootball.com (hemligheten `APIFOOTBALL_KEY`, redan i bruk för startelvorna) har hörnor, kort, skott och skott på mål direkt efter slutsignalen.

- `felodds/snabbrattning.py` körs först i varje molnkörning (alla lägen) och rättar öppna spel vars match började för minst 110 minuter sedan och högst 48 timmar sedan. Ett anrop per liga, bara när något väntar. Kräver att källan säger "Finished" och har statistik; annars väntar spelet. Kort = gula + röda, som i football-datas rättning.
- Spelen märks `kalla="apifootball"`. **football-data är facit:** när dess statistik kommer kontrolleras varje snabbrättat spel en gång (`kontrollerad`), och skiljer sig utfallet rättas spelet om (`omrattad`) och en notis "Rättat i efterhand" skickas. Vid uppföljningen redovisas hur många som omrättades. Statistiken som användes sparas i `data/fotboll_snabbresultat.json` (en vecka).
- Rättningen sker vid nästa körning efter slutsignalen. Med dagens schema (bland annat 17:00, 18:00, 19:00, 20:30, 22:00, 23:00 och 24:00 svensk tid) blir det normalt inom en timme; notisen "Gick in" kommer då direkt, eller nästa morgon om matchen slutar utanför användarens tider.
- Hockeyn ändras inte: NHL:s matcher slutar mellan ungefär 03:00 och 07:00 svensk tid och rättas vid analysen 07:30, före användarens tider.

Ändrar inte vilka spel som väljs, sannolikheterna eller oddsen. Risk att säga: källorna kan räkna olika (t.ex. skott); därför är football-data facit.

## 55. Uppladdning direkt från sidan, även på iPhone (2026-12-02; användarens önskemål; bara uppladdningen)

GitHubs egen uppladdning är krånglig på telefonen. Under steg 3 i uppladdningen finns nu "Välj filer och skicka" (`dashboard._uppladdare`, `UPLOAD_JS`): filerna väljs i Filer-appen, läses i webbläsaren, kontrolleras (Unibets format: `events` eller `betOffers`; annat hoppas över) och läggs i `inkorg/` på `main` med GitHubs API i en enda commit (blobbar, träd, commit, flytta `main` utan tvång; har `main` flyttats under tiden görs det om, högst tre gånger). Pushen startar den vanliga körningen (läget inkorg), som förut.

Det kräver en egen nyckel från GitHub (fine-grained, bara repot Betsystem, Contents: Read and write, gärna med utgångsdatum). Den skrivs in på sidan och sparas bara i den webbläsaren (localStorage `betsystem-gh-nyckel`), aldrig i sidan, repot eller loggarna; "Glöm nyckeln" tar bort den. Risk att säga: sidan är öppen utan lösenord, och ett fel som lät någon köra eget skript på sidan skulle kunna läsa nyckeln. Därför bara det här repot och bara innehållsbehörighet. Länken till GitHubs egen uppladdning finns kvar.

Ingenting hämtas från spelbolagen; användaren sparar filerna själv, som förut. Prövat i en emulerad iPhone mot ett låtsat GitHub-API, inte mot riktig telefon eller riktigt API än.

## 56. NHL:s resultat ur api-web när statistik-API:t slutade svara (2026-12-02; fel som rättas)

Hockeyns enda tips (Minnesota Wild under 27,5 skott på mål, nedsläpp 04:00 svensk tid 2 december) stod fortfarande öppet på kvällen. Orsaken: NHL:s statistik-API (`api.nhle.com/stats/rest/en/game`) svarar sedan omkring 1 december "HTTP 400 Invalid filter" på alla anrop, även utan filter. Hämtningen av resultaten avbröts därför, molnet föll tillbaka på gamla sparade resultat (avsnitt 52), och inga NHL-spel rättades. Troligen var det samma fel som stoppade analysen morgonen den 1 december.

Rättat i `scripts/hamta_nhl.py`: svarar statistik-API:t med ett fel hämtas grundserien vecka för vecka ur NHL:s öppna `api-web.nhle.com/v1/schedule/{datum}` (cirka 30 anrop) och skrivs i exakt samma form som förut (`fran_schema`, `fetch_nhl_web`). Kontrollerat mot den sparade filen: alla 1 344 matcher finns, och ingen skillnad i de cirka 400 färdigspelade (datum, resultat, förlängning/straffar, lag, starttid). Med de nya resultaten rättas tipset: Minnesota hade 29 skott, så under 27,5 gick inte in. Lagstatistik och målvaktsstarter hämtas fortfarande ur statistik-API:t, som svarar som vanligt för dem.

Inga regler ändras. Modellens indata (Elo, form) har under 1–2 december saknat de senaste matchernas resultat; det rättar sig vid nästa analys.


Tillägg 2026-12-02: uppladdningen från sidan (avsnitt 55) är borttagen på användarens begäran. Länken till GitHubs egen uppladdning är tillbaka som förut.


## 57. Live-modeller i NHL och en ny live-vinstchans (2026-12-07; bara visning)

Varianterna 110–112 (xG, farlig chans, momentum, live-vinstchans A/B/C) är redovisade i version 16 i `docs/backtest-resultat.md`. Sidan visar vinstchans A: ställning, tid kvar och lagens styrka före matchen, med samma måltakt hela matchen.

### Vinstchans v2 (förregistrerat 2026-12-07, innan någon siffra räknats; användarens val "Ny modell, prövad")

Svagheten i A: samma måltakt i alla lägen. I verkligheten ändras takten med perioden, med ställningen (laget som ligger under trycker på, laget som leder backar) och i slutet av matchen när laget som ligger under tar ut målvakten (tom kasse ger många mål åt båda hållen). A är därför för säker sent i matcherna (högsta tiondelen 98,4 % mot 95,7 % utfall).

- **D (variant 113): tillståndsmodell.** Måltakten per lag skattas på träningsdatan (grundserien 2025/26) i celler: period (1–3) × målskillnad sedd från hemmalaget (−2 till +2, större skillnader räknas som ±2) och, i period 3 med en målskillnad på 1–2, två slutfönster (sista minuten och 60–150 sekunder kvar), där tom kasse ingår i takten. Varje cells takt krymps mot lagets totala takt med 3 600 sekunders tänkt speltid (fast, väljs inte på testdatan). Lagens styrka före matchen multipliceras in som i A. Vinstchansen räknas baklänges i steg om 10 sekunder över målskillnaden (−10 till +10), så att varje mål ändrar takten resten av matchen. Oavgjort efter ordinarie tid ger hemmalaget samma andel som i A.
- **E (variant 114): D plus pågående numerärt läge.** Ett pågående powerplay eller tom kasse vid mättillfället ger lägets takt (skattad som i variant 111) tills utvisningen beräknas vara slut, därefter D.
- **F (variant 115): kalibrering sent i matcher, bara om D inte klarar kravet.** A:s sannolikhet räknas om med logistisk kalibrering (a + b · logit p) skattad på träningsdatan för de sista 20 minuterna.

Prov: grundserien 2026/27 hittills (matcher modellen inte sett), en punkt per minut i ordinarie tid, utfall = hemmaseger (inklusive förlängning och straffar), log loss. Bootstrap per match (1 000 dragningar). D ersätter A på sidan bara om skillnaden D − A har ett 95 % intervall helt under noll. E ersätter D bara om E − D har intervallet helt under noll. F prövas mot A på samma sätt och används bara om D inte klarade kravet. Redovisas även: kalibrering i tio grupper, högsta tiondelen och de sista fem minuterna för varje variant. Inget ändras i urval, rättning eller pappersböcker. Varianterna räknas in i den samlade räkningen (113–115).

## 58. Vinstchans live och momentum i fotboll (2026-12-07; bara visning)

Användarens val efter hockeyn: vinstchans live och momentum även för fotboll. Inget ändras i urval, rättning eller pappersböcker.

### Vinstchans live (förregistrerat 2026-12-07, innan någon siffra räknats)

- **Data:** apifootball.com:s matcher med målminuter och röda kort (`data/fotboll_lineups/`, Championship, Ligue 1 och La Liga från 2021/22) kopplade till football-data.co.uk (samma koppling som i avsnitt 35). Lagens väntade mål före matchen ur Pinnacles slutodds utan marginal: 1X2 och över/under 2,5 (saknas Pinnacle används Bet365, saknas över/under används ligans snitt). Träning 2021/22–2024/25, prov 2025/26 och 2026/27 hittills (matcher modellen inte sett).
- **Bas:** ställning och tid kvar med ligans snittakt för hemma- och bortalag (ingen styrka före matchen).
- **A (variant 116):** ställning, tid kvar och lagens väntade mål ur marknaden, samma takt hela matchen (Poisson). Motsvarar hockeyns A.
- **B (variant 117):** A plus takt per kvart (tilläggstid räknas till kvarten före), ställningen (leder/ligger under med ett eller minst två mål) och röda kort (lag med en spelare mindre och motståndaren). Takterna skattas på träningsdatan med Poissonregression med A:s takt som utgångspunkt. Vinstchansen räknas minut för minut baklänges, så att varje mål ändrar takten resten av matchen.
- **C (variant 118):** den bästa av A och B med oavgjortkorrigering (Dixon–Coles ρ för låga resultat, skattad på träningsdatan).
- **Prov:** en punkt per minut 0–89, utfall = hemmaseger, oavgjort eller bortaseger efter full tid, log loss över tre utfall, bootstrap per match (1 000 dragningar). A visas bara om A − Bas har ett 95 % intervall helt under noll. B ersätter A bara om B − A har intervallet helt under noll; C ersätter den som visas på samma sätt. Redovisas även: kalibrering i tio grupper, minut 0 mot marknadens eget pris och den del av provet där bara 1X2 finns (ligans snitt för totalen, som sidan gör när över/under saknas).
- **Sidan:** vinstchansen visas bara för matcher där marknadens 1X2 före matchen finns (Pinnacle i jämförelserna eller Unibets uppladdade fil); annars står det att odds saknas.

**Resultat (version 18 i `docs/backtest-resultat.md`):** A slog basnivån och B slog A; C (ρ = 0) tillförde inget. Sidan visar B, bara för Championship, Ligue 1 och La Liga.

### Momentum (beskrivande, ingen modell)

Gratiskällan har ingen händelselista minut för minut, bara lagens löpande summor (farliga anfall, skott, skott på mål, hörnor). Momentum = förändringen i de summorna mellan sidans hämtningar (var 20:e sekund), farliga anfall och skott på mål vägda högst, sparat i webbläsaren per match. Det går inte att pröva bakåt och visas därför som en beskrivning av det sidan sett medan den varit öppen, inte som en prognos. Inga varianter räknas för det.

## 59. Vinstchans live i Premier League, Serie A och Bundesliga (2026-12-07; bara visning)

Användarens önskemål: samma vinstchans live som i avsnitt 58 för Premier League, Serie A och Bundesliga, med **ny skattning per liga** (användarens val). Inget ändras i urval, rättning eller pappersböcker.

### Förregistrerat 2026-12-07, innan historiken hämtats och innan någon siffra räknats

- **Data:** apifootball.com:s matcher för de tre ligorna (`data/fotboll_lineups/premierleague_*`, `seriea_*`, `bundesliga_*`, hämtas med läget `lineuphistorik`) kopplade till football-data.co.uk (E0, I1, D1) på samma sätt som i avsnitt 58. Träning 2021/22–2024/25, prov 2025/26 och 2026/27 hittills.
- **Per liga** (E0, I1, D1 var för sig):
  - **A (varianterna 119–121):** samma A som i avsnitt 58, med ligans eget målsnitt ur träningen när över/under saknas. Visas bara om A − Bas har ett 95 % intervall helt under noll.
  - **B (varianterna 122–124):** samma tolv takter som i avsnitt 58 (kvartar, ställning, röda kort), **skattade på nytt på ligans egna träningssäsonger**. Ersätter A bara om B − A har intervallet helt under noll.
- Samma prov som i avsnitt 58: en punkt per minut 0–89, log loss över tre utfall, bootstrap per match (1 000 dragningar), kalibrering i tio grupper. Ingen oavgjortkorrigering (C tillförde inget i avsnitt 58).
- **Sidan:** en liga får vinstchansen bara om den klarat kravet, med den modell (A eller B) som vunnit och ligans egna takter. Ligor som inte klarar kravet visar som i dag ingen vinstchans.

### Utfall 2026-12-07 (version 19 i `docs/backtest-resultat.md`)

Historiken hämtades i flera körningar (Bundesliga blev klar sist, 23:02 UTC, eftersom gränsen 180 anrop i timmen delas med livetjänsten). Alla tre ligorna klarade både A mot Bas och B mot A; sidan visar B med ligans egna takter. Premier League: B mot A −0,0098 (KI −0,0170 till −0,0020). Serie A: −0,0094 (−0,0183 till −0,0012). Bundesliga: −0,0109 (−0,0169 till −0,0054). Varianterna 119–124 är loggade i `data/varianter.json`; sammanlagt 124 provade varianter.


## 60. Chans live, spelets berättelse, spelstopp, notiser och fliken Lag (2026-12-10; användarens val; bara visning, mätning och notiser)

Användarens val efter frågan om vad som kan förbättras: chans live på spelen, spelets berättelse efter matchen, tydligare spelstopp på tipskortet, enklare och mer omfattande notiser ("spelet avgjort" vid rättningen och "linjen har flyttat") och en ny flik Lag i båda sporterna (hockey: tabell per division och wildcard, lagsida; fotboll: ligor med logga, tabell, lagsida, pil tillbaka). Live-notiser under matchen (Cloudflare) är bortvalda för tillfället. Inget ändras i urval, regler, rättning eller pappersböcker.

### Plan

1. **Chans live** (förregistrerat nedan): bara hockeyns lagskott och matchskott på mål. Spelarspelen får ingen siffra (den sparade händelsedatan saknar spelare). Fotbollen får ingen siffra (ingen gratis händelsedata minut för minut för hörnor, kort och skott; användarens val "bara prövade").
2. **Spelets berättelse:** hockey: matchens play-by-play hämtas vid rättningen (ett gratis anrop per match), skotten minut för minut sparas, och kortet visar en liten kurva mot linjen, när linjen passerades eller hur nära ett under-spel kom. Fotboll: halvtid mot slut ur apifootballs statistik och minuterna för mål och kort ur händelserna som redan sparas.
3. **Spelstopp:** "Ta inte under X" (köpvärdet 1,05 ÷ modellens chans, oförändrat), nedräkning till nedsläpp/avspark och, när en senare uppladdning har samma marknad, Unibets aktuella huvudlinje och odds med riktning ("åt vårt håll" = linjen eller priset har rört sig mot spelet). Riktningen sparas per tips och redovisas på Statistik.
4. **Notiser:** samma form på alla (rubrik, en rad, symbol via ntfy-taggar, tryck öppnar sidan); ny notis "Linjen har flyttat" (en gång per tips och ny linje, bara vid uppladdning); avgjort-notisen med antal och kronor.
5. **Fliken Lag, hockey:** NHL:s tabell (`/v1/standings/now`, gratis), division och wildcard; lagsida med placering, svit, nästa match och form, de tio senaste matcherna (skott på mål, insläppta skott, mål, insläppta mål, motståndare), våra spel på laget och bästa spelarna och målvakterna (NHL:s `club-stats`, hämtas i webbläsaren när sidan öppnas).
6. **Fliken Lag, fotboll:** de sex ligorna som rutor med logga, tabell räknad ur football-datas resultat för pågående säsong, lagsida med hörnor, kort, skott, skott på mål och mål per match, våra spel och bästa spelarna (apifootballs lagdata, som redan hämtas för klubbmärkena).

### Chans live: förregistrering (2026-12-10, version 20, varianterna 125–127, innan någon siffra räknats)

- **Data:** NHL:s play-by-play för grundserien (`data/raw/nhl_pbp/`): 2025/26 är träning, 2026/27 hittills är prov. Skott på mål = händelserna `shot-on-goal` och `goal` utanför straffläggning, ordinarie tid och förlängning (som Unibets marknader "inklusive förlängning"). Kontrolleras mot NHL:s lagstatistik per match innan provet. Lagens väntade skott före matchen ur den godkända skottmodellen (`skottmodell.walk_forward`, bara tidigare matcher).
- **Mätpunkter:** varje hel minut 1–59 av ordinarie tid och vid slutet av ordinarie tid. Linjer: lagets 22,5–32,5 och matchens 50,5–60,5, alla på varje mätpunkt (samma linjer som är godkända före matchen). Utfall: slutligt antal över linjen.
- **Före (jämförelse):** skottmodellens chans före matchen, oförändrad under matchen.
- **G (variant 125):** skott hittills + återstående skott negativt binomialfördelade med medel = väntat före matchen × andel tid kvar och spridningen skalad på samma sätt; förlängningen ingår som väntade skott i förlängning × chansen att matchen går till förlängning (båda skattade på träningsdatan, chansen per ställning och minut).
- **H (variant 126):** som G, men lagets takt uppdateras med det laget skjutit hittills (gamma-poisson: före-matchen-förväntan som prior med skottmodellens spridning).
- **I (variant 127):** H med takten för resten av matchen multiplicerad med en faktor per period och ställning sedd från laget (−2 till +2), skattad på träningsdatan.
- Matchens total: lagens återstående skott faltas (oberoende).
- **Krav för att visas:** den valda modellen ska ha lägre log loss än Före med 95 % intervall helt under noll (bootstrap per match, 1 000 dragningar) och vara kalibrerad (tio grupper; ingen grupp med minst 500 punkter avviker mer än 3 procentenheter). H ersätter G bara om H − G har intervallet helt under noll; I ersätter den valda på samma sätt. Redovisas även de sista tio minuterna. Klarar ingen kravet visas ingen siffra.

**Utfall 2026-12-10 (version 20 i `docs/backtest-resultat.md`): inte godkänd, ingen siffra visas.** Play-by-play stämmer med NHL:s lagstatistik i 882 av 888 lag-matcher. G slår Före med bred marginal (log loss 0,4390 mot 0,6644), men H och I tillför inget mot G (intervallen går över noll), och G klarar inte kalibreringskravet: i grupperna 70–80 % och 80–90 % ligger utfallet 3,3 och 3,2 procentenheter under prognosen (kravet är högst 3). Modellen är alltså något för säker när spelet ser ut att gå in. Enligt förregistreringen visas ingen chans live. Testdelen används inte för justeringar.

**Nästa prov (förregistrerat 2026-12-10):** J (variant 128) = G med logistisk kalibrering (a + b · logit p) skattad på träningsdatan 2025/26. Prövas framåt på grundseriematcher spelade från 2026-12-11, när minst 300 nya matcher finns (omkring mitten av januari), med samma krav (lägre log loss än Före med intervallet under noll och kalibrering inom 3 procentenheter). G:s prov ovan används inte igen.

## 61. Efter provperioden: rätta det vi vet har gått fel (2026-12-19; användarens beslut efter redovisningen)

Följer färdplanen "Efter provperioden" (steg 3 Rätta, steg 4 Gratis källor, steg 5 Bygga ut). Allt efter 2026-12-19 kl. 13:29 svensk tid redovisas som ny modellversion.

### Beslut som gäller direkt (inga modellprov)

- **Serie A skrotas helt** (användarens beslut). Filer från Serie A granskas inte (`fotbollsfiler.BORTTAGNA`), ligan finns inte i matchlistan, Att ladda upp, Matcher, översiktslänkarna eller fliken Lag. Historik och statistik behåller provperiodens Serie A-spel med sitt namn. Redovisat utfall som skäl: 8 av 20 gick in mot 15 väntade, −762 kr; mest hörnor-under och kort-under. Championship behålls (8 avgjorda spel säger inget).
- **Kombo av visade singlar räknas inte i totalerna** (användarens val b: man spelar antingen singlarna eller kombon). En kombo vars alla ben också visades som singlar (`tips.ar_dubbel`) står kvar i listan och i kombosraden, men räknas inte i Avgjort-summan, gårdagsraden, veckokorten, Sammanfattningens kronor eller Historikens kurva och veckor under "Alla". Bara visning och redovisning; böckerna är oförändrade.

### Förregistrering (innan något räknats), varianterna 129–132

Provperiodens data räcker inte för att skatta en justering: en krympning mot oddset per sida gav intervallet 0–1 för vikten i båda sporterna. Justeringarna skattas därför på historiken och prövas där, med samma uppdelning i tränings- och provsäsonger som tidigare (version 13–15). Provsäsongerna har använts förut; varianterna räknas därför med i Benjamini–Hochberg.

- **129, omkalibrering per sida i fotbollens antalsmodeller:** för varje familj (hörnor, kort, skott, skott på mål; lag och match) skattas a + b · logit(p_över) på träningssäsongerna, med matchbilden där den används. Under = 1 − över. Krav: lägre log loss än dagens modell med 95 % intervall helt under noll (bootstrap per match), och ingen chansgrupp med minst 500 punkter avviker mer än 2 procentenheter, på över- och under-sidan var för sig. Klarar en familj kraven ersätter kalibreringen dagens modell för den familjen.
- **130, samma kalibrering för hockeyns lag- och matchskott** (skottmodellen, version 10).
- **131, domaren i kortmodellen (Premier League och Championship, football-datas kolumn Referee):** domarens kort per match i tidigare matcher, krympt mot ligasnittet med k matcher (k väljs på träningen bland 5, 10, 20), som faktor på båda lagens väntade kort. Krav som för 129 på kortlinjerna i de två ligorna, mot 129-versionen om den godkänts, annars mot dagens modell. Övriga ligor saknar domaren gratis.
- **132, spelarmodellens överskattning:** samma logistiska kalibrering per marknad (skott, poäng, assist) på MoneyPucks matchloggar, träning 2024/25, prov 2025/26. Krav som för 129.

Uppföljning framåt: från 2026-12-20 märks böckernas spel med modellversion, och över och under redovisas för sig.

### Resultat (2026-12-19, version 21 i `docs/backtest-resultat.md`)

Testsäsonger fotboll 2021/22–2026/27 (fem ligor, Serie A borttagen), hockey från 2025-10-01. BH över avsnittets 15 prov.

| Variant | Familj | Förbättring i log loss [95 % KI] | Kalibrering | Utfall |
|---|---|---|---|---|
| 129 | Fotboll, matchens kort | +0,00065 [+0,00014; +0,00118] | inom 2 pe | **godkänd** |
| 129 | Fotboll, lagens skott | +0,00043 [+0,00025; +0,00060] | inom 2 pe | **godkänd** |
| 129 | Fotboll, lagens kort | +0,00052 [+0,00017; +0,00089] | 10–20 % och 80–90 % utanför | inte godkänd |
| 129 | Fotboll, matchens skott | +0,00044 [+0,00021; +0,00069] | 0–10 % utanför | inte godkänd |
| 129 | Fotboll, hörnor (lag, match), skott på mål (lag, match) | intervallet når noll | | inte godkända |
| 130 | Hockey, lagets och matchens skott | −0,00006 resp. +0,00019, intervallen når noll | | inte godkända |
| 131 | Domaren i kortmodellen (E0, E1) | +0,00322 [+0,00153; +0,00506] | 10–20 % utanför (+2,8 pe) | inte godkänd |
| 132 | Spelarens skott | +0,00008 [+0,00001; +0,00016] | inom 2 pe | **godkänd** |
| 132 | Spelarens poäng och assist | intervallet når noll | | inte godkända |
| 133 | Domaren plus omkalibrering (E0, E1, kort) | +0,00369 [+0,00188; +0,00554] | inom 2 pe | **godkänd** |

Variant 133 registrerades efter att 131 fallit på kalibreringskravet, före körningen; testsäsongerna var redan använda av 131 och provet räknas i BH. Förbättringarna är små: kort över låg 1,5–2 pe för lågt i dagens modell och flyttas upp; domaren är den största enskilda förbättringen hittills i fotbollens antalsmodeller. Inget av detta visar värde mot spelbolagen.

**Införande (modellversion 2, `felodds/kalibrering.py`):** bara för matcher vars filer inte var uppladdade när versionen infördes (`GAMLA`, användarens beslut). Domaren läses ur football-datas `fixtures.csv` (hämtas högst var tredje timme); saknas den används 129 för matchens kort och dagens modell för lagens kort. Testperioden 2026-12-19 kl. 14:30 till 2027-01-09 kl. 14:30 svensk tid (`pappersbok.TESTPERIOD_*`) räknar bara spel registrerade i perioden på nya matcher.

**Kombo-redovisningen ändrad samma dag (användarens andra svar):** visas två singlar som också bildar en visad kombo räknas kombon i totalerna och singlarna inte (`tips.raknas_ej`, `tackta_singlar`); är bara ett ben en visad singel räknas både singeln och kombon.

## 62. Gratis källor: domaren i NHL, istid i powerplay och domaren i fler fotbollsligor (2026-12-19; användarens beslut)

Följer steg 4 (Gratis källor) i färdplanen "Efter provperioden". Skrivet innan något hämtats eller räknats.

### Förregistrering, varianterna 134–136

Gemensamt: den nya modellen är logit(p') = a + b · logit(p) + c · x, där p är dagens modells chans före kalibrering och x den nya variabeln; a, b och c skattas på träningen. Krav för godkännande:

1. lägre log loss än det som används live i dag (modellversion 2), med 95 % intervall helt på rätt sida (bootstrap per match);
2. lägre log loss än samma kalibrering utan variabeln (a + b · logit(p), skattad på samma träning), med 95 % intervall helt på rätt sida, så att det är variabeln och inte kalibreringen som ger förbättringen;
3. Benjamini–Hochberg (FDR 0,20) över avsnittets 9 prov, med det större av de två p-värdena;
4. ingen chansgrupp om 10 procentenheter med minst 500 punkter avviker mer än 2 procentenheter.

En godkänd variant gäller bara nya filer och märks modellversion 3.

- **134, domaren i NHL:** domarnas namn ur NHL:s `right-rail` för alla matcher i grundserien från 2023/24. Domarens faktor = (utvisningar i hans tidigare matcher + 20 · ligasnittet) / (antal matcher + 20) / ligasnittet; utvisningar = summan av lagens `penaltiesFor` i MoneyPucks lagfil; bara matcher före matchdagen. x = log av snittet av matchens två domares faktor. Familjer: lagets skott på mål och matchens skott på mål (skottmodellen, version 10, godkända linjer), spelarens poäng och assist (spelarmodellen, version 4, alla linjer). Träning före 2025-10-01, prov därefter. 4 prov. Live kräver att NHL visar domarna före nedsläpp; finns de bara efter start går variabeln inte att använda även om den godkänns.
- **135, istid i powerplay:** spelarmodellen har redan väntad istid (tidsviktat snitt av de fem senaste matcherna). Nytt: x = spelarens andel av istiden i powerplay (5 mot 4 i MoneyPucks loggar) de fem senaste matcherna med samma vikter, minus andelen i takt-underlaget (säsongsfönstret). Familjer: skott, poäng, assist. Träning före 2025-10-01, prov därefter. 3 prov.
- **136, domaren i La Liga, Ligue 1 och Bundesliga:** domaren ur apifootballs sparade historik (`data/fotboll_lineups` på grenen data, från 2021/22), kopplad till football-datas matcher på datum och lag. x = log av domarens faktor räknad som i 131/133 (k = 20, kort per match, bara tidigare matcher). Familjer: matchens kort och lagens kort, de tre ligorna tillsammans. Historiken börjar 2021/22, så träning 2021/22–2023/24 och prov 2024/25–2026/27 (kortmodellens parametrar skattades på 2015/16–2020/21 och berörs inte). 2 prov. Live kräver kvällens domare, som för de ligorna bara finns hos apifootball mot betalning; godkänns varianten kopplas den inte in förrän användaren beslutat om det.

### Resultat (2026-12-19, version 22 i `docs/backtest-resultat.md`)

`scripts/kalibrering_v3.py`, resultat i `data/kalibrering_v3.json`. Domarna i NHL hämtade för 4 502 matcher (2023/24–2026/27, 47 domare); domaren i fotboll kopplad till 89 % av matcherna i La Liga, Ligue 1 och Bundesliga. BH över avsnittets 9 prov.

| Variant | Familj | Mot live [95 % KI] | Mot kalibrering utan variabeln [95 % KI] | Kalibrering | Utfall |
|---|---|---|---|---|---|
| 134 | NHL-domaren, lagets skott | +0,00003 [−0,00105; +0,00109] | +0,00009 [−0,00005; +0,00023] | 0–10 % utanför | inte godkänd |
| 134 | NHL-domaren, matchens skott | +0,00029 [−0,00186; +0,00255] | +0,00010 [−0,00085; +0,00103] | 30–60 % utanför | inte godkänd |
| 134 | NHL-domaren, spelarens poäng | +0,00005 [−0,00005; +0,00015] | ±0,00000 | inom 2 pe | inte godkänd |
| 134 | NHL-domaren, spelarens assist | +0,00008 [−0,00001; +0,00017] | ±0,00000 | inom 2 pe | inte godkänd |
| 135 | Istid i powerplay, spelarens skott | +0,00003 [+0,00000; +0,00005] | +0,00003 [+0,00000; +0,00005] | inom 2 pe | **godkänd** (p 0,009) |
| 135 | Istid i powerplay, poäng | +0,00004 [−0,00005; +0,00015] | sämre | inom 2 pe | inte godkänd |
| 135 | Istid i powerplay, assist | −0,00002 | sämre | inom 2 pe | inte godkänd |
| 136 | Domaren (SP1, F1, D1), matchens kort | +0,00088 [−0,00181; +0,00356] | +0,00189 [−0,00066; +0,00441] | 20–40 % och 70–80 % utanför | inte godkänd |
| 136 | Domaren (SP1, F1, D1), lagens kort | +0,00192 [−0,00009; +0,00379] | +0,00154 [−0,00007; +0,00313] | inom 2 pe | inte godkänd (intervallen når noll) |

Domaren i NHL säger inget om skotten eller poängen. Domaren i de tre fotbollsligorna pekar åt samma håll som i England men är inte säkerställd på tre provsäsonger; det finns alltså inget mätt skäl att betala apifootball för domarnas skull. Istiden i powerplay klarade kraven för skott, men förbättringen är mycket liten (ungefär en tredjedel av 132): en spelare som flyttats upp i powerplay får cirka 0,2–0,5 procentenheter högre chans för över.

**Införande (modellversion 3, `felodds/kalibrering.py`):** `PP_SKOTT` på spelarens skott, x ur MoneyPucks istid i 5 mot 4 (`spelarlogg.pp_andel_x`, `med_pp` i `matchdag.load_player_logs`; matcher som bara finns i NHL:s loggar saknar powerplay-istid och räknas inte in i x). Bara för NHL-filer som inte var uppladdade när versionen infördes (`GAMLA_V3`); spelen märks `modellversion` "v3". Övriga marknader är oförändrade (version 2). Testperioden räknar v3-spelen som förut.

## 63. Modellen mot Unibets eget pris på alla linjer i provperiodens filer (2026-12-19; användarens beslut: kalibrera efter vad provperioden visade)

Provperioden visade att de valda spelen gick in mer sällan än modellen sa (fotboll 65 % mot 69 %, hockey 60 % mot 64 %), mest på under. Det väntas även för en välkalibrerad modell: vi väljer just de linjer där modellen och oddset är oense, och där har oddset ofta rätt. Frågan är därför om modellen säger något utöver Unibets pris, och hur mycket den ska väga mot det. Skrivet innan något räknats.

**Underlag:** alla Unibet-filer som laddades upp 2–19 december (grenen data och säkerhetskopiorna; för en match som laddats upp flera gånger används den senaste filen), bara tvåsidiga linjer (över/under, ja/nej), Unibets pris utan marginal (proportionellt). Modellens chans tas ur samma walk-forward-räkning som valideringen (bara tidigare matcher), med modellversion 2 där den gäller. Utfallet ur MoneyPuck och NHL (hockey) och football-data (fotboll).

**Förregistrering, varianterna 137–142:** logit(p') = a + b · logit(p_modell) + c · logit(p_Unibet), skattad och prövad med en dag i taget utanför skattningen (leave-one-day-out). Grupper: 137 NHL lagets och matchens skott, 138 spelarens skott, 139 spelarens poäng och assist, 140 fotbollens hörnor, 141 kort, 142 skott och skott på mål (bara tvåsidiga linjer).

Krav för att blandningen ska ersätta modellens chans när tips väljs: (1) lägre log loss än modellen ensam, 95 % intervall helt på rätt sida (bootstrap per match); (2) BH (FDR 0,20) över de sex grupperna; (3) ingen chansgrupp om 10 pe med minst 200 punkter avviker mer än 3 pe (mindre underlag än i avsnitt 61). En godkänd blandning gäller nya filer som modellversion 4.

Redovisas också, utan krav: modellen mot Unibet ensam (log loss), om modellen tillför något utöver Unibet (blandningen mot Unibet ensam med a + c · logit(p_Unibet)), och träffen för linjer med minst +5 % värde enligt modellen mot modellens, blandningens och Unibets väntade träff.

**Resultat (2026-12-19, `scripts/marknadsprov.py`, `data/marknadsprov.json`): ingen grupp klarade kraven. Ingen modellversion 4.**

| Nr | Grupp | Linjer (matcher) | Log loss modell | Unibet | Blandning | Blandning mot modell (95 % KI) | BH | Kalibrering | Klarar |
|---|---|---|---|---|---|---|---|---|---|
| 137 | NHL lagets och matchens skott | 363 (121) | 0,6810 | 0,6896 | 0,6737 | +0,0073 (−0,0151 till +0,0280) | nej | ja | nej |
| 138 | NHL spelarens skott | 1 752 (96) | 0,6875 | 0,6825 | 0,6838 | +0,0037 (−0,0012 till +0,0088) | ja | nej | nej |
| 139 | NHL spelarens poäng och assist | 7 145 (121) | 0,5427 | 0,5459 | 0,5411 | +0,0016 (−0,0007 till +0,0040) | ja | ja | nej |
| 140 | Fotboll hörnor | 1 855 (99) | 0,6139 | 0,6142 | 0,6131 | +0,0009 (−0,0112 till +0,0136) | nej | ja | nej |
| 141 | Fotboll kort | 532 (92) | 0,5523 | 0,5582 | 0,5573 | −0,0050 (−0,0235 till +0,0140) | nej | ja | nej |
| 142 | Fotboll skott och skott på mål | 0 | – | – | – | Unibet har bara över, inga tvåsidiga linjer | – | – | – |

Redovisat utan krav:
- **Modellen mot Unibet:** modellen har lägre log loss än Unibets pris utan marginal för lagens och matchens skott i NHL, spelarens poäng och assist, och fotbollens kort; lika för hörnor; **sämre för spelarens skott** (0,6875 mot 0,6825). Där väger modellen nästan ingenting i blandningen (b 0,13 mot Unibets c 0,89), och modellen tillför ingenting utöver Unibet (−0,0004, KI −0,0013 till +0,0003).
- **Linjer med minst +5 % värde enligt modellen (odds 1,20–2,29), avkastning till Unibets odds, KI per match:** spelarens skott under 276 linjer, gick in 51,8 % mot modellens 61,7 %, −6,7 % (−18,6 till +5,7); spelarens poäng under 307 linjer, 58,0 % mot 65,2 %, −2,4 %; spelarens assist under 237 linjer, 68,8 % mot 70,6 %, +6,6 % (−3,6 till +16,1); lagets skott under 58 linjer, 55,2 % mot 61,2 %, −0,6 %; matchens skott under 41 linjer, 61,0 % mot 60,9 %, +11,7 %; fotbollens kort under (lag 58, match 41) 74 % och 73 % mot modellens 74 %, +10,8 % och +10,3 %; hörnor över och under −1 till +12 %. Alla intervall utom lagets skott över (14 linjer, +46 %) går genom noll. Linjer i samma match hänger ihop; underlaget är litet.
- **Tolkning:** felet på provperiodens under-spel sitter framför allt i **spelarens skott (under)** och i mindre mån **spelarens poäng (under)**: där överskattar modellen under med 7–10 pe på just de linjer den väljer, medan Unibets pris träffar. På fotbollens kort och hörnor och på lagens skott i NHL stämmer modellens chans på de valda linjerna. NHL-modellen för lagens skott ligger cirka 0,7–1 skott per match för lågt den här säsongen (54,9 mot 53,9), mindre än i valideringen före säsongen.
- **Vad som följer:** reglerna ändras inte av det här provet (inget klarade kraven). Ett eventuellt stopp eller hårdare krav för spelarens skott under kräver användarens beslut och en egen förregistrering.

## 64. Nya marknader med gratis historik: fouls, målvaktsräddningar, PP-mål och PP-poäng (2026-12-19 kväll; användarens beslut: prövas före testperiodens start, läggs till under kvällen bara om de klarar kraven)

Alla fyra finns i Unibets filer (kontrollerat i provperiodens filer): fotbollens "Total Fouls conceded" (match och lag) och "Goalkeeper Saves" (match och lag), bara som över, avgörs med Opta; NHL:s "Total Power Play Goals" (match 1,5 och lag 0,5, över/under) och "Player To score at least 1 Power Play Points" (ja/nej). Skrivet innan något räknats.

**Underlag och modell:**
- Fotboll (football-data.co.uk, Premier League, Championship, La Liga, Ligue 1 och Bundesliga): fouls = `HF`/`AF` (fouls som laget gjort, samma sak som Unibets "fouls conceded"); räddningar för ett lag = motståndarens skott på mål minus motståndarens mål (football-data saknar räddningar; självmål och skillnader mellan leverantörer gör måttet ungefärligt). Samma antalsmodell som hörnor och kort (`felodds/antalsmodell.py`): ligans snitt × lagets styrka framåt × motståndarens styrka bakåt, negativ binomial. Parametrarna väljs på träningssäsongerna 2015/16–2020/21 för Championship, La Liga och Ligue 1 och används oförändrade för Premier League och Bundesliga, som i avsnitt 41; test 2021/22–2026/27.
- NHL: facit ur NHL:s play-by-play (målen med numerärt läge, målskytt och assist; `scripts/nhl_ppmal_hamta.py`, 2023/24–2026/27). Ett mål är PP-mål när laget har fler utespelare än motståndaren och den egna målvakten är kvar i mål, eller när skillnaden är minst två (kontrolleras mot NHL:s officiella `powerPlayGoals` för 2026/27). PP-mål per lag och match: samma antalsmodell som hockeyns skott (lagets styrka framåt, motståndarens bakåt), parametrar valda på 2023/24, test 2024/25–2026/27. PP-poäng: spelarens tidsviktade PP-poäng per match (mål eller assist på PP-mål), krympt mot positionens snitt, Poisson: P(minst 1) = 1 − e^(−λ); halveringstid och krympning väljs på 2023/24.

**Förregistrering, varianterna 143–149:** 143 fotbollens fouls per lag, 144 fouls i matchen, 145 målvaktsräddningar per lag, 146 räddningar i matchen, 147 NHL PP-mål per lag, 148 PP-mål i matchen, 149 spelarens PP-poäng (minst 1).

**Krav per linje (samma som avsnitt 38 och 41):** (1) lägre log loss än basnivån, 95 % intervall helt över noll (kluster per match); basnivån är ligans andel över linjen i matcher före dagen (fotboll, PP-mål) och spelarens egen andel matcher med PP-poäng före matchen, (k + 0,5)/(n + 1) (PP-poäng); (2) BH (FDR 0,20) över alla linjer i avsnittet; (3) snittprognosen avviker högst 2 pe från utfallet. Linjer där andelen över i träningsdelen ligger utanför 15–85 % prövas inte (fotboll och PP-mål); PP-poäng prövas för spelare med minst 10 tidigare matcher. Godkända linjer får ge tips och böcker på samma villkor som övriga marknader och märks modellversion 4 ("v4"). Inte godkända marknader granskas inte.

**Förbehåll som ska sägas:** marknaderna prövas mot en enkel basnivå, inte mot spelbolaget (Unibet har bara över på fouls och räddningar, så marginalen går inte att räkna bort); räddningar och fouls avgörs av Unibet med Opta, medan facit här är football-data.

**Resultat (2026-12-19, `scripts/marknader_v4.py`, `data/fotboll_antal_v4.json`, `data/nhl_pp_v4.json`): räddningar och spelarens PP-poäng godkända; fouls stoppade; PP-mål inte godkända. Modellversion 4.**

| Nr | Marknad | Godkända linjer | Förbättring mot basnivån (log loss) | Beslut |
|---|---|---|---|---|
| 143 | Fotboll fouls per lag | alla 8 + 8 klarade kraven | +0,027 till +0,063 | **stoppad** (se nedan) |
| 144 | Fotboll fouls i matchen | alla 12 + 13 klarade kraven | +0,026 till +0,072 | **stoppad** |
| 145 | Räddningar per lag | 1,5–4,5 (båda grupperna) | +0,011 till +0,026 | godkänd |
| 146 | Räddningar i matchen | 3,5, 5,5, 6,5, 7,5 (CH, LL, L1); 7,5, 8,5 (PL, BL) | +0,004 till +0,007 | godkänd för de linjerna (4,5 föll på avvikelsen 2,2 pe; 3,5–6,5 i PL/BL hade intervall genom noll) |
| 147 | NHL PP-mål per lag (0,5) | – | −0,0015 (KI −0,0054 till +0,0025) | inte godkänd |
| 148 | NHL PP-mål i matchen (0,5, 1,5) | – | −0,0030 och −0,0034 | inte godkänd |
| 149 | Spelarens PP-poäng (minst 1) | 0,5 | +0,0028 (KI +0,0024 till +0,0033), 111 645 spelarmatcher, avvikelse 0,2 pe | godkänd |

- **Fouls stoppade efter provet (beslut i efterhand, försiktigt):** Unibets linjer vid odds kring 1,90 ligger 1–7 fouls över football-datas snitt i samma liga (Bundesliga 28,5 mot 21,6, Ligue 1 31,5 mot 24,9, Premier League 27,5 mot 23,5, La Liga 25,5 mot 24,8). Opta räknar alltså fler fouls än football-data, och modellen skulle ge 26–32 % för över där Unibets pris säger 54 %. Modellen mäter fel sak; marknaden granskas inte.
- **Räddningar:** Unibets linjer (6,5 i matchen) stämmer med football-datas snitt (5,7–7,2), och modellens snittchans för över (40–47 %) mot Unibets 49–54 % motsvarar ungefär marginalen på en marknad med bara över. Måttet är ungefärligt (skott på mål minus mål); Unibet avgör med Opta. Lagens räddningar i Serie A prövades inte (ligan är borttagen, avsnitt 61).
- **PP-mål:** regeln för powerplay stämmer med NHL:s officiella `powerPlayGoals` i 99,7 % av lagmatcherna, men modellen slår inte ligans andel. Lagens PP-mål är i praktiken slump från match till match med den här informationen.
- **PP-poäng:** välkalibrerad (prognos 24,6 % mot utfall 25,7 % i klassen 20–30 %, 33,0 % mot 32,2 % i 30–40 %); halveringstid 40 matcher, krympning 5 matcher. I drift (`felodds/ppmodell.py`): läget byggs ur föregående och pågående säsongs play-by-play (avslutade säsonger i `data/nhl_ppmal/`, pågående hämtas i varje molnkörning till `data/raw/nhl_ppmal_<säsong>.jsonl.gz` och sparas på grenen data); rollregeln gäller (ja bara för spelare i PP/kedja 1–2/backpar 1). Rättas mot NHL:s play-by-play (`nhl_snabb`), inte mot MoneyPuck.
- **Båda godkända marknaderna gäller bara nya filer** (`KAL.ny_modell`/`ny_modell3`) och märks "v4". Ja-oddset på PP-poäng ligger nästan alltid över 2,29, så tips blir i praktiken nej-spel.

## 65. Unibets matchfiler hämtas automatiskt kl. 10, 12 och 19 (2026-12-27; användarens beslut under testperioden)

Ersätter regeln att Unibet aldrig hämtas automatiskt (den gäller fortfarande ATG och andra spelbolag). Användaren uppger att Unibet på fråga har svarat att det är tillåtet att göra det automatiskt. Utan det svaret hade punkt 9.3 i Unibets villkor (version 5, 15 december 2026) hindrat det. Drar Unibet tillbaka beskedet stängs hämtningen av med repovariabeln `UNIBET_HAMTNING` = `nej` (Settings → Secrets and variables → Actions → Variables).

**Så hämtas det:** samma öppna adresser som länkarna på sidan, ingen inloggning, en fil i taget med två sekunders paus, högst en omgång per klockslag, bara dagens matcher (fotboll samma svenska datum, NHL kvällen och natten; ändrat 2026-12-29, användarens beslut). Svarar källan 401, 403, 429 eller 451 avbryts omgången och nästa försök görs först vid nästa klockslag.

**Oförändrat:** modellerna, kraven för tips, högst tre singlar och två kombos, böckerna. Ett spel registreras första gången det klarar kraven.

**Vid uppföljningen:** spel före och efter 2026-12-27 för sig, och nya spel per klockslag (10, 12, 19) med träff, avkastning och hur oddset rörde sig efteråt. Fler granskningar ger fler tillfällen att hitta spel, så antalet går inte att jämföra rakt av med provperioden.

## 66. Modellen öppnas en sista gång före 1 januari: styrkor och svagheter (2026-12-29; användarens beslut)

Användaren tänker börja följa systemet 1 januari 2027 och vill först stärka det som fungerar och ta bort det som inte gör det. Skrivet innan något räknats på de nya matcherna.

**Princip:** styrkorna och svagheterna pekades ut på provperiodens filer (avsnitt 63: NHL till och med 18 december, fotboll till och med 14 december). De prövas nu på **nya matcher** (NHL 19–28 december, fotboll 15–28 december), som inte har använts till något. Pappersböckernas resultat används inte för att välja något.

**Förregistrering, varianterna 150–154:**
- **150, dämpning mot Unibets pris:** logit(p') = ½ · logit(p_modell) + ½ · logit(p_Unibet utan marginal), fast vikt utan skattade tal, för tvåsidiga linjer. Krav: lägre log loss än modellen ensam på de nya matcherna, alla grupper ihop, 95 % intervall helt på rätt sida (bootstrap per match), och BH. Gäller sedan bara grupper där dämpningen är bättre i båda perioderna. Marknader med bara över (fotbollens skott, skott på mål, räddningar) omfattas inte.
- **151, stopp för spelarens skott under:** blir aldrig tips. Krav: på nya matcher (a) modellen överskattar under-linjerna med minst +5 % värde (odds 1,20–2,29) med minst 5 pe, och (b) modellens log loss för spelarens skott är inte bättre än Unibets.
- **152, stopp för spelarens poäng under:** samma två krav för spelarens poäng.
- **153, snabbare ligasnitt i hockeyns skottmodell:** ligans skott per match som tidsviktat snitt i stället för snittet av alla matcher; halveringstid 150, 300 eller 600 matcher väljs på matcher före 2025-10-01 och prövas därefter. Krav som variant 130: lägre log loss med intervall helt på rätt sida, BH, ingen chansgrupp med minst 500 punkter mer än 2 pe fel.
- **154, fotbollens kort med rött kort = 2:** kalibreringen för matchens kort (129) och domarkalibreringen för Premier League och Championship (133) skattas om med den rättade räkningen (träningssäsongerna) och jämförs på testsäsongerna mot de tal som används nu. Räkningen är redan rättad i underlaget; det här gäller bara kalibreringen. Samma krav som 129.

BH (FDR 0,20) över 150, 153 och 154 (två delar). 151 och 152 är stopp i försiktig riktning och prövas med kraven ovan. Stoppade spel fortsätter att samlas i pappersboken som mätning men visas aldrig som singel eller i en kombo.

**Styrkor:** marknaderna där modellen slog Unibet i avsnitt 63 (lagets och matchens skott, spelarens poäng och assist, fotbollens kort) kontrolleras på de nya matcherna och redovisas. Ingen marknad får lättare krav för att den gått bra.

**Därefter låses modellen** till 300 avgjorda visade tips. Bara fel rättas.

## 67. Januarimodellen: urvalet (2026-12-29 kväll; användarens svar på fyra frågor)

Användaren vill ha färre men bättre tips, kombos bara med hårdare krav, svaga marknader stoppade om de faller i provet och oddsintervallet avgjort av datan. All data från prov- och testperioden analyseras den 29:e; inget kopplas in förrän den 30:e. Skrivet innan urvalsproven räknats. (Avsnitt 66 startades och avbröts den 29:e; resultatfilen har inte lästs när det här skrivs.)

**Underlag:** alla linjer i alla Unibet-filer 2–28 december, modellens walk-forward-chans, Unibets odds och träffen i de 10 senaste matcherna före dagen. Period A = avsnitt 63:s matcher, period B = nyare matcher. Urvalet väljs på A och kontrolleras på B. Domarfaktorn ingår inte (ingen lista bakåt).

**Förregistrering, varianterna 155–160.** Bas = dagens krav (minst +5 % värde, minst 60 % chans, odds 1,20–2,00, minst 60 % träff i senaste 10). Varje variant ändrar en sak, alternativen inom parentes, bästa på A tas till B:
- 155 lägsta värde (8 %, 10 %, 15 %)
- 156 tak för gapet mellan modell och oddsets chans utan marginal (8, 12, 15 pe)
- 157 oddsintervall (1,20–1,50; 1,50–2,00; 1,40–2,00; 1,50–2,29 med chans minst 50 %)
- 158 värdet räknas på den dämpade chansen från 150 (minst 0 %, 2 %, 5 %)
- 159 träffkrav (inget, 70 %, 80 %)
- 160 kombon: båda benen måste klara 158:s krav

**Mått:** avkastning per spelad linje och träff mot modellens chans, intervall ur bootstrap per match. **Krav:** högre avkastning än basen på A **och** på B, och träffen närmare modellens chans på båda. Det visar inte en kant; med det här underlaget går det inte. En variant som bara är bättre på A används inte. Hårdare krav får införas på den här nivån eftersom de bara gör urvalet försiktigare; lättare krav (inget träffkrav, odds över 2,00) kräver dessutom att intervallet för skillnaden på A och B ihop ligger helt över noll.

Pappersböckerna redovisas i alla uppdelningar men väljer inget.

**Resultat, avsnitt 66 och 67 (2026-12-29 kväll; inget är inkopplat, det görs den 30:e).** Skript `scripts/sista_oppningen.py`, `scripts/januari_urval.py`; siffror i `data/sista_oppningen.json`, `data/januari_urval.json`.

| Nr | Vad | Utfall |
|---|---|---|
| 150 | Dämpad chans för alla linjer | Klarar inte (+0,0006, KI −0,0018 till +0,0031) |
| 151 | Stopp för spelarens skott under | **Klarar**: modellen 61,5 %, gick in 51,9 % (108 linjer), och modellens log loss är sämre än Unibets även på nya matcher (0,6902 mot 0,6885) |
| 152 | Stopp för spelarens poäng under | Klarar inte: överskattningen finns kvar (66,5 mot 60,0 %) men modellen är bättre än Unibet på poängen (0,5023 mot 0,5065) |
| 153 | Snabbare ligasnitt för NHL-skott | Klarar inte (−0,0006, KI −0,0016 till +0,0003) |
| 154 | Kortkalibrering med rött = 2 | Klarar inte: matchens kort bättre (+0,0003, KI över noll) men faller på chansgrupperna; med domare ingen skillnad |
| 155 | Högre lägsta värde | Klarar inte (10 % bättre på A, sämre på B) |
| 156 | Tak för gapet | Klarar inte med skarpa krav (12 pe: +42 % på A, −24 % på B) |
| 157 | Annat oddsintervall | Klarar inte. 1,20–2,00 ligger kvar |
| 158 | Värdet på dämpad chans minst +2 % | **Klarar**: A +9,6 % mot basens +6,6 %, B −3,0 % mot −5,6 %, och träffen närmare modellens chans på båda |
| 159 | Annat träffkrav | Klarar inte (70 % sämre på A, bättre på B) |
| 160 | 158 på kombons ben | Klarar inte (B har bara 5 kombinationer från en dag); strängare kombokrav är användarens beslut |

- **Rättelse:** första räkningen av 155–160 saknade kravet att värdets nedre gräns ska vara över noll, som alltid gäller skarpt. Då såg 156 och 157 godkända ut. Tabellen gäller skarpa krav. Rollregeln för spelare och domarfaktorn ingår inte.
- **Chansen på valda spel är för hög:** med skarpa krav säger modellen 72,6 % (A) och 70,2 % (B), 66,7 % och 57,4 % gick in; den dämpade chansen säger 65,7 % och 63,5 %.
- **Ingen kant är visad:** basens avkastning på A och B ihop är +2,0 % (KI −13 till +17 %), med 158 +5,0 % (−11 till +22 %).
- **Styrkor på nya matcher:** modellen har fortfarande lägre log loss än Unibet för spelarens poäng och assist, hörnor och kort (inget intervall helt över noll). **Lagets och matchens skott i NHL har tappat försprånget** (0,7081 mot 0,6960, 58 matcher).
- 151 och 152 påverkar få tips: bara tre av de cirka 87 visade singlarna var spelares skott eller poäng.

## 68. Januarimodellen byggs in (2026-12-29 kväll; användarens beslut "från och med imorgon, efter kvällens och nattens matcher, kör vi allt igång")

Skrivet innan något kopplats in. Gäller analyser från **2026-12-30 kl. 08:00 svensk tid** (`felodds/januari.py`, `START`). Allt som registreras dessförinnan hör till testperioden, som slutar då; därefter räknas en egen period, Januari. Modellernas sannolikheter är oförändrade (v1–v4); det som ändras är vad som får bli tips.

1. Spelarens skott under blir aldrig tips (variant 151). Pappersboken samlar dem fortfarande.
2. Tipset ska ha minst +2 % värde även på den sammanvägda chansen: logit = ½ · modellen + ½ · Unibets pris utan marginal (variant 158). Finns bara ena sidan antas 5 % marginal (0,95 ÷ oddset), som i provet.
3. Korten visar den sammanvägda chansen. "Ta inte under" är det högsta av 1,05 ÷ modellens chans och 1,02 ÷ sammanvägd chans.
4. Kombos: högst en per sport och speldag; varje ben ska klara tipskraven och ha minst 60 % sammanvägd chans (användarens önskemål, inte visat i datan).
5. Mätning: varje spel i böckerna får Unibets senaste pris utan marginal på samma linje vid varje senare hämtning före start. Måttet är hur mycket Unibets chans rört sig åt vårt håll sedan tipset. Mätningen väljer inget.

Därefter är modellen låst till 300 avgjorda visade tips. Bara fel rättas.

## 69. Två tillägg till Januarimodellen: spridning och startelvan (2026-12-29 kväll; användarens beslut "gör 2 och 4")

Skrivet innan något kopplats in. Gäller från samma start som avsnitt 68. Inget av tilläggen är prövat mot historiken: de är försiktighetsregler, inte visade förbättringar, och har därför inget variantnummer.

1. **Spridning:** högst två singlar per sport och speldag på samma typ av spel. Typ = statistik och håll: hockeyns skott på mål (lagets och matchens ihop), spelarens skott, poäng, assist och PP-poäng var för sig; fotbollens hörnor, kort och skott (skott, skott på mål och räddningar ihop), över och under var för sig. Räknas över dagens alla hämtningar. En tredje av samma typ ersätts av nästa bästa kandidat av en annan typ, om det finns någon.
2. **Startelvan:** ett fotbollstips märks "Spela inte" när elvan är ute och färre än 70 % av de ordinarie startar i laget spelet gäller (något av lagen när spelet gäller hela matchen). Gränsen är den som funnits sedan avsnitt 44 och väljs inte på utfallen. Samma sak för en kombo med ett sådant ben. Spelet ligger kvar i boken och i resultatet och märks `elva_stopp`, så att de kan redovisas för sig.

**Variant 161, rangordningen (förregistrerad 2026-12-29 kväll, innan den räknats; användarens fråga "finns det något mer vi kan slipa på").** När fler spel klarar kraven än de tre platserna väljs i dag det med högst nedre gräns enligt modellen. 161: välj det med högst värde på den sammanvägda chansen, både inom matchen och mellan matcherna. Samma underlag och perioder som avsnitt 67, kraven från avsnitt 68, högst tre per sport och dag. **Krav:** högre avkastning på A och på B, och träffen närmare den sammanvägda chansen på A och B ihop.

**Resultat 161 (`scripts/januari_rang.py`, `data/januari_rang.json`):** klarar de förregistrerade kraven men bygger på nästan ingenting: bara 4 av 62 valda spel skiljer. A +3,0 % mot −0,7 %, B +14,8 % mot +5,2 %, 62,9 % gick in mot 59,7 % (sammanvägd chans 62 %). Skälet att använda den är att tipsen då rangordnas efter samma chans som kraven bygger på, inte att förbättringen är visad. Inte inkopplad; användaren avgör.

**Beslut (2026-12-29 kväll):** användaren godkände variant 161. Den gäller från januaristarten för singlar, kombos och visningens ordning. Ingen automatisk paus. Därefter är modellen låst till 300 avgjorda visade tips.

## 70. Översynen kvällen före januaristarten (2026-12-29 kl. 22:50 svensk tid; användarens beslut: öppna, pröva allt, sedan igång)

Användaren hade en dålig fotbollskväll och såg fler spel än planerat ("4–5 singlar och 2–3 kombos"). Skrivet innan något nedan räknats. En enda kväll får inte styra modellen: kvällens resultat används inte för att välja något.

**Fel som hittats först:** ett visat tips kunde trängas undan av ett senare och förlorade då sin tipsmärkning i boken. 29 december visades därför sex fotbollssinglar och tre kombos, men Historiken räknade tre singlar. Det rättas oavsett proven: ett tips som visats räknas alltid.

**Urvalet** (samma linjer som avsnitt 67; period A och B är redan använda där, så resultaten är svagare än siffrorna ser ut; bara skärpningar kan införas):
- **162, marginalen på marknader med bara över** (fotbollens skott, skott på mål, räddningar): i dag antas 5 %. Faktorn k = utfall ÷ summan av 1/odds skattas på A (odds 1,20–2,29) och prövas på B. Krav: lägre log loss för Unibets chans på B, och k lägre än 0,95 (strängare).
- **163, vikten i den sammanvägda chansen per grupp** (0, 25 eller 50 % modell): bäst log loss på A, används om den också är bäst på B. Grupper: NHL lagets och matchens skott, spelarens skott, spelarens poäng och assist, fotbollens hörnor, kort, skott/skott på mål/räddningar. Vikt 0 betyder att gruppen inte kan ge tips.
- **164, chanskravet på den sammanvägda chansen** (minst 55, 58 eller 60 %): krav som avsnitt 67 (högre avkastning och träff närmare chansen på både A och B).
- **165, antal per dag** (1, 2 eller 3 singlar per sport): avkastning per plats i rangordningen. Bara redovisning; antalet är användarens val.

**Sannolikheterna** (tusentals matcher utan odds, tränas på äldre matcher och prövas på nyare; krav som avsnitt 61: lägre log loss med 95 % intervall helt på rätt sida, BH med FDR 0,20 över 166–169, ingen chansgrupp med minst 500 punkter mer än 2 pe fel):
- **166, NHL-skotten och matchbilden:** lagets väntade skott × exp(b · (vinstchans − 0,5)), vinstchansen ur vår målmodell före matchen.
- **167, NHL-skotten och vilan:** faktor för match dagen efter match, eget lag och motståndare.
- **168, fotbollens antal och vilan:** faktor för högst tre dygns vila (eget lag, motståndare) ovanpå matchbilden, för hörnor, kort, skott och skott på mål.
- **169, fotbollens ligasnitt:** halveringstid 100 eller 200 matcher i stället för 400.

**Tillägg (förregistrerat efter att 166–169 räknats för hörnor, kort, skott och skott på mål, innan det här räknats):** skotten per match har stigit i alla sex ligorna 2026/27 (till exempel Bundesliga 26,5 till 31,1, Premier League 25,0 till 27,7), och ligasnittet med halveringstid 400 matcher släpar efter. 169 räknas därför även för räddningar. **170:** skott, skott på mål och räddningar med halveringstiden från 169 plus omkalibrering per familj (logit(p') = a + b · logit(p), skattad på träningssäsongerna, som 129). Samma krav, BH över alla.

**Rättelse av underlaget (samma kväll):** Serie A ingick i första räkningen av 168–170, fast ligan är borttagen, och dess skottstatistik bytte räknesätt både 2018/19 och 2021/22 (25,6 till 20,4 och 21,9 till 25,9 skott per match). Det drev upp förbättringen med snabbare ligasnitt. 168–170 räknas om utan Serie A, både skattning, val av halveringstid och prov, och bara de siffrorna avgör. För att användas ska varianten dessutom inte vara sämre än dagens modell på Unibets linjer i december (log loss, A och B ihop).

**171–172, dubbelräknad drift (förregistrerat efter 166–170, innan det räknats).** Lagens styrkor mäts mot ligasnittet. När hela ligan ändras hamnar ändringen både i det ena lagets styrka framåt och i det andra lagets styrka bakåt, och räknas alltså två gånger. I NHL ligger modellen 0,9 ± 0,6 skott per match för lågt 2026/27. Rättelse: väntat antal = snitt × framåt × bakåt ÷ ligans genomsnittliga styrka just nu (medelvärdet av styrkorna för lagen som spelat någon av ligans senaste 60 matcher). **171:** NHL-lagens skott, ovanpå 167. **172:** fotbollens hörnor och kort (ovanpå dagens modell), skott, skott på mål och räddningar (ovanpå 170, med ny omkalibrering). Samma krav som ovan, BH över alla varianter i avsnittet, och inte sämre på Unibets linjer i december.

**Resultat (2026-12-29 kl. 23 svensk tid).** Skript `scripts/oversyn_modeller.py`, siffror i `data/oversyn_modeller.json`.

| Nr | Vad | Utfall |
|---|---|---|
| 162 | Annan marginal på marknader med bara över | Klarar inte (0,945 mot antagna 0,95; sämre på nyare matcher) |
| 163 | Annan vikt än hälften | Klarar inte: bästa vikten byter plats mellan perioderna för NHL-lagens skott och fotbollens skott. Spelarens skott 25 % är lika bra som 50 % |
| 164 | Högre krav på sammanvägd chans | Klarar inte (60 %: +15 % på A, −16 % på B) |
| 165 | Plats 1, 2 och 3 | Inget mönster: plats 1 +8 och −20 %, plats 2 −28 och +82 %, plats 3 +48 och +63 % |
| 166 | NHL-skott och vinstchans | Klarar inte (kalibreringen) |
| 167 | NHL-skott och match dagen efter match | **Klarar** (+0,00095, KI +0,00014 till +0,00173); eget lag −2,3 %, motståndaren +2,9 %. Unibets linjer i december: +0,0037 (KI +0,0004 till +0,0069) |
| 168 | Fotbollens vila | Klarar inte i någon statistik |
| 169 | Snabbare ligasnitt | Bara skott på mål klarar kraven ensamt; ersatt av 170 |
| 170 | Snabbare ligasnitt + omkalibrering | **Klarar**: skott +0,00097 (KI +0,00038 till +0,00157, halveringstid 100 matcher), skott på mål +0,00042, räddningar +0,00032 (200 matcher). Unibets linjer i december: +0,0004, +0,0043 och +0,0023 (intervallen går över noll) |
| 171 | NHL, driften räknad en gång | Klarar inte (+0,0006, KI −0,0009 till +0,0021), men felet i årets nivå blir mindre (0,8 till −0,2 skott per match) |
| 172 | Fotboll, driften räknad en gång | Hörnor och skott klarar provet på historiken men är sämre på Unibets linjer i december (−0,0010 och −0,0040); används inte. Kort, skott på mål och räddningar klarar inte |

- 171 kan prövas igen oförändrad när säsongen har fler matcher. Tills dess: hockeymodellen ligger 0,8 skott per match för lågt i år, vilket lutar våra skottips åt "under". Den sammanvägda chansen halverar felet.
- **Ingen kant är visad.** Januarireglerna på alla linjer 2–28 december, högst två per sport och dag: 55 spel, −1 % (KI −23 till +24 %). Med tre per dag: 65 spel, +8 % (−11 till +28 %).

**Inkopplat från januaristarten 2026-12-30 kl. 08:00 (inget ändras före dess):**
1. Modellversion 5: 167 och 170.
2. Högst **två singlar och en kombo per sport och speldag**, räknat över dagens alla hämtningar, och de två singlarna ska vara av olika typ (skärpning av avsnitt 69). Användarens önskemål om färre spel; antalet är inte valt av datan.
3. Ett visat tips är låst: det trängs aldrig undan av ett senare, och det räknas alltid i Historik. De fyra som trängts undan (Stuttgart under 2,5 kort 20 december; Hull, Bristol City och Burnley över skott på mål 29 december) räknas igen (`tips.aterstall_visade`, märkta `aterstalld`).

Därefter är modellen låst till 300 avgjorda visade tips.

## 71. Finslipningen natten före januaristarten (2026-12-30)

Användarens uppdrag: kontrollera, kalibrera och räkna antalet; bara skärpningar, inget väljs efter decembers resultat. Användaren godkände natten till den 30 december att rena fel rättas utan att vänta på svar, och att starten skjuts upp om regelfrågorna inte är besvarade kl. 08:00 svensk tid.

**Rena fel, rättade (`tests/test_finslipning_2026_12_30.py`):**

1. Ett spel som låg i boken utan att visas och blev tips vid en senare hämtning räknades på det gamla oddset (kortet 1.80, boken 1.68). Boken får nu kortets odds och chans (`tips._blev_tips`, `odds_forst`, `p_forst`, `tips_sedan`), och mätningen av Unibets pris börjar vid tipset.
2. En ombyggnad av sidan utan nya fotbollsfiler kunde visa ett tips som aldrig hamnade i boken. Nu visas då bara tips som redan finns där.
3. Ett hockeyspel som registrerats före starten registrerades inte på nytt i Januari (fotbollen gjorde det). Nu gör båda det.
4. En öppen kombo från en tidigare period spärrade en ny i Januari, och hockeyn kunde visa en kombo som inte fanns i boken.

**Kalibrering på decemberfilerna (alla linjer, odds 1,20–2,29).** Hockey, 179 matcher: modellen 56,1 %, sammanvägd 55,8 %, Unibet 55,5 %, utfall 56,3 %; log loss 0,6613 / 0,6592 / 0,6605. Fotboll, 160 matcher: 57,5 / 58,1 / 58,6 / 59,1 %; log loss 0,6499 / 0,6486 / 0,6524. Marginalen på tvåsidiga marknader är 8–9 %; på dem som bara har över gick 97 % av summan 1/odds in, så antagandet 0,95 behålls. Hockeyns lag- och matchskott över: modellen 46,5 %, sammanvägd 47,7 %, Unibet 49,0 %, utfall 53,8 % (utfall minus sammanvägd +1 till +11 procentenheter, bootstrap per match): sammanvägningen räcker inte mot den låga nivån. För visade tips per marknad är det för lite data.

**Antal i uppspelningen av december med januarireglerna:** 52 singlar (hockey 35, fotboll 17) och 6 kombos på 24 dagar, en dag utan tips. Alla 6 kombos återanvände minst en av dagens singlar.

**Användarens beslut (2026-12-30 kl. 01:05 svensk tid):**

1. Antalet är lagom: högst två singlar och en kombo per sport och speldag står kvar.
2. **Försiktighetsregel, inte en variant:** hockeyns lag- och matchskott under blir tips bara om de klarar alla krav även när modellen höjs med 0,85 skott per match (`JAN.SKOTTLYFT`, `forsiktig`, `tal_nivafelet`, `p_hojd` från `live.py`; även kombobenen och "Ta inte under"). Ungefär 8 i stället för 15 sådana singlar på december. Sannolikheten på kortet är oförändrad.
3. Kombon får som förut återanvända dagens singlar (samma risk två gånger, användaren vet det).
4. **Låset är 300 avgjorda spel som klarat alla krav:** visade singlar, kombos och bakgrunden, det vill säga spel som klarade alla krav men inte visades på grund av dagsgränsen (märkta `kvalad` i böckerna, ett per match, bara matcher utan visat tips; `tips.marka_kvalade`, `statistik.lasraknare`). Rutan "Låset" på Statistik visar läget. Övriga spel med värde samlas som förut i böckerna men räknas inte mot 300.

Starten ligger fast: 2026-12-30 kl. 08:00 svensk tid. Inga nya varianter är prövade. Nästa variant är 173, nästa planavsnitt 72.

## 72. Marknadskollen efter driftfelen (2026-12-30 kl. 15:30 svensk tid; användaren öppnar låset för detta: "finslipa alla marknader vi har inne, jämföra data")

Skrivet innan något räknats. Prov 150–172 räknas inte om. Det nya är att varje marknad kontrolleras var för sig med **exakt den modell som körs** (version 5, tre säsongers spelardata, domaren), mot två facit.

**Kontroll 1, årets matcher:** alla matcher 2026/27 till och med 29 december, per marknad. Mått: utfall minus väntat antal per lag och match (nivåfel) och hur ofta "över" gick in mot modellens chans på de godkända linjerna, med 95 % intervall (bootstrap per match).

**Kontroll 2, Unibets linjer 2–29 december:** per marknad och håll, odds 1,20–2,29: modellen, den sammanvägda chansen, Unibet utan marginal och utfallet, för alla linjer och för dem som klarar januarikraven.

**Förregistrering, varianterna 173–175 (bara skärpningar kan införas; decembers linjer är redan använda många gånger):**
- **173, nivåfel per marknad:** visar kontroll 1 att en marknads nivåfel har ett 95 % intervall helt på ena sidan om noll, och klarar det BH (FDR 0,20) över alla marknader, ska tips åt det håll som modellen gynnar även klara alla krav när modellens väntade antal flyttas med det uppmätta felet. Samma regel som redan gäller hockeyns skott under (avsnitt 71). Räknas per marknad (alla ligor ihop), aldrig per liga.
- **174, självrättande marknader:** en förskjutning per marknad och håll av den sammanvägda chansen (logit), skattad bara på tidigare dagar och krympt mot noll (normalfördelad förhandsgissning med spridning 0,15, vald nu). Prövas dag för dag från och med 9 december. Krav: lägre log loss än den sammanvägda chansen med 95 % intervall helt på rätt sida.
- **175, marknader där Unibet bara visar "över"** (fotbollens skott, skott på mål, räddningar): stoppas som tips om den sammanvägda chansen överskattar linjerna som klarar januarikraven med minst 5 procentenheter i båda halvorna av december (före och från 15 december) och modellens log loss inte är bättre än Unibets.

**Rättelse av måttet i 173 (samma eftermiddag, efter kontroll 1 men innan Unibets linjer lästs):** felet i väntat antal räknas före omkalibreringen, som redan flyttar chansen för bland annat kort, skott och spelarens skott. Regeln utlöses som förregistrerat (av felet i väntat antal), men påslaget är det som återstår **efter** kalibreringen: den förändring av väntat antal som gör att modellens chans i snitt blir lika med utfallet på marknadens godkända linjer. Annars räknas felet två gånger.

**Resultat (samma eftermiddag).** Skript `scripts/marknadskoll.py`, siffror i `data/marknadskoll.json`.

Kontroll 1, årets matcher (NHL 636, fotboll 870; "över" = hur mycket oftare över gick in än modellen sa, på de godkända linjerna):

| Marknad | Väntat | Utfall | Över, procentenheter (95 %) |
|---|---|---|---|
| Hockey, lagets skott | 27,04 | 27,45 | +2,8 (+1,0 till +4,6) |
| Hockey, matchens skott | 54,07 | 54,91 | +3,2 (+0,2 till +6,3) |
| Spelarens skott | 1,56 | 1,54 | +0,1 (−0,3 till +0,5) |
| Spelarens poäng | 0,49 | 0,47 | −0,3 (−0,8 till +0,1) |
| Spelarens assist | 0,30 | 0,30 | −0,3 (−0,7 till +0,1) |
| Lagets hörnor | 5,10 | 5,05 | −0,5 (−2,0 till +0,9) |
| Lagets kort | 2,07 | 2,18 | +1,7 (−0,2 till +3,8) |
| Matchens kort | 4,13 | 4,36 | +2,3 (−0,2 till +4,8) |
| Lagets skott, fotboll | 13,91 | 13,99 | +0,8 (−0,5 till +2,0) |
| Lagets skott på mål, fotboll | 4,53 | 4,63 | +2,5 (+0,9 till +4,0) |
| Lagets räddningar | 3,03 | 3,14 | +2,5 (+0,9 till +4,1) |

- **173 gäller korten.** Nivåfelet är +0,115 kort per lag (+0,04 till +0,19), +0,075 efter kalibreringen (`JAN.KORTLYFT`). Kort under ska klara alla krav även med det påslaget (`p_hojd` i `fotbollsfiler.granska`). Hockeyns skott: 0,83 skott per match mot de 0,85 som redan används, oförändrat. Räddningar utlöser också regeln (skott på mål gör det inte), men felet gynnar under och Unibet har bara över där. Spelarens skott utlöser den på väntat antal, men efter kalibreringen återstår inget fel.
- **174 klarar inte** (+0,0004, KI −0,0005 till +0,0012). **175 klarar inte:** marknaderna med bara över gick in oftare än väntat före 15 december och mer sällan efter; inget stopp. Fotbollens skott över är fortfarande svagast bland linjerna som klarar kraven (matchens: 14 linjer i 6 matcher, 43 % mot 65 %).
- **Kontroll 2, 350 matcher och 11 060 linjer:** den sammanvägda chansen har lägre log loss än Unibets pris utan marginal: +0,0027 (KI +0,0003 till +0,0050); fotboll +0,0044 (−0,0004 till +0,0095), hockey +0,0014 (−0,0002 till +0,0030). Modellen ensam är inte säkert bättre (+0,0010, −0,0038 till +0,0056). Det betyder att modellen tillför information, **inte** att spelen går med vinst: Unibets marginal är 8–9 %, och decembers linjer har använts många gånger (bland annat för att välja januarikraven).
- Största avvikelsen: matchens kort under, modellen 62 %, sammanvägd 62 %, utfall 54 % (150 matcher). Samma håll som kontroll 1.

Låset gäller igen. Nästa variant är 176, nästa planavsnitt 73.
