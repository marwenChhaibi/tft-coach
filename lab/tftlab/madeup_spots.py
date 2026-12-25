"""Made-up games with a known answer, in the shape of the lab files, to prove samespot.py. No real data.

    python -m tftlab.madeup_spots CASE [--games 400] [--runs 200] [--seed 0]     (one line; run cases side by side)

The CASES stand in the spot of rule 3 (level 6 and 50+ gold at 3-3): A buys level 7 at 3-5, B stays 6.
`gap` is the planted answer: A's place is the place the game would have had anyway, plus `gap`, exactly.
`planted` makes games for each of the five rules, to take a rule through both steps (tests, `EveryRule`).
"""
from __future__ import annotations

import argparse
import collections

import numpy as np

from . import samespot

START = samespot.CLEAN_FROM
PRICES = {"DA_Three": 3, "DA_Four": 4}
CASES = {
    "effect": {"gap": -1},
    "worse": {"gap": 1},
    "nothing": {},
    "nothing, few players": {"players": 40, "spread": 1.5, "habit": True},
    "effect that fades": {"gap": -2, "until": 0.5},
    "health decides": {"by_health": True},
    "health decided before": {"by_early": True},
    "boards decide": {"by_boards": True},
    "one side rare": {"gap": -1, "share": 0.04},
}


def round_(label, lvl, hp0, hp1, gold=0, xp=0, xpm=36, rolls=0, me=(), bench=()):
    return {"r": label, "lvl": lvl, "hp0": hp0, "hp1": hp1, "gold": gold, "xp": xp, "xpm": xpm, "rolls": rolls,
            "me": [list(u) for u in me], "bench": [list(u) for u in bench]}


def games(rng, n=400, gap=0, share=0.5, players=200, spread=0.0, habit=False, until=1.0, by_health=False,
          by_early=False, by_boards=False):
    """n games. players, spread: how many players come back, and how much their usual places differ (in places).
    habit: a player nearly always makes the same choice, so 400 games hold far fewer than 400 answers.
    by_health, by_early, by_boards: that thing decides both the choice and the place; the choice itself does nothing."""
    skill, lean = rng.normal(0, spread, players), rng.random(players)
    out = []
    for i in range(n):
        p = int(rng.integers(players))
        hp0 = int(rng.integers(50, 101))
        hp1 = max(1, hp0 - int(rng.integers(0, 31)))
        twos = int(rng.integers(0, 4))
        pull = (hp1 - 60) / 20 if by_health else (hp0 - 75) / 12 if by_early else twos - 1.5 if by_boards else 0
        chance = share if not habit else 0.9 if lean[p] < share else 0.1
        a = rng.random() < (1 / (1 + np.exp(-2 * pull)) if pull else chance)
        usual = float(np.clip(round(rng.uniform(1.5, 7.5) + skill[p] - pull), 1, 8))
        board = [("DA_Four", 2, [])] * twos + [("DA_Three", 1, [])] * 2
        out.append({"id": f"g{i:05d}", "src": "challengers", "player": f"p_{p:012x}", "ended": START + i * 600,
                    "place": usual + (gap if a and i < n * until else 0), "set": "TFTSet19",
                    "stamp": {"period": "19.2b", "patch": "19.2", "uncertain": False, "why": ""},
                    "rounds": [round_("3-1", 6, hp0, hp0), round_("3-3", 6, hp0, hp1, int(rng.integers(50, 70)), 10, me=board),
                               round_("3-5", 7 if a else 6, hp1, hp1)]})
    return out


def test_one(gs, n=3, step=2):
    place = {g["id"]: g["place"] for g in gs}
    rs = samespot.rows(gs, samespot.RULES[n], PRICES, samespot.lobbies(gs))
    return samespot.verdict([dict(r, place=place[r["id"]]) for r in rs], samespot.RULES[n], step)


# ---- every rule, with an exact answer ------------------------------------------------------------------------------

def spot(n, a, x, y, j):
    """The rounds of a game that enters rule n. a: choice A. x, y: which of the rule's groups. j varies what may vary."""
    hp, early = (50 if x else 90), 95 + j % 5
    board = [("DA_Four", 2, [])] * (1 + j % 2) + [("DA_Three", 1, [])] * 2
    if n == 1:                                               # groups: a two-star or none, 5+ gold or less
        return [round_("1-4", 3, 100, 100, j % 5 + 5 * y, 0, 6, me=board if x else board[-2:]),
                round_("2-1", 3 if a else 4 + j % 2, 100, 100)]
    if n == 2:                                               # groups: four health bands; 12 to level, 10 or more left
        return [round_("2-6", 5, early, early), round_("3-1", 5, early, hp - 20 * y, 16 + j % 5, 6, 20, me=board),
                round_("3-2", 6 if a else 5, 90, 90)]
    if n == 3:
        return [round_("3-1", 6, early, early), round_("3-3", 6, early, hp, 50 + 10 * y + j % 5, 10, me=board),
                round_("3-5", 7 if a else 6, 90, 90)]
    # rules 4 and 5: 28 to level, 10 or more left, or 30 or more
    after = round_("4-2", 8 if a else 7, 90, 90, rolls=j % 7) if n == 4 else \
        round_("4-2", 8, 90, 90, rolls=4 + j % 3 if a else j % 3)
    return [round_("3-6", 7, early, early), round_("4-1", 7, early, hp, 30 + 20 * y + j % 5, 20, 48, me=board), after]


def outsiders(n, a, j):
    """{why: rounds} of games that must stay out of rule n, each one step away from entering."""
    def but(i=-2, **k):
        rounds = spot(n, a, 0, 0, j)
        rounds[i].update(k)
        return rounds
    out = {"reroll": but(me=[["DA_Three", 2, []]] * 2), "no gold": but(gold=None), "no board": but(me=[]),
           "another level": but(lvl=spot(n, a, 0, 0, j)[-2]["lvl"] + 1)}
    if n == 5:
        out["three rolls"] = but(-1, rolls=3)
        out["not level 8"] = but(-1, lvl=7)
    else:
        out["free level"] = but(xp=spot(n, a, 0, 0, j)[-2]["xpm"] - 2)
    if n != 1:
        out["too little gold"] = but(gold=49 if n == 3 else 15 if n == 2 else 29)
    if n > 2:
        out["only A in the group"] = [dict(r, hp1=30) if i == 1 else r for i, r in enumerate(spot(n, True, 0, 0, j))]
    return out


def planted(n, gap, blocks=(8, 2), start=START, tag="", seed=0):
    """Games for rule n whose answer is exactly `gap`, whatever the seed: (the games, {id: side} of those that count).

    In every group both sides hold the same games, but for `gap` places, and one side holds them `blocks[0]` times,
    the other `blocks[1]` times. Groups with many A are games that end well anyway, so the plain means mislead.
    The outsiders finished 8th with A and 1st with B: let a kind of them in, and the answer is no longer `gap`.
    """
    rng, made = np.random.default_rng(seed), []
    for x in (0, 1):
        for y in (0, 1):
            for a in (True, False):
                for j in range(9 * blocks[a == (x != y)]):
                    made.append(("in", a, spot(n, a, x, y, j), (2 if x == y else 5) + j % 3 + gap * a))
    for a in (True, False):
        for j in range(5):
            made += [(why, a, rounds, 8 if a else 1) for why, rounds in outsiders(n, a, j).items()]
    out, count = [], {}
    for i, k in enumerate(rng.permutation(len(made))):
        why, a, rounds, place = made[k]
        g = {"id": f"{tag}g{i:05d}", "src": "challengers", "player": f"p_{int(rng.integers(60)):012x}",
             "ended": start + i * 600 - 570 * (i % 2), "place": float(place), "set": "TFTSet19", "rounds": rounds}
        out.append(g)                                        # every second game shares the lobby of the one before
        if why == "in":
            count[g["id"]] = "A" if a else "B"
    return out, count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=CASES)
    ap.add_argument("--games", type=int, default=400)
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    got, why, cover, gaps = collections.Counter(), collections.Counter(), collections.Counter(), []
    for i in range(a.runs):
        v = test_one(games(np.random.default_rng([a.seed, i]), a.games, **CASES[a.case]))
        got[v["verdict"]] += 1
        why[v["note"] or v["why"]] += 1
        if v["result"]:
            gaps.append(v["result"]["gap"])
            for u in ("lobby", "player"):
                lo, hi = v["result"][u]
                cover[u] += lo <= CASES[a.case].get("gap", 0) <= hi
    print(f"{a.case}, {a.games} games, {a.runs} runs: {dict(got)}; average gap {np.mean(gaps):+.2f}; the range holds the "
          f"planted gap: lobbies {cover['lobby'] / a.runs:.1%}, players {cover['player'] / a.runs:.1%}; {dict(why)}")


if __name__ == "__main__":
    main()
