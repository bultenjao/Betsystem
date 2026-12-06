// Livesiffror till Betsystem dashboard (2026-12-06). Cloudflare Worker, gratisnivån räcker.
//
// Vägar (bara läsning, inget annat släpps igenom):
//   /nhl/score/ÅÅÅÅ-MM-DD              -> https://api-web.nhle.com/v1/score/ÅÅÅÅ-MM-DD
//   /nhl/gamecenter/<id>/boxscore      -> https://api-web.nhle.com/v1/gamecenter/<id>/boxscore
//   /nhl/gamecenter/<id>/right-rail    -> lagstatistik och mål/skott per period (fliken Matcher)
//   /nhl/gamecenter/<id>/landing       -> utvisningar och matchens tre stjärnor (fliken Matcher)
//   /nhl/gamecenter/<id>/play-by-play  -> skott utanför mål (fliken Matcher)
//   /fotboll                           -> pågående matcher hos apifootball.com, nedbantade (utan nyckeln)
//
// Inställningar i Cloudflare (Settings -> Variables and Secrets):
//   APIFOOTBALL_KEY  (Secret)  nyckeln till apifootball.com. Lämnar aldrig tjänsten.
//   URSPRUNG         (Text)    sidans adress, t.ex. https://betsystem.onrender.com (flera med komma emellan)
//
// Svaren sparas en kort stund i minnet (NHL 5 s, fotboll 30 s), så att apifootball.com får högst ungefär
// två anrop i minuten från tjänsten (120 av 180 i timmen), hur många som än tittar.

const NHL = 'https://api-web.nhle.com/v1';
const FOTBOLL = 'https://apiv3.apifootball.com/';
const minne = new Map();

function cors(env, req) {
  const tillatna = String(env.URSPRUNG || '').split(',').map(s => s.trim()).filter(Boolean);
  const fran = req.headers.get('Origin') || '';
  return {
    'Access-Control-Allow-Origin': tillatna.includes(fran) ? fran : (tillatna[0] || 'null'),
    'Access-Control-Allow-Methods': 'GET',
    'Vary': 'Origin',
    'Cache-Control': 'no-store',
    'Content-Type': 'application/json; charset=utf-8',
  };
}

async function sparad(nyckel, sek, hamta) {
  const nu = Date.now(), m = minne.get(nyckel);
  if (m && nu - m.t < sek * 1000) return m.v;
  const v = await hamta();
  minne.set(nyckel, {t: nu, v});
  if (minne.size > 200) minne.delete(minne.keys().next().value);
  return v;
}

// NHL:s svar sparas bara när det är JSON. NHL spärrar ibland anrop från Cloudflare (felkod 1015);
// då svarar tjänsten 502 så att sidan går över till Render-regeln eller ögonblicksbilden.
async function nhl(nyckel, url, h) {
  const m = minne.get(nyckel);
  if (m && Date.now() - m.t < 5000) return new Response(m.v, {headers: h});
  const r = await fetch(url);
  const v = await r.text();
  if (!r.ok || !v.trim().startsWith('{')) return new Response('{"fel":"NHL svarade inte"}', {status: 502, headers: h});
  minne.set(nyckel, {t: Date.now(), v});
  if (minne.size > 200) minne.delete(minne.keys().next().value);
  return new Response(v, {headers: h});
}

function dag(d) { return d.toISOString().slice(0, 10); }

function fotbollNorm(lista) {
  const namn = {'Corners': 'hornor', 'Yellow Cards': 'gula', 'Red Cards': 'roda', 'Shots Total': 'skott', 'Shots On Goal': 'sot'};
  return (Array.isArray(lista) ? lista : []).map(e => {
    const stat = {};
    for (const x of e.statistics || []) {
      const k = namn[x.type];
      if (k && !(k in stat)) {
        const h = parseFloat(x.home), a = parseFloat(x.away);
        if (Number.isFinite(h) && Number.isFinite(a)) stat[k] = [h, a];
      }
    }
    return {id: String(e.match_id || ''), status: String(e.match_status || ''), home: String(e.match_hometeam_name || ''),
            away: String(e.match_awayteam_name || ''), hm: e.match_hometeam_score, am: e.match_awayteam_score, stat,
            datum: String(e.match_date || '')};
  });
}

export default {
  async fetch(req, env) {
    const h = cors(env, req);
    if (req.method === 'OPTIONS') return new Response(null, {headers: h});
    if (req.method !== 'GET') return new Response('{"fel":"bara GET"}', {status: 405, headers: h});
    const vag = new URL(req.url).pathname.replace(/\/+$/, '');
    try {
      let m = vag.match(/^\/nhl\/score\/(\d{4}-\d{2}-\d{2})$/);
      if (m) return await nhl('s' + m[1], `${NHL}/score/${m[1]}`, h);
      m = vag.match(/^\/nhl\/gamecenter\/(\d{6,12})\/(boxscore|right-rail|landing|play-by-play)$/);
      if (m) return await nhl(m[2][0] + m[1], `${NHL}/gamecenter/${m[1]}/${m[2]}`, h);
      if (vag === '/fotboll') {
        if (!env.APIFOOTBALL_KEY) return new Response('[]', {headers: h});
        const v = await sparad('f', 30, async () => {
          const nu = new Date(), igar = new Date(nu.getTime() - 864e5);
          const url = `${FOTBOLL}?action=get_events&match_live=1&from=${dag(igar)}&to=${dag(nu)}&APIkey=${encodeURIComponent(env.APIFOOTBALL_KEY)}`;
          const r = await fetch(url);
          let d = [];
          try { d = await r.json(); } catch (e) { d = []; }
          return JSON.stringify(fotbollNorm(d));     // bara de fält sidan behöver; nyckeln finns aldrig i svaret
        });
        return new Response(v, {headers: h});
      }
      return new Response('{"fel":"okänd väg"}', {status: 404, headers: h});
    } catch (e) {
      return new Response('{"fel":"källan svarade inte"}', {status: 502, headers: h});
    }
  },
};
