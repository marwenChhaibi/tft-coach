"""Where the bot's total money differs from the real players' (teaching players, first fold)."""
import sys
import json,numpy as np,collections
from tune import *
from tftlab import shop
over=json.loads(sys.argv[1])
G,o=load(); play=set(o[0::3]); A=[g for g in G if g["player"] not in play]; B=[g for g in G if g["player"] in play]
price=costs.load("/data"); table=s.trait_table(A); model=Explainer("/data").model; world=s.World(A,price,s.Eye(model,table))
class L(cb.CopyBot):
    def shop_phase(self,label):
        g0,h0=self.gold,sum(price[u]*n for u,n in self.own.items()); x0=s.total_xp(self.level,self.xp); st=self.streak
        super().shop_phase(label)
        inc=s.paid(g0,st,label)-g0; ex=round(self.luck.extra.get(label,0))
        h1=sum(price[u]*n for u,n in self.own.items()); buys=round((s.total_xp(self.level,self.xp)-x0-shop.FREE_XP)/4)
        A_[label].append((inc,ex,4*buys,2*self.rolls,g0+inc+ex-4*buys-2*self.rolls-(self.gold+h1-h0)))
A_=collections.defaultdict(list); s.Season=L
starts=[s.start_of(g,"2-1") for g in B]; t=cb.Teacher(A,price,{**cb.VERSIONS[1],**over},set())
s.play(world,[x for x in starts for _ in range(3)],[{"teacher":t}]*(3*len(B)),s.Quick(model,table),1927)
D=collections.defaultdict(list)
for g in B:
    b=None; st=0; d=s.Donor(g,price)
    for r in g["rounds"]:
        if b and s.known(b) and s.known(r) and r["r"] in d.extra:
            buys=max(0,round((s.total_xp(r["lvl"],r["xp"])-s.total_xp(b["lvl"],b["xp"])-2)/4))
            D[r["r"]].append((s.paid(b["gold"],st,r["r"])-b["gold"]+s.win_gold(b),d.extra[r["r"]],4*buys,2*r["rolls"],0))
        if r["kind"]=="PVP" and r["won"] is not None: st=s.next_streak(st,r["won"])
        b=r
print("round  income, extra, xp, rolls, lost by selling   real | bot (bot income without win gold)")
for k in sorted(D):
    if "2-2"<=k<="6-1": print(k,np.mean(D[k],0).round(1),"|",np.mean(A_[k],0).round(1) if A_[k] else "", len(D[k]),len(A_[k]))
print("what was drawn against what was done: xp gold, rolls, gold kept, spare | real state gold, held")
M=collections.defaultdict(list); om=cb.Teacher.money
def money(self,label,now,own,rnd):
    d=om(self,label,now,own,rnd); M[label].append((4*d["buys"],d["rolls"],d["keep"],d["spare"],now[0],now[1],now[2])); return d
cb.Teacher.money=money
s.play(world,starts,[{"teacher":t}]*len(starts),s.Quick(model,table),5)
tb=cb.Teacher(B,price,cb.VERSIONS[1],set())
for k in sorted(M):
    if "2-2"<=k<="6-1":
        i,x,d=tb.spots[k]; print(k,np.mean(M[k],0).round(1),"| real",np.round([np.mean([4*y["buys"] for y in d]),np.mean([y["rolls"] for y in d]),np.mean([y["keep"] for y in d]),np.mean([y["spare"] for y in d]),*(x*tb.scale).mean(0)[:3]],1))
