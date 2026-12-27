"""Teaching players only: how often real players win, last rounds counted, against what the simulator says for the SAME real
boards against rivals drawn as the copy bot draws them (seven places, not from the same hour)."""
import sys
import random,collections,numpy as np
from scipy.optimize import brentq
from tune import *
G,o=load(); price=costs.load("/data"); table=s.trait_table(G); q=s.Quick(Explainer("/data").model,table); rnd=random.Random(1)
D={g["id"]:s.Donor(g,price,True) for g in G}; place={g["id"]:g["place"] for g in G}; pl=sorted(place.values()); by=collections.defaultdict(list)
for g in G: by[g["place"]].append(g)
asked,rows=[],[]
for n,g in enumerate(G):
    for t in range(3):
        mine=rnd.choice(pl); lob=[D[rnd.choice([x for x in by[p] if abs(x["ended"]-g["ended"])>3600])["id"]] for p in range(1,9) if p!=mine]
        for r in g["rounds"]:
            if r["kind"]!="PVP" or r["won"] is None or not r["me"] or not "2-1"<=r["r"]<="6-9": continue
            al=[d for d in lob if r["r"] in d.fights]
            if not al: continue
            d=rnd.choice(al); asked.append((r["r"],r["me"],d.fights[r["r"]],r["lvl"],d.level[r["r"]])); rows.append((r["r"],r["won"],o.index(g["player"]),n,r is g["rounds"][-1]))
p=np.array([x[0] for x in q(asked)]).clip(.001,.999); L=np.log(p/(1-p)); y=np.array([x[1] for x in rows]); who=np.array([x[2] for x in rows]); st=np.array([x[0][0] for x in rows])
sg=lambda z:1/(1+np.exp(-z)); rng=np.random.default_rng(1)
def edge(m,sure): return brentq(lambda a:(sg(sure*L[m]+a)-y[m]).mean(),-3,3)
for name,m in [(k,st==k) for k in "23456"]+[("all",st>"0"),("2-3",st<"4"),("4-6",st>"3")]:
    ix=[np.flatnonzero(m&(who==w)) for w in range(30)]; b=[edge(np.concatenate([ix[i] for i in rng.integers(0,30,30)]),.68) for _ in range(200)]
    print("RES stage",name,"n",m.sum()//3,"real win",y[m].mean().round(3),"said",p[m].mean().round(3),"pulled",sg(.68*L[m]).mean().round(3),"edge",round(edge(m,.68),3),np.percentile(b,[2.5,97.5]).round(3))
for f in range(3):
    m=(who%3!=f); print("RES without group",f,"edge",round(edge(m,.68),3))
