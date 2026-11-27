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
