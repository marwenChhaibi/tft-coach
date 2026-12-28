"""Mark 0 of the stage 2 marks page: eight equal copy bots, 10000 lobbies on one shared pool, quick fight model. The judged seat is the first one.
Pass: its average place is from 4.45 to 4.55. Three groups of ten teaching players, each played by bots taught by the other twenty.
Checks the lobby, not the strength of the bot. usage: mark0.py VERSION SEED LOBBIES PROCESSORS"""
import json,sys,time,random,multiprocessing as mp,numpy as np
from judging import tune
from tftlab import copybot as c,costs,season as s
from tftlab.stage1b import Explainer
V,SEED,N,W=(int(x) for x in sys.argv[1:5]); K=50
def job(k):
    f=k%3; G,o=tune.load(); play=set(o[f::3]); A=[g for g in G if g["player"] not in play]; B=[g for g in G if g["player"] in play]
    price=costs.load("/data"); T=s.trait_table(A); m=Explainer("/data").model; q=s.Quick(m,T); S=c.VERSIONS[V]
    skip={x for x,v in json.load(open("/data/lab/encounters/table.json")).items() if v=="Cheaper Levels"}
    w=c.world(A,price,s.Eye(m,T),S,q); t=c.Teacher(A,price,S,skip); st=[x for x in (s.start_of(g,"2-1") for g in B) if x]; out=[]; t0=time.time()
    for n in range(k*K,N,W*K):                              # this worker's blocks of K lobbies; the seed names the block, not the worker
        size=min(K,N-n); r=random.Random(f"{SEED} {n}")
        L=c.lobbies(w,[r.sample(st,8) for _ in range(size)],t,q,f"{SEED} {n}"); out+=[[x.place for x in y] for y in L]
    return f,out,time.time()-t0
if __name__=="__main__":
    with mp.Pool(W) as p: O=p.map(job,range(W),chunksize=1)
    P=np.array([y for _,o,_ in O for y in o]); a=P[:,0].mean(); e=1.96*P[:,0].std()/len(P)**.5
    print("version",V,"seed",SEED,"lobbies",len(P),"| every lobby has places 1 to 8:",all(sorted(x)==list(range(1,9)) for x in P.tolist()),"| seconds",[round(x[2]) for x in O])
    print("judged seat %.4f, 95%% range %.3f to %.3f | needed 4.45 to 4.55 -> %s"%(a,a-e,a+e,"PASS" if 4.45<=a<=4.55 else "MISS"))
    print("shown, not judged: every seat",P.mean(0).round(3).tolist(),"| judged seat's places 1 to 8, %",[round(100*float((P[:,0]==i).mean()),1) for i in range(1,9)],"| by group of players",[round(float(np.mean([y[0] for f,o,_ in O if f==g for y in o])),3) for g in range(3)])
    json.dump({"version":V,"seed":SEED,"places":P.tolist()},open("/out/mark0.json","w"))
