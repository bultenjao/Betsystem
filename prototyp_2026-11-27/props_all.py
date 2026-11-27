import json, math, csv, unicodedata
def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c)).lower().replace('.','').replace("'",'').strip()
P={}
for r in csv.DictReader(open('players.csv')): P[(r['team'],norm(r['name']))]=r
SA={'WSH':26.95,'FLA':25.36,'MIN':25.89,'COL':27.375,'STL':29.76,'DAL':24.375,'TBL':25.375,'OTT':26.31,'CBJ':28.17,'DET':26.25,'PHI':27.81,'VAN':31.04,'ANA':25.73,'LAK':27.64,'SJS':30.63,'VGK':25.62,'CHI':30.56,'NYR':27.17}
GA={'WSH':3.909,'FLA':2.96,'MIN':2.259,'COL':2.792,'STL':3.16,'DAL':2.375,'TBL':2.917,'OTT':2.923,'CBJ':3.174,'DET':2.917,'PHI':3.481,'VAN':4.407,'ANA':3.654,'LAK':3.227,'SJS':3.667,'VGK':2.885,'CHI':3.84,'NYR':2.833}
G={'wsh_fla':('WSH','FLA'),'min_col':('MIN','COL'),'stl_dal':('STL','DAL'),'tbl_ott':('TBL','OTT'),'cbj_det':('CBJ','DET'),'phi_van':('PHI','VAN'),'ana_lak':('ANA','LAK'),'sjs_vgk':('SJS','VGK'),'chi_nyr':('CHI','NYR')}
def nb_ge(mu,k,disp=1.25):
    p=1/disp; r=mu*p/(1-p); cdf=0
    for x in range(k): cdf+=math.exp(math.lgamma(x+r)-math.lgamma(r)-math.lgamma(x+1)+r*math.log(p)+x*math.log(1-p))
    return 1-cdf
def pois_ge(l,k): return 1-sum(math.exp(-l)*l**x/math.factorial(x) for x in range(k))
res=[]
for g,(h,a) in G.items():
    d=json.load(open(f'data/{g}.json'))
    for o in d['betOffers']:
        if o['betOfferType']['id']!=127: continue
        c=o['criterion']['label']
        for x in o['outcomes']:
            if x.get('status')!='OPEN': continue
            nm=norm(x.get('participant',''))
            team=h if (h,nm) in P else (a if (a,nm) in P else None)
            if not team: continue
            r=P[(team,nm)]; gp=int(r['gp']); opp=a if team==h else h
            if gp<10: continue
            odds=x['odds']/1000; ln=x.get('line',0)/1000; lab=x['label']
            if c.startswith('Spelares skott'):
                mu=int(r['s'])/gp*SA[opp]/27.3; pr=nb_ge(mu,int(ln+0.5)); p=pr if lab=='Över' else 1-pr; m='skott'
            elif c.startswith('Spelare som gör minst 1 poäng') or c.startswith('Spelare som gör minst 1 assist') or c.startswith('Målskytt'):
                col='p' if 'poäng' in c else ('a' if 'assist' in c else 'g'); prior={'p':0.55,'a':0.35,'g':0.22}[col]
                gf=1+(GA[opp]/3.13-1)*.5
                rate=(int(r[col])+prior*10)/(gp+10)*gf; pr=pois_ge(rate,1); p=pr if lab=='Ja' else 1-pr; m={'p':'1+ poäng','a':'1+ assist','g':'målskytt'}[col]
            else: continue
            res.append((p*odds-1,g,team,r['name'],m,lab,ln,odds,1/p,gp,int(r['s'])/gp))
res.sort(reverse=True)
import pickle; pickle.dump(res,open('props_res.pkl','wb'))
for x in res[:40]:
    if x[4]=='målskytt': continue
    print(f"EV {x[0]:+.2f} | {x[1]} {x[2]} {x[3]} | {x[4]} {x[5]} {x[6]} @{x[7]} | fair {x[8]:.2f} | GP {x[9]} skott/m {x[10]:.2f}")
