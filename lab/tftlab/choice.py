"""What does a challenger do at round 4-2: level, roll, both or save? A small model against a simple table.

    python -m tftlab.choice count  [--data /data]                 (how many games, what is left out; no score)
    python -m tftlab.choice sample [--data /data] --out FILE      (200 random rounds for a second reader; no score)
    python -m tftlab.choice list   [--data /data]                 (saves the game ids once; the page names their hash)
    python -m tftlab.choice freeze [--data /data] --page FILE --who NAME --commit ID     (after the page is committed)
    python -m tftlab.choice judge  [--data /data] --page FILE     (once, ever)

It copies what players usually do. It never says which choice is better, and no final place is read here.
The page docs/tests/choice-at-4-2.md holds the rules of the test. `judge` runs only when page, code and list of games are the
frozen ones, and never twice.

`before(game)` is all an input may see: the rounds before 4-2. `done(game)` is the only reader of 4-2 itself, for the answer.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import time
from pathlib import Path

import numpy as np

from . import fights, lock, patches, season, shop

ROUND, LAST = "4-2", "4-1"
PERIOD, UNTIL = "19.2b", patches.utc(2026, 12, 26)          # open games of this period that ended before this moment
CHOICES = ("level", "roll", "both", "save")
SEED, GROUPS, INNER, DRAWS = 42, 5, 4, 10000
STRENGTHS = (.003, .01, .03, .1, .3, 1.0)                   # the model's one setting (C), picked inside the training players
PULLS = (1, 4, 16)                                          # the table's one setting, picked the same way
GAMES, PLAYERS = 30, 10                                     # what a cell of the table needs
NOTE = "Does not cover the rounds with unsure experience buys (65 of 993): more often level 7 and 8, richer. Usual, not better."
GAIN, BUSIEST, OFF, SPOTS = .05, 5, .10, 100                # the pass mark


# ---------- one game -> one spot ----------

def before(game):
    """The rounds that were over when 4-2 began. Inputs are made from these and nothing else."""
    out = []
    for r in game["rounds"]:
        if r["r"] == ROUND:
            return out
        out.append(r)
    return out


def shorter(r):
    """How much shorter this player's experience bar is than the usual one (2 in some games), read from the recording."""
    return shop.XP_NEXT[r["lvl"]] - r["xpm"] if r["xpm"] and r["lvl"] in shop.XP_NEXT else 0


def inputs(rounds):
    """The spot as the player finds it when 4-2 begins, or a reason why it is not known."""
    last = rounds[-1] if rounds else None
    if not last or last["r"] != LAST:
        return "no 4-1"
    if None in (last["gold"], last["lvl"], last["xp"], last["hp1"], last["won"]) or not last["me"]:
        return "4-1 not fully recorded"
    streak = 0
    for r in rounds:
        if r["kind"] == "PVP" and r["won"] is not None:
            streak = season.next_streak(streak, r["won"])
    less = shorter(last)
    level, xp = last["lvl"], last["xp"] + shop.FREE_XP
    if level in shop.XP_NEXT and xp >= shop.XP_NEXT[level] - less:
        level, xp = level + 1, xp - shop.XP_NEXT[level] + less
    copies = collections.Counter()
    two = 0
    for name, stars, *_ in last["me"] + last["bench"]:
        two += stars == 2
        if stars == 1:
            copies[season.form(name)] += 1
    # the recorded gold already holds the win; the streak has 4-1 in it, and it pays after monsters too
    return {"level": level, "missing": max(0, shop.XP_NEXT[level] - less - xp) if level in shop.XP_NEXT else 0,
            "gold": last["gold"] + shop.income(last["gold"], streak),
            "health": last["hp1"], "streak": streak, "two": two, "pairs": sum(n == 2 for n in copies.values()),
            "reroll": level <= 6 or any(u[1] >= 3 for u in last["me"] + last["bench"])}


def done(game):
    """What the player did in 4-2, or why it cannot be said. The free 2 experience are not a purchase."""
    a, b = (next((r for r in game["rounds"] if r["r"] == k), None) for k in (LAST, ROUND))
    if b is None:
        return "no 4-2"
    if b["hp0"] is not None and b["hp0"] <= 0:
        return "already out"
    if a is None or None in (a["lvl"], a["xp"], b["lvl"], b["xp"], b["rolls"]):
        return "4-2 not fully recorded"
    more = season.total_xp(b["lvl"], b["xp"]) - season.total_xp(a["lvl"], a["xp"]) - shop.FREE_XP
    more -= shorter(a) * (b["lvl"] - a["lvl"])
    if more < 0 or more % shop.XP_BUY:
        return "unsure experience"
    return {(True, False): "level", (False, True): "roll", (True, True): "both", (False, False): "save"}[more > 0, b["rolls"] > 0]


def games(data_dir, ids=None):
    out = [g for g in lock.games(data_dir, "challengers") if g["stamp"].get("period") == PERIOD
           and not g["stamp"].get("uncertain") and g["ended"] < UNTIL]
    if ids is not None:
        out = [g for g in out if g["id"] in ids]
        if len(out) != len(ids):
            raise lock.Locked("a game of the frozen list is missing")
    return sorted(out, key=lambda g: g["id"])


def spots(games_):
    """-> (the spots to use, {reason: the games left out})"""
    good, out = [], collections.defaultdict(list)
    for g in games_:
        x, y = inputs(before(g)), done(g)
        if isinstance(x, str) or y not in CHOICES:
            out[x if isinstance(x, str) else y].append(g)
        else:
            good.append(dict(x, id=g["id"], player=g["player"], choice=y))
    return good, dict(out)


# ---------- the two predictors ----------

def groups(players, n, seed=SEED):
    """{player: group}. Whole players; the busiest are dealt first, each to the group with the fewest games so far."""
    count = collections.Counter(players)
    mark = lambda p: hashlib.sha256(f"{seed}|{p}".encode()).hexdigest()
    size, out = [0] * n, {}
    for p in sorted(count, key=lambda p: (-count[p], mark(p))):
        k = min(range(n), key=lambda i: (size[i], i))
        out[p], size[k] = k, size[k] + count[p]
    return out


def cell(s):
    return s["level"], min(max(s["gold"], 0) // 10, 8)


class Table:
    """Shares of the four choices for the same level and gold band; too few games: the level; then every spot."""

    def __init__(self, rows, pull):
        self.at = collections.defaultdict(list)
        for s in rows:
            for k in (cell(s), s["level"], None):
                self.at[k].append(s)
        self.pull, self.share = pull, {}
        self.share[None] = self._mix(None, np.full(4, .25))
        for k in [k for k in self.at if isinstance(k, int)]:
            self.share[k] = self._mix(k, self.share[None])
        for k in [k for k in self.at if isinstance(k, tuple)]:
            self.share[k] = self._mix(k, self.share[k[0]] if self.enough(k[0]) else self.share[None])

    def enough(self, k):
        rows = self.at.get(k, ())
        return len(rows) >= GAMES and len({s["player"] for s in rows}) >= PLAYERS

    def _mix(self, k, wider):
        n = np.array([sum(s["choice"] == c for s in self.at[k]) for c in CHOICES], float)
        return (n + self.pull * wider) / (n.sum() + self.pull)

    def used(self, s):
        return next((k for k in (cell(s), s["level"]) if self.enough(k)), None)

    def predict(self, rows):
        return np.array([self.share[self.used(s)] for s in rows])


SMALL = 9                                                   # the first columns: level, missing experience and gold only


def numbers(s):
    """The model's columns, all made from the listed inputs."""
    cost = 4 * -(-s["missing"] // shop.XP_BUY)              # gold to reach the next level
    high, low = float(s["level"] >= 8), float(s["level"] <= 6)
    return [low, high, s["gold"], max(0, s["gold"] - 50), low * s["gold"], high * s["gold"], cost, float(s["gold"] >= cost),
            max(0, s["gold"] - cost), s["health"], s["streak"], abs(s["streak"]), s["two"], s["pairs"]]


class Model:
    columns = None

    def __init__(self, rows, strength):
        from sklearn.linear_model import LogisticRegression
        x = self.read(rows)
        self.mean, self.sd = x.mean(0), np.where(x.std(0) > 0, x.std(0), 1)
        self.fit = LogisticRegression(C=strength, solver="newton-cg", max_iter=1000).fit((x - self.mean) / self.sd,
                                                                     [CHOICES.index(s["choice"]) for s in rows])

    def read(self, rows):
        return np.array([numbers(s)[:self.columns] for s in rows], float)

    def predict(self, rows):
        p = np.zeros((len(rows), 4))
        p[:, self.fit.classes_] = self.fit.predict_proba((self.read(rows) - self.mean) / self.sd)
        p = np.clip(p, 1e-6, None)
        return p / p.sum(1, keepdims=True)


class Small(Model):
    """Shown, not judged: the same model without the board, health, streak and items."""
    columns = SMALL


def loss(p, rows):
    return -np.log(p[np.arange(len(rows)), [CHOICES.index(s["choice"]) for s in rows]])


def unseen(make, rows, n):
    """Every spot predicted by a predictor that saw no game of its player."""
    who = groups([s["player"] for s in rows], n)
    out = np.zeros((len(rows), 4))
    for k in range(n):
        test = [i for i, s in enumerate(rows) if who[s["player"]] == k]
        if test:
            out[test] = make([s for s in rows if who[s["player"]] != k]).predict([rows[i] for i in test])
    return out


def pick(kind, settings, rows):
    """The setting with the smallest loss among the training players alone."""
    return min(settings, key=lambda v: float(loss(unseen(lambda r: kind(r, v), rows, INNER), rows).mean()))


def chances(kind, settings, rows):
    """Every spot's chances, by a predictor and a setting that never saw its player."""
    return unseen(lambda r: kind(r, pick(kind, settings, r)), rows, GROUPS)


def both(rows):
    return chances(Model, STRENGTHS, rows), chances(Table, PULLS, rows)


# ---------- the pass mark ----------

def gain(model, table):
    return float(1 - model.sum() / table.sum())


def spread(model, table, players):
    """The middle 95% of the gain when whole players are drawn again."""
    names = sorted(set(players))
    at = {p: i for i, p in enumerate(names)}
    sums = np.zeros((len(names), 2))
    np.add.at(sums, [at[p] for p in players], np.stack([model, table], 1))
    drawn = np.random.default_rng(SEED).integers(0, len(names), (DRAWS, len(names)))
    total = sums[drawn].sum(1)
    return [float(v) for v in np.percentile(1 - total[:, 0] / total[:, 1], [2.5, 97.5])]


def bands(p, rows, choices=CHOICES):
    """[from, different spots, chance said, real share] for each tenth, over the given choices. The upper edge belongs to the
    next tenth, 100% to the last."""
    spot = np.tile(np.arange(len(rows)), len(choices))
    said = np.concatenate([p[:, CHOICES.index(c)] for c in choices])
    real = np.concatenate([[s["choice"] == c for s in rows] for c in choices]).astype(float)
    k = np.minimum((said * 10).astype(int), 9)
    return [[b / 10, len(set(spot[k == b].tolist())), float(said[k == b].mean()), float(real[k == b].mean())] for b in range(10) if (k == b).any()]


def score(rows):
    y = np.array([CHOICES.index(s["choice"]) for s in rows])
    m, t = both(rows)
    lm, lt, players = loss(m, rows), loss(t, rows), [s["player"] for s in rows]
    order = groups(players, 1)                                       # busiest first, ties as in the groups
    few = [s for s in rows if s["player"] not in set(list(order)[:BUSIEST])]
    m2, t2 = both(few)                                               # learned again without them
    right = [float((p.argmax(1) == y).mean()) for p in (m, t)]
    out = {"spots": len(rows), "players": len(set(players)), "loss": [float(lm.mean()), float(lt.mean())], "gain": gain(lm, lt),
           "range": spread(lm, lt, players), "right": right, "few": {"spots": len(few), "gain": gain(loss(m2, few), loss(t2, few))},
           "bands": bands(m, rows), "bands by choice": {c: bands(m, rows, (c,)) for c in CHOICES}}
    big = [b for b in out["bands"] if b[1] >= SPOTS]
    out["parts"] = {"error at least 5% lower": out["gain"] >= GAIN, "range above zero": out["range"][0] > 0,
                    "right as often": right[0] >= right[1], "without the five busiest": out["few"]["gain"] > 0,
                    "chances hold": bool(big) and all(abs(b[2] - b[3]) <= OFF for b in big)}
    out["passed"] = all(out["parts"].values())
    shown = {"reroll": [s["reroll"] for s in rows], "not reroll": [not s["reroll"] for s in rows],
             "level 8 or more": [s["level"] >= 8 for s in rows], "level 7 or less": [s["level"] < 8 for s in rows]}
    out["shown, not judged"] = {k: {"spots": int(v.sum()), "gain": gain(lm[v], lt[v]), "right": [float((p.argmax(1) == y)[v].mean()) for p in (m, t)]}
                                for k, v in ((k, np.array(v)) for k, v in shown.items()) if v.any()}
    ls = loss(chances(Small, STRENGTHS, rows), rows)
    wider = spread(lm, ls, players)
    out["small model"] = {"gain of the small one over the table": gain(ls, lt), "range": spread(ls, lt, players),
                          "gain of the full one over the small one": gain(lm, ls), "range of that": wider,
                          "reading the board adds something": wider[0] > 0}
    whole = Table(rows, 1)
    used = collections.Counter("cell" if isinstance(k, tuple) else "level" if k is not None else "all" for k in map(whole.used, rows))
    out["table"] = {"note": NOTE, "answered by": dict(used), "rows": [
        {"level": k[0], "gold": k[1] * 10, "games": len(v), "players": len({s["player"] for s in v}), "enough": whole.enough(k),
         "counts": {c: sum(s["choice"] == c for s in v) for c in CHOICES}}
        for k, v in sorted((k, v) for k, v in whole.at.items() if isinstance(k, tuple))]}
    return out


# ---------- counts, sample, freeze, judge ----------

def looks(rows):
    """Averages of a set of spots."""
    return {k: round(sum(s[k] for s in rows) / len(rows), 1) for k in ("level", "gold", "health", "streak", "two", "pairs")} if rows else {}


def count(games_):
    """How many games, and how the ones left out differ."""
    good, out = spots(games_)
    ids = {k: len(v) for k, v in out.items()}
    lost = [x for v in out.values() for g in v if isinstance(x := inputs(before(g)), dict)]
    return {"games": len(games_), "used": len(good), "players": len({s["player"] for s in good}),
            "left out": ids, "used, average": looks(good), "left out, average": looks(lost),
            "left out who rolled": [sum(bool(next((r["rolls"] for r in g["rounds"] if r["r"] == ROUND), 0)) for g in out.get("unsure experience", ())),
                                    len(out.get("unsure experience", ()))],
            "used who rolled": [sum(s["choice"] in ("roll", "both") for s in good), len(good)],
            "choices": dict(collections.Counter(s["choice"] for s in good)), "level 8 or more": sum(s["level"] >= 8 for s in good), "reroll": sum(s["reroll"] for s in good),
            "games per group": sorted(collections.Counter(groups([s["player"] for s in good], GROUPS)[s["player"]] for s in good).values())}


def sample(data_dir, games_, n=200):
    """Random 4-1 and 4-2 rounds with what the short file says, for a reader who opens the original files."""
    have = [g for g in games_ if fights.raw_path(data_dir, g["id"]).exists()]
    pairs = [(g["id"], k) for g in have for k in (LAST, ROUND) if any(r["r"] == k for r in g["rounds"])]
    at = {g["id"]: g for g in have}
    out = []
    for i, k in random.Random(SEED).sample(pairs, min(n, len(pairs))):
        r = next(r for r in at[i]["rounds"] if r["r"] == k)
        out.append({"id": i, "round": k, **{f: r[f] for f in ("lvl", "xp", "gold", "rolls", "hp0", "hp1", "won", "me", "bench", "spare")},
                    "inputs": inputs(before(at[i])), "choice": done(at[i])})
    return out


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def marks(page):
    """What must not change between freezing and judging: the page and every file that makes a number."""
    from . import costs
    return {"page": _sha(page), **{Path(m).name: _sha(m) for m in (__file__, fights.__file__, lock.__file__, season.__file__, shop.__file__, costs.__file__, patches.__file__)}}


def folder(data_dir):
    return Path(data_dir) / "lab" / "choice"


def listed(data_dir):
    """(the ids of the test, their hash) from the saved list."""
    ids = json.loads((folder(data_dir) / "games.json").read_text(encoding="utf-8"))
    return ids, hashlib.sha256("\n".join(ids).encode()).hexdigest()


def save_list(data_dir):
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    with open(folder(data_dir) / "games.json", "x", encoding="utf-8") as f:
        json.dump(sorted(g["id"] for g in games(data_dir)), f)
    ids, sha = listed(data_dir)
    return {"games": len(ids), "sha256": sha}


def freeze(data_dir, page, who, commit, now=time.time):
    if not who.strip() or not commit.strip():
        raise lock.Locked("freezing needs who and the commit of the page")
    sha = listed(data_dir)[1]
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha}
    with open(folder(data_dir) / "frozen.json", "x", encoding="utf-8") as f:       # never a second time
        json.dump(out, f)
    return out


def judge(data_dir, page, now=time.time):
    try:
        kept = json.loads((folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise lock.Locked("nothing is frozen yet") from None
    if kept["marks"] != marks(page):
        raise lock.Locked("the page or the code is not the frozen one")
    ids, sha = listed(data_dir)
    if sha != kept["games"]:
        raise lock.Locked("the list of games is not the frozen one")
    rows, _ = spots(games(data_dir, set(ids)))
    with open(folder(data_dir) / "result.json", "x", encoding="utf-8") as f:        # taken before the first score: one run
        out = {"at": now(), "commit": kept["commit"], **score(rows)}
        json.dump(out, f, indent=1)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count", "sample", "list", "freeze", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--page")
    ap.add_argument("--who", default="")
    ap.add_argument("--commit", default="")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.what == "sample":
        rows = sample(a.data, games(a.data))
        Path(a.out).write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
        out = {"rounds": len(rows), "games": len({r["id"] for r in rows})}
    else:
        out = (count(games(a.data)) if a.what == "count" else save_list(a.data) if a.what == "list" else freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze"
               else judge(a.data, a.page))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
