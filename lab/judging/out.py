"""Teaching players only: are players who are already out still listed in a recorded round? And who meets whom from 5-1 on."""
import sys
from tune import *
import collections
G,o=load()
for k in("4-6","4-7","5-1","5-6","5-7","6-1"):
    rs=[(g,n) for g in G for n,r in enumerate(g["rounds"]) if r["r"]==k and s.known(r)]
    hp=[g["rounds"][n]["hp0"] for g,n in rs]; last=[n==len(g["rounds"])-1 for g,n in rs]
    print(k,"listed",len(rs),"health<=0",sum(h is not None and h<=0 for h in hp),"last round of the game",sum(last),"both",sum(l and h<=0 for l,h in zip(last,hp)),"kinds",collections.Counter(g["rounds"][n]["kind"] for g,n in rs).most_common(3))
P=[(r["r"],r["lvl"],r["op_lvl"],s.value(r["me"],costs.load("/data")) if 0 else 0,r["won"],r["hp0"],r["op_hp"],g["place"]) for g in G for r in g["rounds"] if r["kind"]=="PVP" and r["won"] is not None]
for st in "3456":
    q=[x for x in P if x[0][0]==st]; f=lambda i:round(np.mean([x[i] for x in q if x[i] is not None]),2)
    print("stage",st,"fights",len(q),"level mine/theirs",f(1),f(2),"health mine/theirs",f(5),f(6),"won",f(4))
pr=costs.load("/data")
for g in ("3","4","5"):
    q=[(s.value(r["me"],pr),s.value(r["op"],pr),len(r["me"]),len(r["op"])) for x in G for r in x["rounds"] if r["r"][0]==g and r["kind"]=="PVP" and r["op"]]
    print("stage",g,"board gold, units: mine/recorded opponent",np.round(np.mean(q,0),1))
