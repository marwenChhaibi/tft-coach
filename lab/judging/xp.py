import sys
from tune import *
import collections
from tftlab import shop
G,o=load(); play=set(o[0::3]); A=[g for g in G if g["player"] not in play]; B=[g for g in G if g["player"] in play]
enc=json.load(open("/data/lab/encounters/table.json")); skip={k for k,v in enc.items() if v=="Cheaper Levels"}; print("cheaper in play",sum(g["id"] in skip for g in B))
price=costs.load("/data"); table=s.trait_table(A); model=Explainer("/data").model; world=s.World(A,price,s.Eye(model,table))
X=collections.defaultdict(list)
class L(cb.CopyBot):
    def note(self): super().note(); X[self.label].append((self.level,self.xp,s.total_xp(self.level,self.xp),self.id in skip))
s.Season=L; t=cb.Teacher(A,price,{**cb.VERSIONS[1],"pull":0,"new":.01},skip)
s.play(world,[s.start_of(g,"2-1") for g in B],[{"teacher":t}]*len(B),s.Quick(model,table),1927)
print("round: total xp real|real without cheaper|bot ; xp in level real|bot ; levels real | bot")
for k in sorted(X):
    r=[(q["lvl"],q["xp"],s.total_xp(q["lvl"],q["xp"]),g["id"] in skip,q["xpm"]) for g in B for q in g["rounds"] if q["r"]==k and s.known(q)]
    n=lambda v:dict(sorted(collections.Counter(x[0] for x in v).items()))
    m=lambda v,i:round(float(np.mean([x[i] for x in v])),1)
    print(k,m(r,2),m([x for x in r if not x[3]],2),m(X[k],2),";",m(r,1),m(X[k],1),";",n(r),n(X[k]))
c=collections.Counter((q["lvl"],q["xpm"],g["id"] in skip) for g in G for q in g["rounds"] if s.known(q)); print(sorted(c.items(),key=lambda x:(x[0][2],x[0][0],str(x[0][1]))))
