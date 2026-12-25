"""Made-up games with a known answer, in the shape of the lab files, to prove samespot.py. No real data.

    python -m tftlab.madeup_spots CASE [--games 400] [--runs 200] [--seed 0]     (one line; run cases side by side)

Every game stands in the spot of rule 3 (level 6 and 50+ gold at 3-3): A buys level 7 at 3-5, B stays 6.
`gap` is the planted answer: A's place is the place the game would have had anyway, plus `gap`, exactly.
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
