import sys
import collections,numpy as np
from tune import *
G,o=load(); print(sorted(G[0].keys())); f=[k for k in G[0] if "place" in k]
for k in f: print(k,sorted(collections.Counter(g[k] for g in G).items(),key=str),np.mean([g[k] for g in G if g[k]]))
