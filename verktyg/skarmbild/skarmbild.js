// node sk2.js <dir> <ut.png> <sport> <flik> <js-steg> [css-fil]
const {chromium, devices} = require('playwright');
const http = require('http'), https=require('https'), fs = require('fs'), path = require('path');
const [dir, ut, sport, flik, steg, cssfil] = process.argv.slice(2);
const cache={};
const srv = http.createServer((q,r)=>{const u=q.url.split('?')[0];
 if(u.startsWith('/nhl/')){const mal='https://api-web.nhle.com/v1/'+q.url.slice(5);
   if(cache[mal]){r.writeHead(200,{'content-type':'application/json'});r.end(cache[mal]);return;}
   https.get(mal,{headers:{'user-agent':'Mozilla/5.0'}},x=>{if(x.statusCode>=300&&x.statusCode<400&&x.headers.location){https.get(x.headers.location.startsWith('http')?x.headers.location:'https://api-web.nhle.com'+x.headers.location,{headers:{'user-agent':'Mozilla/5.0'}},y=>{let d='';y.on('data',c=>d+=c);y.on('end',()=>{cache[mal]=d;r.writeHead(y.statusCode,{'content-type':'application/json'});r.end(d);});});return;}
     let d='';x.on('data',c=>d+=c);x.on('end',()=>{cache[mal]=d;r.writeHead(x.statusCode,{'content-type':'application/json'});r.end(d);});}).on('error',()=>{r.writeHead(502);r.end();});return;}
 let p=path.join(dir, decodeURIComponent(u));fs.readFile(p,(e,d)=>{if(e){r.writeHead(404);r.end();return;}
   if(p.endsWith('.html')&&cssfil){d=d.toString().replace('</head>','<style>'+fs.readFileSync(cssfil,'utf8')+'</style></head>');}
   r.writeHead(200,{'content-type':p.endsWith('.html')?'text/html':'application/json'});r.end(d);});}).listen(+process.env.PORT||8768);
(async()=>{
 const b = await chromium.launch();
 const ctx = await b.newContext({...devices['iPhone 15'], deviceScaleFactor:1});
 const pg = await ctx.newPage(); if(process.env.KLOCKA) await pg.clock.setSystemTime(new Date(process.env.KLOCKA)); pg.on('pageerror',e=>console.log('FEL',e.message));
 await pg.goto('http://localhost:'+(process.env.PORT||8768)+'/index.html');
 await pg.evaluate(x=>localStorage.setItem('betsystem-sport',x), sport);
 await pg.goto('http://localhost:'+(process.env.PORT||8768)+'/index.html#'+flik); await pg.waitForTimeout(4000);
 if(steg){const res=await pg.evaluate(steg); if(res)console.log(res); await pg.waitForTimeout(3500);}
 await pg.screenshot({path:ut, fullPage:true});
 await b.close(); srv.close();
})();
