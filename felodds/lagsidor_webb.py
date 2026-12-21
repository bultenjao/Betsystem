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
.lgm.fb{row-gap:0;padding:8px 0 9px;min-height:0}.lgm.fb .lgmx{margin:2px 0 0;line-height:1.4}.lgm.fb .lgmot em{width:4em;flex:none}
.lgsp .lgpn>span:last-child{min-width:0}
@media (max-width:640px){.lgsp .lgpn b{white-space:normal;line-height:1.2}}
.lgspel{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:12px;min-height:52px;border-bottom:1px solid var(--grid)}
.lgspel:last-child{border-bottom:0}
.lgst{font:700 .72rem 'Inter',sans-serif;padding:4px 8px;border-radius:6px;background:#3a414b;color:#e7ecf2;white-space:nowrap}
.lgst.vann{background:var(--good);color:#04140a}.lgst.forlorade{background:var(--neg);color:#1a0505}
.lgsr{min-width:0}.lgsr b{display:block;font-weight:600;font-size:.9rem}.lgsr small{display:block;color:var(--text-secondary);font-size:.78rem}
.lgodds{font-weight:700}
.lgsph,.lgsp{display:grid;grid-template-columns:minmax(0,1fr) repeat(4,46px);align-items:center;gap:4px;text-align:right}
.lgsph{font-size:.72rem;color:var(--text-secondary);font-weight:600;padding:6px 0 2px}
.lgsp{min-height:56px;border-bottom:1px solid var(--grid)}.lgsp[data-spid]{cursor:pointer}.lgsp[data-spid]:hover{background:rgba(255,255,255,.03)}.lgsp:last-child{border-bottom:0}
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
.lgledare .lm{--s:20px;margin:0;flex:none}.lgledare>span:not(.lm){min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.lgledare em{flex:none;white-space:nowrap;font-style:normal;color:var(--text-primary);font-weight:600}
.lghero.liga .lglogga{width:72px;height:72px;border-radius:16px}
.lgstor .lm{--s:76px;margin:0}
.lagvy .lgin{animation:lgin .24s cubic-bezier(.2,.7,.2,1)}
@keyframes lgin{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.lagvy .lgin{animation:none}}
/* Spelare i hockeyns flik Lag (2026-12-15): Lag | Spelare, listor, sortering och spelarsida */
.lgtopp{max-width:240px;margin:2px 0 16px}
.sphuvud{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;margin:0 0 12px}
.sphuvud .lgseg{margin:0;max-width:none;flex:0 1 auto}
.sphuvud .lgseg button{padding:0 14px;white-space:nowrap}
.spfilter{display:flex;gap:8px;flex:1 1 280px;justify-content:flex-end}
.spfilter input{min-height:36px;padding:0 12px;border-radius:9px;border:1px solid var(--border);background:var(--surface-1);
 color:var(--text-primary);font:500 .88rem 'Inter',sans-serif;min-width:0}
.spfilter input{flex:0 1 220px}
.splv{position:relative;flex:0 0 auto;min-width:0}
.splvk{display:flex;align-items:center;gap:8px;height:36px;max-width:230px;padding:0 10px 0 8px;border-radius:9px;border:1px solid var(--border);background:var(--surface-1);
 color:var(--text-primary);font:600 .88rem 'Inter',sans-serif;cursor:pointer;white-space:nowrap}
.splvk:hover{border-color:rgba(255,255,255,.22)}.splvk.har{border-color:color-mix(in srgb,var(--lf) 70%,#fff 10%);background:color-mix(in srgb,var(--lf) 18%,var(--surface-1))}
.splvk span{overflow:hidden;text-overflow:ellipsis}.splvk i{font-style:normal;font-size:.7rem;color:var(--text-secondary);margin-left:2px;transition:transform .15s}
.splv.oppen .splvk i{transform:rotate(180deg)}
.splvk .lm,.splag .lm,.splalla .lm{--s:22px;margin:0;flex:none}
.splnhl{width:20px;height:20px;object-fit:contain;flex:none}
.splbak{display:none}
.splp{position:absolute;right:0;top:calc(100% + 8px);z-index:40;width:min(760px,calc(100vw - 40px));padding:14px;border-radius:16px;border:1px solid var(--border);
 background:#151b23;box-shadow:0 18px 48px rgba(0,0,0,.55);animation:splin .16s cubic-bezier(.2,.7,.2,1)}
@keyframes splin{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
.splph{display:none}
.splalla{display:flex;align-items:center;gap:10px;width:100%;min-height:42px;padding:0 12px;margin-bottom:12px;border-radius:10px;border:1px solid var(--border);
 background:transparent;color:var(--text-primary);font:600 .9rem 'Inter',sans-serif;cursor:pointer;text-align:left}
.splalla small{margin-left:auto;color:var(--text-secondary);font-weight:500;font-size:.78rem}
.splalla:hover{background:rgba(255,255,255,.05)}.splalla.vald{background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.18)}
.splgrid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px 12px}
.spldiv h4{margin:0 0 6px;padding:0 8px 6px;border-bottom:1px solid var(--grid);font:600 .72rem 'Inter',sans-serif;color:var(--text-secondary)}
.splag{display:grid;grid-template-columns:22px minmax(0,1fr) auto;align-items:center;column-gap:9px;width:100%;min-height:38px;padding:0 8px;border:0;border-radius:9px;
 background:transparent;color:var(--text-primary);font:500 .86rem 'Inter',sans-serif;cursor:pointer;text-align:left;position:relative}
.splag span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.splag small{display:none}
.splag em{font-style:normal;font-size:.72rem;color:var(--text-secondary);font-variant-numeric:tabular-nums}
.splag:hover{background:rgba(255,255,255,.06)}
.splag.vald{background:color-mix(in srgb,var(--lf) 30%,transparent);font-weight:650}
.splag.vald:before{content:'';position:absolute;left:0;top:8px;bottom:8px;width:3px;border-radius:2px;background:color-mix(in srgb,var(--lf) 60%,#fff 40%)}
@media (prefers-reduced-motion:reduce){.splp{animation:none}}
.spfilter input::placeholder{color:var(--text-secondary)}
.spfilter input:focus{outline:none;border-color:rgba(255,255,255,.3)}
.spgrp{display:none}
.splista{background:var(--surface-1);border:1px solid var(--border);border-radius:14px;padding:4px 6px 6px;overflow-x:auto}
.spr{display:grid;grid-template-columns:34px minmax(200px,2.2fr) repeat(var(--n),minmax(46px,1fr));align-items:center;width:100%;min-width:calc(250px + var(--n)*48px);
 min-height:52px;padding:0 8px;border:0;border-bottom:1px solid var(--grid);background:transparent;color:var(--text-primary);font:inherit;font-size:.88rem;
 text-align:right;cursor:pointer;font-variant-numeric:tabular-nums}
.spr:last-of-type{border-bottom:0}
.spr:hover{background:rgba(255,255,255,.035)}
.spr>span:first-child{text-align:left;color:var(--text-secondary);font-size:.8rem}
.sph{min-height:38px;cursor:default;border-bottom:1px solid var(--border)}.sph:hover{background:transparent}
.sph button{justify-self:end;display:inline-flex;align-items:center;gap:3px;min-height:30px;padding:0 4px;border:0;border-radius:6px;background:transparent;
 color:var(--text-secondary);font:600 .74rem 'Inter',sans-serif;cursor:pointer;white-space:nowrap}
.sph button:hover{color:var(--text-primary)}.sph button.ss{color:var(--text-primary)}
.sph button i{font-style:normal;font-size:.66rem;opacity:.9}
.sph button.c{color:var(--text-secondary)}.sph button.c.ss,.sph button.c:hover{color:var(--text-primary)}
.spr .ss{font-weight:700;color:var(--text-primary)}
.spr .c{color:#c9d1db}.spr .c.ss{color:var(--text-primary)}
.spn{display:flex;align-items:center;gap:10px;min-width:0;text-align:left}
.spn .spf{flex:none;width:36px;height:36px;border-radius:50%;object-fit:cover;object-position:50% 12%;background:#232a33}
.spn>span{min-width:0}.spn b{display:block;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.spn small{display:flex;align-items:center;gap:5px;color:var(--text-secondary);font-size:.76rem;margin-top:1px;white-space:nowrap}
.spn small .lm{--s:16px;margin:0;flex:none}
.sprk{display:inline-block;padding:0 5px;border-radius:4px;background:rgba(255,255,255,.08);color:#dfe5ec;font:700 .64rem/1.5 'Inter',sans-serif;letter-spacing:.02em}
.spmer{display:block;width:100%;min-height:42px;margin-top:6px;border:0;border-radius:9px;background:rgba(255,255,255,.04);color:var(--text-primary);
 font:600 .86rem 'Inter',sans-serif;cursor:pointer}.spmer:hover{background:rgba(255,255,255,.07)}
.spnot{margin:10px 4px 0;font-size:.78rem;color:var(--text-secondary)}
.sphero{display:flex;align-items:center;gap:20px;padding:22px 22px;border-radius:18px;background:var(--surface-1);border:1px solid var(--border);position:relative;overflow:hidden}
.sphero:before{content:'';position:absolute;inset:0;background:radial-gradient(120% 140% at 0% 0%,color-mix(in srgb,var(--lf,#2a3445) 22%,transparent) 0%,transparent 60%);pointer-events:none}
.sphero>*{position:relative}
.sphero .spbild{flex:none;width:96px;height:96px;border-radius:50%;object-fit:cover;object-position:50% 10%;background:#232a33}
.sphero h2{margin:0;font:800 1.55rem/1.15 'Inter Tight','Inter',sans-serif;letter-spacing:-.01em}
.sphero .sprad1{display:flex;align-items:center;gap:8px;margin-top:6px;font-size:.92rem;color:var(--text-primary)}
.sphero .sprad1 .lm{--s:22px;margin:0}
.sphero .sprad2{margin-top:4px;font-size:.84rem;color:var(--text-secondary)}
.spdiagram{display:flex;align-items:flex-end;gap:8px;height:150px;padding:14px 12px 8px;background:var(--surface-1);border:1px solid var(--border);border-radius:14px}
.spb{flex:1 1 0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;min-width:0}
.spb i{display:block;width:100%;max-width:30px;border-radius:5px 5px 2px 2px;background:#5b6573;min-height:3px}
.spb.p i{background:#e8eef4}
.spb .spv{font:700 .78rem 'Inter',sans-serif;margin-bottom:4px}
.spb .spo{font-size:.68rem;color:var(--text-secondary);margin-top:5px}
.spdhuv{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 10px;font-size:.78rem;color:var(--text-secondary);margin:0 2px 8px}
.spdhuv span:last-child{white-space:nowrap}.spdhuv i{display:inline-block;width:9px;height:9px;border-radius:2px;margin:0 4px 0 8px;vertical-align:-1px;background:#e8eef4}.spdhuv i.n{background:#5b6573}
.spsen{display:grid;grid-template-columns:60px minmax(0,1fr) repeat(var(--n),54px);align-items:center;gap:4px;min-height:46px;border-bottom:1px solid var(--grid);
 font-size:.86rem;text-align:right;font-variant-numeric:tabular-nums}
.spsen:last-child{border-bottom:0}
.spsen.h{min-height:30px;font-size:.72rem;font-weight:600;color:var(--text-secondary)}
.spsen>span:first-child{text-align:left;font-size:.8rem;color:var(--text-secondary)}
.spsen .lgmot{justify-content:flex-start}
.spsen .sb{font-weight:700}
@media (max-width:640px){
 .lgtopp{max-width:none}
 .sphuvud{gap:8px}
 .sphuvud .lgseg{flex:1 1 100%;overflow-x:auto}.sphuvud .lgseg button{padding:0 8px;font-size:.84rem}
 .spfilter{flex:1 1 100%;justify-content:stretch;min-width:0}.spfilter input{flex:1 1 0;width:0}
 .splv{flex:0 0 44%;width:44%;position:static}.splvk{width:100%;max-width:none}.splvk i{margin-left:auto}
 .splv.oppen .splbak{display:block;position:fixed;inset:0;z-index:60;background:rgba(0,0,0,.55);animation:splbak .18s ease}
 @keyframes splbak{from{opacity:0}to{opacity:1}}
 .splp{position:fixed;left:0;right:0;top:auto;bottom:0;z-index:61;width:auto;max-height:82vh;overflow-y:auto;overscroll-behavior:contain;
  padding:6px 14px calc(16px + env(safe-area-inset-bottom));border-radius:18px 18px 0 0;border-width:1px 0 0;animation:splupp .22s cubic-bezier(.2,.7,.2,1)}
 @keyframes splupp{from{transform:translateY(30px);opacity:0}to{transform:none;opacity:1}}
 .splph{display:flex;align-items:center;justify-content:space-between;position:sticky;top:-6px;z-index:1;margin:0 -14px 8px;padding:12px 14px 10px;background:#151b23}
 .splph b{font:700 1rem 'Inter',sans-serif}
 .splx{flex:none;width:34px;height:34px;padding:0;border-radius:50%;border:0;background:rgba(255,255,255,.08);color:var(--text-primary);font-size:.85rem;cursor:pointer}
 .splgrid{grid-template-columns:1fr;gap:14px}
 .spldiv{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}
 .spldiv h4{grid-column:1/-1;margin:0;padding:0 2px 4px}
 .splag{grid-template-columns:1fr;justify-items:center;row-gap:3px;min-height:68px;padding:8px 2px 6px;border-radius:12px;background:rgba(255,255,255,.03);text-align:center}
 .splag .lm{--s:32px}.splag>span:not(.lm){display:none}.splag small{display:block;font:600 .74rem 'Inter',sans-serif;color:var(--text-primary)}
 .splag em{position:absolute;top:4px;right:6px;font-size:.62rem}
 .splag.vald{background:color-mix(in srgb,var(--lf) 38%,transparent);box-shadow:inset 0 0 0 1.5px color-mix(in srgb,var(--lf) 55%,#fff 45%)}
 .splag.vald:before{display:none}
 .spgrp{display:flex;gap:6px;margin:0 0 10px;overflow-x:auto}
 .spgrp button{flex:none;min-height:32px;padding:0 12px;border-radius:999px;border:1px solid var(--border);background:transparent;color:var(--text-secondary);
  font:600 .8rem 'Inter',sans-serif;cursor:pointer}
 .spgrp button.vald{background:rgba(255,255,255,.1);color:var(--text-primary);border-color:transparent}
 .splista{padding:2px 2px 4px;border-radius:12px;overflow-x:visible}
 .spr{grid-template-columns:22px minmax(0,1fr) repeat(var(--nm),42px);column-gap:3px;min-width:0;padding:0 6px;font-size:.84rem;min-height:50px}
 .spr .c:not(.vis){display:none}
 .sph button{font-size:.7rem;padding:0 2px}
 .spn{gap:8px}.spn .spf{width:32px;height:32px}
 .spn b{white-space:normal;line-height:1.2;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
 .sphero{padding:16px 14px;gap:14px;border-radius:14px}.sphero .spbild{width:72px;height:72px}.sphero h2{font-size:1.25rem}
 .sphero .sprad1{font-size:.84rem}.sphero .sprad2{font-size:.78rem}
 .spdiagram{gap:4px;height:130px;padding:12px 8px 6px}
 .spsen{grid-template-columns:48px minmax(0,1fr) repeat(var(--nm),minmax(38px,auto));font-size:.82rem;gap:4px}
 .spsen .c:not(.vis){display:none}
}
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
   sk.map(p=>`<div class='lgsp' role='button' tabindex='0' data-spid='${+p.playerId}' data-sptyp='ut'><span class='lgpn'>${foto(p.headshot)}<span><b>${namn(p)}</b><small>${POS[p.positionCode]||''}</small></span></span><span>${p.gamesPlayed}</span><span>${p.goals}</span><span>${p.assists}</span><span class='lgp'>${p.points}</span></div>`).join('')+`</div>`:(c.st?"<p class='lgtom'>Ingen statistik än.</p>":fel))+
   (gk.length?`<div class='lglista' style='margin-top:10px'><div class='lgsph'><span>Målvakter</span><span>Start</span><span>V</span><span>Rädd.</span><span>GAA</span></div>`+
   gk.map(p=>`<div class='lgsp' role='button' tabindex='0' data-spid='${+p.playerId}' data-sptyp='mv'><span class='lgpn'>${foto(p.headshot)}<span><b>${namn(p)}</b><small>Målvakt</small></span></span><span>${p.gamesStarted}</span><span>${p.wins}</span><span class='lgp'>${(100*(p.savePercentage||0)).toLocaleString('sv-SE',{minimumFractionDigits:1,maximumFractionDigits:1})}</span><span>${Number(p.goalsAgainstAverage||0).toLocaleString('sv-SE',{minimumFractionDigits:2,maximumFractionDigits:2})}</span></div>`).join('')+`</div>`:'');}
 if(typeof ritaNedr==='function')ritaNedr();}
let lgSt=0;
async function lgFarsk(){if(Date.now()-lgSt<10*6e4||location.protocol.indexOf('http')!==0)return;lgSt=Date.now();
 try{const d=await nhlJson('/standings/'+lgNhlDag());const r=(d.standings||[]).map(s=>{const v=x=>(x&&x.default)||'';return {ab:v(s.teamAbbrev),namn:v(s.teamName),kort:v(s.teamCommonName),
   konf:s.conferenceName||'',div:s.divisionName||'',m:s.gamesPlayed||0,v:s.wins||0,f:s.losses||0,ofl:s.otLosses||0,gm:s.goalFor||0,im:s.goalAgainst||0,p:s.points||0,
   divpos:s.divisionSequence||0,konfpos:s.conferenceSequence||0,ligapos:s.leagueSequence||0,wc:s.wildcardSequence||0,svit:(s.streakCode||'')+(s.streakCount||''),
   l10:[s.l10Wins||0,s.l10Losses||0,s.l10OtLosses||0],hem:[s.homeWins||0,s.homeLosses||0,s.homeOtLosses||0],borta:[s.roadWins||0,s.roadLosses||0,s.roadOtLosses||0]};}).filter(t=>t.ab);
  if(r.length>=20){LAGD.nhl.lag=r;LAGD.nhl.tid=d.standingsDateTimeUtc||new Date().toISOString();if(location.hash==='#lag'&&sport()==='hockey'&&!LS.nlag&&SPS.lvy!=='spelare'&&!SPS.pid)lgNhlRita(false);}}catch(e){}}
function lgNhlRita(anim){const box=document.getElementById('nhllag');if(!box)return;
 let inre,smal=false;
 if(SPS.pid){inre=spSida(SPS.pid,SPS.ptyp);smal=true;}
 else if(SPS.lvy==='spelare')inre=lgToppVal()+spLista();
 else if(LS.nlag){inre=lgNhlSida(LS.nlag);smal=true;}
 else inre=lgToppVal()+lgNhlTabell();
 box.innerHTML=`<div class='${anim?'lgin':''}${smal?' lgsmal':''}'>${inre}</div>`;
 if(typeof ritaNedr==='function')ritaNedr();}
// ---- Spelare (2026-12-15): Lag | Spelare, listor med sortering, spelarsida med de tio senaste matcherna
let SPD=null,spLaddar=null,spFel=false;
const SPPOS={C:'Center',L:'Vänsterforward',R:'Högerforward',D:'Back',G:'Målvakt'};
const SPLAND={CAN:'Kanada',USA:'USA',SWE:'Sverige',FIN:'Finland',RUS:'Ryssland',CZE:'Tjeckien',SVK:'Slovakien',DEU:'Tyskland',GER:'Tyskland',CHE:'Schweiz',SUI:'Schweiz',
 DNK:'Danmark',DEN:'Danmark',NOR:'Norge',LVA:'Lettland',LAT:'Lettland',AUT:'Österrike',FRA:'Frankrike',SVN:'Slovenien',SLO:'Slovenien',BLR:'Belarus',KAZ:'Kazakstan',
 AUS:'Australien',GBR:'Storbritannien',UKR:'Ukraina',NLD:'Nederländerna',ITA:'Italien',POL:'Polen',JPN:'Japan',KOR:'Sydkorea',HUN:'Ungern',EST:'Estland',LTU:'Litauen'};
const spDec=(v,n)=>v==null||isNaN(v)?'–':Number(v).toLocaleString('sv-SE',{minimumFractionDigits:n,maximumFractionDigits:n});
const spPct=v=>v==null?'–':spDec(100*v,1);
const spTid=v=>{v=Math.round(v||0);return Math.floor(v/60)+':'+String(v%60).padStart(2,'0');};
const spSek=t=>{const m=/^(\d+):(\d+)$/.exec(t||'');return m?60*m[1]+ +m[2]:0;};
// kolumner: k = fält, r = rubrik, t = förklaring, g = grupp på mobilen, f = visning, v = värde, kv = kräver minst ett antal matcher, upp = lägst först
const SPUT=[{k:'m',r:'M',t:'Matcher',g:'p'},{k:'mal',r:'Mål',g:'p'},{k:'ass',r:'Ass',t:'Assist',g:'p'},{k:'p',r:'P',t:'Poäng',g:'p'},
 {k:'ppm',r:'P/M',t:'Poäng per match',g:'mer',v:x=>x.p/x.m,f:v=>spDec(v,2),kv:1},{k:'pm',r:'+/−',t:'Plus/minus',g:'spel',f:lgPm},
 {k:'skott',r:'Skott',t:'Skott på mål',g:'skott'},{k:'skpct',r:'Sk %',t:'Skottprocent',g:'skott',f:spPct,kv:1},
 {k:'istid',r:'Istid',t:'Istid per match',g:'skott',f:spTid},{k:'ppp',r:'PP-P',t:'Poäng i powerplay',g:'mer'},
 {k:'tackl',r:'Tackl',t:'Tacklingar',g:'spel'},{k:'block',r:'Block',t:'Blockerade skott',g:'spel'},{k:'utv',r:'Utv',t:'Utvisningsminuter',g:'spel'},
 {k:'tekn',r:'Tekn %',t:'Vunna tekningar (centrar)',g:'mer',v:x=>x.pos==='C'?x.tekn:null,f:spPct,kv:1,fwd:1}];
const SPMV=[{k:'m',r:'M',t:'Matcher',g:'g'},{k:'start',r:'Start',t:'Starter',g:'mer'},{k:'v',r:'V',t:'Vinster',g:'g'},{k:'f',r:'F',t:'Förluster',g:'mer'},
 {k:'fl',r:'FL',t:'Förluster efter förlängning',g:'mer'},{k:'rpct',r:'Rädd %',t:'Räddningsprocent',g:'g',f:spPct,kv:1},
 {k:'gaa',r:'GAA',t:'Insläppta mål per match',g:'g',f:v=>spDec(v,2),kv:1,upp:1},{k:'nollor',r:'Nollor',t:'Hållna nollor',g:'mer'},
 {k:'radd',r:'Räddn',t:'Räddningar',g:'mer'},{k:'skott_mot',r:'Skott mot',t:'Skott mot',g:'mer'}];
const SPGRP={ut:[['p','Poäng'],['skott','Skott'],['spel','Spel'],['mer','Mer']],mv:[['g','Grund'],['mer','Mer']]};
const SPLISTOR=[['ut','Utespelare'],['back','Backar'],['rook','Rookies'],['mv','Målvakter']];
const SPS=(()=>{const g={lvy:'lag',lista:'ut',sort:'p',dir:-1,lag:'',sok:'',grp:'p',vis:50,pid:null,ptyp:'ut',fran:'spelare'};
 try{return Object.assign(g,JSON.parse(sessionStorage.getItem('betsystem-spelare')||'{}'));}catch(e){return g;}})();
function spSpara(){try{sessionStorage.setItem('betsystem-spelare',JSON.stringify(Object.assign({},SPS,{sok:''})));}catch(e){}}
function spForm(d){const obj=(kol,r)=>{const o={};kol.forEach((k,i)=>o[k]=r[i]);return o;};
 return {tid:d.tid,sasong:d.sasong,ut:(d.ut||[]).map(r=>obj(d.ut_kol,r)),mv:(d.mv||[]).map(r=>obj(d.mv_kol,r))};}
function spHamta(){if(SPD)return Promise.resolve(SPD);
 if(!spLaddar)spLaddar=fetch('spelare.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json();})
  .then(d=>{SPD=spForm(d);spFel=false;return SPD;}).catch(e=>{spFel=true;spLaddar=null;throw e;});
 return spLaddar;}
function spFoto(id,lag,klass){const s=(SPD&&SPD.sasong)||LAGD.nhl.sasong||lgSasong();
 return `<img class='${klass||'spf'}' src='https://assets.nhle.com/mugs/nhl/${lgE(s)}/${lgE(lag)}/${+id}.png' alt='' loading='lazy' decoding='async' referrerpolicy='no-referrer' onerror='this.style.visibility="hidden"'>`;}
function spMobil(){return window.matchMedia('(max-width:640px)').matches;}
function spKol(){const mv=SPS.lista==='mv';let k=mv?SPMV:SPUT;if(SPS.lista==='back')k=k.filter(c=>!c.fwd);
 // kolumner som källan saknar helt (tacklingar och block när NHL:s statistik-API är nere) döljs (2026-12-21)
 if(!mv&&SPD)k=k.filter(c=>!['tackl','block'].includes(c.k)||SPD.ut.some(x=>x[c.k]!=null));return k;}
function spVarde(c,x){return c.v?c.v(x):x[c.k];}
function spKval(){if(!SPD)return 0;const mv=SPS.lista==='mv',m=Math.max(1,...(mv?SPD.mv:SPD.ut).map(x=>x.m));return mv?Math.max(3,Math.round(m*.25)):Math.max(5,Math.round(m*.3));}
function spRader(){if(!SPD)return [];const mv=SPS.lista==='mv';let r=mv?SPD.mv:SPD.ut;
 if(SPS.lista==='back')r=r.filter(x=>x.pos==='D');if(SPS.lista==='rook')r=r.filter(x=>x.rookie);
 if(SPS.lag)r=r.filter(x=>x.lag===SPS.lag);
 const q=SPS.sok.trim().toLowerCase();if(q)r=r.filter(x=>x.namn.toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g,'').includes(q.normalize('NFKD').replace(/[̀-ͯ]/g,'')));
 const kol=spKol(),c=kol.find(c=>c.k===SPS.sort)||kol.find(c=>c.k===(mv?'v':'p'));
 if(c.kv)r=r.filter(x=>x.m>=spKval()&&spVarde(c,x)!=null);
 const dir=SPS.dir,sek=mv?['v','rpct']:['p','mal'];
 return r.slice().sort((a,b)=>{const va=spVarde(c,a),vb=spVarde(c,b);if(va!==vb){if(va==null)return 1;if(vb==null)return -1;return dir*(va-vb);}
  for(const k of sek)if(a[k]!==b[k])return (b[k]||0)-(a[k]||0);return a.namn.localeCompare(b.namn,'sv');});}
function spKlassKol(c,grp){return 'c'+(c.g===grp?' vis':'')+(c.k===SPS.sort?' ss':'');}
function spRubrik(kol,grp){return `<div class='spr sph' style='--n:${kol.length};--nm:${kol.filter(c=>c.g===grp).length}'><span>#</span><span></span>`+
 kol.map(c=>`<button type='button' class='${spKlassKol(c,grp)}' data-ssort='${c.k}' title='${lgE(c.t||c.r)}'>${c.r}${c.k===SPS.sort?`<i>${SPS.dir<0?'▼':'▲'}</i>`:''}</button>`).join('')+`</div>`;}
function spRad(x,i,kol,grp){const mv=SPS.lista==='mv';
 return `<button type='button' class='spr' style='--n:${kol.length};--nm:${kol.filter(c=>c.g===grp).length}' data-spid='${+x.id}' data-sptyp='${mv?'mv':'ut'}'><span>${i+1}</span>`+
  `<span class='spn'>${spFoto(x.id,x.lag)}<span><b>${lgE(x.namn)}</b><small>${lgNhl(x.lag)}${lgE(x.lag)}${mv?'':' · '+lgE(x.pos==='D'?'B':x.pos)}${x.rookie&&SPS.lista!=='rook'?" <span class='sprk' title='Rookie'>R</span>":''}</small></span></span>`+
  kol.map(c=>{const v=spVarde(c,x);return `<span class='${spKlassKol(c,grp)}'>${c.f?c.f(v):(v==null?'–':v)}</span>`;}).join('')+`</button>`;}
function spBody(){const kol=spKol(),mv=SPS.lista==='mv',grupper=SPGRP[mv?'mv':'ut'];if(!grupper.some(g=>g[0]===SPS.grp))SPS.grp=grupper[0][0];
 const r=spRader(),c=kol.find(c=>c.k===SPS.sort),visa=r.slice(0,SPS.vis);
 if(!r.length)return `<p class='lgtom'>${SPS.sok||SPS.lag?'Ingen spelare matchar.':'Ingen statistik än.'}</p>`;
 return `<div class='splista'>${spRubrik(kol,SPS.grp)}${visa.map((x,i)=>spRad(x,i,kol,SPS.grp)).join('')}`+
  (r.length>visa.length?`<button type='button' class='spmer' data-svis='1'>Visa fler · ${visa.length} av ${r.length}</button>`:'')+`</div>`+
  (c&&c.kv?`<p class='spnot'>${lgE(c.t)}: minst ${spKval()} matcher.</p>`:'');}
function spLista(){if(!SPD){spHamta().then(()=>{if(SPS.lvy==='spelare')lgNhlRita(false);}).catch(()=>{if(SPS.lvy==='spelare')lgNhlRita(false);});
  return spFel?"<p class='lgtom'>Spelarstatistiken kunde inte hämtas. Ladda om sidan om en stund.</p>":"<p class='lgtom'>Hämtar spelarna …</p>";}
 const mv=SPS.lista==='mv';
 const tid=SPD.tid?new Date(SPD.tid).toLocaleString('sv-SE',{timeZone:'Europe/Stockholm',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).replace(/\./g,''):'';
 return `<div class='sphuvud'><div class='lgseg'>`+SPLISTOR.map(([k,t])=>`<button type='button' data-slista='${k}' class='${SPS.lista===k?'vald':''}'>${t}</button>`).join('')+`</div>`+
  `<div class='spfilter'>${spLagVal(false)}`+
  `<input id='spsok' type='search' placeholder='Sök spelare' autocomplete='off' value='${lgE(SPS.sok)}' aria-label='Sök spelare'></div></div>`+
  `<div class='spgrp'>`+SPGRP[mv?'mv':'ut'].map(([k,t])=>`<button type='button' data-sgrp='${k}' class='${SPS.grp===k?'vald':''}'>${t}</button>`).join('')+`</div>`+
  `<div id='spbody'>${spBody()}</div>`+(tid?`<p class='lgnot'>Säsongen ${lgE(String(SPD.sasong||'').replace(/^(\d{4})\d{2}(\d{2})$/,'$1/$2'))} · grundserien · uppdaterad ${tid}</p>`:'');}
function spBodyRita(){const b=document.getElementById('spbody');if(b)b.innerHTML=spBody();}
const SPC={};
async function spHamtaSpelare(id){const c=SPC[id];if(c&&Date.now()-c.t<10*6e4)return c;const s=(SPD&&SPD.sasong)||LAGD.nhl.sasong||lgSasong();
 const [la,lo]=await Promise.allSettled([nhlJson(`/player/${id}/landing`),nhlJson(`/player/${id}/game-log/${s}/2`)]);
 const ut={t:Date.now(),la:la.status==='fulfilled'?la.value:null,lo:lo.status==='fulfilled'?lo.value:null};if(ut.la||ut.lo)SPC[id]=ut;return ut;}
function spAlder(f){if(!f)return '';const d=new Date(f+'T12:00:00Z'),n=new Date();let a=n.getUTCFullYear()-d.getUTCFullYear();
 if(n.getUTCMonth()<d.getUTCMonth()||(n.getUTCMonth()===d.getUTCMonth()&&n.getUTCDate()<d.getUTCDate()))a--;return a+' år';}
function spPlats(lista,f,x,hogst){const v=f(x);if(v==null)return '';return 1+lista.filter(y=>{const w=f(y);return w!=null&&(hogst?w<v:w>v);}).length;}
function spSida(id,typ){if(!SPD){spHamta().then(()=>{if(SPS.pid===id)lgNhlRita(false);}).catch(()=>{});}
 const mv=typ==='mv',x=SPD&&(mv?SPD.mv:SPD.ut).find(y=>y.id===+id);
 const tillbaka=SPS.fran==='lag'&&LS.nlag?`${LGPIL}${lgE(lgNhlNamn(LS.nlag))}`:`${LGPIL}Spelare`;
 spHamtaSpelare(id).then(c=>{if(SPS.pid===id)spFyll(id,typ,c);});
 let h=`<button type='button' class='lgtill' data-sback='1'>${tillbaka}</button>`+
  `<div class='sphero' id='sphero' style='--lf:${x?NHLF[x.lag]||'#2a3445':'#2a3445'}'>${x?spFoto(x.id,x.lag,'spbild'):"<span class='spbild'></span>"}<div><h2>${x?lgE(x.namn):'…'}</h2>`+
  `<div class='sprad1'>${x?lgNhl(x.lag)+`<span>${lgE(lgNhlNamn(x.lag))}</span>`:''}</div><div class='sprad2' id='spbio'></div></div></div>`;
 if(x&&!mv){const alla=SPD.ut,pl=spPlats(alla,y=>y.p,x),plb=x.pos==='D'?spPlats(alla.filter(y=>y.pos==='D'),y=>y.p,x):0;
  h+=`<div class='lgsiffror'>${lgSf(x.p,'poäng',`${x.mal} mål · ${x.ass} assist`)}${lgSf(spDec(x.p/x.m,2),'poäng per match',`${x.m} matcher`)}`+
   `${lgSf(lgPm(x.pm),'plus/minus',`${x.utv} utvisningsminuter`)}${lgSf(spTid(x.istid),'istid per match',x.ppp?`${x.ppp} poäng i powerplay`:'')}</div>`+
   `<div class='lgsiffror'>${lgSf(x.skott,'skott på mål',`${spDec(x.skott/x.m,1)} per match · ${spPct(x.skpct)} %`)}${x.tackl==null?'':lgSf(x.tackl,'tacklingar',x.block==null?'':`${x.block} blockerade skott`)}`+
   `${x.tekn!=null&&x.pos==='C'?lgSf(spPct(x.tekn)+' %','vunna tekningar',''):lgSf(x.gwg,'matchvinnande mål','')}${lgSf(lgOrd(pl),'i poängligan',[plb?`${lgOrd(plb)} bland backarna`:'',x.rookie?`${lgOrd(spPlats(alla.filter(y=>y.rookie),y=>y.p,x))} bland rookies`:''].filter(Boolean).join(' · '))}</div>`;}
 if(x&&mv){const alla=SPD.mv,kv=Math.max(3,Math.round(Math.max(...alla.map(y=>y.m))*.25)),q=alla.filter(y=>y.m>=kv);
  h+=`<div class='lgsiffror'>${lgSf(`${x.v}–${x.f}–${x.fl}`,'V–F–FL',`${x.m} matcher · ${x.start} starter`)}${lgSf(spPct(x.rpct),'räddningsprocent',x.m>=kv?`${lgOrd(spPlats(q,y=>y.rpct,x))} i NHL`:'')}`+
   `${lgSf(spDec(x.gaa,2),'insläppta mål per match',x.m>=kv?`${lgOrd(spPlats(q,y=>y.gaa,x,1))} i NHL`:'')}${lgSf(x.nollor,'hållna nollor',`${x.radd} räddningar på ${x.skott_mot} skott`)}</div>`;}
 const spel=(LAGD.nhl.spelarspel||{})[String(id)];if(spel&&spel.length)h+=lgSpelHtml(spel).replace('Våra spel i lagets matcher','Våra spel på spelaren');
 return h+`<section class='lgdel' id='spsenaste'><h3>Senaste 10 matcherna</h3><p class='lgtom'>Hämtar …</p></section>`;}
function spFyll(id,typ,c){const la=c.la||{},mv=typ==='mv'||la.position==='G';
 const bio=document.getElementById('spbio');
 if(bio&&c.la){const d=[la.sweaterNumber!=null?'#'+la.sweaterNumber:'',SPPOS[la.position]||'',spAlder(la.birthDate),SPLAND[la.birthCountry]||la.birthCountry||'',
   la.heightInCentimeters?la.heightInCentimeters+' cm':'',la.weightInKilograms?la.weightInKilograms+' kg':'',
   la.shootsCatches?(mv?'fångar ':'skjuter ')+(la.shootsCatches==='L'?'vänster':'höger'):''].filter(Boolean);bio.textContent=d.join(' · ');}
 const hero=document.getElementById('sphero');
 if(hero&&c.la&&!(SPD&&(mv?SPD.mv:SPD.ut).some(y=>y.id===+id))){const n=((la.firstName||{}).default||'')+' '+((la.lastName||{}).default||'');
  const h2=hero.querySelector('h2');if(h2)h2.textContent=n.trim();const r1=hero.querySelector('.sprad1');if(r1&&la.currentTeamAbbrev)r1.innerHTML=lgNhl(la.currentTeamAbbrev)+`<span>${lgE(la.fullTeamName&&la.fullTeamName.default||la.currentTeamAbbrev)}</span>`;
  const b=hero.querySelector('.spbild');if(b&&/^https:\/\/assets\.nhle\.com\//.test(la.headshot||''))b.outerHTML=`<img class='spbild' src='${lgE(la.headshot)}' alt='' referrerpolicy='no-referrer'>`;}
 const box=document.getElementById('spsenaste');if(!box)return;
 const log=((c.lo&&c.lo.gameLog)||[]).slice(0,10);
 if(!log.length){box.innerHTML=`<h3>Senaste 10 matcherna</h3><p class='lgtom'>${c.lo?'Inga matcher än i grundserien.':'NHL svarade inte just nu.'}</p>`;return;}
 const dag=x=>lgDag(x.gameDate),mot=x=>`<span class='lgmot'><em>${x.homeRoadFlag==='H'?'mot':'@'}</em>${lgNhl(x.opponentAbbrev)}<b>${lgE(x.opponentAbbrev)}</b></span>`;
 let h=`<h3>Senaste ${log.length} matcherna</h3>`;
 if(!mv){const mx=Math.max(1,...log.map(x=>x.shots||0)),snS=log.reduce((a,x)=>a+(x.shots||0),0)/log.length,snP=log.reduce((a,x)=>a+(x.points||0),0)/log.length;
  const sx=SPD&&SPD.ut.find(y=>y.id===+id);
  h+=`<div class='spdhuv'><span>Skott på mål per match · snitt ${spDec(snS,1)}${sx?` (säsongen ${spDec(sx.skott/sx.m,1)})`:''}</span><span><i></i>med poäng<i class='n'></i>utan</span></div>`+
   `<div class='spdiagram'>`+log.slice().reverse().map(x=>`<div class='spb${x.points?' p':''}' title='${lgE(dag(x))} mot ${lgE(x.opponentAbbrev)}: ${x.shots} skott, ${x.goals} mål, ${x.assists} assist'><span class='spv'>${x.shots}</span><i style='height:${Math.round(100*(x.shots||0)/mx)}%'></i><span class='spo'>${lgE(x.opponentAbbrev)}</span></div>`).join('')+`</div>`+
   `<p class='lgrad'>Snitt senaste ${log.length}: ${spDec(snP,2)} poäng och ${spDec(snS,1)} skott per match, istid ${spTid(log.reduce((a,x)=>a+spSek(x.toi),0)/log.length)}.</p>`;
  const K=[['mal','Mål','p',x=>x.goals],['ass','Ass','p',x=>x.assists],['p','P','p',x=>x.points],['sk','Skott','p',x=>x.shots],['pm','+/−','m',x=>lgPm(x.plusMinus)],['tid','Istid','m',x=>x.toi]];
  h+=`<div class='lglista' style='margin-top:12px'><div class='spsen h' style='--n:${K.length};--nm:4'><span>Datum</span><span></span>${K.map(k=>`<span class='c${k[2]==='p'?' vis':''}'>${k[1]}</span>`).join('')}</div>`+
   log.map(x=>`<div class='spsen' style='--n:${K.length};--nm:4'><span>${dag(x)}</span>${mot(x)}${K.map(k=>`<span class='c${k[2]==='p'?' vis':''}${k[0]==='p'?' sb':''}'>${k[3](x)}</span>`).join('')}</div>`).join('')+`</div>`;}
 else{const K=[['r','Res','p',x=>x.decision?({W:'V',L:'F',O:'FL'}[x.decision]||x.decision):'–'],['sm','Skott','p',x=>x.shotsAgainst],['im','Insl','p',x=>x.goalsAgainst],['rp','Rädd %','p',x=>spPct(x.savePctg)],['tid','Istid','m',x=>x.toi]];
  const sa=log.reduce((a,x)=>a+(x.shotsAgainst||0),0),ga=log.reduce((a,x)=>a+(x.goalsAgainst||0),0);
  h+=`<p class='lgrad' style='margin-top:0'>Senaste ${log.length}: ${spPct(sa?(sa-ga)/sa:null)} % räddningar, ${ga} insläppta mål på ${sa} skott.</p>`+
   `<div class='lglista' style='margin-top:10px'><div class='spsen h' style='--n:${K.length};--nm:4'><span>Datum</span><span></span>${K.map(k=>`<span class='c${k[2]==='p'?' vis':''}'>${k[1]}</span>`).join('')}</div>`+
   log.map(x=>`<div class='spsen' style='--n:${K.length};--nm:4'><span>${dag(x)}</span>${mot(x)}${K.map(k=>`<span class='c${k[2]==='p'?' vis':''}${k[0]==='rp'?' sb':''}'>${k[3](x)}</span>`).join('')}</div>`).join('')+`</div>`;}
 box.innerHTML=h;}
function lgToppVal(){return `<div class='lgseg lgtopp'><button type='button' data-lvy='lag' class='${SPS.lvy!=='spelare'?'vald':''}'>Lag</button><button type='button' data-lvy='spelare' class='${SPS.lvy==='spelare'?'vald':''}'>Spelare</button></div>`;}
document.addEventListener('input',e=>{if(e.target.id==='spsok'){SPS.sok=e.target.value;SPS.vis=50;spBodyRita();}});
// Lagväljaren (2026-12-15): loggor per division i stället för en vanlig rullista
const NHLLOGGA="<img class='splnhl' src='https://assets.nhle.com/logos/nhl/svg/NHL_dark.svg' alt='' referrerpolicy='no-referrer' onerror='this.remove()'>";
function spLagGrupper(){const L=LAGD.nhl.lag||[],ordn=[].concat(...Object.values(NHLDIV));
 const g=ordn.map(d=>[d,L.filter(t=>t.div===d)]).filter(x=>x[1].length);
 const rest=L.filter(t=>!ordn.includes(t.div));if(rest.length||!g.length)g.push(['',rest.length?rest:L]);
 return g.map(([d,t])=>[d,t.slice().sort((a,b)=>(a.kort||a.namn).localeCompare(b.kort||b.namn,'sv'))]);}
function spLagVal(oppen){const t=(LAGD.nhl.lag||[]).find(x=>x.ab===SPS.lag),r=SPD?(SPS.lista==='mv'?SPD.mv:SPD.ut):[];
 const antal=ab=>r.filter(x=>x.lag===ab&&(SPS.lista!=='back'||x.pos==='D')&&(SPS.lista!=='rook'||x.rookie)).length;
 const knapp=`<button type='button' class='splvk${t?' har':''}' data-splv='1' aria-haspopup='listbox' aria-expanded='${oppen?'true':'false'}'${t?` style='--lf:${NHLF[t.ab]||'#2a3445'}'`:''}>`+
  (t?lgNhl(t.ab):NHLLOGGA)+`<span>${t?lgE(t.kort||t.namn):'Alla lag'}</span><i aria-hidden='true'>▾</i></button>`;
 if(!oppen)return `<div class='splv'>${knapp}</div>`;
 return `<div class='splv oppen'>${knapp}<div class='splbak' data-splstang='1'></div><div class='splp' role='listbox' aria-label='Välj lag'>`+
  `<div class='splph'><b>Välj lag</b><button type='button' class='splx' data-splstang='1' aria-label='Stäng'>✕</button></div>`+
  `<button type='button' class='splalla${!t?' vald':''}' data-splag='' role='option' aria-selected='${!t}'>${NHLLOGGA}<span>Alla lag</span><small>${r.length?r.filter(x=>(SPS.lista!=='back'||x.pos==='D')&&(SPS.lista!=='rook'||x.rookie)).length+' spelare':''}</small></button>`+
  `<div class='splgrid'>`+spLagGrupper().map(([d,lag])=>`<div class='spldiv'>${d?`<h4>${lgE(d)}</h4>`:''}`+
   lag.map(x=>{const n=antal(x.ab);return `<button type='button' class='splag${x.ab===SPS.lag?' vald':''}' data-splag='${lgE(x.ab)}' role='option' aria-selected='${x.ab===SPS.lag}' style='--lf:${NHLF[x.ab]||'#2a3445'}' title='${lgE(x.namn)}'>`+
    `${lgNhl(x.ab)}<span>${lgE(x.kort||x.namn)}</span><small>${lgE(x.ab)}</small>${SPD?`<em>${n}</em>`:''}</button>`;}).join('')+`</div>`).join('')+`</div></div></div>`;}
function spLagRita(oppen){const v=document.querySelector('#nhllag .splv');if(!v)return;v.outerHTML=spLagVal(oppen);
 if(oppen){const s=document.querySelector('#nhllag .splag.vald');if(s&&s.scrollIntoView)s.scrollIntoView({block:'nearest'});}
 else{const k=document.querySelector('#nhllag .splvk');if(k&&oppen===false&&spLagFokus)k.focus();}spLagFokus=false;}
let spLagFokus=false;
document.addEventListener('click',e=>{const v=document.querySelector('#nhllag .splv');if(!v)return;
 const b=e.target.closest('[data-splv],[data-splag],[data-splstang]');
 if(b&&b.closest('.splv')){e.preventDefault();e.stopPropagation();const d=b.dataset;
  if(d.splv)spLagRita(!v.classList.contains('oppen'));
  else if(d.splstang!=null&&d.splag==null)spLagRita(false);
  else{SPS.lag=d.splag;SPS.vis=50;spSpara();spLagRita(false);spBodyRita();}return;}
 if(v.classList.contains('oppen')&&!e.target.closest('.splp'))spLagRita(false);},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&document.querySelector('#nhllag .splv.oppen')){spLagFokus=true;spLagRita(false);}});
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
   return `<div class='lgm fb'><span class='lgd'>${lgDag(d)}</span><span class='lgmot'><em>${hm?'hemma':'borta'}</em>${m(mot)}<b>${lgE(mot)}</b></span><span class='lgres'>${gm}–${im}</span><span class='lgr ${r}'>${r}</span>${fakta?`<span class='lgmx'>${fakta}</span>`:''}</div>`;}).join('')+`</div></section>`;
 if((t.spelare||[]).length)h+=`<section class='lgdel'><h3>Bästa spelarna</h3><div class='lglista'><div class='lgsph'><span></span><span>M</span><span>Mål</span><span>Ass</span><span>P</span></div>`+t.spelare.map(p=>{
   const ini=lgE(p.namn.split(' ').map(w=>w[0]).join('').slice(0,2));const foto=p.bild?`<img class='lgfoto' src='${lgE(p.bild)}' alt='' loading='lazy' referrerpolicy='no-referrer' onerror='this.style.visibility="hidden"'>`:`<span class='lgfoto tom'>${ini}</span>`;
   return `<div class='lgsp'><span class='lgpn'>${foto}<span><b>${lgE(p.namn)}</b><small>${LGTYP[p.typ]||lgE(p.typ)}${p.nr?' · '+lgE(p.nr):''}</small></span></span><span>${p.m}</span><span>${p.mal}</span><span>${p.ass}</span><span class='lgp'>${p.mal+p.ass}</span></div>`;}).join('')+`</div></section>`;
 return h;}
function lgFbRita(anim){const box=document.getElementById('fblag');if(!box)return;const l=LS.fliga&&lgLiga(LS.fliga);if(!l){LS.fliga=null;LS.flag=null;}
 box.innerHTML=`<div class='${anim?'lgin':''}${l?' lgsmal':''}'>${!l?lgFbStart():LS.flag?lgFbLag(l,LS.flag):lgFbTabell(l)}</div>`;if(typeof ritaNedr==='function')ritaNedr();}
function lagRita(sp,ff){if(ff!=='lag')return;if(sp==='hockey'){lgNhlRita(false);lgFarsk();}else if(sp==='fotboll')lgFbRita(false);}
document.addEventListener('click',e=>{const b=e.target.closest('[data-nvy],[data-nab],[data-tillbaka],[data-fliga],[data-flag],[data-lvy],[data-slista],[data-ssort],[data-svis],[data-spid],[data-sgrp],[data-sback]');const vy=b&&b.closest('.lagvy');if(!vy)return;
 const d=b.dataset;let fb=false;
 if(d.svis){SPS.vis+=50;spBodyRita();return;}
 if(d.ssort){const c=spKol().find(c=>c.k===d.ssort);if(SPS.sort===d.ssort)SPS.dir=-SPS.dir;else{SPS.sort=d.ssort;SPS.dir=c&&c.upp?1:-1;}SPS.vis=50;spSpara();spBodyRita();return;}
 if(d.sgrp){SPS.grp=d.sgrp;spSpara();lgNhlRita(false);return;}
 if(d.lvy||d.slista||d.spid||d.sback){
  if(d.lvy){SPS.lvy=d.lvy;SPS.pid=null;LS.nlag=null;}
  else if(d.slista){const mv=d.slista==='mv';if((SPS.lista==='mv')!==mv){SPS.sort=mv?'v':'p';SPS.dir=-1;SPS.grp=mv?'g':'p';}
   else if(SPS.lista!==d.slista&&d.slista==='back'&&SPS.sort==='tekn'){SPS.sort='p';SPS.dir=-1;}SPS.lista=d.slista;SPS.vis=50;}
  else if(d.spid){SPS.fran=LS.nlag&&SPS.lvy!=='spelare'?'lag':'spelare';SPS.pid=+d.spid;SPS.ptyp=d.sptyp||'ut';}
  else if(d.sback){SPS.pid=null;}
  spSpara();lsSpara();const ny=!d.slista;lgNhlRita(ny);
  if(ny){const top=vy.getBoundingClientRect().top+window.scrollY-90;if(window.scrollY>top)window.scrollTo({top:Math.max(0,top),behavior:'instant'});}return;}
 if(d.nvy){LS.nvy=d.nvy;}else if(d.nab){LS.nlag=d.nab;}else if(d.fliga){LS.fliga=d.fliga;LS.flag=null;fb=true;}else if(d.flag){LS.flag=d.flag;fb=true;}
 else if(d.tillbaka==='nhl'){LS.nlag=null;}else if(d.tillbaka==='fliga'){LS.fliga=null;LS.flag=null;fb=true;}else if(d.tillbaka==='flag'){LS.flag=null;fb=true;}
 lsSpara();if(fb)lgFbRita(true);else lgNhlRita(!d.nvy);if(!d.nvy){const top=vy.getBoundingClientRect().top+window.scrollY-90;if(window.scrollY>top)window.scrollTo({top:Math.max(0,top),behavior:'instant'});}});
"""
