# Livesiffror under matchen (2026-12-06)

Under matchen visar delen **Pågår och avgjort** på Dagens spel en räknare mot linjen för varje tips. Den visar t.ex.
"19 skott på mål, P2 08:12, 9 till" eller "4 hörnor, 63', 2 hörnor till". Räknaren är bara information. Spelen rättas som
förut i pappersböckerna, och urvalet ändras inte.

Sidan är statisk (Render Static Site). Därför hämtar webbläsaren siffrorna på något av tre sätt, alla gratis:

| Sätt | Hockey | Fotboll | Vad du gör |
| --- | --- | --- | --- |
| 1. Omskrivningsregel i Render | live, var 10:e sekund | – | en regel, cirka 1 minut |
| 2. Egen Cloudflare-tjänst | reserv om Render-regeln inte svarar | live, var 20:e–30:e sekund | konto och inklistrad kod, cirka 10 minuter |
| 3. Inget (standard) | läget vid senaste molnkörningen | läget vid senaste molnkörningen | inget |

NHL:s öppna API svarar inte på anrop direkt från en webbsida (det skickar ingen CORS-rubrik). Därför går anropen via
sidans egen adress (sätt 1) eller via Cloudflare-tjänsten (sätt 2). apifootball.com kräver en nyckel, och den får
aldrig hamna i webbläsaren. Därför går fotbollen bara via Cloudflare-tjänsten, där nyckeln ligger som hemlighet.

## Sätt 1: NHL via Render (rekommenderas först)

1. Öppna dashboard.render.com, välj den statiska sidan och sedan **Redirects/Rewrites**.
2. Lägg till en regel:
   - Source: `/nhl/*`
   - Destination: `https://api-web.nhle.com/v1/*`
   - Action: **Rewrite**
3. Spara. Nästa gång sidan öppnas under en NHL-match uppdateras räknarna var 10:e sekund (NHL:s egen källa uppdateras ungefär var 15:e sekund).

Kontroll: `https://<din-sida>.onrender.com/nhl/score/2026-12-06` ska visa NHL:s JSON.

## Sätt 2: Cloudflare-tjänst för fotboll (och hockey)

1. Skapa ett gratiskonto på dash.cloudflare.com.
2. Gå till **Workers & Pages → Create → Create Worker**. Ge den namnet `betsystem-live` och tryck **Deploy**.
3. Tryck **Edit code**, ta bort exempelkoden, klistra in hela `live/worker.js` från repot och tryck **Deploy**.
4. Gå till **Settings → Variables and Secrets** och lägg till två värden:
   - `APIFOOTBALL_KEY`, typ **Secret**: samma nyckel som hemligheten `APIFOOTBALL_KEY` i GitHub.
   - `URSPRUNG`, typ **Text**: sidans adress, t.ex. `https://betsystem.onrender.com` (utan snedstreck på slutet).
5. Kopiera tjänstens adress (t.ex. `https://betsystem-live.<ditt-namn>.workers.dev`).
6. I GitHub: **Settings → Secrets and variables → Actions → Variables → New repository variable**,
   med namnet `LIVE_URL` och adressen som värde.
7. Sidan får adressen vid nästa ombyggnad. Därefter hämtas fotbollen via tjänsten. NHL hämtas fortfarande via
   Render-regeln: NHL:s matchlista spärrar ofta anrop från Cloudflare (felkod 1015, provat 2026-12-06), så
   tjänsten används för NHL bara som reserv.

Nyckeln lämnar aldrig tjänsten: den svarar bara med lagnamn, ställning, minut och statistik. Fotbollens svar sparas
30 sekunder i minnet, så att apifootball.com får högst ungefär två anrop i minuten från tjänsten (120 av gränsen 180 i timmen;
resten räcker till molnkörningarna). Tjänsten släpper
bara igenom fem vägar: `/nhl/score/<datum>`, `/nhl/gamecenter/<id>/boxscore`, `/nhl/gamecenter/<id>/right-rail`,
`/nhl/gamecenter/<id>/landing`, `/nhl/gamecenter/<id>/play-by-play` (de tre sista för fliken Matcher, tillagda 2026-12-06) `/fotboll` och `/fotboll/<match_id>`.
Gratisnivån hos Cloudflare tillåter 100 000 anrop per dygn.

**Uppdatering 2026-12-07 (Matchstatistik för fotboll):** vägen `/fotboll/<match_id>` ger en pågående match med mål,
assist, kort, byten, all lagstatistik och startelvorna. Den tas ur samma hämtning som `/fotboll` och kostar inga extra
anrop mot apifootball.com. Den nya koden måste läggas in i Cloudflare: öppna tjänsten `betsystem-live`,
**Edit code**, ersätt allt med innehållet i `live/worker.js` och tryck **Deploy**. Utan det fungerar livekortet som
förut (ställning, minut, hörnor, skott på mål och kort), och Matchstatistik visar startelvan före avspark och
slutstatistiken efter matchen ur molnkörningarna, men inte händelserna under matchen.

**Uppdatering 2027-01-01 (Flashscore):** vägarna `/fs/lista` och `/fs/match/<id>` ger ställning, minut, statistik (även
räddningar, xG och stora chanser), mål, kort och byten för dagens matcher i våra fem ligor, läst högst en gång per 15 sekunder.
Användaren uppger att Flashscore svarat ja till att matcherna skrapas. Lägg in den nya koden på samma sätt: **Edit code**,
ersätt allt med `live/worker.js`, **Deploy**. Utan det, eller om Flashscore säger nej, visar sidan apifootballs siffror.
Kontroll: `https://<tjänsten>/fs/lista` ska visa en lista med matcher.

## Sätt 3: ögonblicksbild

Varje molnkörning sparar läget i pågående matcher med tips i `data/live.json`. NHL kostar inget. Fotbollen kostar ett
anrop mot apifootball.com, och bara när ett fotbollstips pågår. Sidan visar det läget med klockslaget
("läge 21:40") tills en livekälla svarar. Körningarna går inte tätt under matcherna, så det är bara ett nödläge.

## Så läses räknaren

- **Över**: "3 till" = så många till behövs. Passeras linjen blir kortet grönt ("Över linjen redan"), även före slutet.
- **Under**: "Får bli högst 8 till". Passeras linjen blir kortet rött.
- **Takt**: en enkel uppräkning av det hittills till hela matchen (ordinarie tid). Det är ingen prognos från modellen.
- När spelet är rättat i boken vänds kortet till grönt eller rött med det faktiska antalet ("7 hörnor, linjen var 5,5").

## Kvällens matcher på fliken Matcher (2026-12-06)

Överst på fliken Matcher: lika stora kort för kvällens NHL-matcher (pågående, nedsläpp inom 12 timmar, avslutade) med tid i
matchen, ställning och skott på mål. Matchrapporternas kort blir under och efter matchen livekort med ställning, SOG och
"Matchstatistik" (översikt händelse för händelse, lag, spelare, målvakter). Sidan frågar NHL var 10:e sekund medan en match
pågår och var femte minut annars, via Render-regeln `/nhl/*`. Cloudflare-tjänsten är reserv; den nya koden i
`live/worker.js` behöver klistras in och driftsättas där för att reserven ska klara Matchstatistik. Bara visning; urval och
rättning påverkas inte.

### Farlig chans och mål (2026-12-06)
Medan fliken Matcher är öppen hämtar sidan `/nhl/gamecenter/{id}/play-by-play` var 10:e sekund för pågående matcher
(via Render-regeln). Skott på mål eller utanför från det farliga området (högst 22 fot från mål, högst 15 fot från
mittlinjen) eller en retur inom 3 sekunder ger "Farlig chans"; ändrad ställning ger "MÅL". NHL:s händelser kommer
10–30 sekunder efter det som hänt på isen.

## Momentum i fotboll (2026-12-07)

Tjänsten skickar nu även lagens farliga anfall (`farliga`) och anfall (`anfall`) i listan `/fotboll`. Sidan använder dem till momentum under Matchstatistik → Momentum & Live bet. Lägg in den nya `live/worker.js` i Cloudflare (samma steg som ovan) för att momentum ska byggas medan sidan är öppen, även när Matchstatistik inte är utfälld. Utan den nya versionen fungerar allt annat som förut.

## Rättelser i fotbollens liveläge (2026-12-08)

Tjänsten skickar nu även ligans id (`liga`) och korten ur händelselistan (`gk` gula, `rk` röda per lag) i listan
`/fotboll`, och bollinnehavet tas ur källans sista rad (den första raden i källan är fel). Sidan tar bara en match ur
livelistan om namnen stämmer, laget inte är ett dam-, ungdoms- eller reservlag, inga skiljande ord skiljer sig
("Bristol Rovers" är inte "Bristol City"), ligan stämmer och avsparken ligger inom tre timmar. **Lägg in den nya
`live/worker.js` i Cloudflare** (Edit code, ersätt allt, Deploy). Utan den nya versionen fungerar sidan, men ligan
kontrolleras inte och korten tas bara ur statistiken.

## Startelvor och kedjor tidigare (2026-12-08)

Två nya vägar i `live/worker.js`. **Lägg in den nya filen i Cloudflare** (Edit code → klistra in → Deploy); utan den
fungerar allt som förut, men elvor och kedjor kommer bara med molnkörningarna.

- `/fotboll/elvor/<liga>`: dagens och morgondagens matcher i en av de sex ligorna med startelvorna (apifootball.com).
  Sidan frågar varannan minut från 75 minuter före avspark tills båda elvorna finns, och räknar "8 av 10 ordinarie"
  på matchkortet och tipskortet. Tjänsten sparar svaret fem minuter, så det blir högst 12 anrop i timmen per liga och
  bara när sidan är öppen och väntar på en elva. Källan har elvan ungefär 25–30 minuter före avspark; klubbarna släpper
  den en timme före. Tidigare än källan går det inte att få den gratis.
- `/dfo/<lag>`: lagets kedjor hos DailyFaceoff (samma sida som molnkörningen läser, nedbantad). Sidan frågar var femte
  minut från åtta timmar före nedsläpp och ritar om Line up när kedjorna är nyare. Tjänsten sparar svaret tio minuter,
  så DailyFaceoff får högst sex hämtningar i timmen per lag. Efter nedsläpp stryks spelare som inte finns i NHL:s
  matchstatistik ("spelar inte enligt NHL").

## Kort räknade per spelare (2026-12-30)

`live/worker.js` skickar nu också `dg`: antal spelare per lag som fått två gula och sedan rött. Hos Unibet är det 3 kort,
inte 4. **Lägg in den nya filen i Cloudflare** (Edit code → klistra in → Deploy). Utan den visar räknaren under Pågår ett
kort för mycket i de matcherna; rättningen av spelen påverkas inte.
