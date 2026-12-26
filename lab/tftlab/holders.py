"""A finished item appears on the board: which unit wears it? A model against how often each unit holds that item.

    python -m tftlab.holders count    [--data /data]                (how many items, what is left out; no score)
    python -m tftlab.holders examples [--data /data] [--n 12]       (a few real spots with the answer, for a reader; no score)
    python -m tftlab.holders freeze   [--data /data] --page FILE --who NAME --commit ID    (after the page is committed)
    python -m tftlab.holders judge    [--data /data] --page FILE    (once, ever)

The rules are in docs/tests/who-holds-the-item.md. When an item was built, and if waiting was the choice, is not asked: the
recordings do not show it. It says what is usual, never what is better, and no final place is read.

A spot is one item seen for the first time in a game. It has one row per unit on that board, and one of them wears the item.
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

from . import choice, costs, lock, offers, rolls, season

PARTS = {"b": "BFSword", "w": "RecurveBow", "r": "NeedlesslyLargeRod", "t": "TearOfTheGoddess", "v": "ChainVest", "n": "NegatronCloak",
         "l": "GiantsBelt", "g": "SparringGloves"}
MADE = {"Deathblade": "bb", "GiantSlayer": "bw", "HextechGunblade": "br", "SpearOfShojin": "bt", "EdgeOfNight": "bv", "Bloodthirster": "bn",
        "SteraksGage": "bl", "InfinityEdge": "bg", "RedBuff": "ww", "GuinsoosRageblade": "wr", "VoidStaff": "wt", "TitansResolve": "wv",
        "KrakensFury": "wn", "NashorsTooth": "wl", "LastWhisper": "wg", "RabadonsDeathcap": "rr", "ArchangelsStaff": "rt", "Crownguard": "rv",
        "IonicSpark": "rn", "Morellonomicon": "rl", "JeweledGauntlet": "rg", "BlueBuff": "tt", "ProtectorsVow": "tv", "AdaptiveHelm": "tn",
        "SpiritVisage": "tl", "HandOfJustice": "tg", "BrambleVest": "vv", "GargoyleStoneplate": "vn", "SunfireCape": "vl", "SteadfastHeart": "vg",
        "DragonsClaw": "nn", "Evenshroud": "nl", "Quicksilver": "ng", "WarmogsArmor": "ll", "StrikersFlail": "lg", "ThiefsGloves": "gg"}
ITEMS = sorted(MADE)                                        # the 36 made of two components; emblems, artifacts and radiants are not asked
GLOVES = "ThiefsGloves"                                     # shows two random items every round: they are nobody's choice
RELATED = np.array([[bool(set(MADE[a]) & set(MADE[b])) for b in ITEMS] for a in ITEMS])
LEAST = 30                                                  # an item the training players had fewer times gets no answer
LAST_STAGE = 6
COLUMNS = ("stars", "cost", "stage", "round", "units on the board", "copies of it on the board", "on the board before", "on the bench before",
           "finished items on it before", "components on it before", "components of this item on it before", "items of related parts on it before",
           "most finished items on another unit before", "finished items on the board before", "highest cost beside it", "most stars beside it")
AT = {c: i for i, c in enumerate(COLUMNS)}
RATES = 6                                                   # columns a predictor adds: how often the unit holds this item, a related one, any
PULLS = tuple((how, pull) for how in ("part", "number") for pull in (1, 5, 25, 125))
STEPS = (60, 150, 400)


# ---------- one game -> its spots ----------

def short(item):
    return item.removeprefix("DA_")


def follows(a, b):
    """Is b the round after a? The fourth round of a stage is not recorded."""
    if not (a[0].isdigit() and b[0].isdigit()):
        return False
    (s, n), (t, m) = (map(int, k.split("-")) for k in (a, b))
    return (t, m) == (s, n + 1) or (s, n, t, m) == (1, 4, 2, 1) or (n, t, m) in ((3, s, 5), (7, s + 1, 1))


def finished(items):
    """The finished items a unit really has: with Thief's Gloves only the gloves."""
    out = [short(i) for i in season.whole(items)]
    return [i for i in out if GLOVES in i] or out


def board(r):
    """{unit: [stars, copies on the board, finished items, components]} of the round; copies of a unit are taken together."""
    out = {}
    for name, stars, items in r["me"]:
        u = out.setdefault(season.form(name), [0, 0, [], []])
        u[0], u[1] = max(u[0], stars), u[1] + 1
        u[2] += finished(items)
        u[3] += [short(i).removeprefix("Component_") for i in items if "Component" in i]
    return out


def numbers(item, label, now, last, bench, price):
    """One line per unit of the board. Items are those of the round before; from this round only which units stand there."""
    stage, number = map(int, label.split("-"))
    empty = [0, 0, [], []]
    before = {u: last.get(u, empty) for u in now}
    need = [PARTS[p] for p in MADE[item]]
    total = sum(len(v[2]) for v in last.values())
    out = []
    for u in sorted(now):
        stars, copies = now[u][:2]
        items, parts = before[u][2:]
        beside = [k for k in now if k != u]
        out.append([stars, price[u], stage, number, len(now), copies, u in last, u in bench, len(items), len(parts),
                    sum((collections.Counter(need) & collections.Counter(parts)).values()),
                    sum(bool(set(MADE[i]) & set(MADE[item])) for i in items if i in MADE),
                    max(len(before[k][2]) for k in beside), total, max(price[k] for k in beside), max(now[k][0] for k in beside)])
    return out


def owned(r, price):
    """{unit: [most stars, copies]} on the board and the bench together: anvils and eggs on the bench have no
    price and are no choice."""
    out = {}
    for name, stars in [u[:2] for u in r["me"]] + [u[:2] for u in r["bench"] if season.form(u[0]) in price]:
        u = out.setdefault(season.form(name), [0, 0])
        u[0], u[1] = max(u[0], stars), u[1] + 1
    return {u: v for u, v in out.items() if u not in costs.FREE}


def spots(games, price, early=False):
    """-> (rows, {reason: number of items}). rows: x, y, spot, item, unit, player, game, round; one line per unit of a board.
    early: the same spots with nothing of this round at all: the units to choose from are those owned the round before."""
    out, left = collections.defaultdict(list), collections.Counter()
    names, n = sorted(price), 0
    code = {u: i for i, u in enumerate(names)}
    for g in games:
        ever = collections.Counter()
        for a, b in zip([None] + g["rounds"], g["rounds"]):
            now = board(b)
            worn = collections.Counter(i for v in now.values() for i in v[2])
            fresh, ever = worn - ever, ever | worn
            if not season.real_round(b["r"]):
                continue
            for item, k in sorted(fresh.items()):
                if item not in MADE:
                    left["not one of the 36 made of two components"] += k
                    continue
                units = {u: v for u, v in now.items() if u not in costs.FREE}
                holders = [u for u, v in units.items() if item in v[2]]
                why = ("a second copy of an item already seen" if worn[item] > k else "two copies at once" if k > 1
                       else "round before missing" if not a or not follows(a["r"], b["r"]) or not a["me"]
                       else "a unit of unknown price" if any(u not in price for u in units)
                       else "worn by something nobody buys" if len(holders) != 1 else "only one unit on the board" if len(units) < 2 else None)
                if why:
                    left[why] += k
                    continue
                if early:
                    units = owned(a, price)
                    if holders[0] not in units or len(units) < 2 or any(u not in price for u in units):
                        left["holder not owned the round before" if holders[0] not in units else "no fair choice the round before"] += 1
                        n += 1                              # the numbers of the spots stay those of the full version
                        continue
                left["used"] += 1
                x = numbers(item, b["r"], units, board(a), {season.form(u[0]) for u in a["bench"]}, price)
                m = len(x)
                for key, v in (("x", x), ("y", [u == holders[0] for u in sorted(units)]), ("spot", [n] * m), ("item", [ITEMS.index(item)] * m),
                               ("unit", [code[u] for u in sorted(units)]), ("player", [g["player"]] * m), ("game", [g["id"]] * m), ("round", [b["r"]] * m)):
                    out[key] += v
                n += 1
    rows = {k: np.array(out[k]) for k in ("x", "y", "spot", "item", "unit", "player", "game", "round")}
    return {**rows, "x": rows["x"].astype(float).reshape(-1, len(COLUMNS)), "y": rows["y"].astype(bool)}, dict(left)


def answered(rows):
    """Only the items that the training players of every group had often enough."""
    while len(rows["y"]):
        who = choice.groups(rows["player"].tolist(), choice.GROUPS)
        group = np.array([who[p] for p in rows["player"].tolist()])
        keep = np.ones(len(group), bool)
        for i in set(rows["item"].tolist()):
            here = rows["item"] == i
            for k in set(group[here].tolist()):
                if (rows["y"] & here & (group != k)).sum() < LEAST:
                    keep &= ~(here & (group == k))
        if keep.all():
            break
        rows = offers.cut(rows, keep)
    return rows


# ---------- the two predictors ----------

def even(w, spot):
    """Weights to chances: one unit of each board holds the item."""
    _, k = np.unique(spot, return_inverse=True)
    return w / np.bincount(k, w)[k]


def best(w, spot):
    """The largest weight on the same board."""
    _, k = np.unique(spot, return_inverse=True)
    top = np.zeros(k.max() + 1)
    np.maximum.at(top, k, w)
    return top[k]


class Counts:
    """How often each unit was on the board when each item appeared, and how often it was the holder."""

    def __init__(self, rows):
        shape = len(ITEMS), int(rows["unit"].max()) + 1
        self.seen, self.held = np.zeros(shape), np.zeros(shape)
        np.add.at(self.seen, (rows["item"], rows["unit"]), 1)
        np.add.at(self.held, (rows["item"], rows["unit"]), rows["y"])
        self.mean = rows["y"].mean()

    def of(self, table, rows):
        """The entry of each row; a unit the training players never had counts as nothing."""
        known = rows["unit"] < table.shape[-1]
        return np.where(known, table[..., rows["item"], np.where(known, rows["unit"], 0)], 0)

    def any(self):
        """How often a unit holds an item, whatever the item."""
        part = (self.held.sum(0) + 5 * self.mean) / (self.seen.sum(0) + 5)
        return np.broadcast_to(part, self.seen.shape)

    def part(self, rows, pull, near=False):
        """The part of the boards with this unit and item (or an item of related parts) in which the unit was the holder."""
        held, seen = (RELATED @ self.held, RELATED @ self.seen) if near else (self.held, self.seen)
        prior = np.where(rows["unit"] < self.seen.shape[1], self.of(self.any(), rows), self.mean)
        return (self.of(held, rows) + pull * prior) / (self.of(seen, rows) + pull)

    def number(self, rows, pull):
        prior = np.where(rows["unit"] < self.seen.shape[1], self.of(self.any(), rows), self.mean)
        return self.of(self.held, rows) + pull * prior


class Table:
    """The unit on the board that most often holds the item, by part of its boards or by number, as chances."""

    def __init__(self, rows, setting):
        self.counts, (self.how, self.pull) = Counts(rows), setting

    def predict(self, rows):
        w = self.counts.part(rows, self.pull) if self.how == "part" else self.counts.number(rows, self.pull)
        return even(w, rows["spot"])


def rates(counts, rows):
    three = [counts.part(rows, 5), counts.part(rows, 5, near=True), counts.part(rows, 1e9)]
    return np.stack(three + [w / best(w, rows["spot"]) for w in three], 1)


class Model:
    columns = tuple(range(len(COLUMNS)))

    def __init__(self, rows, steps):
        from sklearn.ensemble import HistGradientBoostingClassifier
        # a training row's own rates come from the other players, or the trees would learn to trust their own answer
        who = choice.groups(rows["player"].tolist(), choice.INNER)
        group = np.array([who[p] for p in rows["player"].tolist()])
        own = np.zeros((len(group), RATES))
        for k in sorted(set(group.tolist())):
            own[group == k] = rates(Counts(offers.cut(rows, group != k)), offers.cut(rows, group == k))
        self.counts = Counts(rows)
        self.fit = HistGradientBoostingClassifier(learning_rate=.08, max_iter=steps, max_leaf_nodes=16, min_samples_leaf=50, l2_regularization=1.0,
                                                  early_stopping=False, random_state=choice.SEED).fit(self.read(rows, own), rows["y"])

    def read(self, rows, own):
        return np.hstack([rows["x"][:, self.columns], own])

    def predict(self, rows):
        p = np.clip(self.fit.predict_proba(self.read(rows, rates(self.counts, rows)))[:, 1], 1e-6, 1 - 1e-6)
        return even(p / (1 - p), rows["spot"])


class Small(Model):
    """Shown, not judged: the same model with the rates, stars and cost only."""
    columns = (AT["stars"], AT["cost"])


def loss(p, rows):
    """One number per spot: how little chance the real holder got."""
    return -np.log(np.clip(p[rows["y"]], 1e-6, 1))


def pick(kind, settings, rows):
    """The setting with the smallest loss among the training players alone."""
    return min(settings, key=lambda v: float(loss(offers.unseen(lambda r: kind(r, v), rows, choice.INNER), rows).mean()))


def chances(kind, settings, rows):
    return offers.unseen(lambda r: kind(r, pick(kind, settings, r)), rows, choice.GROUPS)


# ---------- the pass mark ----------

def right(p, rows):
    """Per spot: is the unit with the largest chance the holder? A tie counts as the part of it that is right."""
    top = np.isclose(p, best(p, rows["spot"]), rtol=1e-9, atol=0)
    _, k = np.unique(rows["spot"], return_inverse=True)
    return (np.bincount(k, top & rows["y"]) / np.bincount(k, top))


def groups(rows):
    """Per spot, from what is known before the answer."""
    x, first = rows["x"], rows["y"]                         # the holder's line stands for the spot: these columns are the same on every line
    _, k = np.unique(rows["spot"], return_inverse=True)
    fits = np.bincount(k, rows["x"][:, AT["components of this item on it before"]]) > 0
    stage = np.minimum(x[first, AT["stage"]], LAST_STAGE)
    return {**{f"stage {s}{' and later' if s == LAST_STAGE else ''}": stage == s for s in range(2, LAST_STAGE + 1)},
            "a unit already wore a component of it": fits, "no unit wore a component of it": ~fits,
            **{ITEMS[i]: rows["item"][first] == i for i in sorted(set(rows["item"].tolist()))}}


def before(rows, early, full, table):
    """Shown, not judged: the same two predictors when nothing of this round is known. full, table: right or not, per spot of rows."""
    all_spots = np.unique(rows["spot"])
    early = offers.cut(early, np.isin(early["spot"], all_spots))
    m, t = chances(Model, STEPS, early), chances(Table, PULLS, early)
    lm, lt, players, here = loss(m, early), loss(t, early), early["player"][early["y"]].tolist(), np.isin(all_spots, early["spot"])
    rm, rt = right(m, early), right(t, early)
    return {"spots": len(players), "gain over its own table": choice.gain(lm, lt), "range": choice.spread(lm, lt, players),
            "right on these spots": {"model": float(rm.mean()), "table": float(rt.mean()), "model with this round's board": float(full[here].mean()),
                                     "table with this round's board": float(table[here].mean())},
            "right on all spots, a holder not owned before counts as wrong": {"model": float(rm.sum() / len(all_spots)), "table": float(rt.sum() / len(all_spots))}}


def score(rows, early):
    rows = answered(rows)
    y, players = rows["y"], rows["player"][rows["y"]].tolist()
    m, t = chances(Model, STEPS, rows), chances(Table, PULLS, rows)
    lm, lt, rm, rt = loss(m, rows), loss(t, rows), right(m, rows), right(t, rows)
    busiest = list(choice.groups(players, 1))[:choice.BUSIEST]
    few = answered(offers.cut(rows, ~np.isin(rows["player"], busiest)))              # learned again without them
    out = {"spots": len(players), "players": len(set(players)), "loss": [float(lm.mean()), float(lt.mean())], "gain": choice.gain(lm, lt),
           "range": choice.spread(lm, lt, players), "right": [float(rm.mean()), float(rt.mean())], "bands": offers.bands(m, y),
           "few": {"spots": int(few["y"].sum()), "gain": choice.gain(loss(chances(Model, STEPS, few), few), loss(chances(Table, PULLS, few), few))}}
    out["parts"] = offers.parts(out)
    out["answer"] = "trial pass" if all(out["parts"].values()) else "fail"
    small, names = loss(chances(Small, STEPS, rows), rows), np.array(players)
    one = [choice.gain(lm[names == p], lt[names == p]) for p in sorted(set(players))]
    who = choice.groups(rows["player"].tolist(), choice.GROUPS)
    out["shown, not judged"] = {
        "small model": {"gain of the small one over the table": choice.gain(small, lt), "range": choice.spread(small, lt, players),
                        "gain of the full one over the small one": choice.gain(lm, small), "range of that": choice.spread(lm, small, players)},
        "right by chance alone": float((1 / rows["x"][y, AT["units on the board"]]).mean()), "players with a gain": [sum(v > 0 for v in one), len(one)],
        "table's setting per group": [pick(Table, PULLS, offers.cut(rows, np.array([who[p] != k for p in rows["player"].tolist()]))) for k in range(choice.GROUPS)],
        "nothing of this round known": before(rows, early, rm, rt),
        "groups": {k: {"spots": int(v.sum()), "gain": choice.gain(lm[v], lt[v]), "range": choice.spread(lm[v], lt[v], names[v].tolist()),
                       "right": [float(rm[v].mean()), float(rt[v].mean())]} for k, v in groups(rows).items() if v.any()}}
    return out


# ---------- counts, examples, freeze, judge ----------

def built(games):
    """How many of the 36 items challengers wore by the end of a round (support for a habit; no test)."""
    out = {}
    for label in ("2-1", "3-2", "4-2"):
        n = [sum(i in MADE for v in board(r).values() for i in v[2]) for g in games for r in g["rounds"] if r["r"] == label]
        if n:
            out[label] = {"games": len(n), "middle": float(np.median(n)), "middle half": np.percentile(n, [25, 75]).tolist(),
                          "games with 0, 1, 2, 3, 4 or more": [sum(min(v, 4) == k for v in n) for k in range(5)]}
    return out


def hints(rows, early):
    """What of this round's board could point to the holder: units new since the round before, units with more stars."""
    stars = {(s, u): x for s, u, x in zip(early["spot"].tolist(), early["unit"].tolist(), early["x"][:, AT["stars"]].tolist())}
    was = np.array([stars.get(k, np.nan) for k in zip(rows["spot"].tolist(), rows["unit"].tolist())])
    x, y = rows["x"], rows["y"]
    new = (x[:, AT["on the board before"]] == 0) & (x[:, AT["on the bench before"]] == 0)
    more = x[:, AT["stars"]] > was
    known = ~np.isnan(was)
    return {name: {"holders": [int((v & y & of).sum()), int((y & of).sum())], "other units": [int((v & ~y & of).sum()), int((~y & of).sum())]}
            for name, v, of in (("not owned the round before", new, np.ones(len(y), bool)), ("more stars than the round before", more, known))}


def count(rows, left):
    y = rows["y"]
    per, items = collections.Counter(rows["player"][y].tolist()), collections.Counter(rows["item"][y].tolist())
    kept = answered(rows)
    return {"left out or used": left, "spots": int(y.sum()), "spots with an answer": int(kept["y"].sum()), "units to choose from": len(y), "games": len(set(rows["game"].tolist())), "players": len(per),
            "of the five busiest": sum(n for _, n in per.most_common(choice.BUSIEST)), "of one player, least and most": [min(per.values()), max(per.values())],
            "holder on the board before": int(rows["x"][y, AT["on the board before"]].sum()), "holder on the bench only": int(((rows["x"][:, AT["on the board before"]] == 0) & (rows["x"][:, AT["on the bench before"]] == 1) & y).sum()),
            "holder wore a component of it": int((rows["x"][y, AT["components of this item on it before"]] > 0).sum()),
            "items": {ITEMS[i]: n for i, n in items.most_common()}, "groups": {k: int(v.sum()) for k, v in groups(rows).items() if k not in MADE}}


def examples(rows, price, n):
    """Random spots as a reader needs them: item, round, board with what each unit wore before, and who got the item."""
    names, out = sorted(price), []
    for s in random.Random(choice.SEED).sample(sorted(set(rows["spot"].tolist())), n):
        r = offers.cut(rows, rows["spot"] == s)
        out.append({"round": str(r["round"][0]), "item": ITEMS[r["item"][0]], "holder": names[r["unit"][r["y"]][0]],
                    "board": [[names[u], *(int(x[AT[c]]) for c in ("stars", "finished items on it before", "components of this item on it before"))]
                              for u, x in zip(r["unit"].tolist(), r["x"])]})
    return out


def load(data_dir):
    """-> ((rows, rows of the version that knows nothing of this round), left out, prices, games)"""
    price = costs.prices(costs.load(data_dir))
    games = choice.games(data_dir, set(choice.listed(data_dir)[0]))
    rows, left = spots(games, price)
    early, out = spots(games, price, early=True)
    return (rows, early), {**left, "the round before alone": {k: out.get(k, 0) for k in ("used", *(k for k in out if k not in left))}}, price, games


def contents(*tables):
    """A fingerprint of every row of both versions: inputs, answer, item, unit, player and game."""
    h = hashlib.sha256(json.dumps([COLUMNS, ITEMS]).encode())
    for rows in tables:
        h.update(rows["x"].astype("<f8").tobytes() + rows["y"].tobytes())
        h.update(json.dumps([rows[k].tolist() for k in ("spot", "item", "unit", "player", "game", "round")]).encode())
    return h.hexdigest()


def marks(page):
    return {**offers.marks(page), Path(__file__).name: choice._sha(__file__)}


def folder(data_dir):
    return Path(data_dir) / "lab" / "holders"


def same_rows(both, page):
    now = contents(*both)
    if now not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the spots are not the ones the page names")
    return now


def freeze(data_dir, page, who, commit, now=time.time):
    if not who.strip() or not commit.strip():
        raise lock.Locked("freezing needs who and the commit of the page")
    _, sha = choice.listed(data_dir)
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    rolls.same_code(data_dir)
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha, "spots": same_rows(load(data_dir)[0], page)}
    folder(data_dir).mkdir(parents=True, exist_ok=True)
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
    rolls.same_code(data_dir)
    if choice.listed(data_dir)[1] != kept["games"]:
        raise lock.Locked("the list of games is not the frozen one")
    both = load(data_dir)[0]
    if same_rows(both, page) != kept["spots"]:
        raise lock.Locked("the spots are not the frozen ones")
    with open(folder(data_dir) / "result.json", "x", encoding="utf-8") as f:       # taken before the first score: one run
        out = {"at": now(), "commit": kept["commit"], **score(*both)}
        json.dump(out, f, indent=1)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count", "examples", "freeze", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--page")
    ap.add_argument("--who", default="")
    ap.add_argument("--commit", default="")
    ap.add_argument("--n", type=int, default=12)
    a = ap.parse_args()
    if a.what in ("count", "examples"):
        (rows, early), left, price, games = load(a.data)
        out = examples(rows, price, a.n) if a.what == "examples" else {**count(rows, left), "what this round's board could point to": hints(rows, early),
                                                                             "worn by the end of a round": built(games), "fingerprint": contents(rows, early)}
    else:
        out = freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze" else judge(a.data, a.page)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
