import sys
from tune import *
import collections
G,o=load(); kn=s.known
for a,b,c in(("4-5","4-6","4-7"),("4-6","4-7","5-1"),("5-5","5-6","5-7"),("5-6","5-7","6-1"),("5-2","5-3","5-5"),("5-3","5-5","5-6")):
    gone=[]
    for g in G:
        d={r["r"]:r for r in g["rounds"]}
        if b in d and kn(d[b]) and not(c in d and kn(d[c])): gone.append((d.get(a),d[b],d.get(c),g))
    print(f"in at {b}, not in at {c}:",len(gone),"| lost the fight at",b,sum(x[1]["won"]==0 for x in gone),"won",sum(x[1]["won"]==1 for x in gone),"| lost at",a,sum(bool(x[0]) and x[0]["won"]==0 for x in gone),"| hp0 at",b,sorted(x[1]["hp0"] for x in gone)[:40:4],"hp1",collections.Counter(x[1]["hp1"] for x in gone).most_common(4),"| hp1 at",a,collections.Counter(x[0]["hp1"] if x[0] else None for x in gone).most_common(4),"| place",sorted(collections.Counter(x[3]["place"] for x in gone).items()),"| later round listed at all",sum(x[2] is not None for x in gone), "| last label",collections.Counter(x[3]["rounds"][-1]["r"] for x in gone).most_common(4))
