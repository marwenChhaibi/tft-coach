"""One run on the real mounts: set counts, the top 5 comps of a set, and how well traits are inferred.

docker run --rm --network none -v <academy>:/academy:ro -v <metatft blob>:/metatft:ro -v <data>:/data:ro \
    tft-coach-api python -m tests.real_run [set]
"""
import sys
from collections import Counter

from app import stats
from app.main import paths_from_env
from app.state import build

s = build(paths_from_env())
want = int(sys.argv[1]) if len(sys.argv) > 1 else 19
print(f"{len(s.games)} games, built in {s.build_seconds}s")
for v in s.sets_view():
    print(f"  {v['label']}: {v['games']} games ({v['derived']} with the set worked out), {v['first']} .. {v['last']}")
print("  set worked out from:", dict(Counter((g["set_from"], g["set"]) for g in s.games)))
print("  traits from:", dict(Counter((g["set"], g["traits_from"]) for g in s.games)))

print(f"\nTop 5 comps of Set {want} (by games, then average place):")
for c in stats.comps(s.games_of(want), s.names)[:5]:
    print(f"  {c['games']:>2} games  avg {c['avg_place']:.2f}  top4 {c['top4_rate']:.0%}  wins {c['wins']}  {c['comp']}")

m = s.models.get(want)
if m:
    bad = {t: round(f, 3) for t, f in m.fit.items() if f < 0.95}
    print(f"\nTrait model Set {want}: {len(m.members)} traits, {len(m.known_units)} units;"
          f" traits whose counts match under 95% of boards: {bad or 'none'}")
    for g in s.games_of(want):
        if g["traits_from"] == "riot":
            board = [{"id": u["unit"], "items": u["items"]} for u in g["board"]]
            inf = {(t["id"], t["units"]) for t in m.active(board)}
            riot = {(t["id"], t["units"]) for t in g["traits"]}
            print(f"  {g['match_id']}: inferred = Riot? {inf == riot}"
                  + ("" if inf == riot else f"  only inferred {sorted(inf - riot)}  only Riot {sorted(riot - inf)}"))
