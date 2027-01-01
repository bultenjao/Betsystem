// Livesiffror till Betsystem dashboard (2026-12-06). Cloudflare Worker, gratisnivån räcker.
//
// Vägar (bara läsning, inget annat släpps igenom):
//   /nhl/score/ÅÅÅÅ-MM-DD              -> https://api-web.nhle.com/v1/score/ÅÅÅÅ-MM-DD
//   /nhl/gamecenter/<id>/boxscore      -> https://api-web.nhle.com/v1/gamecenter/<id>/boxscore
//   /nhl/gamecenter/<id>/right-rail    -> lagstatistik och mål/skott per period (fliken Matcher)
//   /nhl/gamecenter/<id>/landing       -> utvisningar och matchens tre stjärnor (fliken Matcher)
//   /nhl/gamecenter/<id>/play-by-play  -> skott utanför mål (fliken Matcher)
//   /fotboll                           -> pågående matcher hos apifootball.com, nedbantade (utan nyckeln)
//   /fotboll/<match_id>                -> en pågående match med händelser, lagstatistik och startelvor
//                                         (ur samma hämtning som /fotboll: kostar inget extra anrop)
//   /fotboll/elvor/<liga_id>           -> dagens och morgondagens matcher i en av våra sex ligor med startelvorna
//                                         (2026-12-08; ett anrop per liga och fem minuter, bara när sidan väntar på en elva)
//   /dfo/<lag>                         -> lagets kedjor hos DailyFaceoff, nedbantade (2026-12-08; samma sida som
//                                         molnkörningen läser, högst en hämtning per lag och tio minuter)
//   /fs/lista                          -> dagens matcher i våra ligor hos Flashscore: ställning och minut (2027-01-01)
//   /fs/match/<id>                     -> en match hos Flashscore: statistik, mål, kort och byten (2027-01-01)
//                                         Användaren uppger att Flashscore svarat ja till att vi skrapar matcherna. Bara
//                                         matchlistan och matcherna, högst en gång per 15 s, och aldrig runt en spärr:
//                                         vid nej svarar tjänsten 502, vilar i tio minuter och sidan visar apifootball.
//
// Inställningar i Cloudflare (Settings -> Variables and Secrets):
//   APIFOOTBALL_KEY  (Secret)  nyckeln till apifootball.com. Lämnar aldrig tjänsten.
//   URSPRUNG         (Text)    sidans adress, t.ex. https://betsystem.onrender.com (flera med komma emellan)
//
// Svaren sparas en kort stund i minnet (NHL 5 s, fotboll 30 s), så att apifootball.com får högst ungefär
// två anrop i minuten från tjänsten (120 av 180 i timmen), hur många som än tittar.

const NHL = 'https://api-web.nhle.com/v1';
const DFO = 'https://www.dailyfaceoff.com/teams/';
// samma lag som felodds/dfo_hamta.py::SLUG; inget annat släpps igenom
const DFO_LAG = new Set(['anaheim-ducks', 'boston-bruins', 'buffalo-sabres', 'calgary-flames', 'carolina-hurricanes',
  'chicago-blackhawks', 'colorado-avalanche', 'columbus-blue-jackets', 'dallas-stars', 'detroit-red-wings', 'edmonton-oilers',
  'florida-panthers', 'los-angeles-kings', 'minnesota-wild', 'montreal-canadiens', 'nashville-predators', 'new-jersey-devils',
  'new-york-islanders', 'new-york-rangers', 'ottawa-senators', 'philadelphia-flyers', 'pittsburgh-penguins', 'san-jose-sharks',
  'seattle-kraken', 'st-louis-blues', 'tampa-bay-lightning', 'toronto-maple-leafs', 'utah-mammoth', 'vancouver-canucks',
  'vegas-golden-knights', 'washington-capitals', 'winnipeg-jets']);
// apifootball.com:s id för Premier League, Championship, Ligue 1, Bundesliga, Serie A och La Liga
const LIGOR = new Set(['152', '153', '168', '175', '207', '302']);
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
// källans datum är i Europe/Berlin
function berlin(d) { return d.toLocaleString('sv-SE', {timeZone: 'Europe/Berlin'}).slice(0, 10); }

// DailyFaceoffs kedjor (2026-12-08): samma uppdelning som felodds/dailyfaceoff.py::_linjer, i kort form
// {lag, kalla, upp, L: {f1: [[namn, nr, pos, roll]], d1: [...], g: [...], pp1: [...]}}
function dfoKedjor(html) {
  const m = html.match(/<script id="__NEXT_DATA__"[^>]*>([\s\S]*?)<\/script>/);
  if (!m) return null;
  const c = ((JSON.parse(m[1]).props || {}).pageProps || {}).combinations;
  if (!c || !Array.isArray(c.players)) return null;
  const ev = new Map(), L = {}, ordning = {lw: 0, c: 1, rw: 2, ld: 0, rd: 1};
  for (const p of c.players) if (p && p.name && p.categoryIdentifier === 'ev') ev.set(p.name, String(p.groupIdentifier || ''));
  for (const p of c.players) {
    if (!p || !p.name || !['ev', 'pp'].includes(p.categoryIdentifier)) continue;
    const g = String(p.groupIdentifier || ''), pos = String(p.positionIdentifier || '');
    const roll = p.categoryIdentifier === 'pp' ? ((ev.get(p.name) || '').startsWith('d') ? 'D' : 'F') : '';
    (L[g] = L[g] || []).push([String(p.name), p.jerseyNumber == null ? '' : String(p.jerseyNumber), pos, roll]);
  }
  for (const g in L) L[g].sort((a, b) => ((ordning[a[2]] ?? 9) - (ordning[b[2]] ?? 9)) || a[2].localeCompare(b[2]));
  return {lag: String(c.teamAbbreviation || ''), kalla: String(c.sourceName || ''), upp: String(c.updatedAt || ''), L};
}

// Matchstatistik för en match (2026-12-07): samma form som felodds/fotboll_detalj.py::detalj.
const t = x => String(x == null ? '' : x).trim();
const tal = x => { const v = parseFloat(String(x).replace('%', '')); return Number.isFinite(v) ? v : 0; };
function statistik(lista) {
  const ut = new Map();
  for (const x of Array.isArray(lista) ? lista : []) {
    const typ = t(x && x.type); if (!typ) continue;
    const h = t(x.home), a = t(x.away), tom = tal(h) + tal(a) === 0, f = ut.get(typ);
    // bollinnehavet: den sista icke-tomma raden gäller (den första kan visa 10 % mot 90 %; felodds/fotboll_detalj.py)
    if (!f || (f[3] && !tom) || (typ === 'Ball Possession' && !tom)) ut.set(typ, [typ, h, a, tom]);
  }
  return [...ut.values()].map(v => v.slice(0, 3));
}
function spelare(lista) {
  return (Array.isArray(lista) ? lista : []).filter(p => p && t(p.lineup_player))
    .map(p => [t(p.lineup_number), t(p.lineup_player), t(p.lineup_position)]);
}
function fotbollDetalj(e) {
  const mal = [], kort = [], byten = [], elva = {};
  for (const g of e.goalscorer || []) {
    const s = t(g.home_scorer) ? 'h' : t(g.away_scorer) ? 'a' : ''; if (!s) continue;
    const p = s === 'h' ? 'home' : 'away';
    mal.push({t: t(g.time), s, n: t(g[p + '_scorer']), a: t(g[p + '_assist']), sc: t(g.score), i: t(g.info), h: t(g.score_info_time)});
  }
  for (const k of e.cards || []) {
    const s = t(k.home_fault) ? 'h' : t(k.away_fault) ? 'a' : '', typ = t(k.card).toLowerCase(); if (!s || !typ) continue;
    kort.push({t: t(k.time), s, n: t(s === 'h' ? k.home_fault : k.away_fault),
      k: typ.includes('red') && !typ.includes('yellow') ? 'r' : typ.includes('red') ? 'yr' : 'y', h: t(k.score_info_time)});
  }
  const sub = e.substitutions || {};
  for (const [s, n] of [['h', 'home'], ['a', 'away']]) for (const b of sub[n] || []) {
    const [ut, inn] = t(b.substitution).split('|').map(x => x.trim()); if (ut || inn) byten.push({t: t(b.time), s, ut: ut || '', inn: inn || ''});
  }
  const lu = e.lineup || {};
  for (const [s, n] of [['h', 'home'], ['a', 'away']]) {
    const x = lu[n] || {}, tr = x.coach || [];
    elva[s] = {start: spelare(x.starting_lineups), byten: spelare(x.substitutes), tranare: tr[0] ? t(tr[0].lineup_player) : ''};
  }
  return {id: t(e.match_id), status: t(e.match_status), datum: t(e.match_date), tid: t(e.match_time),
    home: t(e.match_hometeam_name), away: t(e.match_awayteam_name), hm: t(e.match_hometeam_score), am: t(e.match_awayteam_score),
    hth: t(e.match_hometeam_halftime_score), hta: t(e.match_awayteam_halftime_score),
    sys: [t(e.match_hometeam_system), t(e.match_awayteam_system)], domare: t(e.match_referee), arena: t(e.match_stadium),
    mal, kort, byten, stat: statistik(e.statistics), stat1: statistik(e.statistics_1half), elva};
}

function fotbollNorm(lista) {
  const namn = {'Corners': 'hornor', 'Yellow Cards': 'gula', 'Red Cards': 'roda', 'Shots Total': 'skott', 'Shots On Goal': 'sot',
                'Dangerous Attacks': 'farliga', 'Attacks': 'anfall', 'Saves': 'raddn'};
  return (Array.isArray(lista) ? lista : []).map(e => {
    const stat = {};
    for (const x of e.statistics || []) {
      const k = namn[x.type];
      if (k && !(k in stat)) {
        const h = parseFloat(x.home), a = parseFloat(x.away);
        if (Number.isFinite(h) && Number.isFinite(a)) stat[k] = [h, a];
      }
    }
    // korten ur händelselistan per lag (2026-12-08): statistiken uppdateras i omgångar och saknas ibland helt
    // dg: spelare som fått två gula och rött (räknas som 3 kort hos Unibet, inte 4)
    const gk = [0, 0], rk = [0, 0], per = new Map();
    for (const k of e.cards || []) {
      if (!k) continue;
      const i = String(k.home_fault || '').trim() ? 0 : String(k.away_fault || '').trim() ? 1 : -1;
      if (i < 0) continue;
      const typ = String(k.card || '').toLowerCase();
      if (typ.includes('red')) rk[i]++; else if (typ.includes('yellow')) gk[i]++; else continue;
      const id = i + '|' + String(k.home_fault || k.away_fault).trim(), p = per.get(id) || [i, 0, 0];
      p[typ.includes('red') ? 2 : 1]++; per.set(id, p);
    }
    const dg = [0, 0];
    for (const [i, g, r] of per.values()) if (g > 1 && r) dg[i]++;
    return {id: String(e.match_id || ''), status: String(e.match_status || ''), home: String(e.match_hometeam_name || ''),
            away: String(e.match_awayteam_name || ''), hm: e.match_hometeam_score, am: e.match_awayteam_score, stat,
            datum: String(e.match_date || ''), tid: String(e.match_time || ''), liga: String(e.league_id || ''), gk, rk, dg};
  });
}

// ---- Flashscore (2027-01-01): den lätta mobilsidan, läst som text. Samma form som fotbollDetalj/fotbollNorm.
const FS = 'https://www.flashscore.mobi/';
const FSLIGOR = {'ENGLAND: Premier League': '152', 'ENGLAND: Championship': '153', 'FRANCE: Ligue 1': '168',
  'GERMANY: Bundesliga': '175', 'SPAIN: LaLiga': '302'};
const FSSTAT = {'Ball possession': 'Ball Possession', 'Total shots': 'Shots Total', 'Shots on target': 'Shots On Goal',
  'Shots off target': 'Shots Off Goal', 'Blocked shots': 'Shots Blocked', 'Shots inside the box': 'Shots Inside Box',
  'Corner kicks': 'Corners', 'Goalkeeper saves': 'Saves', 'Fouls': 'Fouls', 'Offsides': 'Offsides', 'Yellow cards': 'Yellow Cards',
  'Red cards': 'Red Cards', 'Expected goals (xG)': 'xG', 'Big chances': 'Big Chances'};
let fsVila = 0;   // efter ett nej vilar tjänsten, så att den aldrig tjatar mot en spärr
function fsText(x) {
  return String(x || '').replace(/<[^>]*>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&#0?39;|&apos;/g, "'")
    .replace(/&quot;/g, '"').replace(/\s+/g, ' ').trim();
}
// "2nd Half - 75'" -> "75", "Half Time" -> "Half Time", "Finished" -> "Finished"
function fsStatus(x) {
  const s = fsText(x), m = s.match(/(\d+(?:\+\d*)?)\s*'/);
  if (m) return m[1].replace(/\+$/, '');
  if (/^(1st|2nd) half$/i.test(s)) return /^1/.test(s) ? '1' : '46';
  return s;
}
function fsLista(html) {
  const ut = [], i = html.indexOf('id="score-data"');
  if (i < 0) return null;
  for (const b of html.slice(i).split('<h4>').slice(1)) {
    const liga = FSLIGOR[fsText(b.slice(0, b.indexOf('</h4>')).split('<a')[0])];
    if (!liga) continue;
    for (const m of b.matchAll(/<\/h4>|<br ?\/?>|$/g)) {   // en rad per match: från radbytet till nästa
      const fran = m.index + m[0].length, rad = b.slice(fran, (b.indexOf('<br', fran) + 1 || b.length + 1) - 1);
      const a = rad.match(/<a href="\/match\/(\w+)\/[^"]*"[^>]*class="(\w+)"[^>]*>([^<]*)<\/a>/);
      if (!a) continue;
      const span = [...rad.slice(0, a.index).matchAll(/<span[^>]*>([^<]*)<\/span>/g)].map(x => fsText(x[1]));
      const lag = fsText(rad.slice(0, a.index).replace(/<span[^>]*>[^<]*<\/span>/g, ' ')).split(' - ');
      if (lag.length !== 2) continue;
      const st = fsText(a[3]).match(/^(\d+)\s*-\s*(\d+)/), ord = span.find(x => /^[A-Za-z]/.test(x));
      const status = a[2] === 'fin' ? (ord || 'Finished') : a[2] === 'live' ? fsStatus(span.find(x => !/^\d\d:\d\d$/.test(x)) || '') : (ord || '');
      ut.push({id: a[1], liga, home: lag[0].trim(), away: lag[1].trim(), status, hm: st ? st[1] : '', am: st ? st[2] : ''});
    }
  }
  return ut;
}
function fsStatistik(html) {
  const ut = [], sett = new Set();
  for (const b of html.split('data-testid="wcl-statistics"').slice(1)) {
    const d = b.slice(b.indexOf('>') + 1).split('data-testid="wcl-chart"')[0].replace(/<[^>]*$/, '').split(/<[^>]+>/).map(x => x.trim()).filter(Boolean);
    const i = d.findIndex(x => /^[A-Za-z]/.test(x));
    if (i < 1 || i >= d.length - 1 || sett.has(d[i])) continue;
    sett.add(d[i]);
    const h = d.slice(0, i).join(' '), a = d.slice(i + 1).join(' ');
    if (d[i] === 'Passes') {
      const q = [h, a].map(x => x.match(/\((\d+)\/(\d+)\)/));
      if (q[0] && q[1]) ut.push(['Passes Total', q[0][2], q[1][2]], ['Passes Accurate', q[0][1], q[1][1]]);
    } else if (FSSTAT[d[i]] && /^\d/.test(h) && /^\d/.test(a)) ut.push([FSSTAT[d[i]], h, a]);
  }
  return ut;
}
// vilket lag en förkortning gäller ("MCI" -> Manchester City); null när det inte går att avgöra säkert
function fsPoang(kod, lag) {
  const k = kod.toLowerCase(), n = lag.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z]/g, '');
  let j = 0; for (const c of n) if (c === k[j]) j++;
  return (n[0] === k[0] ? 2 : 0) + (j === k.length ? 3 : 0) + (n.startsWith(k) ? 1 : 0);
}
function fsSidor(koder, home, away) {
  if (!koder.length) return {};
  if (koder.length > 2) return null;
  const p = koder.map(k => [fsPoang(k, home), fsPoang(k, away)]);
  const rakt = p[0][0] + (p[1] ? p[1][1] : 0), vant = p[0][1] + (p[1] ? p[1][0] : 0);
  if (rakt === vant) return null;
  const ut = {[koder[0]]: rakt > vant ? 'h' : 'a'};
  if (koder[1]) ut[koder[1]] = rakt > vant ? 'a' : 'h';
  return ut;
}
const fsNamn = n => t(n).replace(/^(.+?) ((?:[^\s.]{1,3}\.[ -]?)+)$/, (x, efter, ini) => ini.trim() + ' ' + efter);   // "Manning R." -> "R. Manning"
function fsHandelser(html, home, away, hm, am) {
  const rader = [];
  for (const b of html.split('<h4>').slice(1)) {
    const del = fsText(b.slice(0, b.indexOf('</h4>')));
    const halv = /^1st/i.test(del) ? '1st Half' : /^2nd/i.test(del) ? '2nd Half' : /^extra/i.test(del) ? 'Extra Time' : /^pen/i.test(del) ? 'Penalties' : '';
    if (!halv) continue;
    for (const m of b.matchAll(/<p class="i-field time[^"]*">([^<]*)<\/p>\s*<p class="i-field icon ([\w-]+)">[^<]*<\/p>([\s\S]*?)<\/div>/g)) {
      const txt = fsText(m[3]), kod = txt.match(/\[(\w+)\]$/);
      if (kod) rader.push({t: fsText(m[1]).replace(/'/g, ''), ikon: m[2], kod: kod[1], h: halv, x: txt.slice(0, kod.index).trim()});
    }
  }
  const sida = fsSidor([...new Set(rader.map(r => r.kod))], home, away);
  if (!sida) return null;
  const mal = [], kort = [], byten = [], st = {h: 0, a: 0};
  for (const r of rader) {
    const s = sida[r.kod], par = [...r.x.matchAll(/\(([^)]*)\)/g)].map(m => m[1].trim()).filter(Boolean), n = fsNamn(r.x.split('(')[0]);
    if (r.ikon === 'ball' && r.h !== 'Penalties') {   // självmål står på laget som får målet
      st[s]++;
      const og = par.some(p => /own goal/i.test(p)), pen = par.some(p => /^penalty$/i.test(p));
      const assist = par.find(p => !/own goal|penalty/i.test(p));
      mal.push({t: r.t, s, n: n + (og ? ' (o.g.)' : pen ? ' (PG)' : ''), a: assist ? fsNamn(assist) : '', sc: st.h + ' - ' + st.a, i: '', h: r.h});
    } else if (/card$/.test(r.ikon)) kort.push({t: r.t, s, n, k: r.ikon === 'y-card' ? 'y' : r.ikon === 'yr-card' ? 'yr' : 'r', h: r.h});
    else if (r.ikon === 'substitution') byten.push({t: r.t, s, ut: par[0] ? fsNamn(par[0]) : '', inn: n});
  }
  // målen måste stämma med ställningen, annars är lagen förväxlade eller listan ofullständig
  if (String(hm) !== '' && (st.h !== Number(hm) || st.a !== Number(am))) return null;
  return {mal, kort, byten};
}
function fsMatch(id, stat, summa) {
  const i = summa.indexOf('id="main"'), b = i < 0 ? '' : summa.slice(i), lag = fsText((b.match(/<h3>([\s\S]*?)<\/h3>/) || [])[1]).split(' - ');
  if (lag.length !== 2) return null;
  const d = [...b.matchAll(/<div class="detail">([\s\S]*?)<\/div>/g)].map(m => fsText(m[1]));
  const st = (d[0] || '').match(/^(\d+)\s*-\s*(\d+)/), hv = (d[0] || '').match(/\((\d+)-(\d+)/);
  const dt = d.map(x => x.match(/^(\d\d)\.(\d\d)\.(\d{4}) (\d\d:\d\d)/)).find(Boolean);
  const hm = st ? st[1] : '', am = st ? st[2] : '', h = fsHandelser(b, lag[0], lag[1], hm, am);
  const status = st ? fsStatus(d[1]) : '';
  return Object.assign({id, home: lag[0], away: lag[1], status, hm, am, hth: hv ? hv[1] : '', hta: hv ? hv[2] : '',
    datum: dt ? `${dt[3]}-${dt[2]}-${dt[1]}` : '', stat: fsStatistik(stat)}, h || {});
}
async function fsHamta(vag) {
  if (Date.now() < fsVila) throw new Error('vilar');
  const r = await fetch(FS + vag, {headers: {'User-Agent': 'betsystem-privat-analys/1.0 (privat, icke-kommersiell)'}});
  if (!r.ok) { fsVila = Date.now() + 6e5; throw new Error('nej ' + r.status); }
  return r.text();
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
      m = vag.match(/^\/dfo\/([a-z-]{4,40})$/);
      if (m) {
        if (!DFO_LAG.has(m[1])) return new Response('{"fel":"okänt lag"}', {status: 404, headers: h});
        const v = await sparad('d' + m[1], 600, async () => {
          const r = await fetch(DFO + m[1] + '/line-combinations',
            {headers: {'User-Agent': 'betsystem-privat-analys/1.0 (privat, icke-kommersiell; foljer robots.txt)'}});
          if (!r.ok) return null;
          const k = dfoKedjor(await r.text());
          return k ? JSON.stringify(k) : null;
        });
        if (!v) { minne.delete('d' + m[1]); return new Response('{"fel":"DailyFaceoff svarade inte"}', {status: 502, headers: h}); }
        return new Response(v, {headers: h});
      }
      if (vag === '/fs/lista') {
        const v = await sparad('fsl', 15, async () => { const l = fsLista(await fsHamta('')); return l && JSON.stringify(l); });
        if (!v) { minne.delete('fsl'); return new Response('{"fel":"Flashscore gick inte att läsa"}', {status: 502, headers: h}); }
        return new Response(v, {headers: h});
      }
      m = vag.match(/^\/fs\/match\/([A-Za-z0-9]{8})$/);
      if (m) {
        const v = await sparad('fsm' + m[1], 15, async () => {
          const [stat, summa] = await Promise.all([fsHamta(`match/${m[1]}/?t=stats`), fsHamta(`match/${m[1]}/`)]);
          const d = fsMatch(m[1], stat, summa);
          return d && JSON.stringify(d);
        });
        if (!v) { minne.delete('fsm' + m[1]); return new Response('{"fel":"matchen gick inte att läsa"}', {status: 502, headers: h}); }
        return new Response(v, {headers: h});
      }
      m = vag.match(/^\/fotboll\/elvor\/(\d{3})$/);
      if (m) {
        if (!LIGOR.has(m[1])) return new Response('{"fel":"okänd liga"}', {status: 404, headers: h});
        if (!env.APIFOOTBALL_KEY) return new Response('[]', {headers: h});
        const v = await sparad('e' + m[1], 300, async () => {
          const nu = new Date(), imorgon = new Date(nu.getTime() + 864e5);
          const url = `${FOTBOLL}?action=get_events&league_id=${m[1]}&from=${berlin(nu)}&to=${berlin(imorgon)}&APIkey=${encodeURIComponent(env.APIFOOTBALL_KEY)}`;
          const r = await fetch(url);
          let d = [];
          try { d = await r.json(); } catch (e) { d = []; }
          if (!Array.isArray(d)) return null;
          return JSON.stringify(d.map(e => Object.assign(fotbollDetalj(e), {liga: t(e.league_id)})));
        });
        if (!v) { minne.delete('e' + m[1]); return new Response('[]', {status: 502, headers: h}); }
        return new Response(v, {headers: h});
      }
      m = vag.match(/^\/fotboll(?:\/(\d{1,12}))?$/);
      if (m) {
        if (!env.APIFOOTBALL_KEY) return new Response(m[1] ? '{"fel":"inte påslagen"}' : '[]', {status: m[1] ? 404 : 200, headers: h});
        const v = await sparad('f', 30, async () => {
          const nu = new Date(), igar = new Date(nu.getTime() - 864e5);
          const url = `${FOTBOLL}?action=get_events&match_live=1&from=${dag(igar)}&to=${dag(nu)}&APIkey=${encodeURIComponent(env.APIFOOTBALL_KEY)}`;
          const r = await fetch(url);
          let d = [];
          try { d = await r.json(); } catch (e) { d = []; }
          if (!Array.isArray(d)) d = [];
          // bara de fält sidan behöver; nyckeln finns aldrig i svaret
          return {lista: JSON.stringify(fotbollNorm(d)), detalj: new Map(d.map(e => [t(e.match_id), JSON.stringify(fotbollDetalj(e))]))};
        });
        if (!m[1]) return new Response(v.lista, {headers: h});
        const d = v.detalj.get(m[1]);
        return d ? new Response(d, {headers: h}) : new Response('{"fel":"matchen pågår inte"}', {status: 404, headers: h});
      }
      return new Response('{"fel":"okänd väg"}', {status: 404, headers: h});
    } catch (e) {
      return new Response('{"fel":"källan svarade inte"}', {status: 502, headers: h});
    }
  },
};
