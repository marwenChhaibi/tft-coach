"""For each unit a shop offers: does a challenger buy it? A model against how often that stage, cost and copies held is bought.

    python -m tftlab.offers count  [--data /data]                (how many offers, what is left out; no score)
    python -m tftlab.offers freeze [--data /data] --page FILE --who NAME --commit ID    (after the page is committed)
    python -m tftlab.offers judge  [--data /data] --page FILE    (once, ever)

The rules are in docs/tests/buy-or-pass.md. Buying only: sales are in no record and are not guessed here.
It says what is usual, never what is better, and no final place is read.

An offer is a row of numbers (`COLUMNS`), all known when the shop opens. The shops of a round are recorded in order; the buys
inside one shop are not, so a buy in the same shop is never an input for the four other offers.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import time
from pathlib import Path
from unittest import mock

import numpy as np

from . import choice, costs, fights, lock, rolls, season, shop

ROUNDS = ["1-4"] + [f"{s}-{n}" for s in range(2, 9) for n in (1, 2, 3, 5, 6, 7)]     # the fourth round of a stage is not recorded
COLUMNS = ("stage", "cost", "copies", "level", "gold now", "round", "missing experience", "gold at start", "health", "streak",
           "shop number", "same unit in this shop", "on the board", "items on it", "units on the bench", "two-stars", "pairs",
           "board units with a shared trait", "largest shared trait", "can pay")
AT = {c: i for i, c in enumerate(COLUMNS)}
SMALL = 5                                                   # the first five: the table's own three, level and gold now
LAST_STAGE, MOST = 6, 9                                     # stage 6 and later together, nine copies and more together
PULLS = (4, 30, 200)                                        # the table's one setting, picked inside the training players
STEPS = (60, 150, 400)                                      # the model's one setting, picked like the other


# ---------- recordings -> offers ----------

def shops(raw):
    """{round: [[(unit, traits, bought), ...], ...]} in the order the shops opened. A round recorded twice is None."""
    out = {}
    for s in fights._json(raw.get("stage_data")) or []:
        if not isinstance(s, dict):
            continue
        s = {k: fights._json(s[k]) if isinstance(s.get(k), str) else s.get(k) for k in ("match_info", "shops")}
        label = ((s["match_info"] or {}).get("round_type") or {}).get("stage")
        rows = [[(p.get("name"), tuple(p.get("traits") or ()), bool(p.get("bought"))) for p in ((x or {}).get("shop_pieces") or {}).values()
                 if isinstance(p, dict)] for x in s["shops"] or []]
        out[label] = None if label in out else rows
    return out


def spot(rounds, i):
    """The player's state when round i begins, from the rounds before it, or why it is not known."""
    label = rounds[i]["r"]
    if not i or rounds[i - 1]["r"] != ROUNDS[ROUNDS.index(label) - 1]:
        return "round before missing"
    with mock.patch.multiple(choice, ROUND=label, LAST=rounds[i - 1]["r"]):
        s = choice.inputs(choice.before({"rounds": rounds}))
    return "round before not fully recorded" if isinstance(s, str) else s


def lines(label, state, last, opened, price, traits):
    """One line of numbers per offer of a round, and whether it was bought. `last` is the round before."""
    held, carried = collections.Counter(), collections.Counter()
    for name, stars, *items in last["me"] + last["bench"]:
        held[season.form(name)] += 3 ** (stars - 1)
        carried[season.form(name)] += len(items[0]) if items else 0
    board = {season.form(u[0]) for u in last["me"]}
    count = collections.Counter(t for u in board for t in traits.get(u, ()))
    stage, number = map(int, label.split("-"))
    gold, x, y = state["gold"], [], []
    for k, offer in enumerate(opened):
        gold -= shop.ROLL if k else 0
        units = [season.form(u) for u, *_ in offer]
        for u, (_, _, bought) in zip(units, offer):
            mine = traits.get(u, ())
            x.append([min(stage, LAST_STAGE), price[u], min(held[u], MOST), state["level"], gold, number, state["missing"], state["gold"],
                      state["health"], state["streak"], k + 1, units.count(u), u in board, carried[u], len(last["bench"]), state["two"],
                      state["pairs"], sum(bool(set(mine) & set(traits.get(b, ()))) for b in board - {u}),
                      max((count[t] - (u in board) for t in mine), default=0), gold >= price[u]])
            y.append(bought)
        for u, (_, _, bought) in zip(units, offer):         # known from the next shop on
            if bought:
                held[u] += 1
                gold -= price[u]
    return x, y


def offers(games_, read, price):
    """-> {"x", "y", "player", "game"} and {reason: how many rounds, or games, are left out}. `read(id)` gives the original."""
    kept, out, traits = [], collections.Counter(), {}
    for g in games_:
        raw = read(g["id"])
        if raw is None:
            out["games without the original recording"] += 1
            continue
        opened = shops(raw)
        kept.append((g, opened))
        for offer in (o for v in opened.values() for s in v or () for o in s):
            traits.setdefault(season.form(offer[0]), collections.Counter())[offer[1]] += 1
    traits = {u: n.most_common(1)[0][0] for u, n in traits.items()}                  # a fact of the game, not of a player
    x, y, player, game = [], [], [], []
    for g, opened in kept:
        for i, r in enumerate(g["rounds"]):
            if r["r"] not in ROUNDS[1:]:
                continue
            here = opened.get(r["r"], ())
            s = spot(g["rounds"], i)
            why = ("already out" if r["hp0"] is not None and r["hp0"] <= 0 else "round recorded twice" if here is None else
                   "no shop recorded" if not here else s if isinstance(s, str) else
                   "a shop without five known units" if any(len(o) != shop.SLOTS or any(season.form(u) not in price for u, *_ in o) for o in here) else None)
            if why:
                out[why] += 1
                continue
            a, b = lines(r["r"], s, g["rounds"][i - 1], here, price, traits)
            out["rounds used"] += 1
            x += a
            y += b
            player += [g["player"]] * len(a)
            game += [g["id"]] * len(a)
    return {"x": np.array(x, float).reshape(-1, len(COLUMNS)), "y": np.array(y, bool), "player": np.array(player), "game": np.array(game)}, dict(out)


def cut(rows, which):
    return {k: v[which] for k, v in rows.items()}


def load(data_dir):
    games_ = choice.games(data_dir, set(choice.listed(data_dir)[0]))
    return offers(games_, lambda i: fights._read_raw(data_dir, i), costs.prices(costs.load(data_dir)))


# ---------- the two predictors ----------

class Table:
    """How often it is bought at the same stage, cost and copies held; pulled towards the same cost and copies at any stage,
    and that towards all offers, by `pull` offers."""

    def __init__(self, rows, pull):
        every = rows["y"].mean()
        a, b = self.cells(rows)
        self.low = self.rate(a, rows["y"], 100, pull, np.full(100, every))
        self.high = self.rate(b, rows["y"], 1000, pull, np.tile(self.low, 10))

    @staticmethod
    def cells(rows):
        stage, cost, copies = rows["x"][:, :3].astype(int).T
        return cost * 10 + copies, stage * 100 + cost * 10 + copies

    @staticmethod
    def rate(cell, y, n, pull, towards):
        return (np.bincount(cell, y, n) + pull * towards) / (np.bincount(cell, minlength=n) + pull)

    def predict(self, rows):
        return self.high[self.cells(rows)[1]]


class Model:
    """Small decision trees added one after the other."""
    columns = None

    def __init__(self, rows, steps):
        from sklearn.ensemble import HistGradientBoostingClassifier
        self.fit = HistGradientBoostingClassifier(learning_rate=.08, max_iter=steps, max_leaf_nodes=16, min_samples_leaf=200, l2_regularization=1,
                                                  early_stopping=False, random_state=choice.SEED).fit(rows["x"][:, :self.columns], rows["y"])

    def predict(self, rows):
        return self.fit.predict_proba(rows["x"][:, :self.columns])[:, 1]


class Small(Model):
    """Shown, not judged: the same model with the table's three numbers, level and gold only."""
    columns = SMALL


def loss(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -np.log(np.where(y, p, 1 - p))


def unseen(make, rows, n):
    """Every offer answered by a predictor that saw no game of its player."""
    who = choice.groups(rows["player"].tolist(), n)
    group = np.array([who[p] for p in rows["player"].tolist()])
    out = np.zeros(len(group))
    for k in range(n):
        if (group == k).any():
            out[group == k] = make(cut(rows, group != k)).predict(cut(rows, group == k))
    return out


def pick(kind, settings, rows):
    """The setting with the smallest loss among the training players alone."""
    return min(settings, key=lambda v: float(loss(unseen(lambda r: kind(r, v), rows, choice.INNER), rows["y"]).mean()))


def chances(kind, settings, rows):
    return unseen(lambda r: kind(r, pick(kind, settings, r)), rows, choice.GROUPS)


# ---------- the pass mark ----------

def bands(p, y):
    """[from, offers, chance said, real part bought] for each tenth of the chance of buying."""
    k = np.minimum((p * 10).astype(int), 9)
    return [[b / 10, int((k == b).sum()), float(p[k == b].mean()), float(y[k == b].mean())] for b in range(10) if (k == b).any()]


def parts(out):
    big = [b for b in out["bands"] if b[1] >= choice.SPOTS]
    return {"error at least 5% lower": out["gain"] >= choice.GAIN, "range above zero": out["range"][0] > 0,
            "right as often": out["right"][0] >= out["right"][1], "without the five busiest": out["few"]["gain"] > 0,
            "chances hold": bool(big) and all(abs(b[2] - b[3]) <= choice.OFF for b in big)}


def groups(rows):
    x = rows["x"]

    def col(c):
        return x[:, AT[c]]
    return {**{f"stage {s}{' and later' if s == LAST_STAGE else ''}": col("stage") == s for s in range(2, LAST_STAGE + 1)},
            **{f"cost {c}": col("cost") == c for c in sorted(set(col("cost").astype(int).tolist()))},
            "no copy held": col("copies") == 0, "one copy held": col("copies") == 1, "two copies held": col("copies") == 2, "three copies or more": col("copies") > 2,
            "first shop of the round": col("shop number") == 1, "after a roll": col("shop number") > 1, "gold too low on paper": col("can pay") == 0}


def score(rows):
    y, players = rows["y"], rows["player"].tolist()
    m, t = chances(Model, STEPS, rows), chances(Table, PULLS, rows)
    lm, lt = loss(m, y), loss(t, y)
    busiest = list(choice.groups(players, 1))[:choice.BUSIEST]
    few = cut(rows, ~np.isin(rows["player"], busiest))                               # learned again without them
    out = {"offers": len(y), "players": len(set(players)), "loss": [float(lm.mean()), float(lt.mean())], "gain": choice.gain(lm, lt),
           "range": choice.spread(lm, lt, players), "right": [float(((p >= .5) == y).mean()) for p in (m, t)],
           "never buying is right": float((~y).mean()), "bands": bands(m, y),
           "few": {"offers": len(few["y"]), "gain": choice.gain(loss(chances(Model, STEPS, few), few["y"]), loss(chances(Table, PULLS, few), few["y"]))}}
    out["parts"] = parts(out)
    out["answer"] = "trial pass" if all(out["parts"].values()) else "fail"
    small = loss(chances(Small, STEPS, rows), y)
    one = {p: choice.gain(lm[rows["player"] == p], lt[rows["player"] == p]) for p in set(players)}
    _, game = np.unique(rows["game"], return_inverse=True)
    each = [np.bincount(game, v) / np.bincount(game) for v in (lm, lt)]
    out["shown, not judged"] = {
        "small model": {"gain of the small one over the table": choice.gain(small, lt), "range": choice.spread(small, lt, players),
                        "gain of the full one over the small one": choice.gain(lm, small), "range of that": choice.spread(lm, small, players)},
        "every game counts the same": choice.gain(*each), "players with a gain": [sum(v > 0 for v in one.values()), len(one)],
        "groups": {k: {"offers": int(v.sum()), "bought": float(y[v].mean()), "gain": choice.gain(lm[v], lt[v]), "bands": bands(m[v], y[v])}
                   for k, v in groups(rows).items() if v.any()}}
    return out


# ---------- counts, freeze, judge ----------

def count(rows, out):
    y, per = rows["y"], collections.Counter(rows["player"].tolist())
    number = rows["x"][:, AT["shop number"]]
    return {"left out or used": out, "offers": len(y), "bought": int(y.sum()), "shops": len(y) // shop.SLOTS, "games": len(set(rows["game"].tolist())), "players": len(per),
            "offers of the five busiest": sum(n for _, n in per.most_common(choice.BUSIEST)), "offers of one player, least and most": [min(per.values()), max(per.values())],
            "after a roll": int((number > 1).sum()), "bought with too little gold on paper": int((y & (rows["x"][:, AT["can pay"]] == 0)).sum()),
            "groups": {k: [int(v.sum()), int(y[v].sum())] for k, v in groups(rows).items()}}


def contents(rows):
    """A fingerprint of every offer: inputs, answer, player and game."""
    h = hashlib.sha256(json.dumps(COLUMNS).encode())
    h.update(rows["x"].astype("<f8").tobytes() + rows["y"].tobytes())
    h.update(json.dumps([rows["player"].tolist(), rows["game"].tolist()]).encode())
    return h.hexdigest()


def marks(page):
    return {**rolls.marks(page), Path(__file__).name: choice._sha(__file__)}


def folder(data_dir):
    return Path(data_dir) / "lab" / "offers"


def same_offers(rows, page):
    now = contents(rows)
    if now not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the offers are not the ones the page names")
    return now


def freeze(data_dir, page, who, commit, now=time.time):
    if not who.strip() or not commit.strip():
        raise lock.Locked("freezing needs who and the commit of the page")
    _, sha = choice.listed(data_dir)
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    rolls.same_code(data_dir)
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha, "offers": same_offers(load(data_dir)[0], page)}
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
    rows, _ = load(data_dir)
    if same_offers(rows, page) != kept["offers"]:
        raise lock.Locked("the offers are not the frozen ones")
    with open(folder(data_dir) / "result.json", "x", encoding="utf-8") as f:       # taken before the first score: one run
        out = {"at": now(), "commit": kept["commit"], **score(rows)}
        json.dump(out, f, indent=1)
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
        rows, left = load(a.data)
        out = {**count(rows, left), "fingerprint": contents(rows)}
    else:
        out = freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze" else judge(a.data, a.page)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
