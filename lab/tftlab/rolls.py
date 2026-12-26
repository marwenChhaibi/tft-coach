"""Once a challenger rolls in a round: how many rolls, and how much gold is left at the end of it.

    python -m tftlab.rolls count  [--data /data]                (how many games, what is left out; no score)
    python -m tftlab.rolls freeze [--data /data] --page FILE --who NAME --commit ID    (after the page is committed)
    python -m tftlab.rolls judge  [--data /data] --page FILE    (every round with enough games, once, ever)

The spot, the list of games, the player groups and the redraws are those of `choice.py`, which stays as frozen for 4-2.
The rules are in docs/tests/how-far-to-roll.md. It says what is usual, never what is better, and no final place is read.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import json
import time
from pathlib import Path
from unittest import mock

import numpy as np

from . import choice, choices, lock

BEFORE = {"3-2": "3-1", "3-5": "3-3", "4-1": "3-7", "4-2": "4-1", "4-5": "4-3", "5-1": "4-7"}   # the recorded round before
GAMES, PLAYERS = 300, 30                                    # what a round needs to be judged
STRENGTHS = (.003, .01, .03, .1, .3)                        # the model's one setting, picked inside the training players
LEAST = {"rolls": 1, "left": 0}                             # "rolls" is judged, "left" (gold) is only shown


@contextlib.contextmanager
def at(round_):
    """choice.py, looking at this round. Nothing else in it changes."""
    with mock.patch.multiple(choice, ROUND=round_, LAST=BEFORE[round_]):
        yield


# ---------- one game -> one spot ----------

def rolled(game, round_):
    """(paid rolls, gold left) of this round, or why the game is not used. Unsure experience does not matter here."""
    r = next((r for r in game["rounds"] if r["r"] == round_), None)
    if r is None:
        return f"no {round_}"
    if r["hp0"] is not None and r["hp0"] <= 0:
        return "already out"
    if r["rolls"] is None:
        return "rolls not recorded"
    return (r["rolls"], r["gold"]) if r["rolls"] > 0 else "did not roll"


def spots(games_, round_):
    """-> (the spots to use, {reason: the games left out})"""
    good, out = [], collections.defaultdict(list)
    with at(round_):
        for g in games_:
            y = rolled(g, round_)
            x = choice.inputs(choice.before(g)) if isinstance(y, tuple) else None
            if isinstance(y, str):
                out[y].append(g)
            elif isinstance(x, str):
                out["round before missing or not fully recorded"].append(g)
            else:
                good.append(dict(x, id=g["id"], player=g["player"], rolls=y[0], left=y[1], unsure=choice.done(g) == "unsure experience"))
    return good, dict(out)


# ---------- the two predictors ----------

class Table:
    """The middle number for the same level and gold band; too few games: the level; then every spot of the round."""

    def __init__(self, rows, what):
        self.at, self.what = collections.defaultdict(list), what
        for s in rows:
            for k in (choice.cell(s), s["level"], None):
                self.at[k].append(s)

    def enough(self, k):
        rows = self.at.get(k, ())
        return len(rows) >= choice.GAMES and len({s["player"] for s in rows}) >= choice.PLAYERS

    def used(self, s):
        return next((k for k in (choice.cell(s), s["level"]) if self.enough(k)), None)

    def quarters(self, k):
        return [float(v) for v in np.percentile([s[self.what] for s in self.at[k]], [25, 50, 75])]

    def predict(self, rows):
        return np.array([self.quarters(self.used(s))[1] for s in rows])

    def ranges(self, rows):
        """The middle half of the same group: shown to say how wide "usual" is."""
        return np.array([self.quarters(self.used(s))[::2] for s in rows])


class Model:
    """A straight-line rule for the middle number, with a penalty on large weights."""
    columns = None

    def __init__(self, rows, what, strength):
        from sklearn.linear_model import QuantileRegressor
        x = self.read(rows)
        self.what, self.mean, self.sd = what, x.mean(0), np.where(x.std(0) > 0, x.std(0), 1)
        self.fit = QuantileRegressor(quantile=.5, alpha=strength, solver="highs").fit((x - self.mean) / self.sd, [s[what] for s in rows])

    def read(self, rows):
        return np.array([choice.numbers(s)[:self.columns] for s in rows], float)

    def predict(self, rows):
        return np.maximum(self.fit.predict((self.read(rows) - self.mean) / self.sd), LEAST[self.what])


class Small(Model):
    """Shown, not judged: the same model with level, missing experience and gold only."""
    columns = choice.SMALL


def miss(p, rows, what):
    return np.abs(p - np.array([s[what] for s in rows], float))


def unseen(make, rows, n, ask="predict"):
    """Every spot answered by a predictor that saw no game of its player."""
    who = choice.groups([s["player"] for s in rows], n)
    out = [None] * len(rows)
    for k in range(n):
        test = [i for i, s in enumerate(rows) if who[s["player"]] == k]
        if test:
            made = make([s for s in rows if who[s["player"]] != k])
            for i, v in zip(test, getattr(made, ask)([rows[i] for i in test])):
                out[i] = v
    return np.array(out)


def pick(kind, rows, what):
    """The setting with the smallest average miss among the training players alone."""
    return min(STRENGTHS, key=lambda v: float(miss(unseen(lambda r: kind(r, what, v), rows, choice.INNER), rows, what).mean()))


def said(kind, rows, what):
    """Every spot's number, by a model and a setting that never saw its player."""
    return unseen(lambda r: kind(r, what, pick(kind, r, what)), rows, choice.GROUPS)


def table(rows, what):
    return unseen(lambda r: Table(r, what), rows, choice.GROUPS)


# ---------- the pass mark ----------

def compare(rows, what):
    """Model against table on one number."""
    model, plain = miss(said(Model, rows, what), rows, what), miss(table(rows, what), rows, what)
    players = [s["player"] for s in rows]
    busiest = set(list(choice.groups(players, 1))[:choice.BUSIEST])
    few = [s for s in rows if s["player"] not in busiest]           # learned again without them
    out = {"spots": len(rows), "players": len(set(players)), "average miss": [float(model.mean()), float(plain.mean())],
           "gain": choice.gain(model, plain), "range": choice.spread(model, plain, players),
           "few": {"spots": len(few), "gain": choice.gain(miss(said(Model, few, what), few, what), miss(table(few, what), few, what))}}
    small = miss(said(Small, rows, what), rows, what)
    out["small model"] = {"gain of the small one over the table": choice.gain(small, plain), "range": choice.spread(small, plain, players),
                          "gain of the full one over the small one": choice.gain(model, small), "range of that": choice.spread(model, small, players)}
    shown = {"level 8 or more": [s["level"] >= 8 for s in rows], "level 7 or less": [s["level"] < 8 for s in rows],
             "unsure experience": [s["unsure"] for s in rows], "one roll only": [s["rolls"] == 1 for s in rows]}
    out["groups"] = {k: {"spots": int(v.sum()), "average miss": [float(model[v].mean()), float(plain[v].mean())]}
                     for k, v in ((k, np.array(v)) for k, v in shown.items()) if v.any()}
    low, high = unseen(lambda r: Table(r, what), rows, choice.GROUPS, "ranges").T
    y = np.array([s[what] for s in rows])
    out["inside the table's middle half"] = float(((low <= y) & (y <= high)).mean())
    return out


def short(rows):
    """Why this round gets no answer, or nothing."""
    n, players = len(rows), len({s["player"] for s in rows})
    return [] if n >= GAMES and players >= PLAYERS else [f"{n} rolling games from {players} players, {GAMES} from {PLAYERS} needed"]


def score(games_, round_):
    rows, _ = spots(games_, round_)
    why = short(rows)
    if why:
        return {"answer": "no answer", "why": why, "spots": len(rows)}
    out = compare(rows, "rolls")
    parts = {"average miss at least 5% smaller": out["gain"] >= choice.GAIN, "range above zero": out["range"][0] > 0,
             "without the five busiest": out["few"]["gain"] > 0}
    known = [s for s in rows if s["left"] is not None]
    rolls, left = Table(rows, "rolls"), Table(known, "left")
    cells = [{"level": k[0], "gold": k[1] * 10, "games": len(v), "players": len({s["player"] for s in v}), "enough": rolls.enough(k),
              "rolls": rolls.quarters(k), "gold left": left.quarters(k) if left.at.get(k) else None}
             for k, v in sorted((k, v) for k, v in rolls.at.items() if isinstance(k, tuple))]
    return {"answer": "trial pass" if all(parts.values()) else "fail", "parts": parts, "rolls, judged": out,
            "gold left, not judged": compare(known, "left"), "table": cells}


# ---------- counts, freeze, judge ----------

def count(games_, round_):
    rows, out = spots(games_, round_)
    whole = Table(rows, "rolls")
    used = collections.Counter("cell" if isinstance(k, tuple) else "level" if k is not None else "all" for k in map(whole.used, rows))
    five = lambda v: [float(x) for x in np.percentile(v, [0, 25, 50, 75, 100])]
    return {"games": len(games_), "rolled": len(rows), "players": len({s["player"] for s in rows}), "left out": {k: len(v) for k, v in out.items()},
            "gold left unknown": sum(s["left"] is None for s in rows), "unsure experience": sum(s["unsure"] for s in rows),
            "one roll only": sum(s["rolls"] == 1 for s in rows), "games of the five busiest": sum(n for _, n in collections.Counter(s["player"] for s in rows).most_common(choice.BUSIEST)),
            "more rolls than the gold at the start pays": sum(2 * s["rolls"] > s["gold"] for s in rows),
            "rolls": five([s["rolls"] for s in rows]), "gold left": five([s["left"] for s in rows if s["left"] is not None]),
            "gold at the start": five([s["gold"] for s in rows]), "levels": dict(sorted(collections.Counter(s["level"] for s in rows).items())),
            "table answered by": dict(used), "no answer": short(rows)}


def marks(page):
    return {**choices.marks(page), Path(__file__).name: choice._sha(__file__)}


def folder(data_dir):
    return Path(data_dir) / "lab" / "rolls"


def same_code(data_dir):
    """The files shared with the earlier tests must still be the ones those were run with."""
    old = json.loads((choices.folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))["marks"]
    now = choices.marks(__file__)
    if any(now.get(k) != v for k, v in old.items() if k != "page"):
        raise lock.Locked("the shared code is not the one the five-round test was run with")


def contents(games_):
    """A fingerprint of every round's spots: the ids alone would not show that a recording was read differently."""
    return {r: hashlib.sha256(json.dumps(spots(games_, r)[0], sort_keys=True).encode()).hexdigest() for r in BEFORE}


def same_spots(games_, page):
    """Each round's fingerprint must stand in the page, on the line of its own round."""
    lines = Path(page).read_text(encoding="utf-8").splitlines()
    now = contents(games_)
    other = [r for r, sha in now.items() if not any(line.startswith(f"| {r} |") and sha in line for line in lines)]
    if other:
        raise lock.Locked(f"the spots are not the ones the page names: {', '.join(other)}")
    return now


def freeze(data_dir, page, who, commit, now=time.time):
    if not who.strip() or not commit.strip():
        raise lock.Locked("freezing needs who and the commit of the page")
    ids, sha = choice.listed(data_dir)
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    same_code(data_dir)
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha,
           "spots": same_spots(choice.games(data_dir, set(ids)), page)}
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    with open(folder(data_dir) / "frozen.json", "x", encoding="utf-8") as f:       # never a second time
        json.dump(out, f)
    return out


def judge(data_dir, page, now=time.time):
    """Every round, each learned and judged alone, each once."""
    try:
        kept = json.loads((folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise lock.Locked("nothing is frozen yet") from None
    if kept["marks"] != marks(page):
        raise lock.Locked("the page or the code is not the frozen one")
    same_code(data_dir)
    ids, sha = choice.listed(data_dir)
    if sha != kept["games"]:
        raise lock.Locked("the list of games is not the frozen one")
    games_ = choice.games(data_dir, set(ids))
    if same_spots(games_, page) != kept["spots"]:
        raise lock.Locked("the spots are not the frozen ones")
    (folder(data_dir) / "results").mkdir()                                          # taken before the first score: one run
    out = {}
    for r in BEFORE:
        out[r] = {"at": now(), "commit": kept["commit"], **score(games_, r)}
        (folder(data_dir) / "results" / f"{r}.json").write_text(json.dumps(out[r], indent=1), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count", "freeze", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--page")
    ap.add_argument("--who", default="")
    ap.add_argument("--commit", default="")
    a = ap.parse_args()
    if a.what == "count":
        games_ = choice.games(a.data, set(choice.listed(a.data)[0]))
        out = {**{r: count(games_, r) for r in BEFORE}, "fingerprints": contents(games_)}
    else:
        out = freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze" else judge(a.data, a.page)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
