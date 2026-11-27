import json, math, csv, unicodedata, sys
sys.path.insert(0,'.')
from logs import LOGS, SEASON_TOI
from statistics import NormalDist
D='/home/claude/odds/'
def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c)).lower().replace('.','').replace("'",'').strip()
# team: gp, gf/g, ga/g, sf/g, sa/g, pp%, pk%, ppOpp, timesSH, L10gf, L10ga
T={
'WSH':(22,3.591,3.909,29.23,26.95,.2295,.75,61,72,36,49),'FLA':(25,3.24,2.96,29.08,25.36,.2396,.8542,96,96,34,30),
'MIN':(27,3.630,2.259,28.85,25.89,.2526,.7875,95,80,42,24),'COL':(24,4.0,2.792,30.42,27.375,.241,.8194,83,72,37,24),
'TBL':(24,3.542,2.917,29.125,25.375,.2179,.7333,78,60,33,26),'OTT':(26,3.154,2.923,26.54,26.31,.125,.7528,96,89,32,25),
'CBJ':(23,2.435,3.174,27.35,28.17,.1818,.7344,55,64,22,33),'DET':(24,2.625,2.917,27.79,26.25,.2121,.7164,66,67,24,29),
'PHI':(27,2.593,3.481,24.37,27.81,.1744,.7711,86,83,33,37),'VAN':(27,2.741,4.407,22.78,31.04,.2143,.6047,84,86,24,42),
'ANA':(26,3.692,3.654,26.31,25.73,.3373,.7582,83,91,37,34),'LAK':(22,2.682,3.227,27.23,27.64,.2174,.7042,69,71,26,29),
'SJS':(27,2.519,3.667,27.22,30.63,.2079,.7312,101,93,27,40),'VGK':(26,3.385,2.885,29.46,25.62,.275,.7937,80,63,35,31),
'CHI':(25,2.68,3.84,23.64,30.56,.2254,.8049,71,82,34,39),'NYR':(24,2.917,2.833,26.17,27.17,.2029,.9028,69,72,26,26)}
# startmålvakter: (sv%, GP)
GOALIE={'WSH':(.878,14),'FLA':(.894,13),'TBL':(.897,18),'OTT':(.935,14),'CBJ':(.875,10),'DET':(.930,10),'PHI':(.874,13),'VAN':(.811,9),
'ANA':(.887,6),'LAK':(.891,14),'SJS':(.889,17),'VGK':(.898,12),'MIN':(.920,23),'COL':(.910,17),'CHI':(.891,20),'NYR':(.909,16)}
# skador: anfallsmultiplikator (bara den del som inte redan syns i säsongssiffrorna)
INJ={'COL':0.93,'MIN':0.97,'CHI':0.97,'ANA':0.96,'VAN':0.96,'WSH':0.99}
GAMES={'wsh_fla':('WSH','FLA'),'min_col':('MIN','COL'),'tbl_ott':('TBL','OTT'),'cbj_det':('CBJ','DET'),'phi_van':('PHI','VAN'),'ana_lak':('ANA','LAK'),'sjs_vgk':('SJS','VGK'),'chi_nyr':('CHI','NYR')}
FULL={'WSH':'Washington Capitals','FLA':'Florida Panthers','MIN':'Minnesota Wild','COL':'Colorado Avalanche','TBL':'Tampa Bay Lightning','OTT':'Ottawa Senators','CBJ':'Columbus Blue Jackets','DET':'Detroit Red Wings','PHI':'Philadelphia Flyers','VAN':'Vancouver Canucks','ANA':'Anaheim Ducks','LAK':'Los Angeles Kings','SJS':'San José Sharks','VGK':'Vegas Golden Knights','CHI':'Chicago Blackhawks','NYR':'NY Rangers'}
LS=27.3; LSH=3.13/27.3; GSV=.897
def pois(l,k): return math.exp(-l)*l**k/math.factorial(k)
def team_lams(h,a):
    out=[]
    for t,o,home in ((h,a,1),(a,h,0)):
        A,B=T[t],T[o]
        shots=LS*(A[3]/LS)*(B[4]/LS)*(1.01 if home else 0.99)
        sh=LSH*(1+((A[1]/A[3])/LSH-1)*0.35)
        sv,gp=GOALIE[o]; w=gp/(gp+20); svr=GSV+(sv-GSV)*w; gfac=(1-svr)/(1-GSV)
        form=(0.7+0.3*(A[9]/10)/A[1])
        lam=shots*sh*gfac*form*INJ.get(t,1)*(1.02 if home else 0.98)
        out.append((lam,shots))
    return out
def pp_lam(t,o):
    A,B=T[t],T[o]
    opps=0.5*(A[7]/A[0]+B[8]/B[0])
    pp=.21+(A[5]-.21)*.5; pk=.79+(B[6]-.79)*.5
    return opps*pp*((1-pk)/0.21)
def nb_ge(mu,k,disp):
    if disp<=1.01: return 1-sum(pois(mu,x) for x in range(k))
    p=1/disp; r=mu*p/(1-p); c=0
    for x in range(k): c+=math.exp(math.lgamma(x+r)-math.lgamma(r)-math.lgamma(x+1)+r*math.log(p)+x*math.log(1-p))
    return 1-c
def toi(s): m,sec=s.split(':'); return int(m)*60+int(sec)
P={}
for r in csv.DictReader(open(D+'players.csv')): P[(r['team'],norm(r['name']))]=r
LN={norm(k):v for k,v in LOGS.items()}
res=[]
for g,(h,a) in GAMES.items():
    d=json.load(open(D+f'data/{g}.json'))
    (lh,sh_h),(la,sh_a)=team_lams(h,a)
    M={}
    for i in range(13):
        for j in range(13): M[(i,j)]=pois(lh,i)*pois(la,j)*(1.30 if i==j else 1)
    z=sum(M.values()); M={k:v/z for k,v in M.items()}
    pr=lambda f: sum(v for (i,j),v in M.items() if f(i,j))
    pd=pr(lambda i,j:i==j)
    pph,ppa=pp_lam(h,a),pp_lam(a,h)
    H,A=FULL[h],FULL[a]
    for o in d['betOffers']:
        c=o['criterion']['label']; bt=o['betOfferType']['id']
        if 'eriod' in c or '0:00' in c or 'Först' in c or 'Nästa' in c or '3UP' in c: continue
        for x in o['outcomes']:
            if x.get('status')!='OPEN': continue
            odds=x['odds']/1000; ln=x.get('line',0)/1000; lab=x['label']; part=x.get('participant','')
            p=None; kind='LAG'; desc=f"{c} {part} {lab} {ln if ln else ''}"
            if bt==127 and c.startswith('Spelares skott'):
                nm=norm(part); team=h if (h,nm) in P else (a if (a,nm) in P else None)
                if not team or nm not in LN: continue
                r=P[(team,nm)]; gp=int(r['gp']); opp=a if team==h else h
                shots,ts=LN[nm]; tl=[toi(s) for s in ts.split(',')]
                l10rate=sum(shots)/sum(tl)*3600
                stoi=SEASON_TOI.get(r['name'], sum(tl)/len(tl))
                srate=int(r['s'])/gp/stoi*3600
                rate=0.6*srate+0.4*l10rate
                ptoi=sum(tl[:5])/min(5,len(tl))/60
                mu=rate*ptoi/60*(T[opp][4]/LS)
                m=sum(shots)/len(shots); var=sum((s-m)**2 for s in shots)/max(1,len(shots)-1)
                disp=max(1.0,0.5*1.25+0.5*(var/m if m>0 else 1.25))
                k=int(ln+0.5); po=nb_ge(mu,k,disp); p=po if lab=='Över' else 1-po
                hit=sum((s>=k) if lab=='Över' else (s<k) for s in shots); hit5=sum((s>=k) if lab=='Över' else (s<k) for s in shots[:5])
                kind='SPELARE'; desc=f"{r['name']} ({team}) skott {lab} {ln}  [mu {mu:.2f}, istid {ptoi:.1f} min, L10 {hit}/{len(shots)}, L5 {hit5}/5]"
            elif c=='Match Odds - Ordinarie tid' or c=='Pengarna tillbaka vid oavgjort - Ordinarie tid' or c=='Inklusive förlängning och straffläggning':
                continue
            elif c.startswith('Antal mål - '):
                ot='Inklusive' in c
                po=sum(v for (i,j),v in M.items() if i+j+(1 if (ot and i==j) else 0)>ln); p=po if lab=='Över' else 1-po
            elif c.startswith('Antal mål för') and 'Ordinarie' in c:
                home=H in c; po=pr(lambda i,j:(i if home else j)>ln); p=po if lab=='Över' else 1-po
            elif c.startswith('Antal skott på mål'):
                if ' av ' in c: mu=sh_h if H in c else sh_a; sd=5.3
                else: mu=sh_h+sh_a; sd=7.5
                po=1-NormalDist(mu,sd).cdf(ln); p=po if lab=='Över' else 1-po
            elif 'numerärt överläge' in c and bt==6:
                lam=(pph if H in c else ppa) if ' av ' in c else pph+ppa
                po=1-sum(pois(lam,kk) for kk in range(int(ln+0.5))); p=po if lab=='Över' else 1-po
            elif c.startswith('Båda lagen gör mål - Ordinarie'):
                pb=pr(lambda i,j:i>0 and j>0); p=pb if lab=='Ja' else 1-pb
            elif c=='Match som går till förlängning':
                p=pd if lab=='Ja' else 1-pd
            if p and 0.03<p<0.97:
                res.append((p*odds-1,g,kind,desc,odds,1/p,p))
    print(f"{g}: väntade mål {H} {lh:.2f} - {la:.2f} {A} | skott {sh_h:.1f}-{sh_a:.1f} | PP-mål {pph:.2f}-{ppa:.2f}")
import pickle; pickle.dump(res,open('res_v2.pkl','wb'))
