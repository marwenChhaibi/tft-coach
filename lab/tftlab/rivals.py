"""One question: do Jax starts finish worse when an early opponent showed Jax or Seraphine?

    python -m tftlab.rivals count                 how many unseen games are stored; shows no result
    python -m tftlab.rivals judge --ok "..."      the one look; refuses too early, with too few games, and a second time

A start: Jax with Seraphine, or 3 copies of either, on board or bench at 3-2. Seen: an opponent's board showed Jax or
Seraphine in one of the rounds of EARLY. A start with fewer than BOARDS of those boards recorded is left out, whether a
rival was seen or not: "not seen" would mean little there, and dropping only the unseen ones would tilt the comparison.

The gap is in places, plus is worse, at similar health, gold, level and experience one round earlier and for similar
players (`comp.gap`). ALL games teach what those are worth; the gap itself is only between seen and unseen Jax starts.
It passes when it is above 0 with one side of 5%: the direction was written before the games.

Passing means: players who met a rival early finished worse. Never: leave the comp.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import comp, leads, lock

AT = "3-2"
EARLY = ("2-1", "2-2", "2-3", "2-5", "2-6", "3-1")
BOARDS = 5
ENOUGH = 2500
LOOK = 1799308800            # 7 January 2027 08:00 UTC: games ended by leads.UNTIL have then had two morning downloads
Z = 1.6449                   # one side of 5%
CAREFUL = True               # keep comp's 1.2 on the error; the made-up check decides (`madeup_rivals`)


def ours(unit):
    return unit == "jax" or unit.startswith("seraphine")


def start(held):
    jax = held.get("jax", 0)
    seraphine = sum(n for u, n in held.items() if u.startswith("seraphine"))
    return jax >= 3 or seraphine >= 3 or (jax > 0 and seraphine > 0)


def sight(game):
    """(boards recorded in the early rounds, was a rival on one of them)."""
    rounds = {}
    for x in game["rounds"]:
        rounds.setdefault(x["r"], x)
    boards = [rounds[r]["op"] for r in EARLY if (rounds.get(r) or {}).get("op")]
    return len(boards), any(ours(comp.short(u[0])) for b in boards for u in b)


def table(games, period=leads.PERIOD):
    """(the rows to compare, how many starts were left out). Each row carries `start`, `seen` and `boards`."""
    by, rows, out = {g["id"]: g for g in games}, [], 0
    for s in comp.spots(games, AT, period):
        boards, seen = sight(by[s["id"]])
        mine = start(s["held"])
        if mine and boards < BOARDS:
            out += 1
        else:
            rows.append({**s, "start": mine, "seen": mine and seen, "boards": boards})
    return rows, out


def measure(rows, careful=CAREFUL):
    """The gap, its error and whether it passes. No gap when either group is under comp.MIN_GAMES."""
    mine = np.array([s["start"] for s in rows], float)
    seen = np.array([s["seen"] for s in rows], float)
    one = {"seen": int(seen.sum()), "unseen": int(mine.sum() - seen.sum()), "gap": None, "error": None, "passes": False}
    if min(one["seen"], one["unseen"]) < comp.MIN_GAMES:
        return one
    gap, error = comp.gap(rows, seen, comp.smooth(rows, mine))
    error = error if careful else error / comp.WIDEN
    return {**one, "gap": gap, "error": error, "passes": gap > Z * error}


def judged(data_dir):
    return Path(data_dir) / "lab" / "rivals-judged.json"


def may_open(n, now, done, ok):
    if done:
        return "the one look is used"
    if not (ok or "").strip():
        return "needs the lead's written OK"
    if now < LOOK:
        return "too early: one look, from 7 January 2027 08:00 UTC"
    if n < ENOUGH:
        return f"{n} of {ENOUGH} games: not run on this patch"
    return None


def judge(data_dir, ok, now=time.time):
    ids, file = leads.fresh(data_dir), judged(data_dir)
    no = may_open(len(ids), now(), file.exists(), ok)
    if no:
        raise SystemExit(no)
    with open(file, "x", encoding="utf-8") as f:            # the look is used from here on, even if what follows fails
        json.dump({"at": now(), "ok": ok, "ids": ids}, f)
    rows, out = table(lock.opened(data_dir, "challengers", "rivals", ok, set(ids)))
    result = {**measure(rows), "games": len(ids), "rows": len(rows), "starts left out": out,
              "players": len({s["player"] for s in rows if s["start"]})}
    with open(file.with_name("rivals-result.json"), "x", encoding="utf-8") as f:
        json.dump(result, f)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=("count", "judge"))
    p.add_argument("--ok", default="")
    p.add_argument("--data", default="/data")
    a = p.parse_args()
    if a.what == "judge":
        print(json.dumps(judge(a.data, a.ok), indent=1))
    else:
        when = datetime.fromtimestamp(LOOK, timezone.utc)
        print(f"{len(leads.fresh(a.data))} of {ENOUGH} games; one look from {when:%d %B %Y %H:%M} UTC")


if __name__ == "__main__":
    main()
