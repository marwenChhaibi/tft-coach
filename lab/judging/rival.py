import sys
import random,collections,numpy as np
from tune import *
G,o=load(); price=costs.load("/data"); table=s.trait_table(G); q=s.Quick(Explainer("/data").model,table); rnd=random.Random(1)
by=collections.defaultdict(list)
for g in G:
    for r in g["rounds"]:
        if r["kind"]=="PVP" and s.known(r) and s.real_round(r["r"]): by[r["r"]].append((g["id"],r))
val=lambda b:s.value(b,price); it=lambda b:sum(len(s.whole(u[2])) for u in b)
print("round real win | model me-v-op | me-v-random me | n, op missing | gold me/op units me/op items me/op lvl me/op two-star me/op")
for k in sorted(by):
    if not "2-1"<=k<="6-1": continue
    v=[x for x in by[k] if x[1]["won"] is not None]; w=[x for x in v if x[1]["op"]]
    f=lambda a,b,la,lb:q([(a,b,la,lb,k)])
    a=[(k,x["me"],x["op"]) for _,x in w]
    b=[(k,x["me"],y["me"]) for _,x in v for _,y in [rnd.choice(v)]]
    try: ca,cb_=np.mean([z[0] for z in q(a)]),np.mean([z[0] for z in q(b)])
    except Exception as e: print(repr(e)); break
    m=lambda h:np.mean([h(x) for _,x in w])
    print(k,f"{np.mean([x['won'] for _,x in v]):.2f} | {ca:.2f} | {cb_:.2f} | {len(v)} {len(v)-len(w)} | {m(lambda x:val(x['me'])):.1f}/{m(lambda x:val(x['op'])):.1f} {m(lambda x:len(x['me'])):.1f}/{m(lambda x:len(x['op'])):.1f} {m(lambda x:it(x['me'])):.1f}/{m(lambda x:it(x['op'])):.1f} {m(lambda x:x['lvl']):.2f}/{np.mean([x['op_lvl'] for _,x in w if x['op_lvl']]):.2f}")
