from math import exp, factorial
from statistics import NormalDist
def pois(l,k): return exp(-l)*l**k/factorial(k)
def sim(lh,la,name):
    # regulation scores
    ph=pa=pd=0; tot={}
    for h in range(15):
        for a in range(15):
            p=pois(lh,h)*pois(la,a)
            if h>a: ph+=p
            elif a>h: pa+=p
            else: pd+=p
            tot[h+a]=tot.get(h+a,0)+p
    share=lh/(lh+la)
    mlh=ph+pd*share; mla=pa+pd*(1-share)
    def over(x): return sum(v for k,v in tot.items() if k>x)
    # incl OT total: draws add 1 goal (shootout counts as 1 too)
    def over_ot(x): return sum(v for k,v in tot.items() if k>x) + sum(v for k,v in tot.items() if k==int(x) and False)
    tot_ot={}
    for h in range(15):
        for a in range(15):
            p=pois(lh,h)*pois(la,a); k=h+a+(1 if h==a else 0); tot_ot[k]=tot_ot.get(k,0)+p
    o=lambda d,x: sum(v for k,v in d.items() if k>x)
    print(f"{name}: λ {lh:.2f}-{la:.2f} | 1X2 {ph:.3f}/{pd:.3f}/{pa:.3f} fair {1/ph:.2f}/{1/pd:.2f}/{1/pa:.2f} | ML {mlh:.3f}/{mla:.3f} fair {1/mlh:.2f}/{1/mla:.2f}")
    for x in (4.5,5.5,6.5,7.5): print(f"   reg o{x} {o(tot,x):.3f} (fair {1/o(tot,x):.2f}) | inkl OT o{x} {o(tot_ot,x):.3f} (fair {1/o(tot_ot,x):.2f}) u {1/(1-o(tot_ot,x)):.2f}")
    # team totals
    for lam,t in ((lh,'home'),(la,'away')):
        for x in (2.5,3.5):
            p=1-sum(pois(lam,k) for k in range(int(x)+1)); print(f"   {t} reg o{x} {p:.3f} fair {1/p:.2f} / u {1/(1-p):.2f}")
lg=3.13; r=0.5
def rate(gf,ga_opp,home): 
    a=1+(gf/lg-1)*r; d=1+(ga_opp/lg-1)*r; return lg*a*d*(1.03 if home else 0.97)
sim(rate(3.591,2.96,True),rate(3.24,3.909,False),"WSH-FLA")
sim(rate(3.630,2.792,True),rate(4.00,2.259,False),"MIN-COL")
nd=NormalDist
def shots(mu,line,sd=5.3): p=1-nd(mu,sd).cdf(line); return f"mu {mu:.1f} o{line} {p:.3f} fair {1/p:.2f} / u {1/(1-p):.2f}"
s=27.3
print("WSH shots",shots(s*(29.23/s)*(25.36/s)*1.01,26.5)); print("FLA shots",shots(s*(29.08/s)*(26.95/s)*0.99,27.5))
print("WSH+FLA",shots(s*(29.23/s)*(25.36/s)*1.01+s*(29.08/s)*(26.95/s)*0.99,54.5,7.5))
print("MIN shots",shots(s*(28.85/s)*(27.375/s)*1.01,29.5)); print("COL shots",shots(s*(30.42/s)*(25.89/s)*0.99,27.5))
print("MIN+COL",shots(s*(28.85/s)*(27.375/s)*1.01+s*(30.42/s)*(25.89/s)*0.99,57.5,7.5))
