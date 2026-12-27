import sys
from tune import *
import collections
G,o=load(); c=collections.Counter(); m=collections.Counter(); w=collections.Counter()
for g in G:
    r=g["rounds"][-1]; c["last round known" if s.known(r) else "last round not known"]+=1
    for k in("gold","xp","lvl","rolls","hp0","hp1","won"): m[k]+=r[k] is None
    m["me empty"]+=not r["me"]; m["op empty"]+=not r["op"]; w[(r["r"],)]+=0
    w["earlier unknown fight rounds"]+=sum(not s.known(x) and s.real_round(x["r"]) for x in g["rounds"][:-1]); w["rounds"]+=len(g["rounds"])
    c["place1"]+=g["place"]==1
print("RES",c); print("RES missing in last round",m); print("RES",w["earlier unknown fight rounds"],w["rounds"])
for k in ("4-1","5-1","5-6","5-7","6-1"):
    print("RES",k,"rows",sum(any(r["r"]==k for r in g["rounds"]) for g in G),"known",sum(any(r["r"]==k and s.known(r) for r in g["rounds"]) for g in G))
