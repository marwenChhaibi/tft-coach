"""Copy bot on the 30 teaching players only: three groups of ten, each played by a bot taught by the other twenty. The 20
judging players are dropped before anything is read. Marks as on the gate 2 marks page. NOT a judged run.
usage: tune.py OUT NAME=json-settings ...   (json {"plan":1} = today's start-only plan)"""
import hashlib, json, multiprocessing as mp, pickle, sys, time
import numpy as np
from tftlab import copybot as cb, costs, lock, season as s
from tftlab.stage1b import Explainer
R=[r for r in s.ROUNDS if "2-2"<=r<="6-1" and r[2]!="4"]; W=("gold","lvl","hp0"); T=6
PLAN=s.Season
class Old(PLAN):
    off_board=cb.CopyBot.off_board; off=cb.CopyBot.off
    def note(self):
        super().note(); p,c=self.w.price,[u for u in self.board_ if u[0] in self.w.price]
        self.log[-1].update(off=self.off(),held=sum(p[u]*n for u,n in self.own.items()),two=sum(u[1]>=2 for u in c),on=len(self.board_),cost=sum(p[u[0]] for u in c)/max(1,len(c)))
def load():
    G=[g for g in lock.games("/data","challengers") if g["stamp"]["period"]=="19.2b"]
    G=[g for g in G if any(r["r"]=="2-1" and s.known(r) for r in g["rounds"])]
    order=sorted({g["player"] for g in G},key=lambda p:hashlib.sha256(("gate 2 "+p).encode()).hexdigest())
    judge=set(order[:20]); assert sum(g["player"] in judge for g in G)==421
    G=[g for g in G if g["player"] not in judge]; assert len(G)==574
    return G,order[20:]
def job(a):
    name,over,f=a
    G,o=load(); over=dict(over); over.update(edge=(.154,.188,.09)[f] if over.get('edge')=='fit' else over.get('edge',0)); play=set(o[f::3]); A=[g for g in G if g["player"] not in play]; B=[g for g in G if g["player"] in play]
    price=costs.load("/data"); table=s.trait_table(A); model=Explainer("/data").model
    world=s.World(A,price,s.Eye(model,table),bool(over.get("ends")),s.Quick(model,table) if over.get("hurt") else None); starts=[s.start_of(g,"2-1") for g in B]
    enc=json.load(open("/data/lab/encounters/table.json")); skip={k for k,v in enc.items() if v=="Cheaper Levels"}
    if over.get("plan"):
        s.Season=Old; past=s.Past(A,price,"2-1",s.kept(A)); plans=[p for x in starts for p in [past.plan(x)]*T]
    else:
        if over.get("real"):      # a probe, not a bot: it fights with the boards really played in that game
            truth={g["id"]:{r["r"]:r for r in g["rounds"] if s.real_round(r["r"]) and r["me"]} for g in B}
            class Truth(cb.CopyBot):
                def __init__(self,w,start,*a): super().__init__(w,start,*a); self.t=truth[start["id"]]
                def shop_phase(self,label):
                    super().shop_phase(label); r=self.t.get(label)
                    if r: self.board_=list(r["me"])
        else: Truth=cb.CopyBot
        s.Season=Truth; t=cb.Teacher(A,price,{**cb.VERSIONS[1],**over},skip); plans=[{"teacher":t}]*(T*len(B))
    sims=s.play(world,[x for x in starts for _ in range(T)],plans,s.Quick(model,table),over.get("seed",1927))
    real=[]
    for g in B:
        rs=[]
        for r in g["rounds"]:
            if s.known(r):
                on={s.form(u[0]) for u in r["me"]}
                rs.append({**{w:r[w] for w in W},"r":r["r"],"rolls":r["rolls"],"off":s.value([u for u in r["bench"] if s.form(u[0]) not in on],price),
                           "board":s.value(r["me"],price),"held":s.value(r["me"]+r["bench"],price),"two":sum(u[1]>=2 for u in r["me"] if u[0] in price),"on":len(r["me"]),"cost":np.mean([price.get(u[0],0) for u in r["me"]]),"win":r["won"] if r["kind"]=="PVP" else None})
        real.append(rs)
    keep=("r","gold","lvl","hp0","rolls","off","board","held","two","on","cost")
    def cut(q):
        if not over.get("same"): return q.log
        last=max((i for i,x in enumerate(q.log) if "won" in x),default=len(q.log)); return q.log[:last]    # real games: the last round has no gold on record, so it is not counted
    return name,real,[[{**{k:x[k] for k in keep},"win":x.get("chance")} for x in cut(q)] for q in sims]
def grid(rows,ks):
    V=np.full((len(rows),len(R),len(ks)),np.nan)
    for i,x in enumerate(rows):
        for r in x:
            if r["r"] in R: V[i,R.index(r["r"])]=[np.nan if r[k] is None else r[k] for k in ks]
    return V
def marks(real,bot):
    a,b=grid(real,W),grid(bot,W)
    lo,hi=np.nanpercentile(a,[10,90],axis=0,method="inverted_cdf"); w=np.maximum(1,hi-lo)
    gap=(np.nanmean(b,0)-np.nanmean(a,0))/w
    ins=lambda x:np.nansum((x>=lo)&(x<=hi),0)/np.sum(~np.isnan(x),0)
    wide=np.nanstd(b,0)/np.nanstd(a,0); still=(~np.isnan(b[:,:,0])).mean(0)-(~np.isnan(a[:,:,0])).mean(0)
    d=lambda x:np.nanstd(np.diff(x,axis=1),0); dr=d(a); use=(dr>=2)&np.array([True,False,True]); step=np.where(use,d(b)/np.where(dr>0,dr,1),1)
    bad=[abs(gap)>.2,ins(b)-ins(a)<-.12,(wide<.5)|(wide>1.5),abs(still)>.1,(step<.5)|(step>1.5)]
    rounds=bad[0].any(1)|bad[1].any(1)|bad[2].any(1)|bad[3]|np.concatenate([[False],bad[4].any(1)])
    return bad,rounds,gap,still
def show(name,real,bot,full):
    bad,rounds,gap,still=marks(real,bot)
    print(f"{name:16s} misses 1-5 {[int(x.sum()) for x in bad]}  mark 1 gold/level/health {bad[0].sum(0).tolist()}  rounds missed {int(rounds.sum())}/24  gap size {np.abs(gap).mean(0).round(2).tolist()}")
    if full:
        aa,bb=grid(real,W),grid(bot,W)
        for i in range(12,23):
            z=lambda v:np.diff(v[:,:,2],axis=1)[:,i]; f=lambda v:(round(float(np.nanstd(v)),1),round(float(np.nanmean(v)),1),np.nanpercentile(v,[2,10,50],method="inverted_cdf").tolist(),float(np.nanmax(v)),int(np.sum(v>0))); print("  step to",R[i+1],"real",f(z(aa)),"bot",f(z(bb)))
        for i,k in np.argwhere(bad[1]):
            p=lambda v:np.nanpercentile(v[:,i,k],[5,10,25,50,75,90,95],method="inverted_cdf").astype(int).tolist(); print("  spread",R[i],W[k],"real",p(aa),"bot",p(bb))
        for m in range(5):
            q=bad[m]; o=1 if m==4 else 0
            print("  mark",m+1,"fails:",[(R[i+o]+(" "+("gold","level","health")[k] if q.ndim==2 else "")) for i,k in (np.argwhere(q) if q.ndim==2 else [(i[0],0) for i in np.argwhere(q)])])
        ks=("gold","lvl","hp0","rolls","off","board","held","two","on","cost","win"); a,b=np.nanmean(grid(real,ks),0),np.nanmean(grid(bot,ks),0)
        print("  real/bot:",*ks,"still in")
        for j,r in enumerate(R): print("  "+r+("*" if rounds[j] else " ")," ".join(f"{x:.2f}/{y:.2f}" if k in("win","lvl","cost") else f"{x:.1f}/{y:.1f}" for k,x,y in zip(ks,a[j],b[j])),f"{still[j]*100:+.0f}")
if __name__=="__main__":
    t=time.time(); V=[x.split("=",1) for x in sys.argv[2:]]; J=[(n,json.loads(v),f) for n,v in V for f in range(3)]
    out={n:([],[]) for n,_ in V}
    with mp.Pool(min(9,len(J))) as p:
        for n,a,b in p.imap(job,J): out[n][0].extend(a); out[n][1].extend(b)
    for n,(a,b) in out.items(): show(n,a,b,len(out)<=2)
    print("simulator, not proven; partial games;",round(time.time()-t),"s")
