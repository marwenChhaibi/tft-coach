"""Does version 1 in the working code play exactly as in an older copybot.py (mounted as /old/copybot.py)? Teaching players."""
import sys
import importlib.util, hashlib, json
from tune import *
def load_old():
    sp=importlib.util.spec_from_file_location("tftlab.copybot_old","/old/copybot.py"); m=importlib.util.module_from_spec(sp); sys.modules["tftlab.copybot_old"]=m; sp.loader.exec_module(m); return m
G,o=load(); play=set(o[0::3]); A=[g for g in G if g["player"] not in play]; B=[g for g in G if g["player"] in play]
price=costs.load("/data"); table=s.trait_table(A); world=s.World(A,price,s.Eye(Explainer("/data").model,table)); q=s.Quick(Explainer("/data").model,table)
starts=[s.start_of(g,"2-1") for g in B]; d=[]
for m in (load_old(),cb):
    x=m.play(world,starts*2,m.Teacher(A,price,m.VERSIONS[1],set()),q,1927); d.append([(y.place,y.log) for y in x])
n=sum(a!=b for a,b in zip(*d)); debt=sum(any(r["gold"]<0 for r in y[1]) for y in d[0])
print("games",len(d[0]),"different",n,"; games of the old code with gold below 0:",debt, hashlib.sha256(json.dumps(d[1],default=float).encode()).hexdigest()[:12])
