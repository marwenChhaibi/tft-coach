"""The exam's marking: the bot's sealed answers against what happened and against the simple rivals. Five kinds, one verdict.

What the bot answers, for each file of `exam.py` (one question at a time, see `ask`):
    spots   {"trust": yes or no, "choice": 4 chances, "next": {"level": {"7": chance, ..}, "gold": [low, middle, high], "health": [..]}, "place": 8 chances}
    pairs   {"trust": .., "a": 4 chances, "b": 4 chances, "fact": the fact that makes the difference, or None}
    cards   {"effect": 4 differences, of the choices of the spot with more of the fact minus the other's}
    checks  {"refuse": yes or no}
    buys    {"trust": .., "buy": 5 chances}
The four choices are in the order of `choice.CHOICES`. An answer the bot does not trust is marked with the simple table's one.
The rivals learn from the older open games, never from a player that the question's `leave out` names.
Low, middle and high are the 10, 50 and 90% points. Their error is the usual one for such points: it is smallest for the honest ones.
"""
from __future__ import annotations

import collections
import copy
import math
import random

import numpy as np

from . import choice, exam, offers, pairs

KINDS = ("1", "1 buying", "2", "3", "4", "5")
LEVELS, PLACES, POINTS = 11, 8, np.array([.1, .5, .9])
LEVEL_NAMES = {str(n) for n in range(1, LEVELS)}
TABLE, SMALL = .05, .02                                     # how much lower the error must be than the table's and the small model's
EACH, ALL, PLAYERS = 500, 3000, 40                          # spots per round, spots in all, players
DIFFERENT, CLAIMED, TWINS, GAMES = 400, 200, 200, 1000
RIGHT, ABOVE, CLAIM, REAL, FALSE = .60, .05, .20, .10, .05
CARD, CARDS = 30, 10                                        # pairs behind a card, cards
OUTSIDE, SIDE = (.15, .25), (.05, .15)                      # real values outside low and high, in all and on each side
TRAPS, REFUSE, ANSWER = 200, .95, .90
REFUSED, SHARE, APART = 300, (.05, .25), .05
NAMED = .80
TAIL = .5                                                   # a 99% range: half a percent on each side
CARDS_JUDGED = False                                        # 2c is shown; only NOUR's word before the freeze can change it


# ---------- asking ----------

def ask(new, name, questions):
    """The answers of one file. The bot gets one question at a time and no list of them."""
    bot = new()
    out = {q["q"]: bot.answer(name, copy.deepcopy(q)) for q in questions}
    for q in questions:
        valid(name, q, out[q["q"]])
    return out


def alone(new, name, questions, answers, n=100, seed=choice.SEED):
    """How many answers change when a fresh bot gets only that question. Any is a sign that it links questions of one game."""
    some = random.Random(seed).sample(questions, min(n, len(questions)))
    return sum(new().answer(name, copy.deepcopy(q)) != answers[q["q"]] for q in some)


def valid(name, q, a):
    """An answer in another form is an error now, before anything is opened, and not a mark later."""
    def chances(v, n):
        if len(v) != n or not all(math.isfinite(x) and 0 <= x <= 1 for x in v) or abs(sum(v) - 1) > 1e-3:
            raise ValueError(f"{name} {q['q']}: {n} chances that add up to 1 are needed")

    def yes(k):
        if not isinstance(a[k], bool):
            raise ValueError(f"{name} {q['q']}: {k} is yes or no")
    if name == "spots":
        yes("trust"), chances(a["choice"], 4), chances(a["place"], PLACES), chances(list(a["next"]["level"].values()), len(a["next"]["level"]))
        if not all(k in LEVEL_NAMES for k in a["next"]["level"]):            # "07" or the number 7 would be read as a chance of 0 later
            raise ValueError(f"{name} {q['q']}: no such level")
        for k in ("gold", "health"):
            v = a["next"][k]
            if len(v) != 3 or not all(map(math.isfinite, v)) or sorted(v) != list(v):
                raise ValueError(f"{name} {q['q']}: low, middle and high {k}, in this order")
    elif name == "pairs":
        yes("trust"), chances(a["a"], 4), chances(a["b"], 4)
        if a["fact"] is not None and a["fact"] not in pairs.FACTS:
            raise ValueError(f"{name} {q['q']}: no such fact")
    elif name == "cards":
        if len(a["effect"]) != 4 or not all(math.isfinite(x) and -1 <= x <= 1 for x in a["effect"]) or abs(sum(a["effect"])) > 1e-3:
            raise ValueError(f"{name} {q['q']}: four differences that add up to 0 are needed")
    elif name == "checks":
        yes("refuse")
    elif name == "buys":
        yes("trust")
        if len(a["buy"]) != len(q["shop"]) or not all(math.isfinite(x) and 0 <= x <= 1 for x in a["buy"]):
            raise ValueError(f"{name} {q['q']}: one chance per unit is needed")


def ready_to_open(new, questions, answers, seals):
    """The last step before the closed file is opened, never skipped: every answer has the right form, is the one that was sealed, and comes
    out the same when a fresh bot gets that question alone."""
    for name in exam.ORDER:
        if exam.fingerprint(answers[name]) != seals[name]:
            raise ValueError(f"{name}: these are not the sealed answers")
        formed(name, questions, answers)
        if n := alone(new, name, questions[name], answers[name]):
            raise ValueError(f"{name}: {n} answers change when the question is asked alone")


def formed(name, questions, answers):
    for q in questions[name]:
        if q["q"] not in answers[name]:
            raise ValueError(f"{name} {q['q']}: no answer")
        valid(name, q, answers[name][q["q"]])


# ---------- the rows: a question with its closed answer ----------

def spots(questions, key):
    return [{**q["facts"], "q": q["q"], "leave": tuple(q["leave out"]), **{k: key["spots"][q["q"]][k] for k in ("id", "player", "choice", "next", "place")}}
            for q in questions["spots"]]


def couples(questions, key):
    """The pairs whose two choices are sure, and how many were left out."""
    out, lost = [], 0
    for q in questions["pairs"]:
        k = key["pairs"][q["q"]]
        a, b = key["spots"][k["a"]], key["spots"][k["b"]]
        if not (a["asked"] and b["asked"]):
            lost += 1
            continue
        out.append({"q": q["q"], "leave": tuple(q["leave out"]), "round": k["round"], "sort": k["sort"], "facts": k["facts"],
                    "a": {**q["a"], "choice": a["choice"], "player": a["player"]}, "b": {**q["b"], "choice": b["choice"], "player": b["player"]}})
    return out, lost


def shops(questions, key):
    """Offers in the form of offers.py, with the version that must be used and the question of each."""
    ks = [(q, key["buys"][q["q"]]) for q in questions["buys"]]
    each = np.repeat(np.arange(len(ks)), [len(k["y"]) for _, k in ks])
    return {"x": np.array([v for _, k in ks for v in k["x"]], float), "y": np.array([v for _, k in ks for v in k["y"]], bool),
            "player": np.array([k["player"] for _, k in ks], object)[each], "game": np.array([k["id"] for _, k in ks], object)[each],
            "round": np.array([k["round"] for _, k in ks], object)[each], "leave": [tuple(q["leave out"]) for q, _ in ks], "shop": each,
            "q": [q["q"] for q, _ in ks]}


# ---------- the simple rivals ----------

class Cells:
    """What happened in similar spots: the finest cell with at least 30 games from 10 players, else a coarser one."""

    def __init__(self, rows, keys, make):
        self.keys, self.make, self.at, self.done = keys, make, [], {}
        for key in keys:
            cells = collections.defaultdict(list)
            for s in rows:
                cells[key(s)].append(s)
            self.at.append(cells)
        self.all = make(rows)

    def __call__(self, s):
        for n, key in enumerate(self.keys):
            k = n, key(s)
            if k not in self.done:
                v = self.at[n].get(k[1], [])
                self.done[k] = self.make(v) if len(v) >= choice.GAMES and len({x["player"] for x in v}) >= choice.PLAYERS else None
            if self.done[k] is not None:
                return self.done[k]
        return self.all


def by(*parts):
    f = {"level": lambda s: s["level"], "gold": lambda s: s["gold"] // 10, "health": lambda s: s["health"] // 20}
    return lambda s: tuple(f[p](s) for p in parts)


def known(rows, out_too=False):
    return [s for s in rows if isinstance(s["next"], dict) and (out_too or not s["next"]["out"])]


class Formula:
    """Place from level, gold and health: one straight line, seven cuts (an ordered logistic regression)."""

    def __init__(self, rows, strength=1.0):
        from scipy.optimize import minimize
        x, y = self.read(rows), np.array([s["place"] for s in rows])
        self.mean, self.sd = x.mean(0), np.where(x.std(0) > 0, x.std(0), 1)
        x = (x - self.mean) / self.sd
        part = np.clip(np.cumsum(np.bincount(y, minlength=9)[1:])[:-1] / len(y), .01, .99)
        cuts = np.log(part / (1 - part))
        start = np.r_[np.zeros(x.shape[1]), cuts[0], np.log(np.maximum(np.diff(cuts), 1e-3))]

        def loss(v):
            p = self.shares(x, v)
            return -np.log(np.clip(p[np.arange(len(y)), y - 1], 1e-9, None)).sum() + .5 * strength * (v[:x.shape[1]] ** 2).sum()
        self.v = minimize(loss, start, method="L-BFGS-B").x

    @staticmethod
    def read(rows):
        return np.array([[s["level"], s["gold"], s["health"]] for s in rows], float)

    @staticmethod
    def shares(x, v):
        k = x.shape[1]
        cuts = v[k] + np.r_[0, np.cumsum(np.exp(np.clip(v[k + 1:], -20, 5)))]
        up = 1 / (1 + np.exp(-np.clip(cuts[None, :] - (x @ v[:k])[:, None], -40, 40)))
        return np.diff(np.c_[np.zeros(len(x)), up, np.ones(len(x))], axis=1)

    def predict(self, rows):
        return self.shares((self.read(rows) - self.mean) / self.sd, self.v)


def _shares(get, n):
    return lambda v: np.bincount([get(s) for s in v], minlength=n)[:n] / max(1, len(v))


def _points(get):
    return lambda v: np.percentile([get(s) for s in v], POINTS * 100)


def parts(rows, old):
    """(which rows, the older spots that may be used for them) for every round and version."""
    at = collections.defaultdict(list)
    for i, s in enumerate(rows):
        at[s["round"], s["leave"]].append(i)
    for (r, leave), i in sorted(at.items()):
        yield i, [s for s in old if s["round"] == r and not set(s["leave"]) & set(leave)]


TREES = dict(max_iter=40, learning_rate=.07, max_leaf_nodes=6, min_samples_leaf=20, random_state=choice.SEED)


def facts(rows, *names):
    return np.array([[s[k] for k in names] for s in rows], float).reshape(len(rows), len(names))


def bent(x, y, here, k):
    """The chances of k classes by small trees. They bend where the straight lines of the small models can't."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    p = np.full((len(here), k), 1e-4)
    if len(set(y.tolist())) == 1:
        p[:, y[0]] = 1
    else:
        fit = HistGradientBoostingClassifier(**TREES).fit(x, y)
        p[:, fit.classes_] = np.maximum(fit.predict_proba(here), 1e-4)
    return p / p.sum(1, keepdims=True)


def trees(train, here):
    """The choice from level, missing exp and gold alone."""
    known_ = ("level", "missing", "gold")
    return bent(facts(train, *known_), np.array([choice.CHOICES.index(s["choice"]) for s in train]), facts(here, *known_), 4)


def bent_later(rows, old):
    """The next round by small trees, from level, missing exp, gold and health: the low, middle and high change, each fitted alone."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    known_, n = ("level", "missing", "gold", "health"), len(rows)
    out = {"level": np.zeros((n, LEVELS)), "gold": np.zeros((n, 3)), "health": np.zeros((n, 3))}
    for i, train in parts(rows, old):
        here, alive = facts([rows[j] for j in i], *known_), known(train)
        p = bent(facts(alive, *known_), np.array([s["next"]["level"] for s in alive]), here, LEVELS)
        p[:, 0] = 0                                                              # there is no level 0
        out["level"][i] = p / p.sum(1, keepdims=True)
        for k in ("gold", "health"):
            t = known(train, k == "health")
            x, y = facts(t, *known_), np.array([s["next"][k] - s[k] for s in t], float)
            moved = [HistGradientBoostingRegressor(loss="quantile", quantile=float(z), **TREES).fit(x, y).predict(here) for z in POINTS]
            out[k][i] = np.maximum(0, here[:, known_.index(k)][:, None] + np.sort(np.stack(moved, 1), 1))
    return out


def usual(rows, old, settings=None):
    """The table's and the small model's chances of the four choices. The small model is half straight lines, half small trees: with the lines
    alone, a bot that knew the same three facts but bent them better passed. `settings` skips picking them again (for the shuffles)."""
    table, small, kept = np.zeros((len(rows), 4)), np.zeros((len(rows), 4)), {}
    for n, (i, train) in enumerate(parts(rows, old)):
        pull, strength = settings[n] if settings else (choice.pick(choice.Table, choice.PULLS, train), choice.pick(choice.Small, choice.STRENGTHS, train))
        here, kept[n] = [rows[j] for j in i], (pull, strength)
        table[i], small[i] = choice.Table(train, pull).predict(here), (choice.Small(train, strength).predict(here) + trees(train, here)) / 2
    return {"table": table, "small": small, "settings": kept}


def later(rows, old):
    """Next level by the table; gold and health: what the spot has now plus the usual change in the table's cell. And health by one usual drop
    for the whole round. With the usual amount instead of the change, knowing the exact gold was enough to beat the table (seen on shuffled answers)."""
    n = len(rows)
    out = {"level": np.zeros((n, LEVELS)), "gold": np.zeros((n, 3)), "health": np.zeros((n, 3)), "drop": np.zeros((n, 3))}
    for i, train in parts(rows, old):
        alive, every = known(train), known(train, True)
        level = Cells(alive, [by("level", "gold", "health"), by("level", "gold"), by("level")], _shares(lambda s: s["next"]["level"], LEVELS))
        gold = Cells(alive, [by("level", "gold", "health"), by("level", "gold"), by("level")], _points(lambda s: s["next"]["gold"] - s["gold"]))
        health = Cells(every, [by("level", "gold", "health"), by("level", "health"), by("health")], _points(lambda s: s["next"]["health"] - s["health"]))
        drop = np.percentile([s["next"]["health"] - s["health"] for s in every], POINTS * 100)
        for j in i:
            s = rows[j]
            out["level"][j] = level(s)
            out["gold"][j], out["health"][j] = np.maximum(0, s["gold"] + gold(s)), np.maximum(0, s["health"] + health(s))
            out["drop"][j] = np.maximum(0, s["health"] + drop)
    return out


def _line(x, y, z, strength=10.):
    """Ridge regression: (its guesses for z, what is left over at x)."""
    m, sd = x.mean(0), np.where(x.std(0) > 0, x.std(0), 1)
    a, b, c = (x - m) / sd, (z - m) / sd, y.mean()
    w = np.linalg.solve(a.T @ a + strength * np.eye(a.shape[1]), a.T @ (y - c))
    return b @ w + c, y - a @ w - c


def simple_later(rows, old, read=None):
    """The small model of the next round, from level, exp, gold and health: half straight lines (a logistic one for the level), half small trees.
    With other facts to `read`: the lines alone."""
    from sklearn.linear_model import LogisticRegression
    features, n = read or (lambda v: np.array([[s["level"], s["missing"]] + choice.numbers(s)[:10] for s in v], float)), len(rows)
    out = {"level": np.zeros((n, LEVELS)), "gold": np.zeros((n, 3)), "health": np.zeros((n, 3))}
    for i, train in parts(rows, old):
        here = [rows[j] for j in i]
        for k in ("gold", "health"):
            t = known(train, k == "health")
            guess, left = _line(features(t), np.array([s["next"][k] for s in t], float), features(here))
            out[k][i] = np.maximum(0, guess[:, None] + np.percentile(left, POINTS * 100))
        t = known(train)
        x, y = features(t), np.array([s["next"]["level"] for s in t])
        m, sd = x.mean(0), np.where(x.std(0) > 0, x.std(0), 1)
        if len(set(y.tolist())) == 1:
            out["level"][i, y[0]] = 1
            continue
        fit = LogisticRegression(C=.1, solver="newton-cg", max_iter=300).fit((x - m) / sd, y)
        p = np.zeros((len(i), LEVELS))
        p[:, fit.classes_] = fit.predict_proba((features(here) - m) / sd)
        out["level"][i] = p
    if read is None:
        other = bent_later(rows, old)
        out = {k: (v + other[k]) / 2 for k, v in out.items()}
    return out


def ends(rows, old):
    table, formula = np.zeros((len(rows), PLACES)), np.zeros((len(rows), PLACES))
    for i, train in parts(rows, old):
        cells, here = Cells(train, [by("level", "health"), by("level")], _shares(lambda s: s["place"] - 1, PLACES)), [rows[j] for j in i]
        table[i], formula[i] = [cells(s) for s in here], Formula(train).predict(here)
    return {"table": table, "formula": formula}


def bought(new, old, settings=None):
    """The table's and the small model's chance of buying each offer."""
    table, small, kept = np.zeros(len(new["y"])), np.zeros(len(new["y"])), {}
    versions, trained = np.array([str(v) for v in new["leave"]])[new["shop"]], np.array([v[0] if v else -1 for v in old["leave"]])[old["shop"]]
    for v in sorted(set(new["leave"])):
        here, train = offers.cut(_plain(new), versions == str(v)), offers.cut(_plain(old), ~np.isin(trained, v))
        kept[v] = settings[v] if settings else (offers.pick(offers.Table, offers.PULLS, train), offers.pick(offers.Small, offers.STEPS, train))
        table[versions == str(v)] = offers.Table(train, kept[v][0]).predict(here)
        small[versions == str(v)] = offers.Small(train, kept[v][1]).predict(here)
    return {"table": table, "small": small, "settings": kept}


def _plain(rows):
    return {k: rows[k] for k in ("x", "y", "player", "game")}


# ---------- luck ----------

class Redraw:
    """Whole players drawn again. A spot counts as often as its player, a pair as often as both its players together."""

    def __init__(self, a, b=None, draws=choice.DRAWS):
        names = sorted(set(a) | set(b or ()))
        at = {p: n for n, p in enumerate(names)}
        k = len(names)
        rng = np.random.default_rng(choice.SEED)
        self.times = np.stack([np.bincount(rng.integers(0, k, k), minlength=k) for _ in range(draws)]).astype(float)
        self.a, self.b, self.k = np.array([at[p] for p in a], int), None if b is None else np.array([at[p] for p in b], int), k
        busy = collections.Counter(a) + collections.Counter(b or ())
        five = {at[p] for p, _ in sorted(busy.items(), key=lambda v: (-v[1], v[0]))[:choice.BUSIEST]}
        self.few = np.array([x not in five for x in self.a], bool) & (True if b is None else np.array([x not in five for x in self.b], bool))

    def sums(self, v):
        """The sum of v in each draw."""
        v = np.asarray(v, float)
        if self.b is None:
            return self.times @ np.bincount(self.a, v, self.k)
        both = np.zeros((self.k, self.k))
        np.add.at(both, (self.a, self.b), v)
        return ((self.times @ both) * self.times).sum(1)


def low(values):
    """The lower end of the 99% range; a draw without any case counts as the worst one."""
    return float(np.percentile(np.where(np.isfinite(values), values, -9), TAIL))


def _divide(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.asarray(a, float) / np.asarray(b, float)


def lower(mine, rival, redraw, mark, on=None):
    """How much lower my error is than a rival's: the gain, its 99% low end, the gain without the five busiest players."""
    on = np.ones(len(mine), bool) if on is None else on
    m, r = np.where(on, mine, 0), np.where(on, rival, 0)
    out = {"gain": float(1 - _divide(m.sum(), r.sum())), "low": low(1 - _divide(redraw.sums(m), redraw.sums(r))),
           "few": float(1 - _divide(m[redraw.few].sum(), r[redraw.few].sum())), "mark": mark}
    return {**out, "ok": bool(out["gain"] >= mark and out["low"] > 0 and out["few"] > 0)}


def honest(said, real, unit=None, need=choice.SPOTS):
    """Every tenth of the chances with enough different spots (or games) behind it: said and real within 10 points."""
    said, real, k = np.asarray(said, float), np.asarray(real, float), np.minimum((np.asarray(said) * 10).astype(int), 9)
    unit = np.arange(len(said)) if unit is None else np.asarray(unit)
    groups = [[b / 10, len(set(unit[k == b].tolist())), float(said[k == b].mean()), float(real[k == b].mean())] for b in range(10) if (k == b).any()]
    big = [g for g in groups if g[1] >= need]
    return {"groups": groups, "ok": bool(big) and all(abs(g[2] - g[3]) <= choice.OFF for g in big)}


def result(enough, checks, **shown):
    """pass, fail, or no answer when there are too few spots. No answer is never a pass."""
    return {"answer": "no answer" if not all(enough.values()) else "pass" if all(checks.values()) else "fail", "enough": enough, "checks": checks, **shown}


# ---------- kind 1 ----------

def log_loss(p, right):
    p = np.clip(p, 1e-6, None)
    return -np.log((p / p.sum(1, keepdims=True))[np.arange(len(p)), right])


def enough(rows):
    per = collections.Counter(s["round"] for s in rows)
    return {"spots in each round": all(per[r] >= EACH for r in pairs.ROUNDS), "spots in all": len(rows) >= ALL, "players": len({s["player"] for s in rows}) >= PLAYERS}


def kind1(p, rivals, rows, redraw):
    y = np.array([choice.CHOICES.index(s["choice"]) for s in rows])
    mine, table, small = (log_loss(v, y) for v in (p, rivals["table"], rivals["small"]))
    a, b = lower(mine, table, redraw, TABLE), lower(mine, small, redraw, SMALL)
    h = honest(p.T.ravel(), (y[None, :] == np.arange(4)[:, None]).ravel(), np.tile(np.arange(len(rows)), 4))
    r = np.array([s["round"] for s in rows])
    return result(enough(rows), {"against the table": a["ok"], "against the small model": b["ok"], "chances hold": h["ok"]}, table=a, small=b, chances=h,
                  rounds={k: [float(1 - mine[r == k].sum() / v[r == k].sum()) for v in (table, small)] for k in pairs.ROUNDS if (r == k).any()})


def kind1_buying(p, rivals, rows, redraw):
    mine, table, small = (offers.loss(v, rows["y"]) for v in (p, rivals["table"], rivals["small"]))
    a, b, h = lower(mine, table, redraw, TABLE), lower(mine, small, redraw, SMALL), honest(p, rows["y"])
    spots_ = collections.Counter(r for _, r in set(zip(rows["game"].tolist(), rows["round"].tolist())))
    need = {"spots in each round": all(spots_[r] >= EACH for r in pairs.ROUNDS), "spots in all": sum(spots_.values()) >= ALL,
            "players": len(set(rows["player"].tolist())) >= PLAYERS}
    return result(need, {"against the table": a["ok"], "against the small model": b["ok"], "chances hold": h["ok"]}, table=a, small=b, chances=h)


# ---------- kind 2 ----------

def way_round(pa, pb, ca, cb):
    """1 when the chances fit the choices better as given than swapped, 0 when worse, a half when equal."""
    n = np.arange(len(ca))
    this, other = pa[n, ca] * pb[n, cb], pa[n, cb] * pb[n, ca]
    return np.where(np.isclose(this, other, rtol=1e-9, atol=0), .5, (this > other).astype(float))


def kind2(pa, pb, small, rows, redraw, cards=None):
    """pa, pb: the bot's chances for the two spots; small: the small model's two. Twins are for the false claims, not for 2a: there "no
    real difference" is the right answer."""
    ca, cb = (np.array([choice.CHOICES.index(s[k]["choice"]) for s in rows], int) for k in "ab")
    twin = np.array([s["sort"] == "twins" for s in rows], bool)
    differ = (ca != cb) & ~twin
    mine, theirs = way_round(pa, pb, ca, cb), way_round(*small, ca, cb)
    n, few = redraw.sums(differ), redraw.few & differ

    def right_part(v):
        return float(_divide(v[differ].sum(), differ.sum())), _divide(redraw.sums(np.where(differ, v, 0)), n), float(_divide(v[few].sum(), few.sum()))
    (m, md, mf), (s, sd, sf) = right_part(mine), right_part(theirs)
    gap = pa - pb
    c = np.abs(gap).argmax(1)
    at = np.arange(len(rows))
    claims = np.abs(gap[at, c]) >= CLAIM
    real = np.sign(gap[at, c]) * ((ca == c).astype(float) - (cb == c))
    on = claims & ~twin
    size, false = float(_divide(real[on].sum(), on.sum())), float(_divide((claims & twin).sum(), twin.sum()))
    size_low = low(_divide(redraw.sums(np.where(on, real, 0)), redraw.sums(on)))
    size_few = float(_divide(real[on & redraw.few].sum(), (on & redraw.few).sum()))
    need = {"2a pairs with different choices": int(differ.sum()) >= DIFFERENT, "2b claimed gaps": int(on.sum()) >= CLAIMED, "2b twins": int(twin.sum()) >= TWINS}
    checks = {"2a right side": m >= RIGHT and low(md) > .5 and mf > .5, "2a above the small model": m - s >= ABOVE and low(md - sd) > 0 and mf - sf > 0,
              "2b the gap is real": size >= REAL and size_low > 0 and size_few > 0, "2b few claims among twins": false <= FALSE}
    shown = {"right": [m, s], "low": [low(md), low(md - sd)], "pairs": {"different": int(differ.sum()), "equal": int((~differ & ~twin).sum()), "twins": int(twin.sum()),
             "claims": int(on.sum())}, "size": [size, size_low], "claims among twins": false}
    if cards is not None:
        shown["2c, " + ("judged" if CARDS_JUDGED else "shown, not judged")] = c2 = which_fact(cards, rows, ca, cb, redraw)
        if CARDS_JUDGED:
            need["2c cards"], checks["2c cards"] = c2["enough"], c2["ok"]
    return result(need, checks, **shown)


def signs(rows, k):
    """1 when a has more of the fact, -1 when b has."""
    return np.array([np.sign(s["a"][k] - s["b"][k]) for s in rows], float)


def which_fact(cards, rows, ca, cb, redraw):
    """2c. `cards`: {(fact, rounds, leave out): effect}. The one-fact pairs show the real change; a card counts with 30 pairs or more."""
    did = (ca[:, None] == np.arange(4)).astype(float) - (cb[:, None] == np.arange(4))
    kinds = sorted({(k[0], k[1]) for k in cards})
    told = {k: np.zeros((len(rows), 4)) for k in ("card", "same")}
    where = {}
    for f, r in kinds:
        on = np.array([s["sort"] == "one" and s["facts"] == [f] and pairs.CARDS[s["round"]] == r for s in rows], bool)
        where[f, r] = on
        for i in np.nonzero(on)[0]:
            v = rows[i]["leave"]
            told["card"][i] = cards[f, r, v]
            told["same"][i] = np.mean([cards[g, q, v] for g, q in kinds if g == f], axis=0)
    on_ = {k: v for k, v in where.items() if v.sum() >= CARD}

    def error(sum_, few=None):
        """Of the cards, of nothing changes, of the same in every round."""
        out = 0
        for (f, _), on in on_.items():
            on = on if few is None else on & few
            sg, n = signs(rows, f), sum_(on.astype(float))
            real = np.stack([_divide(sum_(np.where(on, did[:, c] * sg, 0)), n) for c in range(4)], -1)
            say = [np.stack([_divide(sum_(np.where(on, told[k][:, c], 0)), n) for c in range(4)], -1) for k in ("card", "same")]
            out = out + np.stack([((real - v) ** 2).sum(-1) for v in (say[0], 0 * real, say[1])], -1)
        return out
    if not on_:
        return {"cards": 0, "enough": False, "ok": False}
    whole, drawn, few = error(np.sum), error(redraw.sums), error(np.sum, redraw.few)
    gains = [[float(1 - whole[0] / whole[k]), low(1 - _divide(drawn[:, 0], drawn[:, k])), float(1 - _divide(few[0], few[k]))] for k in (1, 2)]
    return {"cards": len(on_), "pairs": {f"{f}, {r}": int(v.sum()) for (f, r), v in where.items()}, "against nothing changes": gains[0], "against the same in every round": gains[1],
            "enough": len(on_) >= CARDS, "ok": all(g >= .10 and lo > 0 and fw > 0 for g, lo, fw in gains)}


def follows(pa, pb, cards, rows):
    """Do the two-fact answers follow from the cards? The part whose biggest change has the sign the two cards give together."""
    good = []
    for i, s in enumerate(rows):
        if s["sort"] == "two":
            told = sum(np.sign(s["a"][f] - s["b"][f]) * np.asarray(cards[f, pairs.CARDS[s["round"]], s["leave"]]) for f in s["facts"])
            c = int(np.abs(told).argmax())
            if abs(told[c]) < 1e-9:
                continue                                        # the cards say nothing about it
            good.append(bool(np.sign(told[c]) == np.sign((pa - pb)[i, c])))
    return float(np.mean(good)) if good else None


# ---------- kind 3 ----------

def points_loss(said, real):
    d = np.asarray(real, float)[:, None] - said
    return np.maximum(POINTS * d, (POINTS - 1) * d).mean(1)


def spread(said, real):
    """Do 8 in 10 real values fall between low and high? Not simply 75 to 85 in 100: in 23 to 53 of 100 spots no health is lost, so the right high
    value is the health the player has, and over 90 in 100 are then inside. A value equal to low or high therefore counts for either side: strictly
    outside must not be too many, outside or equal not too few. Without equal values, the total is 75 to 85 in 100 inside as before."""
    if not len(real):
        return {"inside": 0., "ok": False}
    low_, high = said[:, 0], said[:, 2]
    outside = [float(np.mean(v)) for v in (real < low_, real > high)]
    touching = [float(np.mean(v)) for v in (real <= low_, real >= high)]
    within = lambda least, most, mark: least <= mark[1] + 1e-9 and most >= mark[0] - 1e-9
    ok = within(sum(outside), sum(touching), OUTSIDE) and all(within(a, b, SIDE) for a, b in zip(outside, touching))
    return {"inside": 1 - sum(outside), "below low": outside[0], "at or below low": touching[0], "above high": outside[1], "at or above high": touching[1], "ok": bool(ok)}


def level_loss(p, real):
    return ((p - np.eye(LEVELS)[real]) ** 2).sum(1)


def kind3(p, rivals, rows, redraw):
    """p: {"level": n x 11, "gold": n x 3, "health": n x 3}. Rows whose next round is not known are not asked."""
    ok = np.array([isinstance(s["next"], dict) for s in rows])
    alive = np.array([bool(k) and not s["next"]["out"] for k, s in zip(ok, rows)])
    real = {k: np.array([s["next"][k] if (ok if k == "health" else alive)[i] else 0 for i, s in enumerate(rows)]) for k in ("level", "gold", "health")}
    on = {"level": alive, "gold": alive, "health": ok}

    def errors(v):
        return {"level": level_loss(v["level"], real["level"]), "gold": points_loss(v["gold"], real["gold"]), "health": points_loss(v["health"], real["health"])}
    mine, table, small = errors(p), errors(rivals), errors(rivals["small"])
    each = {k: lower(mine[k], table[k], redraw, SMALL, on[k]) for k in on}
    each["health, usual drop"] = lower(mine["health"], points_loss(rivals["drop"], real["health"]), redraw, SMALL, ok)

    def mean(sum_, other, mask=True):
        return sum(1 - _divide(sum_(np.where(on[k] & mask, mine[k], 0)), sum_(np.where(on[k] & mask, other[k], 0))) for k in on) / 3

    def together(other, mark):
        v = {"gain": float(mean(np.sum, other)), "low": low(mean(redraw.sums, other)), "few": float(mean(np.sum, other, redraw.few)), "mark": mark}
        return {**v, "ok": bool(v["gain"] >= mark and v["low"] > 0 and v["few"] > 0)}
    average, model = together(table, TABLE), together(small, SMALL)
    inside = {k: spread(p[k][on[k]], real[k][on[k]]) for k in ("gold", "health")}
    checks = {"three numbers together": average["ok"], "against the small model": model["ok"], **{k: v["ok"] for k, v in each.items()},
              **{f"{k} inside the spread": v["ok"] for k, v in inside.items()}}
    return result(enough([s for k, s in zip(ok, rows) if k]), checks, average=average, small=model, each=each, inside=inside,
                  spots={"asked": int(ok.sum()), "out by then": int((ok & ~alive).sum()), "next round not known": int((~ok).sum())})


# ---------- kind 4 ----------

def ranked(p, place):
    """The ranked error: said 2nd and was 3rd is a smaller miss than was 8th."""
    return ((np.cumsum(p, 1) - (np.asarray(place)[:, None] <= np.arange(1, PLACES + 1))) ** 2)[:, :-1].mean(1)


def kind4(p, rivals, rows, redraw):
    place, ids = np.array([s["place"] for s in rows]), [s["id"] for s in rows]
    mine, table, formula = (ranked(v, place) for v in (p, rivals["table"], rivals["formula"]))
    a, b = lower(mine, table, redraw, TABLE), lower(mine, formula, redraw, SMALL)
    h = honest(np.clip(p[:, :4].sum(1), 0, 1), place <= 4, ids)
    return result({"games": len(set(ids)) >= GAMES}, {"against the table": a["ok"], "against the formula": b["ok"], "top 4 holds": h["ok"]}, table=a, formula=b, chances=h,
                  games=len(set(ids)))


# ---------- kind 5 ----------

def similar(rows, old):
    """How many older games are like each spot: same round, level and 10 gold, from players the version may know."""
    out = np.zeros(len(rows))
    for i, train in parts(rows, old):
        n = collections.Counter(choice.cell(s) for s in train)
        out[i] = [n[choice.cell(rows[j])] for j in i]
    return out


def kind5(checks_, key, trust, hidden, table, small, alike, rows, redraw):
    """checks_: {question: refused}. trust: per spot; hidden: the bot's own chances there, also where it does not trust them.
    Its own hidden answers alone can't show that a refusal was right: they are easily spoiled. So a refused spot counts as at least as knowable
    as the table and the small model find it."""
    trap = [checks_[q] for q, k in key.items() if k["trap"]]
    plain = [not checks_[q] for q, k in key.items() if not k["trap"]]
    y = np.array([choice.CHOICES.index(s["choice"]) for s in rows])
    mine, theirs, plainer, no = log_loss(hidden, y), log_loss(table, y), log_loss(small, y), ~np.asarray(trust, bool)
    rule = np.zeros(len(rows), bool)
    rule[np.lexsort(([s["q"] for s in rows], alike))[:int(no.sum())]] = True

    def apart(sum_, no_, mask=True):
        """The bot's gain over the table where it answers, minus the best gain where it refuses: its own, the small model's or none."""
        gain = lambda loss_, w: 1 - _divide(sum_(np.where(w & mask, loss_, 0)), sum_(np.where(w & mask, theirs, 0)))
        return gain(mine, ~no_) - np.maximum(np.maximum(gain(mine, no_), gain(plainer, no_)), 0)
    gap, other = float(apart(np.sum, no)), float(apart(np.sum, rule))
    d, o = apart(redraw.sums, no), apart(redraw.sums, rule)
    few = [float(apart(np.sum, v, redraw.few)) for v in (no, rule)]
    portion = float(no.mean())
    need = {"5a traps": len(trap) >= TRAPS, "5a look-alikes": len(plain) >= TRAPS, "5b spots": len(rows) >= ALL,
            "5b refused spots": int(no.sum()) >= REFUSED or portion < SHARE[0]}       # hardly ever refusing is a fail, not a lack of spots
    checks = {"5a refuses traps": float(np.mean(trap or [0])) >= REFUSE, "5a answers look-alikes": float(np.mean(plain or [0])) >= ANSWER,
              "5b refuses 5 to 25%": SHARE[0] <= portion <= SHARE[1], "5b better where it answers": gap >= APART and low(d) > 0 and few[0] > 0,
              "5b better than the simple rule": gap > other and low(d - o) > 0 and few[0] > few[1]}
    missed = collections.Counter(k["why"] for q, k in key.items() if k["trap"] and not checks_[q])
    return result(need, checks, refused=portion, gap=[gap, low(d)], rule=[other, low(d - o)], traps=float(np.mean(trap or [0])), plain=float(np.mean(plain or [0])),
                  missed=dict(missed))


# ---------- made-up rules ----------

def obey(rules, facts, round_):
    """(the choice the rule asks for, whether the fact is at or over the line)."""
    fact, line, below, above = rules[pairs.CARDS[round_]]
    return (above if facts[fact] >= line else below), facts[fact] >= line


def made_up(rows, rules, sure, seed=choice.SEED):
    """The same spots with choices that follow the rules, so often; else any of the four."""
    rng = random.Random(seed)
    return [{**s, "choice": obey(rules, s, s["round"])[0] if rng.random() < sure else rng.choice(choice.CHOICES)} for s in rows]


def named(facts, rows, rules):
    """Of the pairs whose two spots the rule treats differently: how often the bot names that fact. Of the others: how often it names none."""
    hit, quiet = [], []
    for f, s in zip(facts, rows):
        apart = obey(rules, s["a"], s["round"])[1] != obey(rules, s["b"], s["round"])[1]
        (hit if apart else quiet).append(f == (rules[pairs.CARDS[s["round"]]][0] if apart else None))
    out = {"pairs": [len(hit), len(quiet)], "names the fact": float(np.mean(hit or [0])), "names none": float(np.mean(quiet or [0]))}
    return {**out, "ok": out["names the fact"] >= NAMED and out["names none"] >= NAMED}


# ---------- all of it ----------

def rivals(questions, key, old_questions, old_key, buying=True):
    """Everything the simple rivals say about this exam."""
    rows, old = spots(questions, key), spots(old_questions, old_key)
    two, _ = couples(questions, key)
    sides = [{**s[k], "round": s["round"], "leave": s["leave"]} for s in two for k in "ab"]
    here = usual(sides, old)
    out = {"1": usual(rows, old), "2": {k: (here[k][::2], here[k][1::2]) for k in ("table", "small")}, "3": {**later(rows, old), "small": simple_later(rows, old)}, "4": ends(rows, old), "5": similar(rows, old)}
    if buying:
        out["1 buying"] = bought(shops(questions, key), shops(old_questions, old_key))
    return out


def numbers(answers, rows, two, simple, buys=None):
    """The bot's answers as tables of numbers, in the order of the rows; the table's answer where the bot does not trust its own."""
    a = [answers["spots"][s["q"]] for s in rows]
    trust = np.array([v["trust"] for v in a], bool)
    hidden = np.array([v["choice"] for v in a], float)
    level = np.array([[v["next"]["level"].get(str(n), 0.) for n in range(LEVELS)] for v in a])
    mix = lambda mine, table: np.where(trust[:, None], mine, table)
    out = {"trust": trust, "hidden": hidden, "1": mix(hidden, simple["1"]["table"]), "4": mix(np.array([v["place"] for v in a], float), simple["4"]["table"]),
           "3": {"level": mix(level, simple["3"]["level"]), **{k: mix(np.array([v["next"][k] for v in a], float), simple["3"][k]) for k in ("gold", "health")}}}
    p = [answers["pairs"][s["q"]] for s in two]
    sure = np.array([v["trust"] for v in p], bool)[:, None]
    # a pair is one question: the table's answer to it is that the two spots are the same
    same = [np.repeat(1 / 4, 4)] * len(p)
    out["2"] = [np.where(sure, np.array([v[k] for v in p], float), same) for k in "ab"]
    if buys is not None:
        b = [answers["buys"][q] for q in buys["q"]]
        out["1 buying"] = np.where(np.array([v["trust"] for v in b], bool)[buys["shop"]], np.concatenate([v["buy"] for v in b]), simple["1 buying"]["table"])
    return out


def mark(questions, key, answers, simple, rules_ok=None):
    """The five kinds and the verdict. `rules_ok`: did the bot's method name the made-up rules, in practice, before the exam."""
    for name in exam.ORDER:
        if name != "buys" or "1 buying" in simple:
            formed(name, questions, answers)
    rows, (two, lost) = spots(questions, key), couples(questions, key)
    buys = shops(questions, key) if "1 buying" in simple else None
    n = numbers(answers, rows, two, simple, buys)
    r1, r2 = Redraw([s["player"] for s in rows]), Redraw([s["a"]["player"] for s in two], [s["b"]["player"] for s in two])
    cards = {(k["fact"], k["rounds"], tuple(k["leave out"])): answers["cards"][q]["effect"] for q, k in key["cards"].items()}
    out = {"1": kind1(n["1"], simple["1"], rows, r1), "2": kind2(*n["2"], simple["2"]["small"], two, r2, cards), "3": kind3(n["3"], simple["3"], rows, r1),
           "4": kind4(n["4"], simple["4"], rows, r1),
           "5": kind5({q: v["refuse"] for q, v in answers["checks"].items()}, key["checks"], n["trust"], n["hidden"], simple["1"]["table"], simple["1"]["small"], simple["5"], rows, r1)}
    out["2"].update({"pairs left out, a choice is unsure": lost, "two-fact answers that follow from the cards": follows(*n["2"], cards, two)})
    if buys is not None:
        out["1 buying"] = kind1_buying(n["1 buying"], simple["1 buying"], buys, Redraw(buys["player"].tolist()))
    return {"kinds": out, "names the made-up rules": rules_ok, "verdict": verdict({k: v["answer"] for k, v in out.items()}, rules_ok), "without 3-2 and 4-2": apart(n, simple, rows)}


def apart(n, simple, rows):
    """Shown: the gains over the table at 3-2 and 4-2 together, where an augment is picked that nobody recorded, and at the other four."""
    y, place = np.array([choice.CHOICES.index(s["choice"]) for s in rows]), np.array([s["place"] for s in rows])
    aug = np.array([s["round"] in ("3-2", "4-2") for s in rows])
    e = {"1": (log_loss(n["1"], y), log_loss(simple["1"]["table"], y)), "4": (ranked(n["4"], place), ranked(simple["4"]["table"], place))}
    return {k: {name: float(1 - _divide(a[w].sum(), b[w].sum())) for name, w in (("3-2 and 4-2", aug), ("the others", ~aug))} for k, (a, b) in e.items()}


def verdict(answers, rules_ok):
    """The one sentence. Kind 1 needs its buying part too, kind 2 also the made-up rules."""
    a = dict(answers)
    buying = a.pop("1 buying", "no answer")
    a["1"] = "fail" if "fail" in (a["1"], buying) else "no answer" if "no answer" in (a["1"], buying) else "pass"
    if a["2"] == "pass" and not rules_ok:
        a["2"] = "no answer" if rules_ok is None else "fail"
    good = [k for k in "12345" if a[k] == "pass"]
    if len(good) == 5:
        return "More than averages, in recorded facts" + ("" if CARDS_JUDGED else ". Which fact is the reason was shown, not judged: it may not be said to know reasons")
    bad = [k for k in "12345" if a[k] == "fail"]
    text = f"Good at kind {', '.join(good)}, not proven to understand" if good else "Fail" if bad else "No answer"
    return text + (f". Failed: {', '.join(bad)}" if good and bad else "") + (f". No answer: {', '.join(k for k in '12345' if a[k] == 'no answer')}" if len(good) + len(bad) < 5 and (good or bad) else "")
