"""Is the quick fight model too sure? Teaching players only: did fights end as often won as it says? Slope 1 = right, below = too sure."""
import sys
import collections, numpy as np
from sklearn.linear_model import LogisticRegression
from tune import *
G,o=load(); price=costs.load("/data"); table=s.trait_table(G); q=s.Quick(Explainer("/data").model,table)
rows=[(r["r"],r["me"],r["op"],r["won"],g["player"]) for g in G for r in g["rounds"] if r["kind"]=="PVP" and s.known(r) and s.real_round(r["r"]) and r["won"] is not None and r["op"] and len(r["op"])>=len(r["me"])-1]
p=np.clip([z[0] for z in q([x[:3] for x in rows])],1e-4,1-1e-4); x=np.log(p/(1-p)); y=np.array([r[3] for r in rows]); st=np.array([int(r[0][0]) for r in rows]); who=np.array([r[4] for r in rows])
def fit(m):
    f=LogisticRegression(C=1e6).fit(x[m][:,None],y[m]); return f.coef_[0,0],f.intercept_[0]
print("fights with both boards nearly whole",len(rows)); rng=np.random.default_rng(1); names=np.unique(who)
def boot(m):
    v=[]
    for _ in range(300):
        i=np.concatenate([np.where((who==w)&m)[0] for w in rng.choice(names,len(names))])
        v.append(fit(i)[0])
    return np.percentile(v,[2.5,97.5]).round(2)
for k in (2,3,4,5,6):
    m=st==k; b,a=fit(m); print("stage",k,m.sum(),"slope",round(b,2),boot(m),"offset",round(a,2),"sd of the log odds",x[m].std().round(2))
m=st>0; b,a=fit(m); print("all slope",round(b,2),boot(m),"offset",round(a,2))
for lo in np.arange(0,1,.1):
    m=(p>=lo)&(p<lo+.1); print(f"said {lo:.1f}-{lo+.1:.1f}: {m.sum()} fights, said {p[m].mean():.2f}, won {y[m].mean():.2f}")
