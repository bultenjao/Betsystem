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
