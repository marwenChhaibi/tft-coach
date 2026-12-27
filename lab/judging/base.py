"""Today's start-only plan from 2-1, on the 30 teaching players only: are all of KARIM's marks computable, and where does it miss?
Of the 30, the first 20 (KARIM's order) give rivals, loot and plans; the other 10 are played. The 20 judging players are dropped
before anything is read."""
import hashlib, statistics as st, sys, time
import numpy as np
from tftlab import costs, lock, season as s
from tftlab.stage1b import Explainer
R=[r for r in s.ROUNDS if "2-2"<=r<="6-1" and r[2]!="4"]; W=("gold","lvl","hp0")
G=[g for g in lock.games("/data","challengers") if g["stamp"]["period"]=="19.2b"]
G=[g for g in G if any(r["r"]=="2-1" and s.known(r) for r in g["rounds"])]
order=sorted({g["player"] for g in G},key=lambda p:hashlib.sha256(("gate 2 "+p).encode()).hexdigest())
judge=set(order[:20]); assert sum(g["player"] in judge for g in G)==421
G=[g for g in G if g["player"] not in judge]; assert len(G)==574
teach=set(order[20:40]); A=[g for g in G if g["player"] in teach]; B=[g for g in G if g["player"] not in teach]
price=costs.load("/data"); table=s.trait_table(A); model=Explainer("/data").model
world=s.World(A,price,s.Eye(model,table)); past=s.Past(A,price,"2-1",s.kept(A))
starts=[s.start_of(g,"2-1") for g in B]; T=6; t=time.time()
class Log(s.Season):
    def note(self):
        super().note(); self.log[-1]["off"]=s.value([[u,s.stars(n)] for u,n in self.own.items() if n],price)-s.value([u for u in self.board_ if u[0] in price],price)
s.Season=Log
sims=s.play(world,[x for x in starts for _ in range(T)],[p for x in starts for p in [past.plan(x)]*T],s.Quick(model,table),1927)
print(len(A),"games teach,",len(B),"played,",len(sims),"plays,",round(time.time()-t),"s")
def grid(rows):
    V=np.full((len(rows),len(R),3),np.nan)
    for i,x in enumerate(rows):
        for r in x:
            if r["r"] in R: V[i,R.index(r["r"])]=[r[w] for w in W]
    return V
real=grid([[r for r in g["rounds"] if s.known(r)] for g in B]); bot=grid([x.log for x in sims])
lo,hi=np.nanpercentile(real,[10,90],axis=0,method="inverted_cdf"); w=np.maximum(1,hi-lo)
gap=(np.nanmean(bot,0)-np.nanmean(real,0))/w
ins=lambda x:np.nansum((x>=lo)&(x<=hi),0)/np.sum(~np.isnan(x),0)
inn=ins(bot)-ins(real); wide=np.nanstd(bot,0)/np.nanstd(real,0)
still=(~np.isnan(bot[:,:,0])).mean(0)-(~np.isnan(real[:,:,0])).mean(0)
d=lambda x:np.nanstd(np.diff(x,axis=1),0); dr=d(real); use=(dr>=2)&np.array([True,False,True]); step=np.where(use,d(bot)/np.where(dr>0,dr,1),1)
print("numbers that could not be computed:",sum(int((~np.isfinite(x)).sum()) for x in (gap,inn,wide,still,step)))
bad=(abs(gap)>.2),(inn<-.12),(wide<.5)|(wide>1.5),(abs(still)>.1),(step<.5)|(step>1.5)
print("misses, marks 1 to 5:",[int(b.sum()) for b in bad],"mark 1 by gold, level, health:",bad[0].sum(0).tolist())
off=lambda rows,k,f:st.mean(f(r) for x in rows for r in x if r["r"]==k)
for j,r in enumerate(R):
    m=np.nanmean(real[:,j],0),np.nanmean(bot[:,j],0)
    o=off([[r_ for r_ in g["rounds"] if s.known(r_)] for g in B],r,lambda q:s.value(q["bench"],price)),off([x.log for x in sims],r,lambda q:q["off"])
    print(r," ".join(f"{n} {a:.1f}/{b:.1f}{'*' if bad[0][j,k] else ' '}" for k,(n,a,b) in enumerate(zip(("gold","level","health"),*m))),f"unfielded {o[0]:.1f}/{o[1]:.1f}  still in {still[j]*100:+.0f}")
