"""Do simple plans beat the copy bots? Lobbies of copy bot, levels on time, reroll and saves for 8, two seats each, on one shared pool, quick
fight model. A plan that beats the copy bots by more than 0.3 places shows a hole in the simulator or a weakness of the bot. Not advice. Simulator, not proven.
usage: simple.py VERSION SEED LOBBIES PROCESSORS [time]      with `time` nothing about places, levels or gold is shown or written"""
import json,sys,time,random,multiprocessing as mp,numpy as np
from judging import tune
from tftlab import copybot as c,costs,plans,season as s
from tftlab.stage1b import Explainer
V,SEED,N,W=(int(x) for x in sys.argv[1:5]); QUIET=sys.argv[5:]==["time"]; K=50
if W%3: sys.exit("PROCESSORS must divide by 3: only then the groups of players get the same lobbies whatever the number")
KINDS=[k for k in plans.KINDS for _ in range(2)]; SPOTS=("3-2","4-2","5-1")
def job(k):
    f=k%3; G,o=tune.load(); play=set(o[f::3]); A=[g for g in G if g["player"] not in play]; B=[g for g in G if g["player"] in play]
    price=costs.load("/data"); T=s.trait_table(A); m=Explainer("/data").model; q=s.Quick(m,T); S=c.VERSIONS[V]
    skip={x for x,v in json.load(open("/data/lab/encounters/table.json")).items() if v=="Cheaper Levels"}
    w=c.world(A,price,s.Eye(m,T),S,q); t=c.Teacher(A,price,S,skip); st=[x for x in (s.start_of(g,"2-1") for g in B) if x]; out=[]; t0=time.time()
    for n in range(k*K,N,W*K):                              # as in mark0.py: the seed names the block of lobbies, not the worker
        size=min(K,N-n); r=random.Random(f"{SEED} {n}")
        for y in plans.lobbies(w,[r.sample(st,8) for _ in range(size)],t,KINDS,q,f"{SEED} {n}"):
            out.append((n,[x.place for x in y],[[next((e[z] for e in x.log if e["r"]==l),None) for l in SPOTS for z in ("lvl","gold","third")] for x in y],[sum(e["rolls"] for e in x.log) for x in y]))
    return f,out,time.time()-t0
if __name__=="__main__":
    with mp.Pool(W) as p: O=p.map(job,range(W),chunksize=1)
    L=[y for _,o,_ in O for y in o]; P=np.array([y[1] for y in L]); F=np.array([f for f,o,_ in O for _ in o])
    print("version",V,"seed",SEED,"lobbies",len(P),"| every lobby has places 1 to 8:",all(sorted(x)==list(range(1,9)) for x in P.tolist()),"| seconds",[round(x[2]) for x in O])
    if QUIET: sys.exit()
    two=P.reshape(len(P),4,2).mean(2)                       # a lobby is one unit: its two seats of a kind are averaged first
    for i,k in enumerate(plans.KINDS):
        gap=two[:,0]-two[:,i]; e=1.96*gap.std()/len(gap)**.5
        print("%-12s place %.3f"%(k,two[:,i].mean()),"" if not i else "| better than the copy bots by %+.3f, 95%% range %+.3f to %+.3f | at most 0.3 -> %s"%(gap.mean(),gap.mean()-e,gap.mean()+e,("PASS" if gap.mean()<=.3 else "HOLE")+(", too close to call" if gap.mean()-e<=.3<=gap.mean()+e else "")),
              "| by group",[round(float(gap[F==g].mean()),3) for g in range(3)])
    print("shown, not judged: per kind and round, level, gold, three-star units (seats still in), then rolls a game")
    for i,k in enumerate(plans.KINDS):
        rows=np.array([[np.nan if v is None else v for v in y[2][j]] for y in L for j in (2*i,2*i+1)],float)
        print("%-12s"%k,dict(zip(SPOTS,np.nanmean(rows,0).reshape(3,3).round(2).tolist())),"rolls %.1f"%np.mean([y[3][j] for y in L for j in (2*i,2*i+1)]))
    json.dump({"version":V,"seed":SEED,"kinds":KINDS,"places":P.tolist()},open("/out/simple-%d.json"%SEED,"w"))
