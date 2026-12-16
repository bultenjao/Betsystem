const {chromium, devices} = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const dir = process.argv[2];
const srv = http.createServer((q,r)=>{let p=path.join(dir, decodeURIComponent(q.url.split('?')[0]));fs.readFile(p,(e,d)=>{if(e){r.writeHead(404);r.end();return;}r.writeHead(200,{'content-type':p.endsWith('.html')?'text/html':'application/json'});r.end(d);});}).listen(8766);
(async()=>{
 const b = await chromium.launch();
 const ctx = await b.newContext({...devices['iPhone 15'], deviceScaleFactor:1});
 const pg = await ctx.newPage();
 for (const [s,f] of JSON.parse(process.argv[3])){
   await pg.goto('http://localhost:8766/index.html');
   await pg.evaluate(x=>localStorage.setItem('betsystem-sport',x), s);
   await pg.goto('http://localhost:8766/index.html#'+f); await pg.waitForTimeout(1200);
   const r = await pg.evaluate(()=>{const ut=[];const sedd=new Set();
     document.querySelectorAll('body *').forEach(e=>{const cs=getComputedStyle(e);if(e.offsetParent===null&&cs.position!=='fixed')return;
       const har=cs.borderTopWidth!=='0px'&&cs.borderLeftWidth!=='0px'&&cs.borderRightWidth!=='0px'||cs.backgroundColor!=='rgba(0, 0, 0, 0)'&&parseFloat(cs.paddingLeft)>=8;
       if(!har)return;const bb=e.getBoundingClientRect();if(bb.width<200||bb.height<30)return;
       const k=e.tagName+'.'+[...e.classList].join('.');const key=k+Math.round(bb.left)+Math.round(bb.width);if(sedd.has(key))return;sedd.add(key);
       ut.push(`${k} L${Math.round(bb.left)} W${Math.round(bb.width)} pad ${cs.paddingTop}/${cs.paddingLeft} mb ${cs.marginBottom} r ${cs.borderRadius}`);});return ut;});
   console.log('==',s,f);console.log(r.join('\n'));
 }
 await b.close(); srv.close();
})();
