"""Stil och skript för fliken Lag (2026-12-10; bara visning). Data: `lagsidor.nhl_data` och `lagsidor.fotboll_data`,
inbäddade som `<script type='application/json' id='lagdata'>`. Skriptet körs inne i sidans skriptblock (KASSA_JS)
och använder därifrån `nhlJson`, `NHLF`, `sport` och `ritaNedr`."""

LAG_CSS = r"""
/* Fliken Lag (2026-12-10) */
.lagvy{max-width:none}.lagvy .lgsmal{max-width:880px}
.lgseg{display:flex;gap:4px;padding:3px;margin:4px 0 18px;border-radius:10px;background:rgba(255,255,255,.04);border:1px solid var(--border);max-width:360px}
.lgseg button{flex:1 1 0;min-height:34px;border:0;border-radius:7px;background:transparent;color:var(--text-secondary);font:600 .88rem 'Inter',sans-serif;cursor:pointer}
.lgseg button:hover{color:var(--text-primary)}.lgseg button.vald{background:rgba(255,255,255,.09);color:var(--text-primary)}
.lgkonf h2{margin:6px 0 10px;font:700 1rem 'Inter',sans-serif;color:var(--text-secondary)}
.lgkonf+.lgkonf{margin-top:22px}
.lggrid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.lgkort{background:var(--surface-1);border:1px solid var(--border);border-radius:14px;padding:10px 6px 6px;min-width:0}
.lgkort h3{margin:2px 10px 6px;font:700 .92rem 'Inter',sans-serif;color:var(--text-primary)}
.lgwc{grid-column:1/-1}
.ltr{display:grid;grid-template-columns:26px minmax(0,1fr) repeat(3,38px) 42px 40px;align-items:center;gap:0;width:100%;
 min-height:42px;padding:0 8px;border:0;border-radius:9px;background:transparent;color:var(--text-primary);font:inherit;
 font-size:.9rem;text-align:right;cursor:pointer;position:relative}
.ltr:hover{background:rgba(255,255,255,.045)}
.ltr>span:first-child{text-align:left;color:var(--text-secondary);font-size:.8rem}
.ltr .ll{display:flex;align-items:center;gap:9px;min-width:0;text-align:left}
.ltr .ll .lm{--s:26px;flex:none;margin:0}
.ltr .ll b{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ltr .lpo{font-weight:700}.ltr .ld{color:var(--text-secondary)}
.lth{min-height:26px;cursor:default;font-size:.72rem;color:var(--text-secondary);font-weight:600}
.lth:hover{background:transparent}
.ltr.grans:after{content:'';position:absolute;left:8px;right:8px;bottom:-1px;border-bottom:1px dashed rgba(255,255,255,.22)}
.lspel{flex:none;width:7px;height:7px;border-radius:50%;background:var(--good)}
.lgkort.fb .ltr{grid-template-columns:26px minmax(0,1fr) repeat(3,38px) 42px 40px 92px}
.lfo{display:flex;justify-content:flex-end;gap:3px}
.lfo i,.lgformr i{display:block;width:12px;height:12px;border-radius:3px;background:#4b5563}
.lfo i.V,.lgformr i.V{background:var(--good)}.lfo i.F,.lgformr i.F{background:var(--neg)}.lfo i.O,.lgformr i.O,.lgformr i.FL{background:#8a94a3}
.lgnot{margin:12px 4px 0;font-size:.78rem;color:var(--text-secondary)}
.lgtom{margin:6px 0;color:var(--text-secondary);font-size:.88rem}
.lgtill{display:inline-flex;align-items:center;gap:6px;min-height:38px;margin:0 0 10px -6px;padding:0 10px;border:0;border-radius:9px;
 background:transparent;color:var(--text-secondary);font:600 .9rem 'Inter',sans-serif;cursor:pointer}
.lgtill:hover{color:var(--text-primary);background:rgba(255,255,255,.05)}
.lgtill svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.lghero{position:relative;display:flex;align-items:center;gap:18px;padding:22px 20px;border-radius:18px;overflow:hidden;
 background:var(--surface-1);border:1px solid var(--border)}
.lghero:before{content:'';position:absolute;inset:0;background:radial-gradient(120% 140% at 0% 0%,color-mix(in srgb,var(--lf,#2a3445) 22%,transparent) 0%,transparent 60%);pointer-events:none}
.lghero>*{position:relative}
.lghero .lm{--s:76px;margin:0;flex:none}
.lghero h2{margin:0;font:800 1.55rem/1.15 'Inter Tight','Inter',sans-serif;letter-spacing:-.01em}
.lghero p{margin:5px 0 0;color:var(--text-secondary);font-size:.9rem}
.lgsiffror{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:12px 0 4px}
.lgsf{background:var(--surface-1);border:1px solid var(--border);border-radius:14px;padding:12px 14px;min-width:0}
.lgsf b{display:block;font:800 1.35rem/1.15 'Inter Tight','Inter',sans-serif}
.lgsf span{display:block;font-size:.78rem;color:var(--text-secondary);margin-top:2px}
.lgsf small{display:block;font-size:.78rem;color:var(--text-secondary);margin-top:4px}
.lgsf .lgformr{display:flex;gap:3px;margin-top:8px}.lgsf .lgformr.stor{margin:2px 0 6px;gap:4px}.lgformr.stor i{width:20px;height:20px;border-radius:5px}
.lgformr{display:flex;gap:3px;margin-top:6px}
.lgnw{white-space:nowrap}.lgsf .lgnw{display:inline}
.lgrad{margin:8px 2px 0;font-size:.84rem;color:var(--text-secondary)}
.lgdel{margin-top:22px}
.lgdel>h3{margin:0 0 8px;font:700 .95rem 'Inter',sans-serif}
.lgdel>h3 small{font-weight:500;color:var(--text-secondary);margin-left:8px}
.lglista{background:var(--surface-1);border:1px solid var(--border);border-radius:14px;padding:4px 12px}
.lgnm{display:flex;align-items:center;gap:14px;background:var(--surface-1);border:1px solid var(--border);border-radius:14px;padding:14px 16px}
.lgnm .lm{--s:44px;margin:0;flex:none}
.lgnm b{display:block;font-size:1rem}.lgnm small{display:block;color:var(--text-secondary);font-size:.84rem;margin-top:2px}
.lgnm .lglive{color:var(--neg);font-weight:700}
.lgm{display:grid;grid-template-columns:64px minmax(0,1fr) auto 34px;align-items:center;gap:10px;min-height:44px;border-bottom:1px solid var(--grid)}
.lgm:last-child{border-bottom:0}
.lgm .lgd{font-size:.8rem;color:var(--text-secondary)}
.lgmot{display:flex;align-items:center;gap:8px;min-width:0}.lgmot .lm{--s:24px;margin:0;flex:none}
.lgmot b{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.lgmot em{font-style:normal;color:var(--text-secondary);font-size:.8rem}
.lgres{font-weight:700;white-space:nowrap;text-align:right}.lgres small{font-weight:500;color:var(--text-secondary)}
.lgr{display:grid;place-items:center;height:24px;border-radius:6px;font:700 .74rem 'Inter',sans-serif;background:#3a414b;color:#e7ecf2}
.lgr.V{background:var(--good);color:#04140a}.lgr.F{background:var(--neg);color:#1a0505}
.lgmx{grid-column:2/-1;margin:-8px 0 8px;font-size:.76rem;color:var(--text-secondary)}
.lgspel{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:12px;min-height:52px;border-bottom:1px solid var(--grid)}
.lgspel:last-child{border-bottom:0}
.lgst{font:700 .72rem 'Inter',sans-serif;padding:4px 8px;border-radius:6px;background:#3a414b;color:#e7ecf2;white-space:nowrap}
.lgst.vann{background:var(--good);color:#04140a}.lgst.forlorade{background:var(--neg);color:#1a0505}
.lgsr{min-width:0}.lgsr b{display:block;font-weight:600;font-size:.9rem}.lgsr small{display:block;color:var(--text-secondary);font-size:.78rem}
.lgodds{font-weight:700}
.lgsph,.lgsp{display:grid;grid-template-columns:minmax(0,1fr) repeat(4,46px);align-items:center;gap:4px;text-align:right}
.lgsph{font-size:.72rem;color:var(--text-secondary);font-weight:600;padding:6px 0 2px}
.lgsp{min-height:56px;border-bottom:1px solid var(--grid)}.lgsp:last-child{border-bottom:0}
.lgsp .lgpn{display:flex;align-items:center;gap:10px;min-width:0;text-align:left}
.lgsp .lgpn b{display:block;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.lgsp .lgpn small{display:block;color:var(--text-secondary);font-size:.76rem}
.lgfoto{flex:none;width:42px;height:42px;border-radius:50%;object-fit:cover;object-position:50% 12%;background:#232a33}
.lgfoto.tom{display:grid;place-items:center;font:700 .8rem 'Inter',sans-serif;color:var(--text-secondary)}
.lgsp .lgp{font-weight:800}
.lgsn{display:grid;grid-template-columns:70px 1fr 70px;align-items:center;padding:10px 0 4px;font-size:.88rem}
.lgsn b{font:800 1.05rem 'Inter Tight','Inter',sans-serif}.lgsn b:last-child{text-align:right}.lgsn span{text-align:center;color:var(--text-secondary)}
.lgsnb{display:grid;grid-template-columns:1fr 1fr;gap:4px;padding-bottom:8px;border-bottom:1px solid var(--grid)}
.lgsnb:last-child{border-bottom:0}
.lgsnb div{height:6px;border-radius:999px;background:rgba(255,255,255,.06);overflow:hidden;display:flex}
.lgsnb div:first-child{justify-content:flex-end}
.lgsnb i{display:block;height:100%;border-radius:999px;background:#e8eef4}.lgsnb div:last-child i{background:#6b7480}
.lgsnh{display:grid;grid-template-columns:1fr 1fr;font-size:.74rem;color:var(--text-secondary);padding-top:6px}.lgsnh span:last-child{text-align:right}
.lgligor{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.lgliga{display:flex;flex-direction:column;align-items:flex-start;gap:4px;padding:18px;min-height:170px;border-radius:16px;border:1px solid var(--border);
 background:var(--surface-1);color:var(--text-primary);font:inherit;text-align:left;cursor:pointer;transition:border-color .2s,background .2s}
.lgliga:hover{border-color:rgba(255,255,255,.22);background:color-mix(in srgb,var(--surface-1) 92%,#fff)}
.lgliga>b{font:700 1.05rem 'Inter',sans-serif;margin-top:10px}.lgliga>small{color:var(--text-secondary);font-size:.8rem}
.lglogga{display:grid;place-items:center;width:58px;height:58px;border-radius:14px;background:#f2f4f7;overflow:hidden;flex:none}
.lglogga img{width:78%;height:78%;object-fit:contain}
.lglogga.tom{background:#26303b;color:#e7ecf2;font:800 1rem 'Inter Tight','Inter',sans-serif}
.lgledare{display:flex;align-items:center;gap:7px;margin-top:auto;padding-top:10px;font-size:.82rem;color:var(--text-secondary);min-width:0}
.lgledare .lm{--s:20px;margin:0;flex:none}.lgledare em{font-style:normal;color:var(--text-primary);font-weight:600}
.lghero.liga .lglogga{width:72px;height:72px;border-radius:16px}
.lgstor .lm{--s:76px;margin:0}
.lagvy .lgin{animation:lgin .24s cubic-bezier(.2,.7,.2,1)}
@keyframes lgin{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.lagvy .lgin{animation:none}}
@media (max-width:640px){
 .lggrid{grid-template-columns:1fr;gap:10px}
 .lgkort{border-radius:12px;padding:8px 2px 4px}
 .ltr,.lgkort.fb .ltr{grid-template-columns:22px minmax(0,1fr) 28px 30px 30px 34px 32px;padding:0 6px;font-size:.86rem;min-height:40px}
 .ltr .ll{gap:7px}.ltr .ll .lm{--s:22px}
 .lfo{display:none}
 .lgligor{grid-template-columns:1fr 1fr;gap:10px}
 .lgliga{min-height:150px;padding:14px}
 .lglogga{width:48px;height:48px;border-radius:12px}
 .lghero{padding:16px 14px;gap:14px;border-radius:14px}.lghero .lm,.lgstor .lm{--s:58px}
 .lghero h2{font-size:1.25rem}.lghero p{font-size:.82rem}
 .lgsiffror{grid-template-columns:1fr 1fr;gap:8px}
 .lgsf{padding:10px 12px;border-radius:12px}.lgsf b{font-size:1.2rem}
 .lgm{grid-template-columns:54px minmax(0,1fr) auto 30px;gap:8px}
 .lgsph,.lgsp{grid-template-columns:minmax(0,1fr) repeat(4,36px)}
 .lgfoto{width:36px;height:36px}
}
"""

LAG_JS = r"""
// Fliken Lag (2026-12-10): NHL-tabellen per division och wildcard, fotbollens ligor och lagsidor
const LAGD=(()=>{try{return JSON.parse(document.getElementById('lagdata').textContent);}catch(e){return {nhl:{lag:[],spel:{}},fotboll:{ligor:[]}};}})();
const LS=(()=>{const g={nvy:'div',nlag:null,fliga:null,flag:null};try{return Object.assign(g,JSON.parse(sessionStorage.getItem('betsystem-lag')||'{}'));}catch(e){return g;}})();
function lsSpara(){try{sessionStorage.setItem('betsystem-lag',JSON.stringify(LS));}catch(e){}}
const lgE=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const LGPIL="<svg viewBox='0 0 24 24' aria-hidden='true'><path d='M15 5l-7 7 7 7'/></svg>";
const lgPm=v=>v>0?'+'+v:v<0?'−'+Math.abs(v):'0';
const lgD=v=>v==null?'–':Number(v).toLocaleString('sv-SE',{minimumFractionDigits:1,maximumFractionDigits:1});
const lgOrd=n=>n+((n%10===1||n%10===2)&&n%100!==11&&n%100!==12?':a':':e');
function lgDag(iso,klock){if(!iso)return '';const d=new Date(String(iso).length<=10?iso+'T12:00:00Z':iso);if(isNaN(d))return '';
 const o={timeZone:'Europe/Stockholm',day:'numeric',month:'short'};if(klock){o.weekday='short';o.hour='2-digit';o.minute='2-digit';}
 return d.toLocaleString('sv-SE',o).replace(/\./g,'');}
function lgNhl(ab){return `<span class='lm logga nhl' style='--lf:${NHLF[ab]||'#2a3445'}' data-k='${lgE(ab)}' aria-hidden='true'><img src='https://assets.nhle.com/logos/nhl/svg/${lgE(ab)}_dark.svg' alt='' loading='lazy' decoding='async' referrerpolicy='no-referrer' onerror='this.remove()'></span>`;}
function lgNhlDag(){return new Date(Date.now()-10*36e5).toISOString().slice(0,10);}
function lgSasong(){const d=LAGD.nhl.datum||lgNhlDag(),a=+d.slice(0,4),m=+d.slice(5,7);return m>=7?`${a}${a+1}`:`${a-1}${a}`;}
function lgSvit(s){const m=/^(W|L|OT)(\d+)$/.exec(s||'');if(!m)return '';const n=+m[2];
 if(m[1]==='W')return n>1?`${n} raka vinster`:'Vann senast';if(m[1]==='L')return n>1?`${n} raka förluster`:'Förlorade senast';
 return n>1?`${n} raka förluster efter förlängning`:'Förlust efter förlängning senast';}
function lgSf(b,etikett,under,extra){return `<div class='lgsf'><b>${b}</b><span>${etikett}</span>${under?`<small>${under}</small>`:''}${extra||''}</div>`;}
function lgForm(s,klass){return `<span class='${klass||'lfo'}'>${String(s||'').split('').map(r=>`<i class='${r}' title='${{V:'Vinst',O:'Oavgjort',F:'Förlust'}[r]||''}'></i>`).join('')}</span>`;}
function lgSpelHtml(rader){if(!rader||!rader.length)return '';
 return `<section class='lgdel'><h3>Våra spel i lagets matcher</h3><div class='lglista'>`+rader.map(r=>`<div class='lgspel'><span class='lgst ${lgE(r.status)}'>${{vann:'Vann',forlorade:'Förlorade',ogiltigt:'Ogiltigt'}[r.status]||'Öppen'}</span><span class='lgsr'><b>${lgE(r.rubrik)}</b><small>${lgE(String(r.match).replace(' - ','–'))} · ${lgDag(r.start)}${r.kombo?' · i kombo':''}</small></span><span class='lgodds'>${Number(r.odds).toFixed(2)}</span></div>`).join('')+`</div></section>`;}
function lgOppen(rader){return (rader||[]).some(r=>r.status==='oppen');}
function lgHuvud(fb){return `<div class='ltr lth' aria-hidden='true'><span>#</span><span></span><span title='Matcher'>M</span><span title='Gjorda mål'>GM</span><span title='Insläppta mål'>IM</span><span>+/−</span><span title='Poäng'>P</span>${fb?"<span class='lfo'>Form</span>":''}</div>`;}
// ---- hockey
const NHLDIV={Eastern:['Atlantic','Metropolitan'],Western:['Central','Pacific']};
function lgNhlRad(t,pos,klass){return `<button type='button' class='ltr${klass?' '+klass:''}' data-nab='${lgE(t.ab)}'><span>${pos}</span><span class='ll'>${lgNhl(t.ab)}<b>${lgE(t.kort||t.namn)}</b>${lgOppen(LAGD.nhl.spel[t.ab])?"<i class='lspel' title='Vi har ett öppet spel i lagets match'></i>":''}</span><span>${t.m}</span><span>${t.gm}</span><span>${t.im}</span><span class='ld'>${lgPm(t.gm-t.im)}</span><span class='lpo'>${t.p}</span></button>`;}
function lgNhlTabell(){const D=LAGD.nhl.lag||[];if(!D.length)return "<p class='lgtom'>Tabellen har inte hämtats än.</p>";
 let h=`<div class='lgseg'>`+[['div','Division'],['wc','Wildcard'],['liga','Liga']].map(([k,t])=>`<button type='button' data-nvy='${k}' class='${LS.nvy===k?'vald':''}'>${t}</button>`).join('')+`</div>`;
 const kort=(rub,rader,grans,klass)=>`<section class='lgkort${klass?' '+klass:''}'><h3>${rub}</h3>${lgHuvud()}${rader.map((t,i)=>lgNhlRad(t,i+1,i===grans?'grans':'')).join('')}</section>`;
 if(LS.nvy==='liga')h+=kort('NHL',D.slice().sort((a,b)=>a.ligapos-b.ligapos),-1);
 else for(const [konf,divs] of Object.entries(NHLDIV)){h+=`<div class='lgkonf'><h2>${konf}</h2><div class='lggrid'>`;
  for(const dv of divs)h+=kort(dv,D.filter(t=>t.div===dv&&(LS.nvy==='div'||t.divpos<=3)).sort((a,b)=>a.divpos-b.divpos),LS.nvy==='div'?2:-1);
  if(LS.nvy==='wc')h+=kort('Wildcard',D.filter(t=>t.konf===konf&&t.wc>0).sort((a,b)=>a.wc-b.wc),1,'lgwc');
  h+=`</div></div>`;}
 const tid=LAGD.nhl.tid?new Date(LAGD.nhl.tid).toLocaleString('sv-SE',{timeZone:'Europe/Stockholm',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).replace(/\./g,''):'';
 return h+(tid?`<p class='lgnot'>Uppdaterad ${tid}</p>`:'');}
function lgNhlNamn(ab,reserv){const t=(LAGD.nhl.lag||[]).find(x=>x.ab===ab);return t?t.namn:reserv||ab;}
function lgNhlSida(ab){const t=(LAGD.nhl.lag||[]).find(x=>x.ab===ab);if(!t){LS.nlag=null;lsSpara();return lgNhlTabell();}
 const l10=t.l10||[0,0,0],form=`<span class='lgformr' data-lgform></span>`;
 lgNhlHamta(ab).then(c=>{if(LS.nlag===ab)lgNhlFyll(ab,c);});
 return `<button type='button' class='lgtill' data-tillbaka='nhl'>${LGPIL}Tabell</button>`+
  `<div class='lghero' style='--lf:${NHLF[ab]||'#2a3445'}'>${lgNhl(ab)}<div><h2>${lgE(t.namn)}</h2><p>${lgOrd(t.divpos)} i ${lgE(t.div)} · ${lgOrd(t.konfpos)} i ${lgE(t.konf)} · ${lgOrd(t.ligapos)} i NHL</p></div></div>`+
  `<div class='lgsiffror'>${lgSf(t.p,'poäng',t.m+' matcher')}${lgSf(`${t.v}–${t.f}–${t.ofl}`,'V–F–FL',`<span class='lgnw'>Hemma ${t.hem.join('–')}</span> · <span class='lgnw'>Borta ${t.borta.join('–')}</span>`)}${lgSf(`${t.gm}–${t.im}`,'mål',lgPm(t.gm-t.im)+' i målskillnad')}${lgSf(l10.join('–'),'senaste 10',lgSvit(t.svit),form)}</div>`+
  `<section class='lgdel' id='lgnasta'><h3>Nästa match</h3><p class='lgtom'>Hämtar …</p></section>`+
  lgSpelHtml(LAGD.nhl.spel[ab])+
  `<section class='lgdel' id='lgsen'><h3>Senaste 10</h3><p class='lgtom'>Hämtar …</p></section>`+
  `<section class='lgdel' id='lgsp'><h3>Bästa spelarna</h3><p class='lgtom'>Hämtar …</p></section>`;}
const LGC={};
async function lgNhlHamta(ab){const c=LGC[ab];if(c&&Date.now()-c.t<10*6e4)return c;const s=LAGD.nhl.sasong||lgSasong();
 const [sch,st]=await Promise.allSettled([nhlJson(`/club-schedule-season/${ab}/${s}`),nhlJson(`/club-stats/${ab}/${s}/2`)]);
 const ut={t:Date.now(),sch:sch.status==='fulfilled'?sch.value:null,st:st.status==='fulfilled'?st.value:null};if(ut.sch||ut.st)LGC[ab]=ut;return ut;}
function lgNhlUtfall(ab,x){const h=x.homeTeam.abbrev===ab,eg=h?x.homeTeam:x.awayTeam,mo=h?x.awayTeam:x.homeTeam,ex=(x.gameOutcome||{}).lastPeriodType;
 return {h,eg,mo,ex,r:eg.score>mo.score?'V':(ex==='OT'||ex==='SO')?'FL':'F'};}
function lgNhlFyll(ab,c){const g=((c.sch&&c.sch.games)||[]).filter(x=>x.gameType===2);
 const klar=g.filter(x=>x.gameState==='OFF'||x.gameState==='FINAL'),kom=g.filter(x=>!(x.gameState==='OFF'||x.gameState==='FINAL'));
 const n=document.getElementById('lgnasta'),s=document.getElementById('lgsen'),sp=document.getElementById('lgsp');
 const fel="<p class='lgtom'>NHL svarade inte just nu.</p>";
 if(n){const x=kom[0];let inre=fel;if(c.sch&&!x)inre="<p class='lgtom'>Ingen match inlagd.</p>";
  if(x){const h=x.homeTeam.abbrev===ab,mo=h?x.awayTeam:x.homeTeam,live=x.gameState==='LIVE'||x.gameState==='CRIT';
   inre=`<div class='lgnm'>${lgNhl(mo.abbrev)}<div><b>${h?'Hemma':'Borta'} mot ${lgE(lgNhlNamn(mo.abbrev,(mo.placeName||{}).default))}</b><small>${live?`<span class='lglive'>Pågår ${(h?x.homeTeam:x.awayTeam).score??0}–${mo.score??0}</span>`:`${lgDag(x.startTimeUTC,true)} · <span class='nedr' data-start='${lgE(x.startTimeUTC)}'></span>`}</small></div></div>`;}
  n.innerHTML=`<h3>Nästa match</h3>${inre}`;}
 const sen=klar.slice(-10);
 const f=document.querySelector('[data-lgform]');if(f)f.innerHTML=sen.map(x=>{const u=lgNhlUtfall(ab,x);return `<i class='${u.r}' title='${u.r}'></i>`;}).join('');
 if(s)s.innerHTML=`<h3>Senaste 10</h3>`+(sen.length?`<div class='lglista'>`+sen.slice().reverse().map(x=>{const u=lgNhlUtfall(ab,x);
   return `<div class='lgm'><span class='lgd'>${lgDag(x.startTimeUTC)}</span><span class='lgmot'><em>${u.h?'mot':'@'}</em>${lgNhl(u.mo.abbrev)}<b>${lgE(lgNhlNamn(u.mo.abbrev))}</b></span><span class='lgres'>${u.eg.score}–${u.mo.score}${u.ex&&u.ex!=='REG'?` <small>${u.ex==='OT'?'förl.':'str.'}</small>`:''}</span><span class='lgr ${u.r}'>${u.r}</span></div>`;}).join('')+`</div>`:(c.sch?"<p class='lgtom'>Inga spelade matcher än.</p>":fel));
 if(sp){const sk=((c.st&&c.st.skaters)||[]).slice().sort((a,b)=>b.points-a.points||b.goals-a.goals).slice(0,5);
  const gk=((c.st&&c.st.goalies)||[]).filter(x=>x.gamesStarted>0).sort((a,b)=>b.gamesStarted-a.gamesStarted).slice(0,2);
  const foto=u=>/^https:\/\/assets\.nhle\.com\//.test(u||'')?`<img class='lgfoto' src='${lgE(u)}' alt='' loading='lazy' referrerpolicy='no-referrer' onerror='this.style.visibility="hidden"'>`:`<span class='lgfoto'></span>`;
  const namn=p=>lgE(((p.firstName||{}).default||'')+' '+((p.lastName||{}).default||''));
  const POS={C:'Center',L:'Vänsterforward',R:'Högerforward',D:'Back'};
  sp.innerHTML=`<h3>Bästa spelarna</h3>`+(sk.length?`<div class='lglista'><div class='lgsph'><span></span><span>M</span><span>Mål</span><span>Ass</span><span>P</span></div>`+
   sk.map(p=>`<div class='lgsp'><span class='lgpn'>${foto(p.headshot)}<span><b>${namn(p)}</b><small>${POS[p.positionCode]||''}</small></span></span><span>${p.gamesPlayed}</span><span>${p.goals}</span><span>${p.assists}</span><span class='lgp'>${p.points}</span></div>`).join('')+`</div>`:(c.st?"<p class='lgtom'>Ingen statistik än.</p>":fel))+
   (gk.length?`<div class='lglista' style='margin-top:10px'><div class='lgsph'><span>Målvakter</span><span>Start</span><span>V</span><span>Rädd.</span><span>GAA</span></div>`+
   gk.map(p=>`<div class='lgsp'><span class='lgpn'>${foto(p.headshot)}<span><b>${namn(p)}</b><small>Målvakt</small></span></span><span>${p.gamesStarted}</span><span>${p.wins}</span><span class='lgp'>${(100*(p.savePercentage||0)).toLocaleString('sv-SE',{minimumFractionDigits:1,maximumFractionDigits:1})}</span><span>${Number(p.goalsAgainstAverage||0).toLocaleString('sv-SE',{minimumFractionDigits:2,maximumFractionDigits:2})}</span></div>`).join('')+`</div>`:'');}
 if(typeof ritaNedr==='function')ritaNedr();}
let lgSt=0;
async function lgFarsk(){if(Date.now()-lgSt<10*6e4||location.protocol.indexOf('http')!==0)return;lgSt=Date.now();
 try{const d=await nhlJson('/standings/'+lgNhlDag());const r=(d.standings||[]).map(s=>{const v=x=>(x&&x.default)||'';return {ab:v(s.teamAbbrev),namn:v(s.teamName),kort:v(s.teamCommonName),
   konf:s.conferenceName||'',div:s.divisionName||'',m:s.gamesPlayed||0,v:s.wins||0,f:s.losses||0,ofl:s.otLosses||0,gm:s.goalFor||0,im:s.goalAgainst||0,p:s.points||0,
   divpos:s.divisionSequence||0,konfpos:s.conferenceSequence||0,ligapos:s.leagueSequence||0,wc:s.wildcardSequence||0,svit:(s.streakCode||'')+(s.streakCount||''),
   l10:[s.l10Wins||0,s.l10Losses||0,s.l10OtLosses||0],hem:[s.homeWins||0,s.homeLosses||0,s.homeOtLosses||0],borta:[s.roadWins||0,s.roadLosses||0,s.roadOtLosses||0]};}).filter(t=>t.ab);
  if(r.length>=20){LAGD.nhl.lag=r;LAGD.nhl.tid=d.standingsDateTimeUtc||new Date().toISOString();if(location.hash==='#lag'&&sport()==='hockey'&&!LS.nlag)lgNhlRita(false);}}catch(e){}}
function lgNhlRita(anim){const box=document.getElementById('nhllag');if(!box)return;box.innerHTML=`<div class='${anim?'lgin':''}${LS.nlag?' lgsmal':''}'>${LS.nlag?lgNhlSida(LS.nlag):lgNhlTabell()}</div>`;
 if(typeof ritaNedr==='function')ritaNedr();}
// ---- fotboll
function lgLiga(kod){return (LAGD.fotboll.ligor||[]).find(l=>l.kod===kod);}
const LGKORT={E0:'PL',E1:'EFL',SP1:'LL',I1:'SA',D1:'BL',F1:'L1'};
function lgLigaLogga(l){const ini=lgE(LGKORT[l.kod]||l.namn.slice(0,3));
 return l.logga?`<span class='lglogga'><img src='${lgE(l.logga)}' alt='' loading='lazy' referrerpolicy='no-referrer' onerror='this.parentNode.classList.add("tom");this.parentNode.textContent="${ini}"'></span>`:`<span class='lglogga tom'>${ini}</span>`;}
function lgFbStart(){const L=LAGD.fotboll.ligor||[];if(!L.length)return "<p class='lgtom'>Ingen ligadata än.</p>";
 return `<div class='lgligor'>`+L.map(l=>{const t=l.lag[l.ordning[0]];return `<button type='button' class='lgliga' data-fliga='${lgE(l.kod)}'>${lgLigaLogga(l)}<b>${lgE(l.namn)}</b><small>${lgE(l.land)} · ${l.ordning.length} lag</small><span class='lgledare'>${l.marken[t.namn]||''}<span>${lgE(t.namn)}</span><em>${t.p} p</em></span></button>`;}).join('')+`</div>`;}
function lgFbTabell(l){return `<button type='button' class='lgtill' data-tillbaka='fliga'>${LGPIL}Ligor</button>`+
 `<div class='lghero liga'>${lgLigaLogga(l)}<div><h2>${lgE(l.namn)}</h2><p>${lgE(l.land)} · efter matcher till och med ${lgDag(l.senast)}</p></div></div>`+
 `<section class='lgkort fb' style='margin-top:14px'>${lgHuvud(true)}`+l.ordning.map((k,i)=>{const t=l.lag[k];return `<button type='button' class='ltr' data-flag='${lgE(k)}'><span>${i+1}</span><span class='ll'>${l.marken[t.namn]||''}<b>${lgE(t.namn)}</b>${lgOppen(t.spel)?"<i class='lspel' title='Vi har ett öppet spel i lagets match'></i>":''}</span><span>${t.m}</span><span>${t.gm}</span><span>${t.im}</span><span class='ld'>${lgPm(t.gm-t.im)}</span><span class='lpo'>${t.p}</span>${lgForm(t.form)}</button>`;}).join('')+`</section>`;}
const LGSTAT=[['mal','Mål'],['skott','Skott'],['sot','Skott på mål'],['hornor','Hörnor'],['kort','Kort']];
const LGTYP={Forwards:'Anfallare',Midfielders:'Mittfältare',Defenders:'Försvarare',Goalkeepers:'Målvakt'};
function lgFbLag(l,k){const t=l.lag[k];if(!t){LS.flag=null;lsSpara();return lgFbTabell(l);}
 const m=n=>l.marken[n]||'',sn=t.snitt||{};
 let h=`<button type='button' class='lgtill' data-tillbaka='flag'>${LGPIL}${lgE(l.namn)}</button>`+
  `<div class='lghero' style='--lf:${(/--lf:(#[0-9a-fA-F]{6})/.exec(m(t.namn))||[])[1]||'#2a3445'}'><span class='lgstor'>${m(t.namn)}</span><div><h2>${lgE(t.namn)}</h2><p>${lgOrd(t.pos)} i ${lgE(l.namn)} · ${t.p} poäng</p></div></div>`+
  `<div class='lgsiffror'>${lgSf(t.p,'poäng',t.m+' matcher')}${lgSf(`${t.v}–${t.o}–${t.f}`,'V–O–F',`<span class='lgnw'>Hemma ${t.hem.join('–')}</span> · <span class='lgnw'>Borta ${t.borta.join('–')}</span>`)}${lgSf(`${t.gm}–${t.im}`,'mål',lgPm(t.gm-t.im)+' i målskillnad')}<div class='lgsf'>${lgForm(t.form,'lgformr stor')}<span>form</span><small>senaste ${String(t.form||'').length} matcherna</small></div></div>`;
 if(t.nasta)h+=`<section class='lgdel'><h3>Nästa match</h3><div class='lgnm'>${m(t.nasta.mot)}<div><b>${t.nasta.h?'Hemma':'Borta'} mot ${lgE(t.nasta.mot)}</b><small>${lgDag(t.nasta.start,true)} · <span class='nedr' data-start='${lgE(t.nasta.start)}'></span></small></div></div></section>`;
 h+=lgSpelHtml(t.spel);
 const rader=LGSTAT.filter(([s])=>sn[s]);
 if(rader.length)h+=`<section class='lgdel'><h3>Snitt per match</h3><div class='lglista'><div class='lgsnh'><span>${lgE(t.namn)}</span><span>Motståndarna</span></div>`+rader.map(([s,rub])=>{const [a,b]=sn[s],mx=Math.max(a,b,0.01);
   return `<div class='lgsn'><b>${lgD(a)}</b><span>${rub}</span><b>${lgD(b)}</b></div><div class='lgsnb'><div><i style='width:${Math.round(100*a/mx)}%'></i></div><div><i style='width:${Math.round(100*b/mx)}%'></i></div></div>`;}).join('')+`</div></section>`;
 if((t.senaste||[]).length)h+=`<section class='lgdel'><h3>Senaste 10</h3><div class='lglista'>`+t.senaste.map(x=>{const [d,mot,hm,gm,im,s,sm,so,som,c,cm,kk,km]=x,r=gm>im?'V':gm<im?'F':'O';
   const fakta=[c!=null?`hörnor ${c}–${cm}`:'',s!=null?`skott ${s}–${sm}`:'',so!=null?`på mål ${so}–${som}`:'',kk!=null?`kort ${kk}–${km}`:''].filter(Boolean).join(' · ');
   return `<div class='lgm'><span class='lgd'>${lgDag(d)}</span><span class='lgmot'><em>${hm?'mot':'@'}</em>${m(mot)}<b>${lgE(mot)}</b></span><span class='lgres'>${gm}–${im}</span><span class='lgr ${r}'>${r}</span>${fakta?`<span class='lgmx'>${fakta}</span>`:''}</div>`;}).join('')+`</div></section>`;
 if((t.spelare||[]).length)h+=`<section class='lgdel'><h3>Bästa spelarna</h3><div class='lglista'><div class='lgsph'><span></span><span>M</span><span>Mål</span><span>Ass</span><span>P</span></div>`+t.spelare.map(p=>{
   const ini=lgE(p.namn.split(' ').map(w=>w[0]).join('').slice(0,2));const foto=p.bild?`<img class='lgfoto' src='${lgE(p.bild)}' alt='' loading='lazy' referrerpolicy='no-referrer' onerror='this.style.visibility="hidden"'>`:`<span class='lgfoto tom'>${ini}</span>`;
   return `<div class='lgsp'><span class='lgpn'>${foto}<span><b>${lgE(p.namn)}</b><small>${LGTYP[p.typ]||lgE(p.typ)}${p.nr?' · '+lgE(p.nr):''}</small></span></span><span>${p.m}</span><span>${p.mal}</span><span>${p.ass}</span><span class='lgp'>${p.mal+p.ass}</span></div>`;}).join('')+`</div></section>`;
 return h;}
function lgFbRita(anim){const box=document.getElementById('fblag');if(!box)return;const l=LS.fliga&&lgLiga(LS.fliga);if(!l){LS.fliga=null;LS.flag=null;}
 box.innerHTML=`<div class='${anim?'lgin':''}${l?' lgsmal':''}'>${!l?lgFbStart():LS.flag?lgFbLag(l,LS.flag):lgFbTabell(l)}</div>`;if(typeof ritaNedr==='function')ritaNedr();}
function lagRita(sp,ff){if(ff!=='lag')return;if(sp==='hockey'){lgNhlRita(false);lgFarsk();}else if(sp==='fotboll')lgFbRita(false);}
document.addEventListener('click',e=>{const b=e.target.closest('[data-nvy],[data-nab],[data-tillbaka],[data-fliga],[data-flag]');const vy=b&&b.closest('.lagvy');if(!vy)return;
 const d=b.dataset;let fb=false;
 if(d.nvy){LS.nvy=d.nvy;}else if(d.nab){LS.nlag=d.nab;}else if(d.fliga){LS.fliga=d.fliga;LS.flag=null;fb=true;}else if(d.flag){LS.flag=d.flag;fb=true;}
 else if(d.tillbaka==='nhl'){LS.nlag=null;}else if(d.tillbaka==='fliga'){LS.fliga=null;LS.flag=null;fb=true;}else if(d.tillbaka==='flag'){LS.flag=null;fb=true;}
 lsSpara();if(fb)lgFbRita(true);else lgNhlRita(!d.nvy);if(!d.nvy){const top=vy.getBoundingClientRect().top+window.scrollY-90;if(window.scrollY>top)window.scrollTo({top:Math.max(0,top),behavior:'instant'});}});
"""
