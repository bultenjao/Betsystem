const {chromium, devices} = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const dir = process.argv[2];
const srv = http.createServer((q,r)=>{let p=path.join(dir, decodeURIComponent(q.url.split('?')[0]));fs.readFile(p,(e,d)=>{if(e){r.writeHead(404);r.end();return;}r.writeHead(200,{'content-type':p.endsWith('.html')?'text/html':'application/json'});r.end(d);});}).listen(+process.env.PORT||8767);
(async()=>{
 const b = await chromium.launch();
 const ctx = await b.newContext({...devices['iPhone 15'], deviceScaleFactor:1});
 const pg = await ctx.newPage();
 const [s,f,rot] = JSON.parse(process.argv[3]);
 await pg.goto('http://localhost:'+(process.env.PORT||8767)+'/index.html');
 await pg.evaluate(x=>localStorage.setItem('betsystem-sport',x), s);
 await pg.goto('http://localhost:'+(process.env.PORT||8767)+'/index.html#'+f); await pg.waitForTimeout(1500);
 const r = await pg.evaluate((rot)=>{const e=document.querySelector(rot);if(!e)return 'saknas';const ut=[];
   const gå=(n,d)=>{if(d>5)return;for(const c of n.children){const bb=c.getBoundingClientRect();if(bb.width===0)continue;const cs=getComputedStyle(c);
     ut.push(' '.repeat(d*2)+c.tagName+'.'+[...c.classList].join('.')+` L${Math.round(bb.left)} R${Math.round(bb.right)} H${Math.round(bb.height)} p${cs.paddingLeft} m${cs.marginLeft} ${cs.display} gap${cs.gap}`+(c.children.length?'':' "'+c.textContent.trim().slice(0,30)+'"'));gå(c,d+1);}};
   gå(e,0);return ut.join('\n');}, rot);
 console.log(r);
 await b.close(); srv.close();
})();
