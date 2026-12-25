"""Made-up games with a known answer, to test the rule tester. No real game, player or number comes from here.

    python -m tftlab.madeup PART [--runs 1000] [--games 100 1000]

PART is one of: effect, nothing, trap, bins, cause, smallest, blind, players, regulars. Each prints its own
table, so they can run at the same time in separate containers.

A lobby has 8 players. Each has health two rounds ago, loses some, and then does the habit (A), does not (B) or could
not (left out). A hidden score decides the order at the end: health, luck, and the planted effect. Places are the ranking
of that score, so one player's gain is another's loss.

The planted effect is the mean gap in final place, A minus B, between otherwise equal players of one lobby. Because of
the ranking it is not the number added to the score. `true_gap` measures it by swapping: take an A and a B from one
group, swap only their choices, rank again; half the change in their distance is the effect. `shift_for` looks for the
score that gives the wanted gap.

Place spread: 8 different places always have an SD of 2.29, a little above the 2.15 of one real player's results.
"""
from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations

import numpy as np
from scipy.stats import beta

from . import rules

EDGES = [20, 40, 60, 80]
RULE = {"name": "made-up habit", "when": [["round", "==", "4-1"]], "a": [["habit", "==", "yes"]],
        "b": [["habit", "==", "no"]], "spot": {"health": EDGES}}
UNMATCHED = dict(RULE, spot={})
START = 1_790_000_000


@dataclass(frozen=True)
class Settings:
    games: int = 1000
    gap: float = 0.0            # the planted effect in places, A minus B; negative = A finishes better
    follow: float = 0.5         # share who do the habit, at average health
    could_not: float = 0.1      # share who are neither A nor B
    health_pull: float = 0.45   # how much health decides the end: about 15% of the result (real: 0% at 2-5, 34% at 5-1)
    lean: float = 0.0           # healthier players do the habit more: log-odds per SD of health
    # A cause from before the decision, one value per player per game:
    cause_choice: float = 0.0   # log-odds of doing the habit, per SD of the cause
    cause_place: float = 0.0    # score at the end, per SD
    cause_health: float = 0.0   # health two rounds earlier, per SD
    # The same players again and again, each with their own skill and taste for the habit (not linked to each other):
    pool: int = 0               # number of players; 0 = every player is new
    pool_skill: float = 0.4     # SD of skill, in score
    pool_taste: float = 1.5     # SD of taste, in log-odds
    regular: bool = False       # one player sits in every game, with such a skill and taste; the others are new
    always_a: int = 0           # one of this many people sits in every game and always does A; skill as above, the others are new


TRAP = Settings(lean=1.0)
CAUSE = Settings(cause_choice=1.0, cause_place=0.5, cause_health=8.0)


def _world(s, seed):
    """Everything but the planted effect, as games x 8 arrays."""
    rng, shape = np.random.default_rng(seed), (s.games, 8)
    cause = rng.normal(size=shape)
    before = np.clip(np.round(rng.normal(70, 15, shape) + s.cause_health * cause), 1, 100)
    lost = ((rng.random((2, *shape)) < 0.5) * np.clip(rng.normal(9, 3, (2, *shape)), 1, None)).sum(0)
    health = np.clip(np.round(before - lost), 1, None)
    fit = (health - 61) / 16.5
    score = s.health_pull * fit + np.sqrt(1 - s.health_pull ** 2) * rng.normal(size=shape) + s.cause_place * cause
    odds = np.log(s.follow / (1 - s.follow)) + s.lean * fit + s.cause_choice * cause
    who = np.arange(s.games * 8).reshape(shape)
    if s.pool:
        who = np.argsort(rng.random((s.games, s.pool)), 1)[:, :8]
        score = score + rng.normal(0, s.pool_skill, s.pool)[who]
        odds = odds + rng.normal(0, s.pool_taste, s.pool)[who]
    if s.regular:
        who[:, 0] = -1
        score[:, 0] += rng.normal(0, s.pool_skill)
        odds[:, 0] += rng.normal(0, s.pool_taste)
    did = rng.random(shape) < 1 / (1 + np.exp(-odds))
    could = rng.random(shape) >= s.could_not
    if s.always_a:
        one = rng.integers(0, s.always_a, s.games)
        who[:, 0], did[:, 0], could[:, 0] = -1 - one, True, True
        score[:, 0] += rng.normal(0, s.pool_skill, s.always_a)[one]
    return {"before": before, "health": health, "score": score, "did": did, "could": could, "who": who}


def _places(score):
    return 8 - np.argsort(np.argsort(score, 1), 1)


def _swap_gap(w, shift):
    """The mean effect over the pairs the tester would compare, with the tester's weights."""
    a, b = w["did"] & w["could"], ~w["did"] & w["could"]
    spot, score = np.digitize(w["health"], EDGES), w["score"] + shift * a
    top = bottom = 0.0
    for i, j in combinations(range(8), 2):
        for x, y in ((i, j), (j, i)):
            g = np.flatnonzero(a[:, x] & b[:, y] & (spot[:, x] == spot[:, y]))
            if not len(g):
                continue
            now, swapped = score[g], score[g].copy()
            swapped[:, x] -= shift
            swapped[:, y] += shift
            place = lambda z, k: 1 + (z > z[:, [k]]).sum(1)
            change = (place(now, x) - place(now, y) - place(swapped, x) + place(swapped, y)) / 2
            weight = 1 / ((spot[g] == spot[g, x][:, None]) & (a[g] | b[g])).sum(1)
            top, bottom = top + (weight * change).sum(), bottom + weight.sum()
    return top / bottom


@lru_cache(maxsize=None)
def shift_for(s):
    """The number to add to the score of A so that the true gap is s.gap. Found on 10,000 lobbies of their own."""
    if not s.gap:
        return 0.0
    w, low, high = _world(replace(s, games=10_000), 1), -4.0, 4.0
    for _ in range(14):
        mid = (low + high) / 2
        low, high = (mid, high) if _swap_gap(w, mid) > s.gap else (low, mid)     # more score, lower place
    return (low + high) / 2


def _shift(s):
    return shift_for(replace(s, games=0))


def true_gap(s, seed, games=20_000):
    """The effect the generator really plants, measured on fresh lobbies."""
    return _swap_gap(_world(replace(s, games=games), seed), _shift(s))


def make(s, seed):
    """Rows for the tester, one per player per game."""
    w = _world(s, seed)
    place = _places(w["score"] + _shift(s) * (w["did"] & w["could"]))
    habit = np.where(w["could"], np.where(w["did"], "yes", "no"), "could not")
    flat = zip(*(x.ravel().tolist() for x in (w["who"], place, habit, w["health"], w["before"])))
    return [{"game": f"g{k // 8}", "player": f"p{who}", "ended": START + k // 8 * 1800, "place": p, "round": "4-1",
             "habit": h, "health": now, "health_before": then} for k, (who, p, h, now, then) in enumerate(flat)]


def repeat(s, runs, first_seed, rule=RULE):
    return [rules.check(rule, make(s, first_seed + k)) for k in range(runs)]


def share(results, test):
    return sum(map(bool, map(test, results))) / len(results)


def ok(r):
    return r["state"] == "ok"


def clear(r):
    """The gap alone looks like an effect: 30 games and a range without zero, before the other guards."""
    return r["games"] >= rules.MIN_GAMES and rules.clear(r)


def caught(r):
    return r["state"] == "off" and (rules.clear(r["before"]) or rules.clear(r["before"]["by_player"]))


def covers(gap):
    return lambda r: r["low"] <= gap <= r["high"]


def line(label, s, results):
    print(f"{label:<44} {s.games:>5} games ({np.mean([r['games'] for r in results]):6.0f} compared) | {len(results)} runs"
          f" | gap {np.mean([r['gap'] for r in results]):+.2f} | ok {share(results, ok):6.1%}"
          f" | gap looks real {share(results, clear):6.1%} | stopped by earlier health {share(results, caught):6.1%}"
          f" | over players too {share(results, lambda r: clear(r) and rules.clear(r['by_player'])):6.1%}"
          f" | range holds the truth {share(results, covers(s.gap)):6.1%}, over players"
          f" {share(results, lambda r: covers(s.gap)(r['by_player'])):6.1%}", flush=True)
    return results


def highest(results):
    """The upper end of the exact 95% range of the share of `ok`: is the real rate clearly under a limit?"""
    hits = sum(map(ok, results))
    return float(beta.ppf(0.975, hits + 1, len(results) - hits))


def effect(runs, sizes):
    for gap in (-1.0, 1.0):
        s = Settings(gap=gap)
        print(f"planted {gap:+.1f}, measured by swapping {true_gap(s, 2, 100_000):+.3f}")
        for n in sizes:
            line(f"effect {gap:+.1f}", replace(s, games=n), repeat(replace(s, games=n), runs, 10_000))


def nothing(runs, sizes):
    for n in (40, *sizes):
        s = Settings(games=n)
        line("no effect", s, repeat(s, runs, 20_000))


def trap(runs, sizes):
    fine = dict(RULE, spot={"health": list(range(10, 100, 10))})
    for n in sizes:
        for lean, pull in ((1.0, 0.45), (1.0, 0.6), (2.0, 0.6)):
            s = replace(TRAP, games=n, lean=lean, health_pull=pull)
            for name, rule in (("not matched", UNMATCHED), ("bins of 20", RULE), ("bins of 10", fine)):
                line(f"trap, lean {lean}, health pull {pull}, {name}", s, repeat(s, runs, 30_000, rule))


def bins(runs, sizes):
    """The price of the earlier-health check: a habit that works AND is done more by healthy players."""
    for n in sizes:
        for wide in (20, 10, 5, 2):
            rule = dict(RULE, spot={"health": list(range(wide, 100, wide))})
            s = replace(TRAP, games=n, gap=-1.0)
            line(f"healthy players lean, worth 1.0, bins of {wide}", s, repeat(s, runs, 35_000, rule))


def cause(runs, sizes):
    for n in sizes:
        for points in (4.0, 8.0):
            s = replace(CAUSE, games=n, cause_health=points)
            line(f"earlier cause, {points:.0f} health per SD", s, repeat(s, runs, 40_000))


def smallest(runs, sizes):
    for n in sizes:
        for gap in ((0.3, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0) if n < 500 else (0.1, 0.15, 0.2, 0.25, 0.3)):
            s = Settings(games=n, gap=-gap)
            line(f"effect -{gap}", s, repeat(s, runs, 50_000))


def blind(runs, sizes):
    """What the guards cannot see. These are known weaknesses, not tests to pass."""
    for n in sizes:
        s = replace(CAUSE, games=n, cause_health=0.0)
        line("a cause that never shows in health", s, repeat(s, runs, 60_000))


def players(runs, sizes, pools=(20, 30, 200)):
    """No effect, the same players again and again. `ok` is shown WITHOUT the two minimums of players.

    Every line has seeds of its own, none of them used when the range over players was chosen (those were 65,000 up).
    """
    kept, rules.MIN_PLAYERS, rules.MIN_SIDE = (rules.MIN_PLAYERS, rules.MIN_SIDE), 0, 0
    for n in sizes:
        for k, (skill, taste) in enumerate(((0.4, 1.5), (0.8, 3.0))):
            for m, pool in enumerate((*pools, 0)):
                s = Settings(games=n, pool=pool, regular=not pool, pool_skill=skill, pool_taste=taste)
                name = f"{pool} players" if pool else "one regular"
                got = line(f"{name}, skill {skill}, taste {taste}", s,
                           repeat(s, runs, 1_000_000 * (1 + k) + 100_000 * m + 10 * n))
                print(f"    ok at most {highest(got):.2%} (upper end of its 95% range)", flush=True)
    rules.MIN_PLAYERS, rules.MIN_SIDE = kept


def regulars(runs, sizes):
    """No effect, but A is done mostly by a few regulars. With all guards, and again without the minimum per side.

    The minimum of 20 was set before these runs, from other seeds (90,000 to 114,000). Seeds here are new.
    """
    at = 5_000_000
    for n in sizes:
        for follow in (0.001, 0.1):
            for m in (6, 15, 25, 40):
                s = Settings(games=n, always_a=m, follow=follow, pool_skill=0.8)
                got, without = [], []
                for k in range(runs):               # one run's games at a time: all 2,000 together took 9.5 GB
                    rows = make(s, at + k)
                    got.append(rules.check(RULE, rows))
                    kept, rules.MIN_SIDE = rules.MIN_SIDE, 0
                    without.append(rules.check(RULE, rows))
                    rules.MIN_SIDE = kept
                at += runs
                free = share(without, ok)
                line(f"{m} always do A, others {follow:.1%}", s, got)
                print(f"    ok at most {highest(got):.2%}; without the minimum per side {free:.1%}; A is worth "
                      f"{np.mean([r['by_player']['alike_a'] for r in got]):.0f} equal players", flush=True)


PARTS = {f.__name__: f for f in (effect, nothing, trap, bins, cause, smallest, blind, players, regulars)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=PARTS)
    ap.add_argument("--runs", type=int, default=1000)
    ap.add_argument("--games", type=int, nargs="+", default=[100, 1000])
    args = ap.parse_args()
    began = time.time()
    PARTS[args.part](args.runs, args.games)
    print(f"{time.time() - began:.0f} s")
