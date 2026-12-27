"""Where do units stand? Challengers counted by round and by player, next to your own open ranked games.

    python -m tftlab.places units --set-data FILE [--data /data]                 (once: cost, role and reach of each unit)
    python -m tftlab.places count --recordings DIR --out FILE [--data /data]     (PRIVATE: the output holds your own games)

It says what is usual, never what is better: no result of a fight and no final place is read here.
Open games of one patch period only, the same list as `choice.games`. Reads the original recordings, because the short
files keep no places.

The definitions, written before the first count:

* A board is the player's own `matchup_boards.player_board` of that round. Summons, dummies and instruments (cost 0) are
  not units. A board with a unit nobody knows, a unit without a cell or two units on one cell is left out and counted.
* MAIN CARRY: of the units whose role is not Tank, the one holding the most finished items; then the most components; then
  the most stars; then the highest cost. It holds at least one item of either kind. Two units still equal: "not clear".
* MAIN TANK: of the units whose role is Tank, chosen by exactly the same rules.
* A ranged carry reaches 3 cells or more, a melee carry 1 or 2, before items.
* Rows go from A (front) to D (back). Side, seen by the player: left is columns 1 to 3, middle 4, right 5 to 7.
* Corner: column 1 or 7 of the front row or the back row.
* Clumped: every unit can be reached from every other one by stepping from unit to touching unit. Spread is the average
  number of steps between two units, over all pairs. Both depend on how many units there are, so they are compared after
  taking away the usual value of challenger boards with as many units in the same round.
* By round: every board counts once. By player: every player counts once, whatever the number of games.
* Compared with you: the same round and the same reach of the carry. Challengers by player, their range from drawing whole
  players again. The words are fixed in `word`.

Changed after the first count, both only take hints away: fewer than ten of your boards is always "can't say", and the range
for "clumped" comes from the plain yes-or-no answers (when all your boards gave the same answer it had no width at all).
"""
from __future__ import annotations

import argparse
import collections
import itertools
import json
import re
from pathlib import Path

import numpy as np
from scipy.stats import norm, t as student

from . import choice, costs, fights, walk

ROUNDS = ("2-5", "3-2", "4-2", "5-1")
CELL = re.compile(r"^([A-D])_?([1-7])$")
SEED, DRAWS = 42, 4000
LEAST, FEW, WIDE, REGULAR = 10, 20, .15, 10      # your boards for any word, for a firm word; a percentage known worse than this says nothing; a player's boards
YES = ("carry in the back row", "carry in the front row", "carry in a corner", "carry on the left", "carry on the right",
       "carry on the tank's side", "carry touches nobody", "tank in the front row", "tank in a corner", "tank in the middle three columns")
SIZED = ("clumped", "spread")          # after taking away what is usual for that many units


# ---------- one board ----------

def cell(loc):
    m = CELL.match(loc or "")
    return ("ABCD".index(m[1]), int(m[2]) - 1) if m else None


def steps(a, b):
    """Steps between two cells. Rows B and D stand half a cell to the right of A and C."""
    (r1, c1), (r2, c2) = a, b
    q1, q2 = c1 - (r1 - r1 % 2) // 2, c2 - (r2 - r2 % 2) // 2
    return max(abs(q1 - q2), abs(r1 - r2), abs(q1 + r1 - q2 - r2))


def units(board, known):
    """[{unit, stars, items, at, cost, role, reach}] or the reason why the board is not used."""
    out = []
    for u in board or []:
        name = costs.FORMS.get(u["unit"], u["unit"])
        if u["unit"] in costs.NOT_UNITS or known.get(name, {}).get("cost") == 0:
            continue
        if name not in known:
            return "a unit nobody knows"
        at = cell(u.get("loc"))
        if at is None:
            return "a unit without a cell"
        out.append({"unit": u["unit"], "stars": int(u.get("tier") or 1), "items": [i for i in u.get("items") or [] if i], "at": at, **known[name]})
    if not out:
        return "no board"
    return "two units on one cell" if len({u["at"] for u in out}) < len(out) else out


def main_one(board, tank):
    """The main tank or the main carry, or None when nobody holds an item or two units are equal."""
    def rank(u):
        parts = sum(i.startswith("DA_Component_") for i in u["items"])
        return len(u["items"]) - parts, parts, u["stars"], u["cost"]
    held = sorted((u for u in board if (u["role"] == "Tank") == tank and u["items"]), key=rank, reverse=True)
    return None if not held or len(held) > 1 and rank(held[0]) == rank(held[1]) else held[0]


def side(at):
    return "left" if at[1] < 3 else "right" if at[1] > 3 else "middle"


def corner(at):
    return at[0] in (0, 3) and at[1] in (0, 6)


def clumped(cells):
    reached, todo = {cells[0]}, [cells[0]]
    while todo:
        here = todo.pop()
        new = [c for c in cells if c not in reached and steps(here, c) == 1]
        reached.update(new)
        todo += new
    return len(reached) == len(cells)


def look(board):
    """What is counted of one board. None where it has no answer."""
    cells = [u["at"] for u in board]
    c, k = main_one(board, False), main_one(board, True)
    out = {"units": len(cells), "clumped": float(clumped(cells)),
           "spread": float(np.mean([steps(a, b) for a, b in itertools.combinations(cells, 2)])) if len(cells) > 1 else None,
           "reach": None if c is None else "ranged" if c["reach"] >= 3 else "melee", **dict.fromkeys(YES),
           "carry row": None, "tank row": None, "carry side": None, "tank side": None}
    if c:
        r, _ = at = c["at"]
        out |= {"carry row": "ABCD"[r], "carry side": side(at), "carry in the back row": r == 3, "carry in the front row": r == 0,
                "carry in a corner": corner(at), "carry on the left": side(at) == "left", "carry on the right": side(at) == "right",
                "carry touches nobody": all(steps(at, o) != 1 for o in cells)}
    if k:
        r, col = at = k["at"]
        out |= {"tank row": "ABCD"[r], "tank side": side(at), "tank in the front row": r == 0, "tank in a corner": corner(at),
                "tank in the middle three columns": 2 <= col <= 4}
    if c and k and "middle" not in (side(c["at"]), side(k["at"])):
        out["carry on the tank's side"] = side(c["at"]) == side(k["at"])
    return out


# ---------- games -> boards ----------

def rounds(raw):
    """{round: the first record of that round}, as in `fights.compact`."""
    out = {}
    for s in fights._json(raw["stage_data"]) or []:
        out.setdefault(((s.get("match_info") or {}).get("round_type") or {}).get("stage"), s)
    return out


def read(raw, player, known, out):
    """The boards of one recording. `out` counts, per round, the ones that are not used."""
    rows, here = [], rounds(raw)
    for r in ROUNDS:
        if r not in here:
            continue
        pair = here[r].get("matchup_boards")
        board = units(pair.get("player_board") if isinstance(pair, dict) else None, known)
        if isinstance(board, str):
            out[r, board] += 1
        else:
            rows.append(dict(look(board), round=r, player=player))
    return rows


def level_out(theirs, mine):
    """`clumped` and `spread` minus what is usual for challenger boards of that round with that many units, in place."""
    usual = collections.defaultdict(list)
    for x in theirs:
        for k in SIZED:
            if x[k] is not None:
                usual[x["round"], x["units"], k].append(x[k])
    usual = {k: float(np.mean(v)) for k, v in usual.items()}
    for x in [*theirs, *mine]:
        for k in SIZED:
            at = usual.get((x["round"], x["units"], k))
            x[k + ", for its size"] = None if x[k] is None or at is None else x[k] - at


# ---------- counting ----------

def by_player(rows, key):
    """[(a player's average, that player's boards)]"""
    got = collections.defaultdict(list)
    for x in rows:
        if x[key] is not None:
            got[x["player"]].append(float(x[key]))
    return [(float(np.mean(v)), len(v)) for _, v in sorted(got.items())]


def drawn(means):
    """The average of the players when whole players are drawn again."""
    means = np.asarray(means, float)
    return means[np.random.default_rng(SEED).integers(0, len(means), (DRAWS, len(means)))].mean(1)


def part_of(rows, key):
    """By round and by player, with the middle 95% over players."""
    got = by_player(rows, key)
    if not got:
        return None
    n = sum(b for _, b in got)
    return {"boards": n, "players": len(got), "by round": sum(m * b for m, b in got) / n, "by player": float(np.mean([m for m, _ in got])),
            "range": [float(v) for v in np.percentile(drawn([m for m, _ in got]), [2.5, 97.5])]}


def split(rows, key, answers):
    """Shares of the answers, by round and by player."""
    out = {}
    for a in answers:
        s = part_of([dict(x, _=None if x[key] is None else x[key] == a) for x in rows], "_")
        out[a] = s and [s["by round"], s["by player"]]
    return out


def own(values, yes, level):
    """Your average and its range at this level of doubt: Wilson for yes or no, Student for a number."""
    v, n = np.asarray(values, float), len(values)
    m = float(v.mean())
    if yes:
        z = norm.ppf(1 - level / 2)
        mid, half = (m + z * z / 2 / n) / (1 + z * z / n), z / (1 + z * z / n) * (m * (1 - m) / n + z * z / 4 / n / n) ** .5
        return m, mid - half, mid + half
    if n < 2:
        return m, -np.inf, np.inf
    half = student.ppf(1 - level / 2, n - 1) * float(v.std(ddof=1)) / n ** .5
    return m, m - half, m + half


def gap(mine, means, yes, level, shares=None):
    """You minus the average challenger, with its range (the two ranges joined, each side its own). `shares`: the yes or no
    answers behind numbers that were put on another footing; the range is then theirs."""
    m, low, high = own(mine, yes, level)
    if shares:
        s, a, b = own(shares, True, level)
        low, high = m - (s - a), m + (b - s)
    c, d = float(np.mean(means)), drawn(means)
    a, b = np.percentile(d, [100 * level / 2, 100 - 100 * level / 2])
    return m - c, float(m - c - ((m - low) ** 2 + (b - c) ** 2) ** .5), float(m - c + ((high - m) ** 2 + (c - a) ** 2) ** .5)


def word(n, plain, strict, outside, wide):
    """clear: 20 boards or more, zero outside the range even after allowing for the number of comparisons, and you stand outside
    the middle 80% of the players. hint: zero outside the ordinary 95% range. Otherwise "no difference seen", or "can't say"
    when there are fewer than 20 boards or the range is wide. Fewer than ten boards: always "can't say"."""
    if n < LEAST:
        return "can't say"
    off = lambda r: r[1] > 0 or r[2] < 0
    if off(plain):
        return "clear" if n >= FEW and outside and off(strict) else "hint"
    return "can't say" if n < FEW or wide else "no difference seen"


def compare(theirs, mine):
    """Every measure, at every round and reach where you have a board."""
    jobs = []
    for r, reach in itertools.product(ROUNDS, ("ranged", "melee")):
        for key in (*YES, *(k + ", for its size" for k in SIZED)):
            at = [x for x in mine if (x["round"], x["reach"]) == (r, reach) and x[key] is not None]
            a = [float(x[key]) for x in at]
            b = by_player([x for x in theirs if (x["round"], x["reach"]) == (r, reach)], key)
            if a and len(b) > 1:
                jobs.append((r, reach, key, a, b, [x["clumped"] for x in at] if key.startswith("clumped") else None))
    out = []
    for r, reach, key, a, b, c in jobs:
        yes, means = key in YES, [m for m, _ in b]
        plain, strict = gap(a, means, yes, .05, c), gap(a, means, yes, .05 / len(jobs), c)
        steady = [m for m, n in b if n >= REGULAR]
        low, high = np.percentile(steady, [10, 90]) if len(steady) >= REGULAR else (np.nan, np.nan)
        m = float(np.mean(a))
        wide = plain[2] - plain[1] > 2 * WIDE if yes or key.startswith("clumped") else plain[2] - plain[1] > .5
        out.append({"round": r, "reach": reach, "what": key, "your boards": len(a), "you": m, "challengers": float(np.mean(means)),
                    "players": len(b), "gap": plain[0], "range": plain[1:], "strict range": strict[1:], "middle 80% of players": [float(low), float(high)],
                    "word": word(len(a), plain, strict, bool(m < low or m > high), wide)})
    return out


def table(rows):
    """What one side does, per round, for all carries and split by reach."""
    out = {}
    for r in ROUNDS:
        for reach in ("all", "ranged", "melee"):
            at = [x for x in rows if x["round"] == r and reach in ("all", x["reach"])]
            if at:
                out[f"{r} {reach}"] = {"boards": len(at), "players": len({x["player"] for x in at}), "units": float(np.mean([x["units"] for x in at])),
                                       "carry row": split(at, "carry row", "ABCD"), "tank row": split(at, "tank row", "ABCD"),
                                       "carry side": split(at, "carry side", ("left", "middle", "right")),
                                       "tank side": split(at, "tank side", ("left", "middle", "right")),
                                       **{k: part_of(at, k) for k in (*YES, *SIZED)}}
    return out


def habit(rows):
    """Of the players with ten boards or more whose carry is on a side: how many keep one side in 80% of them."""
    got = collections.defaultdict(list)
    for x in rows:
        if x["carry side"] in ("left", "right"):
            got[x["player"]].append(x["carry side"] == "left")
    regular = [float(np.mean(v)) for v in got.values() if len(v) >= REGULAR]
    return {"players": len(regular), "mostly left": sum(m >= .8 for m in regular), "mostly right": sum(m <= .2 for m in regular)}


# ---------- files ----------

def known_path(data_dir):
    return Path(data_dir) / "lab" / "places" / "units.json"


def make_units(data_dir, source):
    """Cost, role and reach of each unit from a set data file. Kept in the private folder."""
    got = {u["id"]: {"cost": u["cost"], "role": (u.get("role") or {}).get("cls"), "reach": u["stats"]["range"]}
           for u in json.loads(Path(source).read_text(encoding="utf-8"))["units"]}
    p = known_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(got, indent=1, sort_keys=True), encoding="utf-8")
    return got


def count(data_dir, folder):
    known = json.loads(known_path(data_dir).read_text(encoding="utf-8"))
    lost, mine_lost, theirs, mine, short = collections.Counter(), collections.Counter(), [], [], 0
    games = choice.games(data_dir)
    for g in games:
        raw = fights._read_raw(data_dir, g["id"])
        if raw is None:
            short += 1
        else:
            theirs += read(raw, g["player"], known, lost)
    wanted = {i: g for i, g in walk.ranked(data_dir).items() if g["ended"] < choice.UNTIL}
    raws = walk.recordings(data_dir, folder, wanted)
    for i, raw in sorted(raws.items()):
        mine += read(raw, "you", known, mine_lost)
    level_out(theirs, mine)
    left = lambda c: {f"{r}: {why}": n for (r, why), n in sorted(c.items())}
    return {"challengers": {"games": len(games), "without a recording": short, "players": len({x["player"] for x in theirs}), "left out": left(lost),
                            "one side": habit(theirs), "table": table(theirs)},
            "you": {"games": len(wanted), "with a recording": len(raws), "left out": left(mine_lost), "one side": habit(mine), "table": table(mine)},
            "compared": compare(theirs, mine)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("units", "count"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--set-data")
    ap.add_argument("--recordings")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.what == "units":
        if not a.set_data:
            ap.error("units needs --set-data")
        print(len(make_units(a.data, a.set_data)), "units")
        return
    if not a.recordings or not a.out:
        ap.error("count needs --recordings and --out")
    got = count(a.data, a.recordings)
    Path(a.out).write_text(json.dumps(got, indent=1), encoding="utf-8")
    print({k: v for k, v in got["challengers"].items() if k != "table"})
    print({k: v for k, v in got["you"].items() if k != "table"})
    print(collections.Counter(x["word"] for x in got["compared"]))


if __name__ == "__main__":
    main()
