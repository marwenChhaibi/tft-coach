"""Exam, kind 2: pairs of similar spots from two players, picked from the facts alone. The choices stay closed.

    python -m tftlab.pairs count [--data /data]      (how many pairs there are; no choice and no final place is read)

A spot is what a player had when a round began, read by `choice.inputs` from the rounds before it, with the repairs of `value.py`:
the gold for a win is not added twice, a streak also pays after monsters, health is the one the round starts with, and things without a
price make no pair. That health is the only thing read from the round itself, so rounds whose choice turns out to be unsure are still in the count: 0 to 9% of the spots of a round (docs/tests).
Two spots can be a pair when they are from the same round and two players, with the same level, experience within one purchase and
gold within 5. Each of six facts must then be alike or clearly different; anything between rules the pair out.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from unittest import mock

import numpy as np

from . import choice, choices, costs, season, shop

BEFORE = {**choices.ROUNDS, choice.ROUND: choice.LAST}
ROUNDS = ("3-2", "3-5", "4-1", "4-2", "4-5", "5-1")
FACTS = ("health", "streak", "two", "pairs", "parts", "reroll")
CARDS = {"3-2": "stage 3", "3-5": "stage 3", "4-1": "4-1 and 4-2", "4-2": "4-1 and 4-2", "4-5": "4-5 and 5-1", "5-1": "4-5 and 5-1"}
GOLD, MISSING = 5, 4
CLEAR = {"health": 20, "two": 2, "pairs": 2, "parts": 2}
ALIKE = {"strict": {"health": 8, "two": 0, "pairs": 0, "parts": 0}, "wide": {"health": 12, "two": 1, "pairs": 1, "parts": 1}}
RUN = 2                                                     # a streak pays from two in a row: losing against winning is the clear difference
CHEAP, COPIES = 3, 5                                        # a reroll game: five copies or more of one unit that costs 1 to 3
TWINS = 40                                                  # twins wanted per round; every other spot goes to one clear fact first
USED = "wide"                                               # fixed on 27 Dec 2026 from the counts alone; "strict" is only shown beside it
SEED = 42


def begins(game, round_, last_round, price):
    """(the numbers a player has when the round begins, the round before), or a reason why they are not known."""
    with mock.patch.multiple(choice, ROUND=round_, LAST=last_round):
        rounds = choice.before(game)
        x = choice.inputs(rounds)
    health = next((r["hp0"] for r in game["rounds"] if r["r"] == round_), None)
    if any(r["hp1"] is not None and r["hp1"] <= 0 for r in rounds) or health is not None and health <= 0:
        return "already out"
    if isinstance(x, str) or health is None:
        return "not known"
    last = rounds[-1]
    copies = collections.Counter(season.form(u[0]) for u in last["me"] + last["bench"] if u[1] == 1 and price.get(season.form(u[0])) != 0)
    return {**x, "health": health, "gold": last["gold"] + shop.income(last["gold"], x["streak"]), "pairs": sum(n == 2 for n in copies.values())}, last


def spot(game, round_, price):
    """The facts at the start of the round, or a reason why they are not known."""
    x = begins(game, round_, BEFORE[round_], price)
    if isinstance(x, str):
        return x
    x, last = x
    held = collections.Counter()
    for name, stars, *_ in last["me"] + last["bench"]:
        if 1 <= price.get(season.form(name), 0) <= CHEAP:
            held[season.form(name)] += 3 ** (stars - 1)
    parts = sum(n for name, n, *_ in filter(None, last["spare"]) if name.startswith("DA_Component_"))
    return {**{k: x[k] for k in ("level", "missing", "gold", "health", "streak", "two", "pairs")}, "parts": parts,
            "reroll": int(max(held.values(), default=0) >= COPIES), "id": game["id"], "player": game["player"], "round": round_}


def run_of(streak):
    return (streak >= RUN) - (streak <= -RUN)


def compare(rows, alike):
    """For every two spots of one round: can they be a pair, which facts are clearly different, and how far apart they are."""
    col = lambda k: np.array([s[k] for s in rows], float)
    gap = lambda v: np.abs(v[:, None] - v[None, :])
    who = np.unique([s["player"] for s in rows], return_inverse=True)[1]
    gold, missing = gap(col("gold")), gap(col("missing"))
    ok = (gap(who) > 0) & (gap(col("level")) == 0) & (gold <= GOLD) & (missing <= MISSING)
    far, clear = gold / GOLD + missing / MISSING, {}
    for k, most in alike.items():
        d = gap(col(k))
        clear[k] = (d if k in ("health", "two") else gap(np.minimum(col(k), 2))) >= CLEAR[k]     # pairs and parts: two or more against none
        ok &= clear[k] | (d <= most)
        far = far + np.where(clear[k], 0, d / max(most, 1))
    run = np.array([run_of(s["streak"]) for s in rows])
    clear["streak"] = gap(run) == 2
    ok &= gap(run) != 1
    clear["reroll"] = gap(col("reroll")) > 0
    return np.triu(ok, 1), np.stack([clear[k] for k in FACTS]), far


def _order(rows, i, j, far):
    """Closest first; equally close ones in an order set by the seed."""
    mark = [hashlib.sha256(f"{SEED}|{rows[a]['id']}|{rows[b]['id']}|{rows[a]['round']}".encode()).digest()[:8] for a, b in zip(i, j)]
    return sorted(range(len(i)), key=lambda n: (round(float(far[i[n], j[n]]), 6), mark[n]))


def alone(rows, ok, clear, far, want):
    """The pairs of one sort when no other sort takes a spot first."""
    i, j = np.nonzero(ok & want(clear))
    used, out = set(), []
    for n in _order(rows, i, j, far):
        a, b = int(i[n]), int(j[n])
        if a not in used and b not in used:
            used |= {a, b}
            out.append((a, b))
    return out


def together(rows, ok, clear, far):
    """Every spot in one pair at most. The twins wanted first; then one clear fact, always the
    fact with the fewest pairs so far; then two."""
    how_many = clear.sum(0)
    used, out = set(), []

    def line(where):
        i, j = np.nonzero(ok & where)
        return iter([(int(i[n]), int(j[n])) for n in _order(rows, i, j, far)])

    def take(it, sort, fact):
        for a, b in it:
            if a not in used and b not in used:
                used.update((a, b))
                out.append({"a": a, "b": b, "sort": sort, "facts": fact(a, b)})
                return True
        return False
    names = lambda a, b: [k for n, k in enumerate(FACTS) if clear[n, a, b]]
    twins = line(how_many == 0)
    for _ in range(TWINS):
        if not take(twins, "twins", names):
            break
    lines = {k: line((how_many == 1) & clear[n]) for n, k in enumerate(FACTS)}
    got = dict.fromkeys(FACTS, 0)
    while lines:
        k = min(lines, key=lambda k: (got[k], FACTS.index(k)))
        if take(lines[k], "one", names):
            got[k] += 1
        else:
            del lines[k]
    two = line(how_many == 2)
    while take(two, "two", names):
        pass
    return out


def count(data_dir):
    ids, sha = choice.listed(data_dir)
    games = choice.games(data_dir, set(ids))
    price = costs.prices(costs.load(data_dir))
    out = {"games": len(games), "sha256 of the list": sha}
    spots = {r: [spot(g, r, price) for g in games] for r in ROUNDS}
    out["spots"] = {r: {"known": sum(isinstance(s, dict) for s in v), **collections.Counter(s for s in v if isinstance(s, str))}
                    for r, v in spots.items()}
    spots = {r: [s for s in v if isinstance(s, dict)] for r, v in spots.items()}
    out["reroll games"] = {r: sum(s["reroll"] for s in v) for r, v in spots.items()}
    for name, alike in ALIKE.items():
        here = out[name] = {"alone": {}, "together": {}, "cards": collections.Counter()}
        everyone, busy = collections.Counter(), collections.Counter()
        for r, rows in spots.items():
            ok, clear, far = compare(rows, alike)
            many = clear.sum(0)
            sorts = {"twins": lambda c: many == 0, "one": lambda c: many == 1, "two": lambda c: many == 2,
                     **{k: (lambda c, n=n: (many == 1) & c[n]) for n, k in enumerate(FACTS)}}
            here["alone"][r] = {k: len(alone(rows, ok, clear, far, w)) for k, w in sorts.items()}
            got = together(rows, ok, clear, far)
            here["together"][r] = dict(collections.Counter(p["sort"] for p in got))
            for p in got:
                everyone[p["sort"]] += 1
                for i in "ab":
                    busy[rows[p[i]]["player"]] += 1
                if p["sort"] == "one":
                    here["cards"][f"{p['facts'][0]}, {CARDS[r]}"] += 1
        here["cards"] = dict(here["cards"].most_common())
        here["all"] = {**everyone, "players": len(busy), "places taken by the five busiest":
                       round(sum(n for _, n in busy.most_common(5)) / max(1, sum(busy.values())), 3)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count",))
    ap.add_argument("--data", default="/data")
    print(json.dumps(count(ap.parse_args().data), indent=1))
