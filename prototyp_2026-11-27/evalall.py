import json, math, glob
from statistics import NormalDist
T='/tmp/claude-tool-results/fd1c2206-45b7-591d-8b47-21e491788884/'
def load_partial(p):
    t=json.load(open(p))[0]['text']; s=t[t.index('{"betOffers":[')+14:]
    dec=json.JSONDecoder(); i=0; out=[]
    while i<len(s):
        try: o,j=dec.raw_decode(s,i)
        except Exception: break
        out.append(o); i=j
        while i<len(s) and s[i] in ', ': i+=1
    return out
offers=[]
for f in ['toolu_01VWR1GoM4cotxtXtsz4fcAG-7569925c.json','toolu_01HFsvt3vvMtyv8J3jxJVdg7-3b81b573.json','toolu_01NjDMaYqCUodZHcGvsU5365-807a44b2.json','toolu_013YjSXEGQ9wo8wtorYjt14w-0c6d10ba.json','toolu_013xLkCE8yHYg3wdzkWdZdiT-1d0c0deb.json','toolu_01S7gJoXduppt3ZJAkFB2wha-44335e62.json','toolu_01XATvbPqkUBmQz9keSZTfpS-657ac93c.json']:
    offers+=load_partial(T+f)
for f in ['data/wsh_fla.json','data/min_col.json']:
    offers+=json.load(open(f))['betOffers']
rows=[]
for o in offers:
    for x in o['outcomes']:
        if x.get('status')!='OPEN': continue
        rows.append((o['eventId'],o['criterion']['label'],x.get('participant',''),x['label'],x.get('line',0)/1000,x['odds']/1000))
# manual: STL-DAL (1028450715) and CHI-NYR (1028410145) type 6 key lines
M=[(1028450715,'Antal mål - Ordinarie tid','', 'Över',5.5,1.83),(1028450715,'Antal mål - Ordinarie tid','','Under',5.5,2.00),
 (1028450715,'Antal mål - Inklusive förlängning och straffläggning','','Över',5.5,1.82),(1028450715,'Antal mål - Inklusive förlängning och straffläggning','','Under',5.5,1.98),
 (1028450715,'Antal mål - Inklusive förlängning och straffläggning','','Under',6.5,1.64),(1028450715,'Antal mål - Ordinarie tid','','Under',6.5,1.49),(1028450715,'Antal mål - Ordinarie tid','','Över',4.5,1.44),
 (1028450715,'Antal mål för St Louis Blues - Ordinarie tid','','Över',2.5,1.86),(1028450715,'Antal mål för St Louis Blues - Ordinarie tid','','Under',2.5,1.87),(1028450715,'Antal mål för St Louis Blues - Ordinarie tid','','Över',1.5,1.27),
 (1028450715,'Antal mål för Dallas Stars - Ordinarie tid','','Över',2.5,1.60),(1028450715,'Antal mål för Dallas Stars - Ordinarie tid','','Under',2.5,2.23),(1028450715,'Antal mål för Dallas Stars - Ordinarie tid','','Under',3.5,1.49),(1028450715,'Antal mål för Dallas Stars - Ordinarie tid','','Över',1.5,1.18),
 (1028450715,'Antal skott på mål - Inklusive förlängning','','Över',53.5,1.92),(1028450715,'Antal skott på mål - Inklusive förlängning','','Under',53.5,1.78),
 (1028450715,'Antal skott på mål av Dallas Stars - Inklusive förlängning','','Över',26.5,1.79),(1028450715,'Antal skott på mål av Dallas Stars - Inklusive förlängning','','Under',26.5,1.90),
 (1028450715,'Antal skott på mål av St Louis Blues - Inklusive förlängning','','Över',25.5,1.78),(1028450715,'Antal skott på mål av St Louis Blues - Inklusive förlängning','','Under',25.5,1.91),
 (1028450715,'Antal mål i numerärt överläge av St Louis Blues - inklusive förlängning','','Över',0.5,1.90),(1028450715,'Antal mål i numerärt överläge av St Louis Blues - inklusive förlängning','','Under',0.5,1.79),
 (1028450715,'Antal mål i numerärt överläge av Dallas Stars - inklusive förlängning','','Över',0.5,1.80),(1028450715,'Antal mål i numerärt överläge av Dallas Stars - inklusive förlängning','','Under',0.5,1.89),
 (1028450715,'Antal mål i numerärt överläge - inklusive förlängning','','Över',1.5,2.25),(1028450715,'Antal mål i numerärt överläge - inklusive förlängning','','Under',1.5,1.57),
 (1028410145,'Antal mål - Ordinarie tid','','Över',5.5,1.70),(1028410145,'Antal mål - Ordinarie tid','','Under',5.5,2.18),(1028410145,'Antal mål - Inklusive förlängning och straffläggning','','Över',6.5,2.10),(1028410145,'Antal mål - Inklusive förlängning och straffläggning','','Under',6.5,1.74),
 (1028410145,'Antal mål för NY Rangers - Ordinarie tid','','Över',2.5,1.42),(1028410145,'Antal mål för NY Rangers - Ordinarie tid','','Över',3.5,2.04),(1028410145,'Antal mål för NY Rangers - Ordinarie tid','','Under',3.5,1.71),
 (1028410145,'Antal mål för Chicago Blackhawks - Ordinarie tid','','Över',1.5,1.30),(1028410145,'Antal mål för Chicago Blackhawks - Ordinarie tid','','Över',2.5,1.93),(1028410145,'Antal mål för Chicago Blackhawks - Ordinarie tid','','Under',2.5,1.79),
 (1028410145,'Antal skott på mål av NY Rangers - Inklusive förlängning','','Över',27.5,1.88),(1028410145,'Antal skott på mål av NY Rangers - Inklusive förlängning','','Under',27.5,1.81),
 (1028410145,'Antal skott på mål av Chicago Blackhawks - Inklusive förlängning','','Över',25.5,1.97),(1028410145,'Antal skott på mål av Chicago Blackhawks - Inklusive förlängning','','Under',25.5,1.74),
 (1028410145,'Antal skott på mål - Inklusive förlängning','','Över',52.5,1.81),(1028410145,'Antal skott på mål - Inklusive förlängning','','Under',52.5,1.89),
 (1028410145,'Antal mål i numerärt överläge av NY Rangers - inklusive förlängning','','Över',0.5,1.70),(1028410145,'Antal mål i numerärt överläge av NY Rangers - inklusive förlängning','','Under',0.5,2.02),
 (1028410145,'Antal mål i numerärt överläge av Chicago Blackhawks - inklusive förlängning','','Över',0.5,2.06),(1028410145,'Antal mål i numerärt överläge av Chicago Blackhawks - inklusive förlängning','','Under',0.5,1.67),
 (1028410145,'Antal mål i numerärt överläge - inklusive förlängning','','Över',1.5,2.25),(1028410145,'Antal mål i numerärt överläge - inklusive förlängning','','Under',1.5,1.56)]
rows+=M
rows=list(dict.fromkeys(rows))
# team stats: gf, ga, sf, sa, pp, pk
S={'Washington Capitals':(3.591,3.909,29.23,26.95,.2295,.75),'Florida Panthers':(3.24,2.96,29.08,25.36,.2396,.854),
'Minnesota Wild':(3.630,2.259,28.85,25.89,.2526,.7875),'Colorado Avalanche':(4.0,2.792,30.42,27.375,.241,.819),
'St Louis Blues':(3.28,3.16,26.96,29.76,.2121,.8358),'Dallas Stars':(2.667,2.375,25.71,24.375,.2105,.8916),
'Tampa Bay Lightning':(3.542,2.917,29.125,25.375,.2179,.7333),'Ottawa Senators':(3.154,2.923,26.54,26.31,.125,.7528),
'Columbus Blue Jackets':(2.435,3.174,27.35,28.17,.1818,.7344),'Detroit Red Wings':(2.625,2.917,27.79,26.25,.2121,.7164),
'Philadelphia Flyers':(2.593,3.481,24.37,27.81,.1744,.7711),'Vancouver Canucks':(2.741,4.407,22.78,31.04,.2143,.6047),
'Anaheim Ducks':(3.692,3.654,26.31,25.73,.3373,.7582),'Los Angeles Kings':(2.682,3.227,27.23,27.64,.2174,.7042),
'San José Sharks':(2.519,3.667,27.22,30.63,.2079,.7312),'Vegas Golden Knights':(3.385,2.885,29.46,25.62,.275,.7937),
'Chicago Blackhawks':(2.68,3.84,23.64,30.56,.2254,.8049),'NY Rangers':(2.917,2.833,26.17,27.17,.2029,.9028)}
EV={1028450715:('St Louis Blues','Dallas Stars'),1028450702:('Tampa Bay Lightning','Ottawa Senators'),1028410133:('Columbus Blue Jackets','Detroit Red Wings'),
1028450704:('Philadelphia Flyers','Vancouver Canucks'),1028450713:('Anaheim Ducks','Los Angeles Kings'),1028450712:('San José Sharks','Vegas Golden Knights'),
1028410145:('Chicago Blackhawks','NY Rangers'),1028450703:('Washington Capitals','Florida Panthers'),1028450714:('Minnesota Wild','Colorado Avalanche')}
lg=3.13; ls=27.3
def pois(l,k): return math.exp(-l)*l**k/math.factorial(k)
def rate(gf,ga,home): return lg*(1+(gf/lg-1)*.5)*(1+(ga/lg-1)*.5)*(1.03 if home else 0.97)
res=[]
for eid,(h,a) in EV.items():
    H,A=S[h],S[a]
    lh,la=rate(H[0],A[1],1),rate(A[0],H[1],0)
    Mx={}
    for i in range(13):
        for j in range(13): Mx[(i,j)]=pois(lh,i)*pois(la,j)*(1.30 if i==j else 1)
    z=sum(Mx.values()); Mx={k:v/z for k,v in Mx.items()}
    pr=lambda f: sum(v for (i,j),v in Mx.items() if f(i,j))
    pd=pr(lambda i,j:i==j); sh=lh/(lh+la)
    sh_h=ls*(H[2]/ls)*(A[3]/ls)*1.01; sh_a=ls*(A[2]/ls)*(H[3]/ls)*0.99
    pp_h=3.0*H[4]*((1-A[5])/0.21); pp_a=3.0*A[4]*((1-H[5])/0.21)
    for (e,c,part,lab,ln,odds) in rows:
        if e!=eid or 'eriod' in c or '0:00' in c or 'Först' in c or 'Nästa' in c or '3UP' in c: continue
        p=None; reg=('Ordinarie' in c)
        if c=='Match Odds - Ordinarie tid':
            p={'1':pr(lambda i,j:i>j),'X':pd,'2':pr(lambda i,j:j>i)}.get(lab)
        elif c=='Inklusive förlängning och straffläggning':
            ph=pr(lambda i,j:i>j)+pd*sh
            p=ph if part==h else (1-ph if part==a else None)
        elif c=='Pengarna tillbaka vid oavgjort - Ordinarie tid':
            ph=pr(lambda i,j:i>j)/(1-pd); p=ph if lab=='1' else 1-ph
        elif c.startswith('Antal mål - '):
            ot='Inklusive' in c
            po=sum(v for (i,j),v in Mx.items() if i+j+(1 if (ot and i==j) else 0)>ln)
            p=po if lab=='Över' else 1-po
        elif c.startswith('Antal mål för') and reg:
            home=h in c; po=pr(lambda i,j:(i if home else j)>ln); p=po if lab=='Över' else 1-po
        elif c.startswith('Antal skott på mål'):
            if ' av ' in c: mu=sh_h if h in c else sh_a; sd=5.3
            else: mu=sh_h+sh_a; sd=7.5
            po=1-NormalDist(mu,sd).cdf(ln); p=po if lab=='Över' else 1-po
        elif 'numerärt överläge' in c:
            if ' av ' in c: lam=pp_h if h in c else pp_a
            else: lam=pp_h+pp_a
            po=1-sum(pois(lam,k) for k in range(int(ln+0.5))); p=po if lab=='Över' else 1-po
        if p and 0.02<p<0.98:
            res.append((p*odds-1,f"{h.split()[-1]}-{a.split()[-1]}",c.replace(' - Inklusive förlängning och straffläggning',' inkl OT').replace(' - Ordinarie tid',' ord').replace(' - Inklusive förlängning',' inkl OT').replace(' - inklusive förlängning',''),part,lab,ln,odds,1/p,p))
res.sort(reverse=True)
import pickle; pickle.dump(res,open('res.pkl','wb'))
for r in res[:45]: print(f"EV {r[0]:+.2f} | {r[1]} | {r[2]} {r[3]} {r[4]} {r[5]} @{r[6]} | fair {r[7]:.2f} p {r[8]:.2f}")
