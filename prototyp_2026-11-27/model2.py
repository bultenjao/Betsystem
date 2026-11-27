exec(open('model.py').read().split("lg=3.13")[0])
lg=3.13; r=0.5
def rate(gf,ga_opp,home):
    a=1+(gf/lg-1)*r; d=1+(ga_opp/lg-1)*r; return lg*a*d*(1.03 if home else 0.97)
sim(rate(2.519,2.885,True),rate(3.385,3.667,False),"SJS-VGK")
sim(rate(2.68,2.833,True),rate(2.917,3.84,False),"CHI-NYR")
from statistics import NormalDist as nd
def shots(mu,line,sd=5.3): p=1-nd(mu,sd).cdf(line); return f"mu {mu:.1f} o{line} {p:.3f} fair {1/p:.2f} / u {1/(1-p):.2f}"
s=27.3
sj=s*(27.22/s)*(25.62/s)*1.01; vg=s*(29.46/s)*(30.63/s)*0.99
ch=s*(23.64/s)*(27.17/s)*1.01; ny=s*(26.17/s)*(30.56/s)*0.99
print("SJS",shots(sj,25.5)); print("VGK mu",round(vg,1)); print("SJS+VGK",shots(sj+vg,55.5,7.5))
print("CHI",shots(ch,25.5)); print("NYR",shots(ny,27.5)); print("CHI+NYR",shots(ch+ny,52.5,7.5))
