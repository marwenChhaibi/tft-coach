"""Comps worth a second look: found on the open games, judged ONCE on games nobody had seen.

    python -m tftlab.leads scan --at 4-2     every unit and pair at a round, open games only
    python -m tftlab.leads count             how many unseen games are stored; shows no result
    python -m tftlab.leads judge             the one try; refuses before the games are there, and a second time

A scan tries hundreds of pairs, so its best ones are partly luck. `scan` prints how much of the gap is left on other
players. LEADS is the short list taken from it on 25 December 2026, before any game of 26 December was stored. It is
fixed: adding, dropping or turning a lead after that date makes it a new list that needs new games.

The rule, written before the games: judge all leads together, once, at the first count with ENOUGH games of the same
patch that ended from FROM and before UNTIL, or after UNTIL with what there is. A lead holds when its gap (`comp.gap`:
same health, gold, level and experience one round earlier, same player) points the way it was written, at 90% for the
whole list together (Holm's method). The gap at equal board strength is printed beside it and decides nothing.
The error is the largest of three: each player counted once, each game counted once, each lobby counted once
(`lobbies.py`; written on 28 December 2026, before the leads were judged).

Holds means: players who hold this finish so. It does not prove that holding it is the reason.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import time
from pathlib import Path

import numpy as np

from . import comp, lobbies, lock

PERIOD = "19.2b"
FROM, UNTIL = 1798243200, 1799154000        # 26 December 2026 00:00 UTC, 5 January 2027 13:00 UTC
ENOUGH = 1000
LUCK = 0.10                                 # chance that even one lead of the list holds by luck
LEADS = (                                   # round, units (a star: any form of it), better or worse
    ("4-2", ("jax", "seraphine*"), "better"),
    ("5-1", ("jax", "seraphine*"), "better"),
    ("4-2", ("twistedfate",), "better"),
    ("5-1", ("twistedfate",), "better"),
    ("4-2", ("ezreal", "kayn"), "worse"),
    ("5-1", ("ezreal", "kayn"), "worse"),
    ("5-1", ("kayn", "yone"), "worse"),
)


def has(held, units):
    return all(any(h.startswith(u[:-1]) for h in held) if u.endswith("*") else u in held for u in units)


def strengths(games, rows, at, model):
    """Points of each row's board in our fight model, and their square: what `comp.smooth` takes out on top."""
    by = {g["id"]: g for g in games}
    now = [next(x for x in by[s["id"]]["rounds"] if x["r"] == at) for s in rows]
    points = np.asarray(model.scores([(at, x["me"], x["tr"]) for x in now]), float)
    return np.c_[points, points ** 2]


def chance(gap, error, way):
    """How often luck alone gives a gap this far the written way."""
    z = gap / error if way == "better" else -gap / error
    return 0.5 * math.erfc(-z / math.sqrt(2))


def holm(chances, luck=LUCK):
    """Which ones hold when the whole list may be wrong only `luck` of the time. None counts as tried and failed."""
    order = sorted(range(len(chances)), key=lambda i: 1.0 if chances[i] is None else chances[i])
    out = [False] * len(chances)
    for k, i in enumerate(order):
        if chances[i] is None or chances[i] > luck / (len(chances) - k):
            break
        out[i] = True
    return out


def measure(games, leads=LEADS, period=PERIOD, model=None, lobby=None):
    """One dict per lead. With a fight model also the gap at equal board strength. `lobby`: what `together` gives."""
    out, seen = [], {}
    for at, units, way in leads:
        if at not in seen:
            rows = comp.spots(games, at, period)
            enough = len(rows) >= 2 * comp.MIN_GAMES
            seen[at] = (rows, comp.smooth(rows) if enough else None,
                        comp.smooth(rows, strengths(games, rows, at, model)) if enough and model else None)
        rows, clean, level = seen[at]
        mark = [has(s["held"], units) for s in rows]
        mine = [s for s, m in zip(rows, mark) if m]
        one = {"at": at, "units": units, "way": way, "games": len(mine), "others": len(rows) - len(mine),
               "players": len({s["player"] for s in mine}), "gap": None, "chance": None}
        r = comp.gap(rows, mark, clean, lobby) if clean else None
        if r:
            one.update(place=float(np.mean([s["place"] for s in mine])), gap=r[0], error=r[1], chance=chance(*r, way))
            if level:
                one["same_board"] = comp.gap(rows, mark, level, lobby)
        out.append(one)
    for one, ok in zip(out, holm([o["chance"] for o in out])):
        one["holds"] = ok
    return out


def together(data_dir, games):
    """{game id: lobby}. Reads the names of games that were already handed out, so an opening comes first."""
    known = lobbies.names(data_dir, [g["id"] for g in games])
    lobby = lobbies.same(games, known)
    print(f"{len(games)} recordings from {len(set(lobby.values()))} lobbies, {len(games) - len(known)} recordings without names")
    return lobby


def say(o):
    head = f"{o['at']} {' + '.join(o['units'])}, written as {o['way']}: "
    if o["gap"] is None:
        return head + f"can't say, {o['games']} games"
    text = head + f"{'HOLDS' if o['holds'] else 'does not hold'}; gap {o['gap']:+.2f} +- {o['error']:.2f} places (minus is " \
                  f"better), average place {o['place']:.2f}, {o['games']} games by {o['players']} players"
    if o.get("same_board"):
        text += "; at equal board strength {:+.2f} +- {:.2f}".format(*o["same_board"])
    return text


# ---------- the one try ----------

def judged(data_dir):
    return Path(data_dir) / "lab" / "leads-judged.json"


def fresh(data_dir):
    """Ids of the unseen games that count. Looks at end times and patches only."""
    return [i for i, t, g in lock._rows(data_dir, "challengers")
            if t is not None and FROM <= t < UNTIL and g["stamp"]["period"] == PERIOD and not g["stamp"]["uncertain"]]


def may_open(n, now, done):
    if done:
        return "the one try is used"
    if n < ENOUGH and now < UNTIL:
        return f"{n} of {ENOUGH} unseen games: too early"
    return None


def judge(data_dir, model=None, now=time.time):
    ids, file = fresh(data_dir), judged(data_dir)
    no = may_open(len(ids), now(), file.exists())
    if no:
        raise SystemExit(no)
    with open(file, "x", encoding="utf-8") as f:            # the try is used from here on, even if what follows fails
        json.dump({"at": now(), "leads": LEADS, "ids": ids}, f)
    games = lock.opened(data_dir, "challengers", "leads", "the fixed list of 25 December 2026", set(ids))
    out = measure(games, model=model, lobby=together(data_dir, games))
    with open(file.with_name("leads-result.json"), "x", encoding="utf-8") as f:
        json.dump(out, f)
    return out


# ---------- the scan ----------

def gaps(rows, groups):
    clean, out = comp.smooth(rows), {}
    for c in groups:
        r = comp.gap(rows, [comp.holds(s, c) for s in rows], clean)
        if r:
            out[c] = r
    return out


def scan(games, at, size=1, period=PERIOD, splits=6, top=5):
    """(every group with its gap, what the best `top` of one half of the players do on the other half: before, after)."""
    rows = comp.spots(games, at, period)
    held = {}
    for s in rows:
        for u in s["held"]:
            held[u] = held.get(u, 0) + 1
    units = sorted(u for u, n in held.items() if n >= comp.MIN_GAMES)
    groups = [c for c in itertools.combinations(units, size)
              if sum(comp.holds(s, c) for s in rows) >= comp.MIN_GAMES]
    who, before, after = sorted({s["player"] for s in rows}), [], []
    for seed in range(splits):
        mine = set(np.random.default_rng(seed).permutation(who)[:len(who) // 2])
        a = gaps([s for s in rows if s["player"] in mine], groups)
        b = gaps([s for s in rows if s["player"] not in mine], groups)
        best = sorted((c for c in a if c in b), key=lambda c: a[c][0] / a[c][1])[:top]
        if best:
            before.append(np.mean([a[c][0] for c in best]))
            after.append(np.mean([b[c][0] for c in best]))
    return gaps(rows, groups), (float(np.mean(before)), float(np.mean(after))) if before else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("scan", "open", "count", "judge"), help="open: the fixed list on the games it came from")
    ap.add_argument("--data", default="/data")
    ap.add_argument("--at", default="4-2")
    a = ap.parse_args()
    if a.what == "count":
        n = len(fresh(a.data))
        print(may_open(n, time.time(), judged(a.data).exists()) or f"{n} unseen games: ready for the one try")
        return
    if a.what == "scan":
        games = lock.games(a.data, "challengers")
        for size in (1, 2):
            found, halves = scan(games, a.at, size)
            order = sorted(found, key=lambda c: found[c][0] / found[c][1])
            print(f"{a.at}, groups of {size}: {len(order)} tried" + (
                f"; best five on half of the players {halves[0]:+.2f}, the same five on the others {halves[1]:+.2f}" if halves else ""))
            for c in order[:8] + order[8:][-4:]:
                print(f"  {' + '.join(c):34s} {found[c][0]:+.2f} +- {found[c][1]:.2f}")
        return
    from .stage1b import Explainer
    model = Explainer(a.data).model
    if a.what == "open":
        print("On the games the list came from. This proves nothing.")
        games = lock.games(a.data, "challengers")
        out = measure(games, model=model, lobby=together(a.data, games))
    else:
        out = judge(a.data, model)
    print("\n".join(map(say, out)))


if __name__ == "__main__":
    main()
