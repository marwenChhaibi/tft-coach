"""What could `rivals` find? Made-up games with a known gap, on the players and situations of the older open games.

    python -m tftlab.madeup_rivals OUT       in blocks (`blocks`), for scripts/idle.ps1
    python -m tftlab.madeup_rivals OUT say   the table, when all blocks are there

Each set draws games from the SAME players, each as often as in the older games, with real health, gold, level, holdings
and sightings. Only the place is made up, so no real link between a sighting and a place is used or shown:
a player's own level and own hand with Jax, health and gold, the gap, and luck, as whole places from 1 to 8 as common as
the real ones. A start with one board missing may have met a rival nobody recorded; its place then feels it.

Written before the first run. Two errors are tried: comp's careful one, and the same without its factor 1.2. The plain one
is used only when a gap of 0 passes in at most 5% of the sets in BOTH zero settings; otherwise the careful one. With the
one chosen: go on when 0.8 is found in at least 80% at 2,500 games and 0 passes in at most 5%; otherwise stop.
"""
from __future__ import annotations

import os
import sys

import numpy as np

from . import blocks, comp, leads, lock, rivals

SETS = 2000
PART = 50                                     # sets in one item
# games, gap, how much the gap differs between players. The first three decide, the others are shown.
SETTINGS = ((2500, 0.0, 0.0), (2500, 0.0, 0.5), (2500, 0.8, 0.0),
            (2500, 0.8, 0.5), (2500, 0.65, 0.0), (2500, 1.0, 0.0), (2110, 0.8, 0.0), (3090, 0.8, 0.0))
PLAYER, HAND = 0.5, 0.5                       # places: how much players differ, and once more with Jax starts
HEALTH, GOLD = -0.6, -0.3                     # places for one usual step more
MISSED = 0.12                                 # a sixth board shows a rival about this often
ITEMS = [[*s, n] for s in SETTINGS for n in range(SETS // PART)]


def pool(games):
    """The older games by player, `None` for a game the test cannot use, how common each place is, usual health and gold."""
    rows, _ = rivals.table(games)
    by = {s["id"]: s for s in rows}
    use = [g for g in games if g["stamp"]["period"] == leads.PERIOD and not g["stamp"]["uncertain"]]
    players = {}
    for g in use:
        s = by.get(g["id"])
        players.setdefault(g["player"], []).append(s and {k: s[k] for k in ("player", "state", "start", "seen", "boards")})
    places = np.bincount([g["place"] for g in use if 1 <= (g["place"] or 0) <= 8], minlength=9)[1:]
    state = np.array([s["state"][:2] for s in rows], float)
    return [players[p] for p in sorted(players)], places / places.sum(), state.mean(0), np.where(state.std(0) > 0, state.std(0), 1)


def tilts(common):
    """Averages, and the running sums of the place chances that give them: the common chances leaned one way."""
    lean = np.linspace(-3, 3, 1201)
    p = common * np.exp(lean[:, None] * (np.arange(1, 9) - 4.5))
    p /= p.sum(1, keepdims=True)
    return p @ np.arange(1, 9), p.cumsum(1)


def draw(made, n, gap, differ, rng):
    """`n` made-up games as rows for `rivals.measure`; those the test cannot use are gone."""
    players, common, middle, spread = made
    k = len(players)
    own, hand, more = rng.normal(0, PLAYER, k), rng.normal(0, HAND, k), rng.normal(0, 1, k) * differ
    share = np.array([len(p) for p in players], float)
    rows, want = [], []
    for i in rng.choice(k, n, p=share / share.sum()):
        s = players[i][rng.integers(len(players[i]))]
        if s is None:
            continue
        met = s["seen"] or (s["start"] and s["boards"] < len(rivals.EARLY) and rng.random() < MISSED)
        x = (np.array(s["state"][:2], float) - middle) / spread
        rows.append(dict(s))
        want.append(own[i] + HEALTH * x[0] + GOLD * x[1] + s["start"] * hand[i] + met * (gap + more[i]))
    want = np.array(want) + common @ np.arange(1, 9)
    averages, sums = tilts(common)
    at = np.clip(np.searchsorted(averages, want), 0, len(averages) - 1)
    for s, place in zip(rows, 1 + (rng.random(len(rows))[:, None] > sums[at][:, :-1]).sum(1)):
        s["place"] = int(place)
    return rows


_made = None


def work(item, seed):
    """[sets, passed with the careful error, passed with the plain one, sum of gaps, sum of seen, sum of unseen]."""
    global _made
    if _made is None:
        _made = pool(lock.games(os.environ.get("DATA", "/data"), "challengers"))
    n, gap, differ, _ = item
    rng, out = np.random.default_rng(seed), np.zeros(6)
    for _ in range(PART):
        m = rivals.measure(draw(_made, n, gap, differ, rng), careful=True)
        if m["gap"] is None:                          # too few starts: a set that did not pass
            out[0] += 1
            continue
        out += [1, m["passes"], m["gap"] > rivals.Z * m["error"] / comp.WIDEN, m["gap"], m["seen"], m["unseen"]]
    return out.tolist()


def decide(share):
    """share: {setting: (careful, plain)}. Returns (which error, go on?)."""
    zero, uneven, big = SETTINGS[:3]
    plain = max(share[zero][1], share[uneven][1]) <= .05
    return ("plain" if plain else "careful"), bool(share[zero][plain] <= .05 and share[big][plain] >= .80)


def say(results):
    total = {}
    for item, r in zip(ITEMS, results):
        total[tuple(item[:3])] = total.get(tuple(item[:3]), 0) + np.array(r)
    share = {s: (t[1] / t[0], t[2] / t[0]) for s, t in total.items()}
    lines = ["games  gap  differs  careful  plain  average gap  seen  unseen"]
    for (n, gap, differ), t in total.items():
        lines.append(f"{n:5d} {gap:4.2f} {differ:8.1f} {t[1] / t[0]:8.1%} {t[2] / t[0]:6.1%} "
                     f"{t[3] / t[0]:12.2f} {t[4] / t[0]:5.0f} {t[5] / t[0]:7.0f}")
    error, go = decide(share)
    return "\n".join([*lines, f"error: {error}; {'go on' if go else 'STOP'}"])


if __name__ == "__main__":
    from tftlab import madeup_rivals             # by its real name, so the other processes find `work`
    if sys.argv[2:] == ["say"]:
        print(say(blocks.read(sys.argv[1])))
    else:
        sys.exit(0 if blocks.run(ITEMS, madeup_rivals.work, sys.argv[1], size=1) else blocks.STOPPED)
