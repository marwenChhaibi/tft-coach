"""Gate 2: a copy bot version against the 20 judging players. Marks: the gate 2 marks page, with KARIM's own functions.
usage: judge.py rehearse VERSION | judge.py run VERSION TRY
`rehearse` never reads a judging player: ten teaching players stand in for them, taught by the other twenty.
`run` writes one result file per try and refuses a try that exists, a fourth try, or code that is not the announced code."""
import collections, hashlib, json, os, sys, multiprocessing as mp, re
import numpy as np
from tftlab import copybot as cb, costs, encounters, lock, season as s
from tftlab.stage1b import Explainer
MARKS="/gate2/arithmetic.py"; MARKS_SHA="585ec175b4883c6758ed810adc04380c5968eb2d8859b1dd1d9a0243c0d29b58"
OUT="/out"; T=6; SEED=1927; W=("gold","lvl","hp0"); R=[r for r in s.ROUNDS if "2-2"<=r<="6-1" and r[2]!="4"]
sha=lambda p:hashlib.sha256(open(p,"rb").read()).hexdigest()
CODE=lambda:{n:sha(f"/app/lab/tftlab/{n}.py") for n in("copybot","season","strength","shop","stage1b","costs")}
class Old(s.Season):
    off_board=cb.CopyBot.off_board; off=cb.CopyBot.off
    def note(self): super().note(); self.log[-1].update(off=self.off())
def split(mode):
    G=[g for g in lock.games("/data","challengers") if g["stamp"]["period"]=="19.2b"]
    G=[g for g in G if any(r["r"]=="2-1" and s.known(r) for r in g["rounds"])]
    o=sorted({g["player"] for g in G},key=lambda p:hashlib.sha256(("gate 2 "+p).encode()).hexdigest())
    judge=set(o[:20]); assert len(G)==995 and sum(g["player"] in judge for g in G)==421
    if mode=="rehearse":
        G=[g for g in G if g["player"] not in judge]; judge=set(o[20:][::3])
    return [g for g in G if g["player"] not in judge],[g for g in G if g["player"] in judge]
def job(a):
    mode,who,part,parts=a; A,B=split(mode); price=costs.load("/data"); table=s.trait_table(A); model=Explainer("/data").model
    world=s.World(A,price,s.Eye(model,table)); starts=[s.start_of(g,"2-1") for g in B]; more=[x for x in starts for _ in range(T)]
    if who=="plan":
        past=s.Past(A,price,"2-1",s.kept(A)); sims=s.play(world,more,[p for x in starts for p in [past.plan(x)]*T],s.Quick(model,table),SEED,Old)
    else:
        enc=json.load(open("/data/lab/encounters/table.json")); v=cb.VERSIONS[int(who)]
        sims=cb.play(world,more,cb.Teacher(A,price,v,{k for k,n in enc.items() if n=="Cheaper Levels"}),s.Quick(model,table),SEED)
    return who,[[{k:x.get(k) for k in("r","gold","lvl","hp0","off")} for x in q.log] for q in sims]
def grid(rows,ks=W):
    V=np.full((len(rows),len(R),len(ks)),np.nan)
    for i,x in enumerate(rows):
        for r in x:
            if r["r"] in R: V[i,R.index(r["r"])]=[np.nan if r[k] is None else r[k] for k in ks]
    return V
def karim(everyone):
    """KARIM's `q` and `marks`, word for word out of the fingerprinted file."""
    assert sha(MARKS)==MARKS_SHA,"the marks changed"; src=open(MARKS,encoding="utf8").read()
    d=re.search(r"^def q\(x\).*?(?=^lo,hi=q\(V\))",src,re.M|re.S).group(0); box={"np":np,"V":everyone}; exec(d,box); return box["marks"]
def judged(marks,real,bot):
    g,i,w,st,t=marks(bot,real); step=np.zeros_like(g,bool); step[1:]=(t<.5)|(t>1.5)
    bad={"1 average":abs(g)>.20,"2 in band":i<-.12,"3 spread":(w<.5)|(w>1.5),"4 change":step}; still=abs(st)>.10
    miss=np.any(list(bad.values()),0); rounds=miss.any(1)|still
    return {"misses":{**{k:int(v.sum()) for k,v in bad.items()},"5 still in":int(still.sum())},"rounds missed":[r for r,x in zip(R,rounds) if x],
      "where":{**{k:[f"{R[a]} {W[b]}" for a,b in np.argwhere(v)] for k,v in bad.items()},"5 still in":[r for r,x in zip(R,still) if x]},
      "by category":{**{k:[r for r,x in zip(R,miss[:,n]) if x] for n,k in enumerate(W)}},
      "gap in band widths":np.round(g,3).tolist(),"still in":np.round(st,3).tolist()}
def main(mode,version,n=None):
    if mode=="run":
        out=f"{OUT}/judged-try{int(n)}.json"; assert int(n) in(1,2,3) and not os.path.exists(out),"this try is used"
        assert int(n)==1 or os.path.exists(f"{OUT}/judged-try{int(n)-1}.json"); said=json.load(open(f"{OUT}/announced-try{int(n)}.json"))
        assert said=={"version":version,"code":CODE(),"script":sha(__file__)},"not what was announced"
    A,B=split(mode); price=costs.load("/data"); real=[]
    for g in B:
        rs=[]
        for r in g["rounds"]:
            if s.known(r):
                on={s.form(u[0]) for u in r["me"]}; rs.append({**{w:r[w] for w in W},"r":r["r"],"off":s.value([u for u in r["bench"] if s.form(u[0]) not in on],price),"bench":s.value(r["bench"],price)})
        real.append(rs)
    everyone=grid([[r for r in g["rounds"] if s.known(r)] for g in A+B]); marks=karim(everyone); V=grid(real)
    with mp.Pool(2) as p: sims=dict(p.map(job,[(mode,"plan",0,1),(mode,version,0,1)]))
    res={"mode":mode,"version":version,"label":"simulator, not proven; partial games: augments not chosen, no encounters, no positions","games":len(B),"players":len({g["player"] for g in B}),"plays":T,"seed":SEED,
      "taught by":len(A),"bot":judged(marks,V,grid(sims[version])),"start-only plan":judged(marks,V,grid(sims["plan"]))}
    b,o=res["bot"],res["start-only plan"]; k=len(b["rounds missed"]); m1,m0=b["misses"]["1 average"],o["misses"]["1 average"]
    res["answer"]="pass" if k==0 and (m1<m0 or m0==0) else "near" if k<=6 else "fail"
    f=lambda rows,key:dict(zip(R,np.round(np.nanmean(grid(rows,(key,)),0)[:,0],1).tolist()))
    res["gold in units with no copy on the board"]={"real":f(real,"off"),"bot":f(sims[version],"off"),"plan":f(sims["plan"],"off")}; res["real gold in all bench units"]=f(real,"bench")
    res["averages real / bot"]={r:[f"{x:.1f}/{y:.1f}" for x,y in zip(a,c)] for r,a,c in zip(R,np.nanmean(V,0),np.nanmean(grid(sims[version]),0))}
    if mode=="run":
        with open(out,"x") as h: json.dump({**res,"code":CODE()},h,indent=1)
    for k,v in res.items():
        if k in("bot","start-only plan"): v={a:c for a,c in v.items() if a not in("gap in band widths","still in")}
        print(k,":",json.dumps(v))
if __name__=="__main__":
    if sys.argv[1]=="announce": json.dump({"version":sys.argv[2],"code":CODE(),"script":sha(__file__)},open(f"{OUT}/announced-try{int(sys.argv[3])}.json","x"),indent=1); print("announced")
    else: main(*sys.argv[1:])
