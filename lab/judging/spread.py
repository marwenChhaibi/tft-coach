"""Why the bot's health spreads too widely. Teaching players only. No name is printed: opponents are compared, never shown."""
import sys
import collections, gzip, json, math, random
import numpy as np
from tune import *
from tftlab import fights
G,o=load(); HAVE=[g for g in G if fights.raw_path("/data",g["id"]).exists()]
KEYS=collections.Counter()
def opponents(id):
    d=json.loads(gzip.open(fights.raw_path("/data",id)).read()); d=d.get("data",d)
    sd=d.get("stage_data"); sd=json.loads(sd) if isinstance(sd,str) else sd
    out={}
    for k,x in (sd.items() if isinstance(sd,dict) else ((None,x) for x in sd or [])):
        a=x.get("match_info") or {}; r=(a.get("round_type") or {}).get("stage") if isinstance(a.get("round_type"),dict) else None
        z=a.get("opponent"); KEYS.update(z if isinstance(z,dict) else [type(z).__name__]); out[r or k]=json.dumps({q:z[q] for q in z if "name" in q or "tag" in q},sort_keys=True) if isinstance(z,dict) else z
    return out
if len(sys.argv)>1 and sys.argv[1]=="keys":
    d=json.loads(gzip.open(fights.raw_path("/data",HAVE[0]["id"])).read()); print(type(d),list(d)[:30])
    sd=d.get("stage_data") or d.get("data",{}).get("stage_data"); sd=json.loads(sd) if isinstance(sd,str) else sd
    x=list(sd.items())[8] if isinstance(sd,dict) else (None,sd[8]); print(x[0],list(x[1])); print(list(x[1].get("match_info") or {}),{k:v for k,v in (x[1].get("match_info") or {}).items() if k in("round_type","stage")}); sys.exit()
gaps=collections.defaultdict(collections.Counter); n=0
for g in HAVE:
    try: op=opponents(g["id"])
    except Exception as e: n+=1; continue
    last={}; i=0
    for r in g["rounds"]:
        if r["kind"]!="PVP" or not s.real_round(r["r"]): continue
        w=op.get(r["r"]); i+=1
        if not w: continue
        alive=r["others"] if isinstance(r["others"],int) else None
        gaps[r["r"][0]][i-last[w] if w in last else 0]+=1; last[w]=i
print("games unread",n,"keys",dict(KEYS)); print("fights since the same opponent was met (0 = first time), by stage")
for k,v in sorted(gaps.items()): print(k,dict(sorted(v.items())))
# do wins come in runs?
def runs(rows):
    out=[]
    for x in rows:
        w=[r["won"] for r in x if r["kind"]=="PVP" and s.real_round(r["r"]) and r["won"] is not None and r["r"]<"5-1"]; out.append(w)
    p=np.mean([a for w in out for a in w]); m=np.array([np.mean(w) for w in out if len(w)>=10]); k=np.mean([len(w) for w in out if len(w)>=10])
    same=np.mean([a==b for w in out for a,b in zip(w,w[1:])]); return round(p,3),"sd of games' win rate",round(m.std(),3),"if coin",round(math.sqrt(p*(1-p)/k),3),"same as last",round(same,3),"if coin",round(p*p+(1-p)**2,3)
print("real",runs([g["rounds"] for g in G]))
price=costs.load("/data"); play=set(o[0::3]); A=[g for g in G if g["player"] not in play]; B=[g for g in G if g["player"] in play]
table=s.trait_table(A); model=Explainer("/data").model; world=s.World(A,price,s.Eye(model,table)); t=cb.Teacher(A,price,cb.VERSIONS[1],set())
sims=s.play(world,[s.start_of(g,"2-1") for g in B]*3,[{"teacher":t}]*(3*len(B)),s.Quick(model,table),1927,cb.CopyBot)
print("bot ",runs([[{**x,"kind":"PVP"} for x in q.log if x.get("won") is not None and x["r"]>="2-2"] for q in sims])); print("real, same players",runs([[r for r in g["rounds"] if r["r"]>="2-2"] for g in B]))
# health lost in a defeat
for k in "2345":
    v=[r["hp0"]-r["hp1"] for g in G for r in g["rounds"] if r["kind"]=="PVP" and r["won"]==0 and r["r"][0]==k and None not in(r["hp0"],r["hp1"]) and r["hp1"]>0]
    print("lost in stage",k,len(v),np.mean(v).round(1),np.percentile(v,[10,50,90]))
    for q in range(1,7):
        z=[r["hp0"]-r["hp1"] for g in G for r in g["rounds"] if r["kind"]=="PVP" and r["won"]==0 and r["r"]==f"{k}-{q}" and None not in(r["hp0"],r["hp1"]) and r["hp1"]>0]
        if len(z)>20: print("   ",f"{k}-{q}",len(z),np.mean(z).round(1),np.std(z).round(1))
