# Backtestresultat, version 1 (2026-11-27)

## Upplägg
- **Data:** alla 3 024 spelade NHL-matcher i grundserien 2024/25, 2025/26 och 2026/27 fram till 2026-11-26, från NHL:s öppna statistik-API. Fullständigheten är kontrollerad: inga luckor i matchnumren.
- **Metod:** walk-forward med veckovisa fönster. Varje vecka förutsägs av modeller som bara sett tidigare matcher. Ensemblens vikter och kalibreringen sätts bara på tidigare osedda prognoser. Testperiod: 2025-10-01 till 2026-11-26, 1 711 matcher.
- **Marknad som utvärderas:** hemmaseger inklusive förlängning (moneyline), samt 1X2 i ordinarie tid.
- **Faktorer i denna version:** målmodell (tidsviktad Dixon-Coles, halveringstid 120 dagar), Elo, ML-lager (logistisk regression) med vila, back-to-back, matchtäthet, resor och tidsviktad målform. xG, målvakter, PP/BP och skador ingår **inte** än (kräver MoneyPuck-data eller matchstatistik).
- **Antal provade varianter:** 4 (loggade i `data/varianter.json`).

## Resultat (osedd data, 1 711 matcher)

| Modell | Log loss | Brier |
|---|---|---|
| Alltid 53,5 % hemmaseger | 0,6924 | 0,2496 |
| Målmodell | 0,6855 | – |
| Elo | 0,6849 | 0,2459 |
| ML-lager (efter rättning) | 0,6851 | – |
| Ensemble, okalibrerad | 0,6839 | – |
| **Ensemble, kalibrerad** | **0,6830** | – |

- Den kalibrerade ensemblen är signifikant bättre än att alltid gissa hemmaseger: skillnad −0,0095 i log loss, 95 % KI [−0,0165; −0,0021].
- Den är **inte** signifikant bättre än Elo ensam: skillnad −0,0020, 95 % KI [−0,0061; +0,0020].
- 1X2 i ordinarie tid: modellens andel oavgjort 24,0 %, faktisk 24,1 %. Oavgjort-faktorn fungerar.
- Kalibrering per säsong: ECE 1,6 % (2025/26) och 2,1 % (2026/27). Kalibreringslutningen var 0,71 respektive 1,19. Modellen var alltså för säker 2025/26 och för försiktig 2026/27, så kalibreringen är **inte stabil** mellan säsonger.

## Fel som hittades och rättades
- **Version 1 av ML-lagret var sämre än slump** (log loss 0,728). Orsak: vilodagar över sommaruppehållet och resor gav extrema värden och därmed extrema sannolikheter (4 % och 97 %). Rättat genom att kapa vila vid 4 dygn, nollställa resor efter långa uppehåll, hårdare regularisering och kapning av ML-sannolikheten till 5–95 %.
- **Ren Poisson underskattar oavgjort** (16 % i stället för cirka 23 %). Rättat med en oavgjort-faktor som anpassas mot träningsdatan.

## Verifiering (steg 3)
- Läckagetest: när framtida utfall manipuleras är alla 213 prognoser före brytpunkten oförändrade.
- Reproducerbarhet: omkörning ger exakt samma siffror.
- Inga API-nycklar i git-historiken.
- 56 enhetstester gröna (`./run_tests.sh`).

## Ärlig tolkning
- Modellen fångar verklig information (den slår en konstant gissning), men skillnaden mot enkel Elo är inte säkerställd.
- **Det går inte att säga om modellen slår marknaden**, eftersom historiska odds saknas i gratisdatan. Som jämförelse brukar stängningsodds på NHL-matcher ha en log loss runt 0,67–0,68 enligt allmänt rapporterade analyser; det är en grov referens, inte en mätning. Den rimligaste slutsatsen idag: modellen är troligen inte bättre än marknaden på matchvinnare.
- Ingen edge efter marginal är visad. Alla flaggor i verktyget förblir märkta "obevisad".

## Nästa steg
1. Lägga till xG, målvakter och PP/BP (MoneyPuck-data, NHL:s matchstatistik) och mäta varje faktor med ablation.
2. Börja spara tidsstämplade oddsfiler före varje matchdag för att kunna mäta CLV framåt, eller köpa en månad historiska odds.
3. Kalibrera spelarmodellerna mot riktiga matchloggar.

Data: NHL.com.

## Tillägg: totalmål och marknadsgrind (samma kväll)
En kontrollkörning på kvällens oddsfiler flaggade 32 "felodds", nästan alla under-spel på totalmål. Kontroll mot backtestet visade att **totalmålsmodellen saknar träffsäkerhet**: på osedd data är den sämre än en konstant basnivå (över 5,5 mål: log loss 0,6856 mot 0,6807) och ligger för lågt (54,4 % över 5,5 mot faktiska 57,9 %). Flaggorna var alltså ett modellfel, inte felodds.

Åtgärder:
- **Marknadsgrind:** bara marknadstyper som slår en enkel basnivå i walk-forward får flaggas. Godkända idag: moneyline (0,6830 mot 0,6921) och 1X2 i ordinarie tid (1,0628 mot 1,0771). Totals, lagmål, puck line, perioder och spelarmarknader visas bara som bevakning med märkningen "ej validerad".
- **Målvaktsjusteringen** räknade den ordinarie målvakten dubbelt (den ingår redan i lagets försvarsvärde). Nu justeras bara relativt lagets egen räddningsprocent, och utan den görs ingen justering.

Efter åtgärderna: 747 granskade marknader, **0 felodds**, 130 bevakning.

---

# Version 3: alla faktorer med ablation (steg 2, 2026-11-27)

## Upplägg (bestämt innan körningen)
- **Samma matcher och testperiod som v1:** 3 023 grundseriematcher 2024/25–2026/27, test från 2025-10-01 (1 711 matcher), samma walk-forward.
- **Nya data:** MoneyPucks matchfiler (lag, målvakter och utespelare per match 2024–2026) och NHL:s `gamesStarted` för målvaktsstarter. Alla 3 023 matcher finns i MoneyPuck och lag och mål stämmer mot NHL:s resultat.
- **Nya faktorer** (`felodds/moneypuck.py`), alla beräknade från tidigare matcher:
  - *xG-form* och *skott-form*: tidsviktade snitt av xG och skott på mål, för och emot.
  - *PP/BP*: PP-mål per tillfälle och BP-procent. Tillfällen skattas som istid i 5 mot 4 delat med 2 minuter.
  - *Målvakt*: startmålvaktens krympta GSAx per 60 före matchen och skillnaden mot lagets vanliga målvakt. Startern tas från NHL, inte från "mest istid". Det senare läcker utfallet: i de 165 lagmatcher där målvakten med mest istid inte var startern vann laget bara 17,6 %.
  - *Skador/frånvaro*: summerat spelarvärde (krympt, tidsviktat gameScore) för ordinarie spelare som saknas i matchen.
  - *xG i målmodellen*: målmodellen anpassas mot 50 % mål och 50 % xG.
  - *Kalibrering* prövades också som en faktor (utan den: okalibrerad ensemble).
- **Antagande:** startmålvakt och laguppställning anses kända före nedsläpp. Målvakts- och frånvarofaktorernas nytta är alltså en övre gräns.
- **Beslutsregel:** en faktor i taget tas bort ur hela modellen. Måttet är log loss för den slutliga sannolikheten, parvis på samma matcher. Faktorn behålls bara om nedre gränsen i 95 % KI för försämringen utan den är > 0 **och** den klarar Benjamini–Hochberg (FDR 0,20) över de 10 prövade faktorerna.
- Körs med `python3 scripts/ablation_nhl.py`. Tabellen finns i `data/ablation.csv` och sammanfattningen i `data/ablation_sammanfattning.json`.

## Resultat: ingen ny faktor klarar kriteriet

| Faktor som tas bort | Försämring utan faktorn (log loss) | 95 % KI | p (ensidigt) | Behålls |
|---|---|---|---|---|
| Vila | +0,0036 | [−0,0005; +0,0093] | 0,049 | nej |
| Resor | +0,0015 | [−0,0007; +0,0055] | 0,23 | nej |
| Skador/frånvaro | +0,0013 | [−0,0014; +0,0055] | 0,29 | nej |
| xG-form | +0,0011 | [−0,0013; +0,0051] | 0,34 | nej |
| Målform | −0,0001 | [−0,0003; +0,0001] | 0,88 | nej |
| Skott | −0,0003 | [−0,0050; +0,0047] | 0,56 | nej |
| PP/BP | −0,0011 | [−0,0021; −0,0003] | 1,00 | nej (gör modellen **sämre**) |
| Målvakt | −0,0012 | [−0,0060; +0,0037] | 0,70 | nej |
| xG i målmodellen | −0,0013 | [−0,0061; +0,0024] | 0,70 | nej |
| Kalibrering | −0,0025 | [−0,0067; +0,0008] | 0,92 | nej |

Positivt värde betyder att modellen blir sämre utan faktorn, alltså att faktorn hjälper.

| Modell (1 711 osedda matcher) | Log loss |
|---|---|
| v2 (nuvarande modell, oförändrad) | 0,6830 |
| Hela modellen med alla faktorer | 0,6826 (mot v2: −0,0004, KI [−0,0051; +0,0048]) |
| Strikt: alla faktorer bort samtidigt | 0,6847 (mot v2: +0,0017, KI [−0,0019; +0,0054]) |

- **Beslut enligt regeln:** inga nya faktorer läggs till. Modellen förblir v2: målmodell, Elo och ML-lager med vila, resor och målform.
- v2:s egna faktorer (vila, resor, målform) klarar inte heller kriteriet i den här prövningen. Att ta bort alla samtidigt är inte vad som testades, och det gav ett sämre (men inte signifikant sämre) resultat. De ligger därför kvar tills vidare, och frågan är öppen.
- Slutmodellen jämfört med Elo ensam: 0,0019 bättre, KI [−0,0020; +0,0061]. Det är fortfarande inte signifikant. Mot en konstant basnivå: 0,0094 bättre, KI [+0,0021; +0,0165].

## Fel som hittades och rättades
- **Isotonisk kalibrering gav 0,000001 och 0,999999** i ändarna, där få observationer finns. En enda sådan match gav log loss 12,6. Felet fanns redan i v1 och påverkade även livemodellen och därmed matchdagens flaggor. Kalibrerade sannolikheter kapas nu till 2–98 %. v1-siffrorna blir oförändrade (0,6830).
- **MoneyPuck-läsaren kraschade** på trasiga rader i källfilen (2011) och använde andra lagkoder än NHL. Båda delarna är rättade.

## Verifiering
- Läckagetest med alla faktorer: 213 prognoser före brytpunkten är oförändrade när framtida utfall och all framtida MoneyPuck-statistik manipuleras.
- Enhetstester visar att målvaktsvärdet inte påverkas av matchens eget utfall och att den riktiga startern används.
- Omkörning ger exakt samma siffror. Antal provade varianter totalt: 16.

## Ärlig tolkning
- Med 1 711 testmatcher syns inga förbättringar på 0,001–0,004 i log loss med säkerhet. Det är ungefär den storlek man kan vänta sig av sådana här faktorer. "Inte visad" betyder alltså inte "verkningslös", men det räcker inte för att lägga in dem.
- **PP/BP gör modellen mätbart sämre** i den här formen. Troligen beror det på brus i PP-andelar över få matcher och på att PP-tillfällen bara skattas. Faktorn ska inte användas.
- **Kalibreringen gav ingen säker nytta** med den rikare modellen (−0,0025 utan den, inte signifikant). Den ligger kvar i v2 eftersom regeln inte ger stöd för en ändring åt något håll.
- **En iakttagelse, inget beslut:** målmodellen ensam blev bättre med xG (log loss 0,6808 mot 0,6855). Det syntes inte i den slutliga sannolikheten. Det kan prövas igen, förregistrerat, på nya matcher framåt.
- Målvakts- och frånvarofaktorerna bygger på perfekt kunskap om starter och uppställning. Ändå visade de ingen nytta. Det talar emot att de skulle hjälpa mer i skarpt läge.
- Ingenting här säger något om marknaden. Det kräver fortfarande historiska odds eller CLV framåt.

Data: MoneyPuck.com (krediteras enligt villkoren), NHL.com.

---

# Version 4: spelarmarknader kalibrerade och validerade (steg 3, 2026-11-27)

## Upplägg
Upplägget förregistrerades i `docs/utveckling-plan.md`, avsnitt 10, och committades innan testresultaten sågs.

- **Data:** MoneyPucks matchloggar för utespelare 2024–2026 (108 799 spelarmatcher). Spelarnas skott stämmer mot lagets skott i 99,6 % av lagmatcherna och målen i 99,9 %.
- **Indata före matchen** (`felodds/spelarlogg.py`), byggd på samma sätt i backtestet och på matchdagen:
  - spelarens senaste 82 matcher och de 10 senaste av dem
  - väntad istid från de senaste matcherna
  - motståndarens tillåtna skott respektive mål
  
  Den faktiska istiden i matchen används aldrig. Den vektoriserade beräkningen i backtestet ger exakt samma sannolikheter som skalärvägen i `felodds/live.py`.
- **Kalibrering**, bara på matcher före 2025-10-01: ligasnitt per 60, priorns styrka med empirisk Bayes, och överspridning ur prognoserna på träningssäsongen. Resultatet sparas i `data/spelarkalibrering.json`.
- **Test:** 59 617 spelarmatcher i 1 711 matcher (2025-10-01 till 2026-11-25), utespelare med minst 10 tidigare matcher.
- **Basnivå:** spelarens träffandel i de 20 senaste matcherna, krympt mot positionens andel.
- **Kriterium:** log loss bättre än basnivån med 95 % KI under 0 (bootstrap där hela matcher dras), Benjamini–Hochberg FDR 0,20, snittavvikelse ≤ 1,0 pe och ECE ≤ 0,02.
- Körs med `python3 scripts/spelare_nhl.py`. Resultaten finns i `data/spelarvalidering.csv`.

## Resultat: alla 9 linjer godkända

| Marknad | Utfall | Modell (snitt) | Log loss modell | Log loss basnivå | Vinst mot basnivå, 95 % KI | ECE |
|---|---|---|---|---|---|---|
| Skott över 1,5 | 42,9 % | 43,8 % | 0,6090 | 0,6234 | 0,0144 [0,0129; 0,0160] | 0,011 |
| Skott över 2,5 | 22,0 % | 22,4 % | 0,4568 | 0,4701 | 0,0134 [0,0118; 0,0149] | 0,005 |
| Skott över 3,5 | 10,2 % | 10,5 % | 0,2797 | 0,2916 | 0,0119 [0,0103; 0,0134] | 0,003 |
| Minst 1 poäng | 35,3 % | 35,9 % | 0,5963 | 0,6089 | 0,0126 [0,0111; 0,0141] | 0,014 |
| Minst 2 poäng | 9,2 % | 9,3 % | 0,2706 | 0,2837 | 0,0131 [0,0115; 0,0147] | 0,003 |
| Minst 3 poäng | 2,1 % | 2,1 % | 0,0856 | 0,0971 | 0,0114 [0,0098; 0,0131] | 0,000 |
| Minst 1 assist | 24,5 % | 24,9 % | 0,5229 | 0,5356 | 0,0127 [0,0112; 0,0142] | 0,010 |
| Minst 2 assist | 4,3 % | 4,3 % | 0,1591 | 0,1720 | 0,0130 [0,0113; 0,0147] | 0,002 |
| Minst 1 mål | 15,4 % | 15,7 % | 0,3973 | 0,4108 | 0,0134 [0,0121; 0,0149] | 0,008 |

- Linjerna ligger nu i `VALIDATED_PLAYER` i `felodds/flagging.py`. Grinden gäller per linje: till exempel är skott över 4,5 inte validerad.
- Antal provade varianter totalt: 18. Två nya: spelarmodellen med v1-konstanter och med kalibrerade konstanter.

## Ärlig tolkning
- **Basnivån är låg.** Det som är visat är att modellen är välkalibrerad och bättre än att titta på spelarens senaste 20 matcher. Det är **inte** visat att modellen slår spelbolagets pris. Marginalen på spelarmarknader är stor: på kvällens oddsfil var väntevärdet i snitt −7 till −22 % per marknad.
- **Kalibreringen ändrade nästan ingenting.** v1:s ungefärliga konstanter var redan nära (skillnad i log loss cirka 0,0004). Det viktiga steget var att mäta.
- **Modellen överskattar systematiskt lite**, med 0,0–0,9 procentenheter på alla linjer, mest för skott över 1,5 (0,85 pe, nära gränsen 1,0). Det gynnar överspel något. Den bör följas framåt.
- Osäkerheten per spelarspel (`se` i `felodds/live.py`) är fortfarande en tumregel och inte kalibrerad. Den är ganska bred (cirka 0,10 vid p = 0,77), vilket gör det svårare att klara felodds-tröskeln.

## Inkopplat på matchdagen
- `scripts/matchdag.py` bygger nu spelarindata ur MoneyPuck-loggarna och använder de kalibrerade konstanterna. Tidigare skickades inga spelare med, så spelarmarknaderna granskades aldrig.
- **Fel som rättades:** samma spelarindata användes tidigare för alla statistiktyper. Nu finns en indata per statistik.
- **Namnmatchning:** MoneyPuck tar bort tecken utanför ASCII ("Lafrenire"), medan oddsfilen behåller dem. Matchningen sker därför i tre steg: först normaliserat namn, sedan samma efternamn med samma förnamnsinitial, och tvetydiga namn hoppas över. På kvällens oddsfil matchades 315 av 321 spelare. De 6 som saknas har färre än 10 matcher eller är tvetydiga, som de två Elias Pettersson i Vancouver.
- **Torrkörning på kvällens oddsfil:** 2 560 granskade marknader, varav 1 813 spelarmarknader. Resultatet blev **0 felodds**, 318 bevakning och 10 kombos.

## Att uppmärksamma: kombos
Komboregeln (förregistrerad: varje ben minst +3 %, kombinerat minst +10 % och nedre gräns > 0) har **ingen korrigering för multipla tester**. Med 227 möjliga ben blir det miljontals kombinationer. Redan innan steg 3 gav regeln 10 kombos, byggda av oavgjort-ben. Nu ingår spelarben i 7 av de 10. Kombos bör läsas med stor försiktighet tills regeln har prövats.

Data: MoneyPuck.com (krediteras enligt villkoren), NHL.com.

## Version 5: målmarknader (2026-11-28)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 19. Körs med `python3 scripts/malmarknader_nhl.py`; siffrorna sparas i `data/malmarknader.json`.

- Data: 1 711 walk-forward-prognoser. Kalibreringsdel 1 026 matcher (till 2026-03-11), testdel 685 matcher.
- Fast variant (nivåfaktor 1,013 och oavgjortfaktor 1,75 från kalibreringsdelen): 1 av 20 händelser klarade alla fyra kraven (hemmalagets mål över 3,5 i ordinarie tid). Bortalagets motsvarande test föll, så ingen marknad godkänns.
- Rullande variant (faktorerna ur de 400 föregående matcherna; bestämd efter att första resultatet setts): 0 av 20.
- Totalmål slår inte en konstant basnivå på någon linje. Lagens mål, handikapp, dubbelchans och förlängning har lägre log loss än basnivån men faller på kalibreringen (avvikelser på 1–8 procentenheter).
- Största felet: bortaseger med minst två mål, prognos 21,9 % mot faktiskt 29,1 %.

Slutsats: målmarknaderna får fortsatt bara bevakas. Antal provade varianter: 24.

## Version 6: prövning av principen på historiska fotbollsodds (2026-11-28)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 21. Körs med `python3 scripts/fotboll_princip.py <mapp>`; siffrorna sparas i `data/fotboll_princip.json`. Data: football-data.co.uk.

- 8 214 matcher (Championship, Ligue 1, La Liga, säsongerna 2019/20–2025/26), 24 639 utfall.
- Att spela alla utfall till bästa odds av Bet365 och Bwin ger CLV −4,9 % och ROI −5,3 %. Det är bolagens marginal.
- Bara 150 utfall (0,6 %) hade minst +3 % mot Pinnacles rättvisa pris före match. De slog inte slutpriset: CLV +0,04 % (95 % KI −2,1 % till +2,2 %). ROI +1,2 % med KI −30 % till +35 %, alltså ingen slutsats.
- Med hela regeln (minst +3 % och Benjamini–Hochberg per matchdag) godkändes inget utfall på sju säsonger.

Slutsats enligt förregistreringen: principen får inget stöd i den här datan. Förbehåll: datan har en enda ögonblicksbild per match och fångar inte korta stunder då ett bolag hänger efter; Bet365 och Bwin är inte Unibet och ATG. Regeln med BH kräver i praktiken ett värde på runt 8–10 % och ger därför mycket sällan ett spel.

## Version 7: egen fotbollsmodell (2026-11-28)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 22. Körs med `python3 scripts/fotbollsmodell.py <mapp>`; siffrorna sparas i `data/fotbollsmodell.json`. Data: football-data.co.uk, säsongerna 2015/16–2025/26 (test 2021/22–2025/26, 6 264 matcher).

- Ablation mot Elo ensam: skott på mål (+0,0038) och skott (+0,0036) behålls; målform (+0,0004) och hörnor (+0,0015) behålls inte.
- Elo + skott på mål + skott: log loss 1,0143 mot basnivån 1,0719 (KI för skillnaden −0,066 till −0,049), största avvikelse 0,4 procentenheter, ECE 0,007.
- Pinnacle före match 1,0005 och vid stängning 0,9996. Modellen är sämre än marknaden (skillnad mot stängning +0,009 till +0,017).
- En blandning av marknad och modell blev aldrig bättre än marknaden ensam (vikt 0 alla säsonger).

Slutsats: modellen är kalibrerad och godkänd som kontroll, men den hittar inget marknaden inte redan vet.

## Version 8: faktorbank för fotbollsmodellen (2026-11-28)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 27. Körs med `python3 scripts/fotbollsfaktorer.py <mapp>`; siffrorna sparas i `data/fotbollsfaktorer.json`. Data: football-data.co.uk, samma 6 264 testmatcher som version 7.

Varje faktor prövades som tillägg till dagens modell (Elo + skott på mål + skott). Förbättring i log loss (positivt = bättre), 95 % KI:

| Faktor | Förbättring | KI | p |
|---|---|---|---|
| Kort | +0,00009 | -0,00008 till +0,00026 | 0,155 |
| Fouls | +0,00002 | -0,00033 till +0,00039 | 0,449 |
| Vila | -0,00034 | -0,00088 till +0,00016 | 0,908 |
| Poäng per match i säsongen | -0,00017 | -0,00086 till +0,00052 | 0,684 |
| Hemma-/bortaform | +0,00042 | -0,00010 till +0,00095 | 0,061 |
| Kort form (3 matcher) | -0,00032 | -0,00059 till -0,00004 | 0,989 |
| Effektivitet i avsluten | -0,00037 | -0,00121 till +0,00048 | 0,803 |
| Anfall och försvar var för sig | +0,00023 | -0,00009 till +0,00054 | 0,074 |
| Nykomling | -0,00054 | -0,00133 till +0,00027 | 0,903 |
| Inbördes möten | +0,00095 | -0,00016 till +0,00201 | 0,045 |
| Jämnhet (oavgjort) | -0,00009 | -0,00095 till +0,00079 | 0,586 |
| Andel oavgjorda | -0,00003 | -0,00028 till +0,00021 | 0,609 |
| Målsnitt | +0,00025 | -0,00044 till +0,00091 | 0,246 |

- Ingen av de 13 faktorerna klarade kravet (nedre KI-gräns över 0 och Benjamini–Hochberg, FDR 0,20). Närmast var inbördes möten (+0,0010), som inte klarar korrigeringen.
- Modellen är därför oförändrad: Elo + skott på mål + skott, log loss 1,0143.
- Avståndet till marknaden är 0,0125 i log loss (Pinnacle före match 1,0005). Den största enskilda faktorn gav under en tiondel av det. Lagstatistik av det här slaget kan alltså inte stänga gapet.
- xG finns bara för säsongen 2026/27 och prövas när minst två hela säsonger finns.

Slutsats: den fria lagstatistiken är uttömd för fotbollsmodellen. Det marknaden vet och vi saknar är i första hand startelvor, skador och nyheter, och det finns inte i någon gratiskälla vi får använda automatiskt. Antal provade varianter: 44.

## Version 9: faktorbank för NHL-modellen (2026-11-28)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 28. Körs med `python3 scripts/nhl_faktorer.py`; siffrorna sparas i `data/nhl_faktorer.json`. Data: MoneyPuck.com och NHL.com, samma 1 711 osedda matcher som förut (från 2025-10-01).

Varje faktor prövades som tillägg till dagens modell v2 (vila, resor, målform; log loss 0,6830). Förbättring i log loss (positivt = bättre), 95 % KI:

| Faktor | Förbättring | KI | p |
|---|---|---|---|
| xG fem mot fem, justerat | -0,00103 | -0,00805 till +0,00491 | 0,604 |
| Farliga lägen | -0,00223 | -0,00685 till +0,00065 | 0,905 |
| Puckinnehav (skottförsök) | +0,00258 | -0,00165 till +0,00664 | 0,121 |
| Tekningar | -0,00175 | -0,00612 till +0,00085 | 0,832 |
| Utvisningar | -0,00049 | -0,00186 till +0,00077 | 0,768 |
| Tacklingar | -0,00013 | -0,00066 till +0,00041 | 0,693 |
| Brytningar och puckförluster | +0,00036 | -0,00024 till +0,00104 | 0,125 |
| Avslutstur (mål minus xG) | +0,00081 | -0,00218 till +0,00390 | 0,292 |
| Returer | -0,00190 | -0,00400 till +0,00029 | 0,956 |
| Blockerade skott | -0,00088 | -0,00633 till +0,00344 | 0,619 |
| Tabelläge | -0,00169 | -0,00602 till +0,00085 | 0,814 |
| Hemma-/bortaform | -0,00028 | -0,00076 till -0,00000 | 0,977 |
| Hemmasvit och bortaturné | -0,00143 | -0,00569 till +0,00108 | 0,748 |
| Tidszoner | -0,00122 | -0,00569 till +0,00159 | 0,719 |

- Ingen av de 14 faktorerna klarade kravet. Störst var puckinnehav (+0,0026), men intervallet går från −0,0017 till +0,0066 och säger alltså ingenting säkert.
- Tio av fjorton faktorer gjorde modellen något sämre. Det är vad man väntar sig när man lägger till brus på 1 711 matcher.
- Tillsammans med steg 2 är nu 22 faktorgrupper prövade för NHL utan att någon klarat sig. Modellen är oförändrad v2.

Slutsats: lagstatistiken är uttömd även för NHL. Antal provade varianter: 58.

## Version 10: skott på mål per lag och i matchen, NHL (2026-11-28)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 33. Körs med `python3 scripts/skott_nhl.py`; siffrorna sparas i `data/skott_nhl.json`. Data: MoneyPuck.com och NHL.com, 1 711 osedda matcher (från 2025-10-01).

- Modellen: ligasnitt × lagets skottstyrka framåt × motståndarens skottstyrka bakåt, negativ binomialfördelning (k = 86, korrelation mellan lagen −0,14). Medelfel 4,76 skott mot 5,07 för ligasnittet.
- **Per lag (22,5–32,5): alla 11 linjer godkända.** Log loss 0,031–0,041 bättre än basnivån, största avvikelse i snittprognosen 1,6 procentenheter.
- **Matchens total (50,5–60,5): 9 av 11 godkända.** Linjerna 51,5 och 54,5 föll på kalibreringen (avvikelse över 2,0 procentenheter).
- Modellen ligger genomgående något lågt: snittprognosen för "över" är 0,2–2,6 procentenheter under utfallet på varje linje.
- Första provet mot riktiga odds (Unibets filer för 12 matcher 2026-11-28, 66 utfall): modellens sannolikhet skiljer sig från Unibets med en spridning på 7 procentenheter, och 15 utfall visade minst +3 %. Så stora skillnader betyder antingen att marknaden är mjuk eller att Unibets linje vet något modellen saknar (uppställning, målvakt, matchbild). Det avgörs av mätningen under provperioden, inte av det här testet.

Slutsats: modellen är användbar och kalibrerad mot en enkel basnivå, och 20 linjer får flaggas mot Unibets odds i uppladdade filer. Att den slår spelbolagets linje är inte visat. Antal provade varianter: 82.

## Version 11: fler fotbollsligor, prövade liga för liga (2026-11-29)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 32. Körs med `python3 scripts/fotboll_ligor.py <mapp>`; siffrorna sparas i `data/fotboll_ligor.json`. Data: football-data.co.uk, 35 871 matcher i 17 ligor, säsongerna 2019/20–2024/25.

Utfall där marknadens högsta odds gav minst +3 % mot Pinnacles rättvisa pris före match, inom oddsen 1,20–2,29. CLV mot Pinnacles slutpris:

| Liga | Utfall | CLV | 95 % KI | Minst lika bra |
|---|---|---|---|---|
| La Liga (dagens) | 45 | +6,4 % | +4,1 % till +8,5 % | – |
| Serie A | 52 | +5,5 % | +3,5 % till +7,5 % | ja |
| Eredivisie | 26 | +5,5 % | +2,7 % till +8,5 % | ja |
| Skotska Premiership | 10 | +5,2 % | +0,2 % till +9,0 % | ja |
| Bundesliga | 57 | +5,0 % | +3,3 % till +6,7 % | ja |
| Turkiet | 48 | +4,8 % | +2,9 % till +6,6 % | ja |
| Championship (dagens) | 32 | +4,0 % | +1,8 % till +6,6 % | – |
| 2. Bundesliga | 26 | +3,6 % | +1,2 % till +6,3 % | nej |
| Premier League | 27 | +3,5 % | +1,0 % till +5,7 % | nej |
| Ligue 2 | 23 | +3,3 % | +1,0 % till +5,4 % | nej |
| La Liga 2 | 50 | +3,2 % | +0,8 % till +5,2 % | nej |
| Belgien | 24 | +3,2 % | −0,1 % till +6,3 % | nej |
| Ligue 1 (dagens) | 50 | +3,1 % | +1,7 % till +4,6 % | – |
| League One | 52 | +2,8 % | +1,0 % till +4,5 % | nej |
| Primeira Liga | 37 | +2,6 % | −0,1 % till +5,2 % | nej |
| Grekland | 32 | +1,9 % | −0,8 % till +4,7 % | nej |
| Serie B | 12 | +1,1 % | −4,3 % till +6,9 % | nej |

- Dagens tre ligor tillsammans: 127 utfall på sex säsonger, CLV +4,5 % (KI +3,3 % till +5,7 %), ROI +1,1 % (KI −14,5 % till +16,7 %).
- Fem kandidater klarar kravet: Serie A, Eredivisie, skotska Premiership, Bundesliga och Turkiet. Skotska Premiership har bara 10 utfall och ska inte tas på allvar.
- Skillnaderna mellan ligorna ryms inom osäkerheten. Ingen liga är bevisat bättre än någon annan; det som skiljer är hur ofta fynden uppstår.
- Fynden är sällsynta överallt: 0,2–1,0 % av utfallen. Dagens tre ligor gav ungefär 21 utfall per säsong inom användarens odds, alltså mindre än ett i veckan, och då med alla bolag källan följer, även sådana som inte går att nå från Sverige.
- ROI går inte att läsa i någon enskild liga; intervallen är tiotals procentenheter breda.

Slutsats: Serie A och Bundesliga är de starkaste kandidaterna (flest utfall och tydligt positiv CLV), följda av Eredivisie och Turkiet. Inget läggs till nu: gratiskvoten räcker inte till fler ligor utan att dagens blir lidande, och vår fotbollsmodell är bara validerad för dagens tre. Antal provade varianter: 82.

## Version 12: startelvor i fotbollsmodellen (2026-11-29)

Förregistrerat i `docs/utveckling-plan.md` avsnitt 35. Körs med `python3 scripts/fotboll_startelvor.py <football-data-mapp> <startelvemapp>`; siffrorna sparas i `data/fotboll_startelvor.json`. Data: apifootball.com (startelvor, 6 853 matcher från 2021/22 och framåt) och football-data.co.uk.

4 898 testmatcher med startelva (säsongerna 2022/23–2025/26, tre ligor). Varje faktor prövades som tillägg till dagens modell (Elo + skott på mål + skott). Förbättring i log loss (positivt = bättre), 95 % KI:

| Faktor | Förbättring | KI | p |
|---|---|---|---|
| Andel ordinarie som startar | −0,00033 | −0,00089 till +0,00022 | 0,870 |
| Startelvans rutin | +0,00004 | −0,00059 till +0,00069 | 0,450 |
| Samma spelare som förra matchen | −0,00050 | −0,00122 till +0,00022 | 0,913 |
| Ordinarie målvakt startar | −0,00036 | −0,00112 till +0,00043 | 0,817 |
| Lagets målskyttar i startelvan | −0,00038 | −0,00079 till +0,00002 | 0,970 |

- Ingen av de fem faktorerna klarade kravet. Fyra gjorde modellen marginellt sämre och den femte gjorde ingen skillnad.
- Testet var generöst mot modellen: det förutsätter att startelvan är känd, vilket den är först ungefär en timme före avspark.
- Faktorerna är enkla (hur många ordinarie som startar, inte hur bra de är). Att en enskild nyckelspelare saknas fångas inte av dem.

Slutsats: startelvan mätt på det här sättet gör inte fotbollsmodellen bättre. Modellen är oförändrad. Antal provade varianter: 88.

## Version 13: fotbollens antalsmarknader – hörnor, kort, skott, skott på mål och mål (2026-11-29)

Förregistrerat i plan avsnitt 38 (varianterna 90–94). Körs med `python3 scripts/fotboll_antal.py`; resultatet ligger i `data/fotboll_antal.json`. Data: football-data.co.uk, Championship, Ligue 1 och La Liga. Parametrarna valdes på säsongerna 2015/16–2020/21 och testet gjordes på 6770 matcher från 2021/22 till och med november 2026.

| Statistik | Halvering / krympning (matcher) | Medelfel per lag, modell mot ligasnitt | Linjer per lag som klarar kraven | Linjer för matchen som klarar kraven |
|---|---|---|---|---|
| Hörnor | 15 / 10 | 2,08 mot 2,17 | 6 av 6 | 0 av 7 |
| Kort | 15 / 10 | 1,13 mot 1,14 | 2 av 2 | 3 av 4 |
| Skott | 15 / 5 | 3,51 mot 3,84 | 10 av 10 | 12 av 12 |
| Skott på mål | 30 / 10 | 1,73 mot 1,86 | 4 av 4 | 6 av 6 |
| Mål | 30 / 10 | 0,88 mot 0,93 | 2 av 2 | 3 av 3 |

Dessutom "båda lagen gör mål": klarar inte kraven (snittprognosen 2,1 procentenheter för låg och ingen säker förbättring).

**Vad som är godkänt.** 43 av 57 linjer får ge spel: lagens hörnor (2,5–7,5), lagens kort (1,5 och 2,5), matchens kort (3,5–5,5), lagens skott (7,5–16,5), matchens skott (18,5–29,5), lagens skott på mål (2,5–5,5) och matchens skott på mål (5,5–10,5). Matchens hörnor klarar inte kraven på någon linje: modellen vet vilket lag som tar hörnorna men inte hur många det blir sammanlagt. Matchens kort över 2,5 faller på kalibreringen.

**Mål prövades mot riktiga odds och höll inte.** För över/under 2,5 mål finns historiska odds, så regeln kunde simuleras mot Bet365 på 6770 testmatcher:

| Urval | Spel | Träff | Snittodds | Avkastning | 95 %-intervall |
|---|---|---|---|---|---|
| Värde enligt modellen och minst 60 % chans, odds 1,20–2,00 | 197 | 48,7 % | 1,82 | -11,3 % | -24,1 % till +0,9 % |
| Värde enligt modellen, odds 1,20–2,29 | 482 | 43,4 % | 1,96 | -15,7 % | -24,4 % till -6,5 % |
| Jämförelse: över 2,5 i varje match | 6770 | 49,6 % | 1,98 | -4,5 % | -6,8 % till -2,3 % |

Spelen där modellen såg värde gick alltså sämre än att spela på måfå. Där modellen trodde på minst 60 % gick 48,7 % in. Modellens log loss var 0,6867 mot marknadens 0,6770 (skillnad 0,0098, intervall 0,0073 till 0,0125). När modellen och spelbolaget är oense om mål har spelbolaget rätt. Enligt den förregistrerade regeln får mål därför bara bevakas, trots att fem mållinjer klarar kraven mot basnivån.

**Vad det betyder för hörnor, kort och skott.** För dem finns inga historiska odds, så de är bara prövade mot basnivån (ligans andel över linjen). Att slå basnivån visar att modellen vet något om lagen, inte att den vet mer än spelbolaget. Målprovet talar för att samma sak kan gälla här: det modellen ser som värde kan vara modellens eget fel. Pappersboken för fotbollsfilerna är det första riktiga provet, och det ska läsas med den förväntan.

**Kända brister.** Unibets marknadsnamn för fotboll är inte kontrollerade mot en riktig fil. football-data räknar i England inte det första gula kortet när en spelare får två gula, medan spelbolagen räknar båda korten; kortspel kan därför rättas fel i enstaka matcher. Skott och skott på mål kan skilja mellan statistikleverantörer. Osäkerheten per spel (0,05) är en tumregel.

## Version 14: antalsmodellerna på Premier League, Serie A och Bundesliga (2026-11-29)

Förregistrerat i plan avsnitt 41 (varianterna 97–101). Körs med `python3 scripts/fotboll_antal.py --extra`; resultatet ligger i `data/fotboll_antal_extra.json`. Samma parametrar som för de tre första ligorna (inget nytt val), 5649 testmatcher från 2021/22 till och med november 2026.

| Statistik | Linjer per lag som klarar kraven | Linjer för matchen som klarar kraven |
|---|---|---|
| Hörnor | 6 av 6 | 6 av 7 |
| Kort | 2 av 2 | 4 av 4 |
| Skott | 11 av 11 | 11 av 12 |
| Skott på mål | 5 av 5 | 7 av 7 |

52 av 62 linjer får ge spel i de nya ligorna (mål räknas inte: de får aldrig ge spel). Till skillnad från de tre första ligorna klarar matchens hörnor kraven här (7,5–12,5). Inte godkända: matchens hörnor över 13,5 och matchens skott över 28,5. Modellen ligger 1–2 procentenheter för högt på matchens skott vid höga linjer.

Förbehållet är detsamma som i version 13: linjerna är prövade mot en enkel basnivå, inte mot spelbolaget. Första riktiga filen (Espanyol–Getafe, La Liga) visade att modellen ligger inom en procentenhet från Unibets pris på hörnor och att inget utfall hade plusvärde; det talar för att spelbolaget redan har samma information.

## Version 15: Matchbild och farliga anfall i fotbollens antalsmodeller (2026-11-30, plan avsnitt 51, varianterna 102–109)

Förregistrerat innan något räknades. `scripts/fotboll_matchbild.py`, resultat i `data/fotboll_matchbild.json`. Mått: medel av log loss över statistikens godkända linjer, ny mot dagens modell, bootstrap per match (95 %), Benjamini–Hochberg (FDR 0,20) över alla prov i avsnittet.

**A. Matchbild** (Bet365:s 1X2 och över/under 2,5 före matchen, utan marginal; skattat 2015/16–2020/21, prövat 2021/22–2026/27 på 12 474 matcher i sex ligor):

| Statistik | Förbättring i log loss | 95 % KI | Linjer kvar |
|---|---|---|---|
| Hörnor | +0,00235 | +0,00187 till +0,00283 | 12 av 12 |
| Skott | +0,00134 | +0,00095 till +0,00173 | 24 av 24 |
| Skott på mål | +0,00152 | +0,00112 till +0,00191 | 13 av 13 |
| Kort | +0,00114 | +0,00032 till +0,00194 | 3 av 6 (lagens 1,5 och matchens 2,5 och 3,5 föll på kalibreringen) |

Favoriter får fler hörnor och skott och färre kort; öppna matcher (högt pris på över 2,5 mål) ger något fler skott och färre kort. Alla fyra klarar kraven.

**B. Farliga anfall** (apifootball.com, Championship, La Liga och Ligue 1; skattat 2021/22–2023/24, prövat 2024/25–2026/27 på 2 658 matcher): hörnor +0,00085 [+0,00042; +0,00129], skott +0,00040 [+0,00009; +0,00069], skott på mål +0,00094 [+0,00037; +0,00153]. Klarar kraven mot dagens modell.

**Kombinationen (109)** på B:s testmatcher: lika bra som matchbilden ensam (hörnor +0,00010 [−0,00035; +0,00055], skott −0,00002, skott på mål +0,00001 mot matchbilden). Kravet att kombinationen också ska slå matchbilden ensam lades till efter att A och B räknats men innan kombinationen räknades; det kan bara göra beslutet försiktigare. Farliga anfall tillför alltså inget som oddsen inte redan har, och används inte.

**Beslut:** matchbilden (A) används för hörnor, skott, skott på mål och kort i de uppladdade fotbollsfilerna från 2026-11-30, med Unibets egna 1X2 och över/under 2,5 i samma fil. Pappersböckerna märker spelen med `modell` och provperioden redovisas före och efter.

**Storleken.** Förbättringen är verklig men liten. Milan under 5,5 hörnor (Cagliari–Milan 2026-11-30) hade gått från 75,5 % till 72,8 % med matchbilden, mot oddsets 58 %; singeln hade fortfarande valts. Det mesta av gapet mot spelbolaget står kvar, och det är fortfarande okänt om modellen eller spelbolaget har rätt på hörnor. Det besvaras av jämförelsen mot Unibets linjer efter provperioden.


## Version 16 – xG, farlig chans, momentum och live-vinstchans i NHL (2026-12-07, varianterna 110–112)

`scripts/nhl_live_modell.py` på NHL:s play-by-play (`scripts/nhl_pbp_hamta.py`, `data/raw/nhl_pbp/`): träning grundserien 2025/26 (1 311 matcher), prov 2026/27 hittills (476 matcher). Resultat i `data/nhl_live.json`. Bara visning och information; inga spel påverkas.

- **xG** (logistisk regression på avstånd och avståndszoner, vinkel, skottyp, retur, rusning, numerärt läge; skott mot tom kasse ingår inte): log loss 0,2317 mot basnivån 0,2577, AUC 0,744, 2 724 väntade mål mot 2 810 faktiska.
- **Farlig chans** = xG minst 0,27 (lägsta tröskel där minst vart fjärde skott blev mål på träningsdatan). Prov: 0,69 per match, 32 % blev mål (alla skott: cirka 7 %). Den gamla regeln (nära mål eller retur) slog till 27 gånger per match. Inget läge i NHL blir mål "nästan varje gång": även över xG 0,35 går ungefär hälften in, och det händer en gång var femte match.
- **Momentum** (variant 110) = väntad xG-skillnad de närmaste två minuterna ur händelserna de senaste minuterna (halveringstid 60 s, positiva vikter): R² 0,062 mot 0,006 med bara xG; skillnad i kvadratfel −0,0020 (KI −0,0024 till −0,0018). Nästan all förklaring kommer från numerärt läge och vunna tekningar i anfallszonen; skott förutsäger nästa två minuter mycket svagt.
- **Live-vinstchans**: (A) ställning, tid kvar och lagens styrka före matchen; (B) A plus numerärt läge och tom kasse (variant 111): −0,0004 i log loss, KI −0,0010 till +0,0001; (C) B plus xG i matchen (variant 112): KI går över noll. Varken B eller C klarade kravet, så sidan behåller A. A är något överskattad sent i matcherna (högsta tiondelen: 98,4 % mot 95,7 %).

## Version 17 – ny live-vinstchans i NHL, förregistrerad (2026-12-07, varianterna 113–115)

Förregistrerat i plan avsnitt 57 innan något räknades. `python3 scripts/nhl_live_modell.py --vinst2`: samma träning (grundserien 2025/26, 1 311 matcher) och samma prov (2026/27 hittills, 476 matcher, 28 560 punkter, en per minut i ordinarie tid). Kravet: skillnaden mot den modell som visas ska ha ett 95 % intervall (bootstrap per match) helt under noll.

| Variant | Log loss | Mot jämförelsen | 95 % intervall | Klarar |
|---|---|---|---|---|
| A (visas i dag): ställning, tid kvar, lagens styrka | 0,5030 | – | – | – |
| D (113): tillståndsmodell, takt per period, ställning och slutminuter | 0,5019 | −0,0011 mot A | −0,0029 till +0,0004 | nej |
| E (114): D plus pågående numerärt läge | 0,5017 | −0,0002 mot D | −0,0007 till +0,0002 | nej |
| F (115): A kalibrerad sent i matcher (sista 20 min) | 0,5015 | −0,0015 mot A | −0,0034 till +0,0001 | nej |

Alla tre ligger lägre än A i punktskattningen, men ingen klarar kravet: sidan behåller A. De sista fem minuterna, när matchen inte redan är avgjord: A 0,464, D 0,448, E 0,444, F 0,445 i log loss. Där underskattar A laget som ligger under (gruppen där A säger 25 % gick in 37 %), och de nya varianterna rättar bara en del av det. Takten skiljer sig tydligt mellan lägena (mål per 60 minuter och lag i träningsdatan): period 1 vid oavgjort cirka 2,6, period 2 cirka 3,1, period 3 vid oavgjort cirka 2,3. Sista minuten när hemmalaget leder med ett mål: hemmalaget 15,6 och bortalaget 5,8, eftersom laget som leder oftast skjuter in pucken i tom kasse. Det är alltså inte bara laget som ligger under som gör fler mål när målvakten tas ut. Provet har bara 476 matcher; samma modeller kan prövas igen oförändrade när säsongen 2026/27 är längre, som ett nytt förregistrerat prov.

## Version 18 – vinstchans live i fotboll, förregistrerad (2026-12-07, varianterna 116–118)

Förregistrerat i plan avsnitt 58 innan något räknades. `python3 scripts/fotboll_live_modell.py data/fotboll_historik data/fotboll_lineups`: apifootball.com:s matcher med målminuter och röda kort kopplade till football-data.co.uk (Championship, Ligue 1, La Liga). Lagens väntade mål före matchen ur Pinnacles slutodds utan marginal (1X2 och över/under 2,5). Träning 2021/22–2024/25 (5 077 matcher), prov 2025/26 och 2026/27 hittills (1 692 matcher, 152 280 punkter, en per minut 0–89). Utfall: hemmaseger, oavgjort eller bortaseger efter full tid. Kravet: 95 % intervall (bootstrap per match) helt under noll.

| Variant | Log loss | Mot jämförelsen | 95 % intervall | Klarar |
|---|---|---|---|---|
| Bas: ställning, tid kvar, ligans snittakt | 0,8390 | – | – | – |
| A (116): ställning, tid kvar, lagens väntade mål ur marknaden | 0,8006 | −0,0384 mot Bas | −0,0477 till −0,0289 | ja |
| B (117): A plus takt per kvart, ställningen och röda kort | 0,7888 | −0,0118 mot A | −0,0159 till −0,0081 | ja |
| C (118): B med Dixon–Coles ρ | 0,7888 | 0,0000 mot B | ρ = 0 skattades bäst | nej |

Sidan visar B. Takterna (gånger A:s takt, träningsdatan): första kvarten 0,79, andra 0,84, därefter cirka 1,0, sista kvarten inklusive tilläggstid 1,34. Laget som leder med ett mål 0,93, med två eller fler 0,95; laget som ligger under med ett mål 1,07, med två eller fler 1,15. Ett lag med en spelare mindre gör 0,54 gånger så många mål, motståndaren 1,63 gånger. Vid avspark ligger B nära marknaden (log loss 0,9977 mot marknadens 0,9972; skillnaden är att två oberoende Poissonfördelningar ger något för få oavgjorda). Med bara 1X2 och ligans snitt för totalen (som sidan gör när ingen Unibet-fil finns) blir A:s log loss 0,8035 mot 0,8006. Kalibreringen är god: lägsta tiondelen 1,2 % mot 1,7 % utfall, högsta 97,5 % mot 96,6 %. Bara prövad på de tre ligorna; sidan visar därför vinstchansen bara för Championship, Ligue 1 och La Liga. En riktlinje under matchen, inga spel påverkas.

Momentum i fotboll är beskrivande (förändringen i farliga anfall, skott och hörnor mellan sidans hämtningar) och prövas inte.


## Version 19 – vinstchans live i Premier League, Serie A och Bundesliga, förregistrerad (2026-12-07, varianterna 119–124)

Förregistrerat i plan avsnitt 59 innan historiken hämtats. `python3 scripts/fotboll_live_modell.py --extra data/fotboll_historik data/fotboll_lineups`: samma prov som version 18, men varje liga för sig med egen skattning av B:s takter på ligans träningssäsonger (2021/22–2024/25); prov 2025/26 och 2026/27 hittills. Lagens väntade mål före matchen ur slutoddsen utan marginal (1X2 och över/under 2,5). Kravet: 95 % intervall (bootstrap per match) helt under noll.

| Liga | Träning / prov | Bas | A | B | A mot Bas (95 % KI) | B mot A (95 % KI) | Visas |
|---|---|---|---|---|---|---|---|
| Premier League | 1 515 / 509 | 0,8370 | 0,8117 | 0,8020 | A (119) −0,0252 (−0,0435 till −0,0085) | B (122) −0,0098 (−0,0170 till −0,0020) | B |
| Serie A | 1 517 / 510 | 0,7925 | 0,7311 | 0,7218 | A (120) −0,0614 (−0,0808 till −0,0406) | B (123) −0,0094 (−0,0183 till −0,0012) | B |
| Bundesliga | 1 219 / 405 | 0,8301 | 0,7790 | 0,7681 | A (121) −0,0512 (−0,0723 till −0,0301) | B (124) −0,0109 (−0,0169 till −0,0054) | B |

Alla tre ligorna klarar båda kraven, och sidan visar B med ligans egna takter (`ligor` i `data/fotboll_live.json`). Takterna (gånger A:s takt): Premier League: första kvarten 0,81, sista 1,41, leder med ett 0,89, under med ett 1,07, en spelare mindre 0,46, motståndaren 1,64; Serie A: första kvarten 0,77, sista 1,38, leder med ett 0,84, under med ett 1,15, en spelare mindre 0,50, motståndaren 1,80; Bundesliga: första kvarten 0,82, sista 1,26, leder med ett 1,01, under med ett 1,09, en spelare mindre 0,55, motståndaren 1,82. Mönstret är detsamma som i de tre första ligorna: lugn första kvart, mest mål sista kvarten och stor effekt av utvisning. B:s förbättring mot A är liten (cirka 0,01 i log loss) och intervallet för Serie A ligger nära noll (övre gräns −0,0012). Sidan räknar lagens väntade mål ur den uppladdade Unibet-filens 1X2 och över/under, eftersom de här ligorna saknar automatiska Pinnacle-odds; provet använde slutodds från football-data. En riktlinje under matchen, inga spel påverkas.

## Version 20 – chans live för hockeyns lag- och matchskott, förregistrerad (2026-12-10, plan avsnitt 60, varianterna 125–127)

`python3 scripts/nhl_chans_live.py` → `data/nhl_chans_live.json`. Träning grundserien 2025/26 (1 311 matcher), prov grundserien 2026/27 hittills (476 matcher, 942 480 punkter: varje minut 1–60, lagets linjer 22,5–32,5 och matchens 50,5–60,5). Skott på mål ur play-by-play stämmer med NHL:s lagstatistik i 882 av 888 lag-matcher. Skott i förlängning per lag (träning): 1,85.

| | log loss |
|---|---|
| Före matchen (skottmodellen) | 0,6644 |
| G: skott hittills + NB för resten | 0,4390 |
| H: G med takten uppdaterad (gamma-poisson) | 0,4385 |
| I: H med faktor per period och ställning | 0,4379 |

- G mot Före: −0,2255 (KI −0,2438 till −0,2086).
- H mot G: −0,0005 (KI −0,0028 till +0,0018), inte bättre. I mot H: −0,0006 (−0,0051 till +0,0037), inte bättre. Vald: G.
- Kalibrering (G): 0–60 % inom 1,6 pe; 60–70 % 64,9 mot 62,4; 70–80 % 74,9 mot 71,6; 80–90 % 84,9 mot 81,7; 90–100 % 97,8 mot 97,1. Två grupper avviker mer än 3 pe.
- **Inte godkänd** (kalibreringskravet). Ingen chans live visas. Medelnivån stämmer (väntat 27,0 skott per lag mot utfall 27,3), så felet ligger i spridningen: modellen är för säker när spelet ser ut att gå in.
- Nästa prov (J, variant 128, förregistrerat i plan avsnitt 60): G med kalibrering skattad på 2025/26, prövas framåt på matcher från 2026-12-11.

## Version 21 – omkalibrering per sida och domaren, förregistrerad (2026-12-19, plan avsnitt 61, varianterna 129–133)

Efter provperioden låg modellen för högt på under (fotboll 64 % mot väntade 73 %, hockey 59 % mot 65 %). Provperiodens spel räcker inte för att skatta en justering, så den skattades och prövades på historiken. Godkänt: fotbollens matchens kort och lagens skott (129), spelarens skott i NHL (132), domaren plus omkalibrering för korten i Premier League och Championship (133). Inte godkänt: övriga fotbollsfamiljer, hockeyns lag- och matchskott (130), domaren utan kalibrering (131), spelarens poäng och assist. Tabell och siffror i plan avsnitt 61; rådata i `data/kalibrering_fotboll.json`, `kalibrering_fotboll_133.json`, `kalibrering_nhl.json`, `kalibrering_spelare.json`.

I historiken låg dagens modell 1,5–2 pe för lågt på över för korten, vilket stämmer med provperiodens överskattning av kort-under; för hörnor och hockeyns skott går det inte att skilja justeringen från slumpen på historiken. Ingen av förbättringarna visar värde mot spelbolagen: det mäts i testperioden.

## Version 22 – domaren i NHL, istid i powerplay och domaren i fler fotbollsligor (2026-12-19, plan avsnitt 62, varianterna 134–136)

Förregistrerat innan något hämtats. Ny modell logit(p') = a + b · logit(p) + c · x, skattad på träningen; krav: bättre än live och bättre än kalibreringen utan x (95 % KI på rätt sida, bootstrap per match), BH (FDR 0,20) över 9 prov, chansgrupper (minst 500) inom 2 pe. `scripts/kalibrering_v3.py`, `data/kalibrering_v3.json`.

- **134, domaren i NHL** (right-rail, 4 502 matcher, faktor ur utvisningar per match krympt med 20 matcher): inget av de fyra proven (lagets skott, matchens skott, spelarens poäng och assist) klarade kraven; förbättringarna ligger på noll.
- **135, istid i powerplay** (MoneyPuck 5 mot 4): spelarens skott **godkänd** (+0,00003 i log loss mot live, KI +0,00000 till +0,00005, p 0,009, c = +0,24); poäng och assist inte godkända.
- **136, domaren i La Liga, Ligue 1 och Bundesliga** (apifootballs sparade historik, träning 2021/22–2023/24, prov 2024/25–2026/27): inte godkänd; lagens kort +0,0019 med intervall som når noll, matchens kort felkalibrerat.

Införs som modellversion 3 (bara spelarens skott, bara nya filer). Inget av detta visar värde mot spelbolagen.


## Version 23 – modellen mot Unibets eget pris på provperiodens filer (2026-12-19, plan avsnitt 63, varianterna 137–142)

Alla tvåsidiga linjer i Unibet-filerna 2–19 december (senaste filen per match), Unibets pris utan marginal, modellens chans walk-forward. Blandningen logit(p') = a + b · logit(p_modell) + c · logit(p_Unibet) prövades en dag i taget utanför skattningen. **Ingen grupp klarade kraven**; modellerna är oförändrade. Modellen slår Unibets pris i log loss för lagens och matchens skott i NHL (0,6810 mot 0,6896), spelarens poäng och assist (0,5427 mot 0,5459) och fotbollens kort (0,5523 mot 0,5582), är lika för hörnor och sämre för spelarens skott (0,6875 mot 0,6825). På linjer med minst +5 % värde överskattar modellen under för spelarens skott (61,7 % mot 51,8 % utfall, 276 linjer, avkastning −6,7 %, KI −18,6 till +5,7 %) och spelarens poäng (65,2 % mot 58,0 %). Detaljer i plan avsnitt 63 och `data/marknadsprov.json`.

## Version 24 – nya marknader med gratis historik: fouls, räddningar, PP-mål och PP-poäng (2026-12-19, plan avsnitt 64, varianterna 143–149)

Förregistrerat i plan avsnitt 64; tabellen och förbehållen står där. Kort:
- **Fotbollens målvaktsräddningar** (lag 1,5–4,5; matchen 3,5–8,5 beroende på liga) **godkända** mot basnivån; underlaget är football-datas skott på mål minus mål, Unibet avgör med Opta.
- **Fotbollens fouls** klarade kraven mot basnivån men **stoppades**: Opta (Unibet) räknar 1–7 fouls fler per match än football-data, så modellen mäter fel sak.
- **NHL:s PP-mål** (lag och match) **inte godkända**: modellen slår inte ligans andel.
- **Spelarens PP-poäng (minst 1)** **godkänd**: +0,0028 i log loss (KI +0,0024 till +0,0033) på 111 645 spelarmatcher 2024/25–2026/27, välkalibrerad.
- Ingen av marknaderna är prövad mot spelbolagets pris. Godkända linjer gäller nya filer och märks modellversion 4.


## Version 25: Januarimodellens urval (2026-12-29, varianterna 150–160)

Bakgrund och krav i `docs/utveckling-plan.md` avsnitt 66–68, siffror i `data/sista_oppningen.json` och `data/januari_urval.json`. Alla linjer i Unibets filer 2–28 december.

- Godkända: stopp för spelarens skott under (151; modellen 61,5 %, 51,9 % gick in på 108 nya linjer) och minst +2 % värde på den sammanvägda chansen (158; avkastning +9,6 mot +6,6 % i period A och −3,0 mot −5,6 % i period B).
- Inte godkända: 150, 152–157, 159 och 160.
- Ingen kant är visad: med 158 är avkastningen på A och B ihop +5,0 % (KI −11 till +22 %).
