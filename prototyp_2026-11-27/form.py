import pickle, math
L={ # name: (L10 shots newest first)
'Justin Sourdif':[1,0,1,0,1,0,1,1,2,2],'Jackson LaCombe':[1,1,1,3,2,0,0,2,1,2],'Gabriel Landeskog':[0,1,0,4,4,1,5,0,0,1],
'Ryan Donato':[3,0,3,0,2,1,3,0,0,0],'Alex Killorn':[1,2,2,1,0,1,0,1,0,3],'Sam Rinzel':[3,2,6,2,1,2,1,1,4,2],
'Cam Fowler':[0,1,0,1,0,0,1,2,2,0],'Valeri Nichushkin':[1,4,3,0,0,4,0,1,1,3],'Sean Monahan':[0,3,0,1,1,0,1,0,1,1],
'Dmitry Orlov':[1,2,1,0,1,2,1,2,1,0],'Pavel Buchnevich':[1,1,2,1,1,2,3,3,1,3],'Porter Martone':[1,0,4,2,0,1,4,2,1,1],
'Rasmus Andersson':[0,2,5,2,3,0,0,4,3,2],'Brandt Clarke':[1,2,0,1,2,3,1,0,1,0],'Travis Sanheim':[1,1,2,2,2,1,3,1,0,3],
'Ivar Stenberg':[1,1,2,1,1,2,4,4,2,0],'Jake Sanderson':[0,2,0,0,2,5,2,5,1,1],'Ryan Hartman':[1,2,0,2,1,4,0,2,0,1],
'Boone Jenner':[3,2,1,4,4,0,1,0,1,2],'Robert Thomas':[2,2,2,2,2,1,0,2,0,4],'Alex Ovechkin':[1,1,3,1,4,2,0,3,2,2],
'Roger McQueen':[0,0,2,5,1],'Anton Frondell':[1,1,2,2,0,0,1,2,2,9],'Denver Barkey':[1,0,1,3,2,0,3,0,2,1],
'Nicolas Roy':[2,4,1,1,1,0,1,1,1,0],'Zeev Buium':[5,0,0,0,0,1,1,2,2,0],'Linus Karlsson':[4,2,0,0,1,7,3,0,3,1],
'Erik Haula':[0,2,0,1,0,1,0,2,2,4],'Mika Zibanejad':[1,4,2,3,2,1,1,2,1,5],'Shane Pinto':[2,4,2,0,3,1,2,2,1,3],
'Claude Giroux':[1,1,3,0,2,1,3,1,3,3],'Noah Cates':[2,3,1,3,1,1,1,0,1,1],'Wyatt Johnston':[2,3,4,2,3,1,4,5,3,2],
'Seth Jones':[3,0,1,2,4,2,0,3,1,4],'Lucas Raymond':[3,0,1,2,3,2,2,3,5,2],
'Brandon Hagel':[3,4,6,5,3,0,3,1,3,5],'Sam Reinhart':[6,1,2,2,4,4,3,3,2,6],'Anton Lundell':[4,0,2,2,1,3,2,5,0,1],
'Mitch Marner':[4,4,3,3,3,1,3,3,3,3],'Tyler Seguin':[4,1,1,1,3,3,6,2,3,1]}
SA={'WSH':26.95,'FLA':25.36,'MIN':25.89,'COL':27.375,'STL':29.76,'DAL':24.375,'TBL':25.375,'OTT':26.31,'CBJ':28.17,'DET':26.25,'PHI':27.81,'VAN':31.04,'ANA':25.73,'LAK':27.64,'SJS':30.63,'VGK':25.62,'CHI':30.56,'NYR':27.17}
G={'wsh_fla':('WSH','FLA'),'min_col':('MIN','COL'),'stl_dal':('STL','DAL'),'tbl_ott':('TBL','OTT'),'cbj_det':('CBJ','DET'),'phi_van':('PHI','VAN'),'ana_lak':('ANA','LAK'),'sjs_vgk':('SJS','VGK'),'chi_nyr':('CHI','NYR')}
def nb_ge(mu,k,disp=1.25):
    p=1/disp; r=mu*p/(1-p); cdf=0
    for x in range(k): cdf+=math.exp(math.lgamma(x+r)-math.lgamma(r)-math.lgamma(x+1)+r*math.log(p)+x*math.log(1-p))
    return 1-cdf
r=pickle.load(open('props_res.pkl','rb'))
out=[]
for x in r:
    if x[4]!='skott' or x[3] not in L: continue
    ev0,g,team,name,m,lab,ln,odds,fair0,gp,spg=x
    l=L[name]; l10=sum(l)/len(l); l5=sum(l[:5])/min(5,len(l))
    h,a=G[g]; opp=a if team==h else h
    mu=(0.6*spg+0.4*l10)*SA[opp]/27.3
    k=int(ln+0.5); pr=nb_ge(mu,k); p=pr if lab=='Över' else 1-pr
    hit10=sum((s>=k) if lab=='Över' else (s<k) for s in l); hit5=sum((s>=k) if lab=='Över' else (s<k) for s in l[:5])
    out.append((p*odds-1,g,team,name,lab,ln,odds,1/p,spg,l10,l5,hit10,len(l),hit5))
out.sort(reverse=True)
pickle.dump(out,open('form_res.pkl','wb'))
for o in out: print(f"EV {o[0]:+.2f} | {o[1]} {o[2]} {o[3]} {o[4]} {o[5]} @{o[6]} fair {o[7]:.2f} | säsong {o[8]:.2f} L10 {o[9]:.1f} L5 {o[10]:.1f} | träff L10 {o[11]}/{o[12]} L5 {o[13]}/5")
