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
`/nhl/gamecenter/<id>/landing` (de två sista för fliken Matcher, tillagda 2026-12-06) och `/fotboll`.
Gratisnivån hos Cloudflare tillåter 100 000 anrop per dygn.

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

Alla kvällens NHL-matcher visas överst på fliken Matcher med ställning, period och klocka (pågående först, sedan
kommande, sist avslutade). Ett tryck på "Statistik, mål och spelare" fäller ut översikt (mål och skott per period,
lagjämförelse, matchens tre stjärnor), mål, utvisningar och spelare. Sidan frågar NHL var 10:e sekund medan en match
pågår och var femte minut annars, via Render-regeln `/nhl/*` (Cloudflare-tjänsten är reserv; den nya koden behöver
klistras in och driftsättas där för att reserven ska klara statistik och utvisningar). Ställningen syns också i
1X2-raderna på Dagens spel och i matchrapporterna. Bara visning; urval och rättning påverkas inte.
