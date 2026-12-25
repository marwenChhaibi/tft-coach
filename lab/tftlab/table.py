"""The data table of the coach plan (section 3), counted from the files, never typed by hand.

    python -m tftlab.table [--data /data]

Stamps every game again first, so the numbers and the stamps cannot disagree. It counts locked games too: only how
many there are and how many fights they hold, never who won.
"""
from __future__ import annotations

import argparse
import collections
import json
import time
from pathlib import Path

from . import fights, lock, patches, stamps
from .strength import fights_of

PERIODS = [r[1] for r in patches.TABLE]


def by_period(rows):
    """'19.1: 3, 19.2: 1, 19.2b: 9, uncertain: 2' from stamps"""
    n = collections.Counter("uncertain" if m["uncertain"] else m["period"] for m in rows)
    return ", ".join(f"{p}: {n[p]:,}" for p in [*PERIODS, "uncertain"])


def facts(data_dir):
    """Every number of the table."""
    stamps.make(data_dir)
    out = {"stamps": {s: stamps.load(data_dir, s) for s in ("mine", "challengers", "recordings", "matches")}}
    for src in ("mine", "challengers"):
        games = fights.read_all(data_dir, src)
        found = fights_of(games)
        per_game = collections.Counter(gi for _, gi, _ in found)
        sets = [patches.set_number(g["set"]) for g in games]
        out[src] = {"games": len(games), "players": len({g["player"] for g in games}), "fights": len(found),
                    "both": len(per_game), "sets": collections.Counter(sets),
                    "fights19": [patches.stamp(games[gi]["set"], games[gi]["ended"]) for _, gi, _ in found
                                 if sets[gi] == patches.SET],
                    "cut19": collections.Counter(patches.side(games[gi]["ended"]) for _, gi, _ in found
                                                 if sets[gi] == patches.SET)}
    boards = json.loads((Path(data_dir) / "challengers" / "boards.json").read_text(encoding="utf-8"))
    out["urls"] = len(boards.get("url") or {})
    with stamps.collect_db(data_dir) as db:
        out["ranked"] = [r[0] for r in db.execute(
            "SELECT match_id FROM matches WHERE set_number = ? AND queue_id = 1100", (patches.SET,))]
        out["tiers"] = dict(db.execute("SELECT tier, COUNT(*) FROM players GROUP BY tier"))
        out["own"] = db.execute("SELECT COUNT(*) FROM matches WHERE COALESCE(patch, '') IN ('', 'unknown')").fetchone()[0]
    return out


def lines(f):
    s, m, c = f["stamps"], f["mine"], f["challengers"]
    all19 = m["fights19"] + c["fights19"]
    cut = m["cut19"] + c["cut19"]
    t = f["tiers"]
    top = t.get("CHALLENGER", 0), t.get("GRANDMASTER", 0)
    every = [x for store in s.values() for x in store.values()]
    sure = sum(not x["uncertain"] for x in every)
    ranked = [s["matches"][i] for i in f["ranked"] if i in s["matches"]]
    return [
        ("Marwen's recordings, round by round", f"{m['games']} games ({m['sets'][19]} Set 19, {m['sets'][18]} Set 18), "
         f"{m['fights']:,} fights", "`data/lab/mine.jsonl.gz`"),
        ("Challenger recordings, listed", f"{len(s['recordings']):,} ({by_period(s['recordings'].values())})",
         "`collect.db`, table `recordings`"),
        ("...with a download address today", f"{f['urls']:,}", "`data/challengers/boards.json`"),
        ("...downloaded, with both boards", f"**{c['both']:,} games, {c['players']} players, {c['fights']:,} fights** "
         f"({c['games'] - c['both']} more without both boards)", "`data/lab/challengers.jsonl.gz`"),
        ("Set 19 fights usable", f"**{len(all19):,} from {m['sets'][19] + c['sets'][19]:,} games** ({by_period(all19)})",
         "both files above"),
        ("...the same fights by the single cut time", ", ".join(f"{p}: {cut[p]:,}" for p in PERIODS),
         "`lab/tftlab/patches.py`"),
        ("Riot matches, final boards only", f"{len(s['matches']):,} ({len(ranked):,} ranked Set 19: {by_period(ranked)})",
         "`collect.db`, table `matches`"),
        ("Players followed", f"{sum(t.values())} ({top[0]} challenger, {top[1]} grandmaster, "
         f"{sum(t.values()) - sum(top)} lower)", "`collect.db`, table `players`"),
        ("Patch stamps", f"{len(every):,} of {len(every):,} rows marked: {sure:,} sure, {len(every) - sure:,} uncertain. "
         f"Riot's own version is missing on {f['own']:,} of {len(s['matches']):,} matches", "`data/lab/stamps.db`"),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/data")
    a = ap.parse_args()
    f = facts(a.data)
    rows = lines(f)
    try:
        parts = lock.manifest(a.data)["stores"]
        rows.append(("Locked, the newest 20%", ", ".join(
            f"{k} {len(v['ids']):,} of {v['of']:,} (from {time.strftime('%d %b %H:%M', time.gmtime(v['from']))} UTC)"
            for k, v in parts.items()), "`data/lab/lock.json`"))
    except lock.Locked:
        rows.append(("Locked, the newest 20%", "no lock yet", "`data/lab/lock.json`"))
    print("| What | Count | Where |\n|---|---|---|")
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print("\nWhy uncertain:")
    for store, rows_ in f["stamps"].items():
        why = collections.Counter(x["why"] for x in rows_.values() if x["uncertain"])
        print(f"- {store}: {len(rows_):,} games, {sum(why.values()):,} uncertain"
              + "".join(f"; {n:,} {w}" for w, n in why.most_common()))


if __name__ == "__main__":
    main()
