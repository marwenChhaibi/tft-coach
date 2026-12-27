"""Proof for `matters.py` before any real choice is read: the real spots, with made-up choices that follow a known rule.

    python -m tftlab.matters_proof null  --out FILE [--sets 20]                 (choices follow level and gold only)
    python -m tftlab.matters_proof right --out FILE [--sets 10] [--points 30]   (one fact is behind them: is it the one named?)
    python -m tftlab.matters_proof power --out FILE [--sets 20]                 (how small a change is still found)
    python -m tftlab.matters_proof score --out FOLDER                           (the marks, from null.jsonl, right.jsonl and power.jsonl)

Players, number of spots and facts are those of the real test. The real choice is never read: `facts` calls `matters.spot`, which has none.
Every set is one line in FILE; sets already there are not run again, so a stopped run can go on.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import random
from pathlib import Path

import numpy as np

from . import choice, matters, value

SPOTS = {"3-2": 894, "3-5": 910, "4-2": 913, "4-5": 925, "5-1": 938}     # spots of the real test, from `matters count`
SHARES = {}                                                 # {round: how often each choice was made}, from the results of the first choice tests
NULLS = ("plain", "habits", "habits and steps")
POINTS = (5, 10, 15, 20, 30, 40)
HABIT = .5                                                  # how far players lean to a choice of their own, in log odds


def facts(data_dir):
    """The spots of the real test without their choices, and as many of them."""
    games_, _ = value.listed(data_dir)
    price, out = value.table(data_dir), {}
    for r in matters.ROUNDS:
        rows = [dict(x, id=g["id"], player=g["player"]) for g in games_ for x in [matters.spot(g, r, price)] if not isinstance(x, str)]
        out[r] = random.Random(f"proof|{r}").sample(rows, min(SPOTS[r], len(rows)))
    return out


def known(data_dir):
    """How often each choice was made, as already published. Totals of a round; no fact is next to them."""
    for r in matters.ROUNDS:
        path = Path(data_dir) / "lab" / ("choice/result.json" if r == "4-2" else f"choices/results/{r}.json")
        x = json.loads(path.read_text(encoding="utf-8"))
        n = np.sum([[row["counts"][c] for c in choice.CHOICES] for row in x["table"]["rows"]], 0)
        SHARES[r] = n / n.sum()


def lean(rows, fact):
    """How strongly each spot has the fact, one step for one clear difference."""
    v = np.array([s[fact] for s in rows], float)
    return {"health": lambda: (100 - v) / matters.HEALTH, "streak": lambda: -np.clip(v, -2, 2) / 4, "two": lambda: v / 2, "reroll": lambda: v}.get(
        fact, lambda: np.minimum(v, 2) / 2)()


def pull(rows, kind, rng):
    """What draws a player to level, roll, both or save, from level and gold alone (and habits)."""
    gold, missing = (np.array([s[k] for s in rows], float) for k in ("gold", "missing"))
    cost = 4 * np.ceil(missing / 4)
    u = np.stack([np.where(gold >= cost, (gold - cost) / 25, -8), np.where(gold >= 2, gold / 25, -8), np.where(gold >= cost + 2, (gold - cost) / 15, -8), 0 * gold], 1)
    if "habits" in kind:
        own = {p: rng.normal(0, HABIT, 4) for p in sorted({s["player"] for s in rows})}
        u += [own[s["player"]] for s in rows]
    if "steps" in kind:                                     # bends the model has no column for
        u[:, 3] += 1.5 * ((gold >= 40) & (gold < 50))
        u[:, 1] += 1.5 * ((gold >= 20) & (gold < 30))
    return u


def chances(u, shares):
    """The chances, moved so that each choice is as common as in the real round."""
    add = np.zeros(4)
    for _ in range(200):
        e = np.exp(u + add - (u + add).max(1, keepdims=True))
        p = e / e.sum(1, keepdims=True)
        add += np.log(shares / p.mean(0))
    return p


def planted(rows, u, shares, fact, points):
    """(chances with this fact behind the choice to roll, how many points it really moves rolling between matched spots)"""
    m = matters.Matched(rows, fact)
    if not m.enough:
        return chances(u, shares), None
    now, other = lean(rows, fact), lean([{**s, **m.other().get(i, {})} for i, s in enumerate(rows)], fact)

    def moved(b):
        pushed = u + np.outer(b * now, [0, 1, 0, 0])
        p = chances(pushed, shares)
        back = p[m.a] * np.exp(np.outer(b * (other - now)[m.a], [0, 1, 0, 0]))      # the same spot, only this fact changed
        return p, 100 * float((p[m.a, 1] - back[:, 1] / back.sum(1)).mean())
    low, high = 0.0, 12.0
    for _ in range(14):
        mid = (low + high) / 2
        low, high = (mid, high) if moved(mid)[1] < points else (low, mid)
    return moved(high)


def one(job):
    what, kind, fact, points, n = job
    out = {"what": what, "kind": kind, "fact": fact, "points": points, "set": n, "rounds": {}, "moved": {}}
    whole = {}
    for r, rows in ROWS.items():
        rng = np.random.default_rng([n, matters.ROUNDS.index(r), sorted([*matters.FACTS, "none"]).index(fact or "none"), int(points or 0), len(what)])
        u = pull(rows, kind, rng)
        p, moved = planted(rows, u, SHARES[r], fact, points) if fact else (chances(u, SHARES[r]), None)
        if fact and moved is None:
            continue
        y = (p.cumsum(1) > rng.random((len(rows), 1))).argmax(1)
        made = [dict(s, choice=choice.CHOICES[k]) for s, k in zip(rows, y)]
        got = whole[r] = matters.ask(made, (fact,) if what == "power" else tuple(matters.FACTS), quick=True)
        out["moved"][r] = moved
        out["rounds"][r] = {f: {"answer": x["answer"], "parts": list(x.get("parts", {}).values()), "choice": x.get("card", {}).get("choice")} for f, x in got.items()}
    if what != "power":
        out["sizes"] = matters.sizes(whole)
    return out


ROWS = {}


def begin(data_dir):
    known(data_dir)
    ROWS.update(facts(data_dir))


def jobs(what, sets, points):
    if what == "null":
        return [(what, k, None, None, n) for n in range(sets) for k in NULLS]
    if what == "right":
        return [(what, "habits", f, points, n) for n in range(sets) for f in matters.FACTS]
    return [(what, "habits", f, p, n) for n in range(sets) for p in POINTS for f in matters.FACTS]


def score(folder):
    """The marks of the page, fixed before the first set was scored.

    null: of all sets, how many name any fact in any round (mark: at most 1 of 20).
    right: a set is right when the planted fact is named in more than half of its rounds and no other fact is named in any (mark: at least 8 of 10).
    power: the smallest change named in at least 8 of 10 sets, for each round and fact."""
    named = lambda x: x["answer"] in ("matters", "changes the answer")
    read = lambda name: [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()] if (p := Path(folder) / f"{name}.jsonl").exists() else []
    out = {"null": {}, "right": {}, "power": {}}
    for k in NULLS:
        some = [x for x in read("null") if x["kind"] == k]
        wrong = [[(r, f) for r, got in x["rounds"].items() for f, a in got.items() if named(a)] for x in some]
        out["null"][k] = {"sets": len(some), "with a fact named": sum(map(bool, wrong)), "named": [w for w in wrong if w]}
    for f in matters.FACTS:
        some, good, found, other = [x for x in read("right") if x["fact"] == f], 0, 0, []
        for x in some:
            mine = [named(x["rounds"][r][f]) for r in x["moved"]]
            wrong = [(r, g) for r, got in x["rounds"].items() for g, a in got.items() if g != f and named(a)]
            most = sum(mine) > len(mine) / 2
            good, found, other = good + (most and not wrong), found + most, other + wrong
        out["right"][f] = {"sets": len(some), "right": good, "named in most rounds": found, "others named": other, "cards passed together": sum(x["sizes"]["passed"] for x in some)}
    some = read("power")
    for f in matters.FACTS:
        for r in matters.ROUNDS:
            row = {}
            for p in POINTS:
                got = [(x["rounds"][r][f], x["moved"][r]) for x in some if x["fact"] == f and x["points"] == p and r in x["moved"]]
                if got:
                    row[p] = {"sets": len(got), "found": sum(named(a) for a, _ in got), "really moved": round(float(np.mean([m for _, m in got])), 1),
                              "parts": [sum(len(a["parts"]) > i and a["parts"][i] for a, _ in got) for i in range(3)]}
            enough = [v["really moved"] for v in row.values() if v["found"] >= .8 * v["sets"]]
            out["power"][f"{r} {f}"] = {"smallest found": min(enough) if enough else None, "sizes": row}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("null", "right", "power", "score"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--out", required=True, help="the file of the sets; for score, the folder they are in")
    ap.add_argument("--sets", type=int, default=20)
    ap.add_argument("--points", type=int, default=30)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.what == "score":
        print(json.dumps(score(a.out)))
        return
    path = Path(a.out)
    key = lambda x: tuple(x[k] for k in ("what", "kind", "fact", "points", "set"))
    have = {key(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
    todo = [j for j in jobs(a.what, a.sets, a.points) if j not in have]
    with multiprocessing.Pool(a.workers, begin, (a.data,)) as pool, open(path, "a", encoding="utf-8") as f:
        for got in pool.imap_unordered(one, todo):
            f.write(json.dumps(got) + "\n")
            f.flush()
    print(f"{len(todo)} sets run, {len(have)} were there")


if __name__ == "__main__":
    main()
