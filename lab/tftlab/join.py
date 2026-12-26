"""One plan for one round: level, rolls, buys and sales within the gold in hand. The tested parts joined, against the simple tables joined.

    python -m tftlab.join count  [--data /data]                (how many rounds, what is left out, fingerprints; no score)
    python -m tftlab.join cost   [--data /data]                (the whole run on shuffled answers: time and memory; says nothing real)
    python -m tftlab.join freeze [--data /data] --page FILE --who NAME --commit ID    (after the page is committed)
    python -m tftlab.join judge  [--data /data] --page FILE    (once, ever)

The rules are in docs/tests/one-brain.md. Six rounds, one round ahead. It says what is usual, never what is better, and no
final place is read. Both sides go through the same steps, fixed rules and random numbers; only the tested parts differ.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import resource
import time
from pathlib import Path

import numpy as np

from . import choice, costs, fights, holders, lock, offers, rolls, season, shop

ROUNDS = tuple(rolls.BEFORE)
CHOICE_MODEL = ("3-2", "3-5", "4-2", "4-5", "5-1")          # the parts that passed; everywhere else the table, on both sides
ROLLS_MODEL = ("4-1", "4-2", "4-5", "5-1")
SIDES = ("brain", "tables")
NUMBERS = ("level", "gold", "rolls")                        # the three judged numbers, one third each
ALONE = .02                                                 # what each number must gain alone: more than shuffled answers ever did
TIMES = 21                                                  # how often the later shops of one plan are drawn
BENCH = 9
COST = shop.XP_BUY                                          # 4 gold for 4 experience


# ---------- small facts ----------

def pieces(n):
    """How many places n copies of a unit take: three become one."""
    return n // 9 + n % 9 // 3 + n % 3


def room(held):
    return sum(map(pieces, held.values()))


def held(r, price):
    """{unit: copies}, board and bench together, of units that a shop sells."""
    return collections.Counter({u: n for u, n in season.copies(r["me"] + r["bench"], price).items() if price[u]})


def packs(missing):
    """Purchases of experience that reach the next level."""
    return -(-missing // shop.XP_BUY)


# ---------- recordings -> spots ----------

def ended(game, x, price, round_):
    """What the fixed rules learn from one round: experience bought, gold from nowhere, spare units kept. Unsure experience: None."""
    a, b = (next(r for r in game["rounds"] if r["r"] == k) for k in (rolls.BEFORE[round_], round_))
    more = season.total_xp(b["lvl"], b["xp"]) - season.total_xp(a["lvl"], a["xp"]) - shop.FREE_XP - choice.shorter(a) * (b["lvl"] - a["lvl"])
    bought, need = more // shop.XP_BUY, packs(x["missing"])
    worth = [season.value(r["me"] + r["bench"], price) for r in (a, b)]
    return {"player": game["player"], "level": x["level"], "part": min(1.0, bought / need) if bought > 0 and need else None,
            "loot": b["gold"] - x["gold"] + shop.ROLL * b["rolls"] + COST * bought + worth[1] - worth[0],
            "spare": room(held(b, price)) - b["lvl"]}


def spot(game, opened, round_, price):
    """-> (the judged spot, what the fixed rules learn from it or None), or why the round cannot be rebuilt."""
    with rolls.at(round_):
        x, y = choice.inputs(choice.before(game)), choice.done(game)
    a, b = (next((r for r in game["rounds"] if r["r"] == k), None) for k in (rolls.BEFORE[round_], round_))
    if b is None:
        return "round not in the recording"
    if y == "already out":
        return y
    if isinstance(x, str):
        return "start not fully recorded"
    if None in (b["lvl"], b["gold"], b["rolls"]):
        return "end not fully recorded"
    if opened is None:
        return "no original recording"
    shops = opened.get(round_)
    if not shops:
        return "no shop recorded, or the round twice"
    first = [season.form(u) for u, *_ in shops[0]]          # the only shop of the round that is ever read
    if len(first) != shop.SLOTS or any(not price.get(u) for u in first):
        return "first shop without five known units"
    board = [season.form(u[0]) for u in a["me"]]
    carried = collections.Counter()
    for name, _, *items in a["me"] + a["bench"]:
        carried[season.form(name)] += len(items[0]) if items else 0
    s = {"id": game["id"], "player": game["player"], "round": round_, "x": x, "first": first, "held": dict(held(a, price)),
         "board": sorted(set(board)), "bench": len(a["bench"]), "carried": dict(carried),
         # anvils and the like take bench room too, and a unit of unknown price takes a place on the board; what fights for free does not
         "other": sum(not price.get(season.form(u[0])) for u in a["bench"]) + sum(season.form(u[0]) not in price for u in a["me"]),
         "real": [b["lvl"], b["gold"], b["rolls"]], "real board": sorted({season.form(u[0]) for u in b["me"]}), "sure": y in choice.CHOICES}
    return s, ended(game, x, price, round_) if s["sure"] and None not in (a["xp"], b["xp"]) else None


def load(data_dir, games_=None, read=None, price=None):
    """Everything the run needs, and {round: {reason: rounds left out}}."""
    games_ = choice.games(data_dir, set(choice.listed(data_dir)[0])) if games_ is None else games_
    read, price = read or (lambda i: fights._read_raw(data_dir, i)), price or costs.prices(costs.load(data_dir))
    opened = {g["id"]: offers.shops(raw) for g in games_ if (raw := read(g["id"])) is not None}
    seen, traits = collections.defaultdict(collections.Counter), {}
    for g in games_:
        for u, mine, _ in (o for v in opened.get(g["id"], {}).values() for s in v or () for o in s):
            u = season.form(u)
            traits.setdefault(u, collections.Counter())[mine] += 1
            if price.get(u):
                seen[g["player"]][u] += 1
    data = {"price": price, "traits": {u: n.most_common(1)[0][0] for u, n in traits.items()}, "seen": {p: dict(c) for p, c in seen.items()},
            "judged": {}, "ends": {}, "choice": {}, "rolls": {}}
    out = {}
    for r in ROUNDS:
        made = [spot(g, opened.get(g["id"]), r, price) for g in games_]
        out[r] = dict(collections.Counter(m for m in made if isinstance(m, str)))
        data["judged"][r] = [dict(m[0], n=n) for n, m in enumerate(m for m in made if not isinstance(m, str))]
        data["ends"][r] = [m[1] for m in made if not isinstance(m, str) and m[1]]
        with rolls.at(r):
            data["choice"][r] = choice.spots(games_)[0]
        data["rolls"][r] = rolls.spots(games_, r)[0]
    data["offers"] = offers.offers(games_, read, price)[0]
    data["items"] = holders.answered(holders.spots(games_, price)[0])
    return data, out


def some(data, keep):
    """The same data, of the players for whom keep(player) is true."""
    rows = lambda d: {r: [s for s in v if keep(s["player"])] for r, v in d.items()}
    which = lambda d: offers.cut(d, np.array([keep(p) for p in d["player"].tolist()], bool))
    return {**data, "seen": {p: c for p, c in data["seen"].items() if keep(p)}, **{k: rows(data[k]) for k in ("judged", "ends", "choice", "rolls")},
            "offers": which(data["offers"]), "items": which(data["items"])}


# ---------- what is learned from the training players ----------

def middle(values, otherwise=0.0):
    return float(np.median(values)) if len(values) else otherwise


class Rules:
    """The fixed rules' own numbers, the same on both sides: middle numbers of the training players of the round."""

    def __init__(self, data, r):
        rows = data["ends"][r]
        buyers = [s for s in rows if s["part"] is not None]
        self.whole, self.cell = middle([s["part"] for s in buyers], 1.0), {}
        for level in {s["level"] for s in buyers}:
            here = [s for s in buyers if s["level"] == level]
            if len(here) >= choice.GAMES and len({s["player"] for s in here}) >= choice.PLAYERS:
                self.cell[level] = middle([s["part"] for s in here])
        self.loot, self.spare = round(middle([s["loot"] for s in rows])), round(middle([s["spare"] for s in rows]))

    def part(self, level):
        """How far towards the next level a buyer goes: the middle one of this level, or of the whole round when too few."""
        return self.cell.get(level, self.whole)


def pool(data):
    """{cost: the units that are always in the shop}: the ones offered most, as many as the game has of that cost."""
    count = collections.Counter()
    for c in data["seen"].values():
        count.update(c)
    return {c: sorted((u for u in count if data["price"][u] == c), key=lambda u: (-count[u], u))[:shop.REGULAR[c - 1]] for c in range(1, 6)}


def learned(data):
    """Every part, with its setting, from these players alone."""
    out = {"rules": {r: Rules(data, r) for r in ROUNDS}, "pool": pool(data), "brain": {}, "tables": {}}
    for side in SIDES:
        of = out[side]
        of["choice"], of["rolls"] = {}, {}
        for r in ROUNDS:
            kind, settings = (choice.Model, choice.STRENGTHS) if side == "brain" and r in CHOICE_MODEL else (choice.Table, choice.PULLS)
            of["choice"][r] = kind(data["choice"][r], choice.pick(kind, settings, data["choice"][r]))
            rows = data["rolls"][r]
            of["rolls"][r] = (rolls.Model(rows, "rolls", rolls.pick(rolls.Model, rows, "rolls")) if side == "brain" and r in ROLLS_MODEL
                              else rolls.Table(rows, "rolls"))
        kind, settings = (offers.Model, offers.STEPS) if side == "brain" else (offers.Table, offers.PULLS)
        of["buy"] = kind(data["offers"], offers.pick(kind, settings, data["offers"]))
    out["items"] = holders.Table(data["items"], holders.pick(holders.Table, holders.PULLS, data["items"]))
    return out


# ---------- one plan ----------

def order(s, parts, rules):
    """What the plan sets out to do: (purchases of experience, paid rolls). Both are cut by the gold in hand when it is played."""
    does = choice.CHOICES[int(np.argmax(parts["choice"][s["round"]].predict([s["x"]])[0]))]
    need = packs(s["x"]["missing"])
    xp = min(need, max(1, int(np.ceil(rules.part(s["x"]["level"]) * need - 1e-9)))) if does in ("level", "both") and need else 0
    n = int(np.floor(parts["rolls"][s["round"]].predict([s["x"]])[0] + .5)) if does in ("roll", "both") else 0
    return xp, max(n, 1) if does in ("roll", "both") else 0


class Run:
    """One plan being played, with its log. `purse` is the gold in hand; `paper` is the gold the buying part was trained to see."""
    __slots__ = ("s", "time", "purse", "paper", "held", "level", "cap", "todo", "rolled", "log")

    def __init__(self, s, time_, xp, todo):
        x = s["x"]
        self.s, self.time, self.todo, self.rolled = s, time_, todo, 0
        self.purse = self.paper = x["gold"]
        self.held, self.log = collections.Counter(s["held"]), []
        xp = min(xp, max(self.purse, 0) // COST)
        self.level = x["level"] + bool(xp and xp * shop.XP_BUY >= x["missing"])
        if xp:
            self.purse -= xp * COST
            self.log.append(("experience", xp))
        self.cap = max(self.level + BENCH, room(self.held) + s["other"])

    def spare(self, but=None):
        """The unit the fixed rule sells next: not on the board, never upgraded; fewest copies first, then the cheapest."""
        some_ = [(n, self.s["price"][u], u) for u, n in self.held.items() if 0 < n < 3 and u != but and u not in self.s["on"]]
        return min(some_)[2] if some_ else None

    def sell(self, u):
        self.held[u] -= 1
        self.purse += self.s["price"][u]
        self.log.append(("sell", u))

    def fits(self, u):
        after = room(self.held) - pieces(self.held[u]) + pieces(self.held[u] + 1)
        return after + self.s["other"] <= self.cap

    def buy(self, u):
        """Bought if the gold in hand pays for it and there is room; for room, one spare unit may be sold."""
        cost = self.s["price"][u]
        if self.purse < cost or self.held[u] >= 9:
            return
        if not self.fits(u):
            out = self.spare(u)
            if out is None:
                return
            self.sell(out)
        self.held[u] += 1
        self.purse -= cost
        self.paper -= cost
        self.log.append(("buy", u))

    def finish(self, keep):
        while room(self.held) - self.level > keep and (u := self.spare()) is not None:
            self.sell(u)


def draw(run, chances, pool_):
    """A later shop: a cost by the published odds of the level held, then a unit of that cost by the copies this player leaves in the pool.
    Never the real one."""
    out = []
    odds, price = shop.ODDS[run.level], run.s["price"]
    for a, b in chances:
        c, least = 0, odds[0]
        while a >= least and c < 4:
            c += 1
            least += odds[c]
        while not odds[c]:                                  # rounding at the very top of the last band
            c -= 1
        units = pool_[c + 1] + [u for u in run.s["extra"] if price[u] == c + 1]
        weight = np.cumsum([max(0, shop.COPIES[c] - run.held[u]) if run.held[u] < 9 else 0 for u in units])
        out.append(units[int(np.searchsorted(weight, b * weight[-1], side="right"))])
    return out


def line(run, u, k, units, traits):
    """The numbers of one offer, column by column those of offers.py. The unit's ties to the board do not change within a round."""
    s, x = run.s, run.s["x"]
    if u not in s["ties"]:
        mine, count = traits.get(u, ()), s["traits"]
        s["ties"][u] = (u in s["on"], s["carried"].get(u, 0), sum(bool(set(mine) & set(traits.get(b, ()))) for b in s["on"] - {u}),
                        max((count[t] - (u in s["on"]) for t in mine), default=0))
    on, carried, shared, largest = s["ties"][u]
    cost = s["price"][u]
    return [min(s["at"][0], offers.LAST_STAGE), cost, min(run.held[u], offers.MOST), x["level"], run.paper, s["at"][1], x["missing"], x["gold"],
            x["health"], x["streak"], k + 1, units.count(u), on, carried, s["bench"], x["two"], x["pairs"], shared, largest, run.paper >= cost]


def ready(s, data, regular):
    """The spot with what the steps look up again and again."""
    on = set(s["board"])
    return {**s, "price": data["price"], "on": on, "ties": {}, "at": tuple(map(int, s["round"].split("-"))),
            "traits": collections.Counter(t for u in on for t in data["traits"].get(u, ())),
            "extra": sorted(u for u in s["held"] if u not in regular)}              # an unlocked unit he holds is in his shops


def play(spots_, parts, all_, data, times=TIMES):
    """Every plan of one side, `times` times, side by side. The same place, time and shop get the same random numbers on both sides."""
    regular = {u for v in all_["pool"].values() for u in v}
    runs = []
    for s in spots_:
        s = ready(s, data, regular)
        runs += [Run(s, t, *order(s, parts, all_["rules"][s["round"]])) for t in range(times)]
    now, k = runs, 0
    while now:
        chances = {}
        for r in {run.s["round"] for run in now}:
            most = max(run.s["n"] for run in now if run.s["round"] == r) + 1
            chances[r] = np.random.default_rng([choice.SEED, ROUNDS.index(r), k]).random((most, times, shop.SLOTS, 3))
        shops_ = []
        for run in now:
            mine = chances[run.s["round"]][run.s["n"], run.time]
            if k:
                run.purse -= shop.ROLL
                run.paper -= shop.ROLL
                run.rolled += 1
                units = draw(run, mine[:, :2].tolist(), all_["pool"])
                run.log.append(("roll", *units))
            else:
                units = run.s["first"]
            shops_.append((units, mine[:, 2]))
        x = np.array([line(run, u, k, units, data["traits"]) for run, (units, _) in zip(now, shops_) for u in units], float)
        p = parts["buy"].predict({"x": x}).reshape(-1, shop.SLOTS)
        for run, (units, luck), want in zip(now, shops_, p):
            for u, a, b in zip(units, luck, want):
                if a < b:
                    run.buy(u)
        k += 1
        now = [run for run in now if run.rolled < run.todo and run.purse >= shop.ROLL]
    for run in runs:
        run.finish(all_["rules"][run.s["round"]].spare)
    return runs


# ---------- is every plan allowed? ----------

def broken(run, regular):
    """Played again from the log alone, by other code: the first rule it breaks, or nothing."""
    s, gold, have, level = run.s, run.s["x"]["gold"], collections.Counter(run.s["held"]), run.s["x"]["level"]
    start = sum(n // 9 + (n % 9) // 3 + n % 3 for n in have.values()) + s["other"]
    on_offer, rolled = collections.Counter(s["first"]), 0
    for what, *more in run.log:
        if what == "experience":
            gold -= 4 * more[0]
            if on_offer != collections.Counter(s["first"]) or rolled or more[0] < 1:
                return "experience out of order"
            if s["x"]["missing"] <= 0:
                return "experience at the last level"
            if 4 * (more[0] - 1) >= s["x"]["missing"]:
                return "experience beyond the next level"
            level += 4 * more[0] >= s["x"]["missing"]
        elif what == "roll":
            gold -= 2
            rolled += 1
            on_offer = collections.Counter(more)
            if len(more) != 5:
                return "a shop without five units"
            for u in more:
                if not shop.ODDS[level][s["price"][u] - 1]:
                    return "a cost this level never sees"
                if have[u] >= 9 or not (u in regular or s["held"].get(u)):
                    return "a unit that cannot be offered"
        elif what == "buy":
            u = more[0]
            gold -= s["price"][u]
            on_offer[u] -= 1
            have[u] += 1
            if on_offer[u] < 0:
                return "a unit that was not offered"
        elif what == "sell":
            u = more[0]
            if u in s["on"] or not 0 < have[u] < 3:
                return "a unit that may not be sold"
            have[u] -= 1
            gold += s["price"][u]
        if gold < 0:
            return "gold below zero"
        if sum(n // 9 + (n % 9) // 3 + n % 3 for n in have.values()) + s["other"] > max(level + 9, start):
            return "no room"
    same = (gold, level, rolled) == (run.purse, run.level, run.rolled) and +have == +run.held
    return None if same else "the log does not give the same end"


# ---------- answers ----------

def lineup(run):
    """Shown, not judged. The board of the round before; free places are filled from the bench, most copies first, then the dearest."""
    on = [u for u in run.s["board"]]
    rest = sorted((u for u, n in run.held.items() if n > 0 and u not in run.s["on"]), key=lambda u: (-season.stars(run.held[u]), -run.s["price"][u], u))
    return set(on + rest[:max(0, run.level - sum(run.s["price"].get(u) != 0 for u in on))])


def answers(data, every, times=TIMES):
    """{side: one row per judged spot}: the middle level, gold and rolls of its plans, and what is only shown. `every` learns all parts."""
    here = [s for r in ROUNDS for s in data["judged"][r]]
    who = choice.groups([s["player"] for s in here], choice.GROUPS)
    at = {(s["round"], s["n"]): i for i, s in enumerate(here)}
    out = {side: {"said": np.zeros((len(here), 3)), "board": np.zeros(len(here)), "wide": np.zeros(len(here)), "items": np.full(len(here), np.nan)} for side in SIDES}
    wrong, plans = collections.Counter(), 0
    code = {u: i for i, u in enumerate(sorted(data["price"]))}
    new = collections.defaultdict(list)
    it = data["items"]
    for i in np.flatnonzero(it["y"]):
        new[it["game"][i], it["round"][i]].append((int(it["item"][i]), int(it["unit"][i])))
    for k in range(choice.GROUPS):
        test = [s for s in here if who[s["player"]] == k]
        if not test:
            continue
        all_ = every(some(data, lambda p: who.get(p) != k))
        regular = {u for v in all_["pool"].values() for u in v}
        for side in SIDES:
            runs = play(test, all_[side], all_, data, times)
            plans += len(runs)
            wrong.update(filter(None, (broken(run, regular) for run in runs)))
            of, item = out[side], collections.defaultdict(list)
            for s, mine in zip(test, (runs[i:i + times] for i in range(0, len(runs), times))):
                i, loot = at[s["round"], s["n"]], all_["rules"][s["round"]].loot
                gold = [run.purse + loot for run in mine]
                of["said"][i] = np.median([[run.level, g, run.rolled] for run, g in zip(mine, gold)], 0)
                of["wide"][i] = np.subtract(*np.percentile(gold, [75, 25]))
                boards = [lineup(run) for run in mine]
                named = [sorted(u for u in b if data["price"].get(u)) for b in boards]
                real = set(s["real board"])
                of["board"][i] = np.mean([len(b & real) / len(real) for b in boards]) if real else 0
                for what, unit in new.get((s["id"], s["round"]), ()):
                    for b in named:
                        n = len(item["spot"])
                        item["spot"] += [(i, n)] * len(b)
                        item["item"] += [what] * len(b)
                        item["unit"] += [code[u] for u in b]
                        item["y"] += [code[u] == unit for u in b]
            if item["spot"]:
                keys = {v: n for n, v in enumerate(dict.fromkeys(item["spot"]))}
                rows = {"spot": np.array([keys[v] for v in item["spot"]]), "item": np.array(item["item"]), "unit": np.array(item["unit"]), "y": np.array(item["y"], bool)}
                hit, per = holders.right(all_["items"].predict(rows), rows), collections.defaultdict(list)
                for (i, _), v in zip(keys, hit):
                    per[i].append(v)
                for i, v in per.items():
                    of["items"][i] = np.mean(v)
    return here, out, {"plans": plans, "not allowed": dict(wrong)}


# ---------- the pass mark ----------

def gains(model, table):
    """Per number 1 - miss / the tables' miss, and last their plain mean. model, table: (..., 3) summed misses."""
    each = 1 - np.divide(model, table, out=np.where(model > 0, 2., 1.), where=table > 0)
    return np.concatenate([each, each.mean(-1, keepdims=True)], -1)


def ranges(miss, players):
    """The middle 95% of those four when whole players are drawn again."""
    names, k = np.unique(players, return_inverse=True)
    sums = np.zeros((len(names), 2, 3))
    np.add.at(sums, k, np.stack([miss["brain"], miss["tables"]], 1))
    drawn = np.random.default_rng(choice.SEED).integers(0, len(names), (choice.DRAWS, len(names)))
    total = sums[drawn].sum(1)
    return np.percentile(gains(total[:, 0], total[:, 1]), [2.5, 97.5], axis=0).T


def compared(miss, players, which):
    miss = {k: v[which] for k, v in miss.items()}
    g, wide = gains(miss["brain"].sum(0), miss["tables"].sum(0)), ranges(miss, np.array(players)[which])
    return {"spots": int(len(miss["brain"])), **{n: {"gain": float(g[i]), "range": wide[i].tolist(),
            **({"average miss": [float(miss[s][:, i].mean()) for s in SIDES]} if i < 3 else {})} for i, n in enumerate((*NUMBERS, "joined"))}}


def parts(out):
    return {"every plan allowed": not out["plans"]["not allowed"] and not out["few"]["plans"]["not allowed"],
            "joined at least 5% closer": out["all"]["joined"]["gain"] >= choice.GAIN, "joined range above zero": out["all"]["joined"]["range"][0] > 0,
            **{f"{n}: at least 2% closer, range above zero": out["all"][n]["gain"] >= ALONE and out["all"][n]["range"][0] > 0 for n in NUMBERS},
            "no round clearly worse": all(v["joined"]["range"][1] >= 0 for v in out["rounds"].values()),
            "without the five busiest": all(out["few"]["all"][n]["gain"] > 0 for n in (*NUMBERS, "joined"))}


def judged(data, every, times=TIMES):
    here, said, plans = answers(data, every, times)
    real = np.array([s["real"] for s in here], float)
    players, label = [s["player"] for s in here], np.array([s["round"] for s in here])
    miss = {side: np.abs(said[side]["said"] - real) for side in SIDES}
    sure = np.array([s["sure"] for s in here])
    known = ~np.isnan(said["brain"]["items"]) & ~np.isnan(said["tables"]["items"])
    kept = np.array([len(set(s["board"]) & set(s["real board"])) / max(1, len(s["real board"])) for s in here])
    each = lambda f: {r: f(label == r) for r in ROUNDS if (label == r).any()}
    return {"plans": plans, "all": compared(miss, players, slice(None)), "rounds": each(lambda w: compared(miss, players, w)),
            "shown, not judged": {
                "sure experience only": compared(miss, players, sure),
                "leaning, said minus real": {side: (said[side]["said"] - real).mean(0).tolist() for side in SIDES},
                "middle half of the end gold over the drawn shops, wide": {side: float(np.median(said[side]["wide"])) for side in SIDES},
                "part of the real board on the planned one": each(lambda w: {**{side: float(said[side]["board"][w].mean()) for side in SIDES}, "the board left as it was": float(kept[w].mean())}),
                "new item on the right unit": each(lambda w: {"spots": int((w & known).sum()), **{side: float(said[side]["items"][w & known].mean()) for side in SIDES if (w & known).any()}})}}


def score(data, every=learned, times=TIMES):
    out = judged(data, every, times)
    busiest = set(list(choice.groups([g for r in ROUNDS for g in (s["player"] for s in data["judged"][r])], 1))[:choice.BUSIEST])
    few = judged(some(data, lambda p: p not in busiest), every, times)              # everything learned again without them
    out["few"] = {"plans": few["plans"], "all": few["all"]}
    out["parts"] = parts(out)
    out["answer"] = "trial pass" if all(out["parts"].values()) else "fail"
    return out


# ---------- counts, cost ----------

def count(data, out):
    five = lambda v: [float(q) for q in np.percentile(v, [5, 25, 50, 75, 95])] if len(v) else None
    return {r: {"judged": len(v), "players": len({s["player"] for s in v}), "unsure experience, kept": sum(not s["sure"] for s in v), "left out": out[r],
                "train the choice": len(data["choice"][r]), "train the rolls": len(data["rolls"][r]), "train the fixed rules": len(data["ends"][r]),
                "gold from nowhere": five([s["loot"] for s in data["ends"][r]]), "spare units kept": five([s["spare"] for s in data["ends"][r]]),
                "part of the next level bought": five([s["part"] for s in data["ends"][r] if s["part"] is not None])} for r, v in data["judged"].items()}


def shuffled(data, seed=choice.SEED):
    """The same inputs with every answer dealt to another row: for time and memory, and it must not pass."""
    rng, np_rng = random.Random(seed), np.random.default_rng(seed)

    def deal(rows, *keys):
        mixed = rng.sample(rows, len(rows))
        return [{**s, **{k: m[k] for k in keys}} for s, m in zip(rows, mixed)]
    return {**data, "judged": {r: deal(v, "real", "real board") for r, v in data["judged"].items()}, "ends": {r: deal(v, "part", "loot", "spare") for r, v in data["ends"].items()},
            "choice": {r: deal(v, "choice") for r, v in data["choice"].items()}, "rolls": {r: deal(v, "rolls") for r, v in data["rolls"].items()},
            "offers": {**data["offers"], "y": np_rng.permutation(data["offers"]["y"])}}


# ---------- freeze, judge ----------

def contents(data):
    """A fingerprint per round, one of the offers, one of the items, one of the facts of the shop."""
    sha = lambda v: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()
    return {**{r: sha([data[k][r] for k in ("judged", "ends", "choice", "rolls")]) for r in ROUNDS}, "offers": offers.contents(data["offers"]),
            "items": sha({k: v.tolist() for k, v in data["items"].items()}), "facts": sha([data["price"], data["traits"], data["seen"]])}


def marks(page):
    code = ("offers.py", "holders.py", "season.py", "shop.py", "costs.py", "fights.py", "lock.py", Path(__file__).name)
    return {**rolls.marks(page), **{n: choice._sha(Path(__file__).with_name(n)) for n in code}}


def folder(data_dir):
    return Path(data_dir) / "lab" / "join"


def same_code(data_dir):
    """The parts must be the files their own tests were run with."""
    rolls.same_code(data_dir)
    now = marks(__file__)
    for name in ("rolls", "offers", "holders"):
        old = json.loads((Path(data_dir) / "lab" / name / "frozen.json").read_text(encoding="utf-8"))["marks"]
        if any(now.get(k, v) != v for k, v in old.items() if k != "page"):
            raise lock.Locked(f"the shared code is not the one the test of {name} was run with")


def same_spots(data, page):
    lines_ = Path(page).read_text(encoding="utf-8").splitlines()
    now = contents(data)
    other = [r for r, sha in now.items() if not any(v.startswith(f"| {r} |") and sha in v for v in lines_)]
    if other:
        raise lock.Locked(f"not the ones the page names: {', '.join(other)}")
    return now


def freeze(data_dir, page, who, commit, now=time.time, read=load):
    if not who.strip() or not commit.strip():
        raise lock.Locked("freezing needs who and the commit of the page")
    _, sha = choice.listed(data_dir)
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    same_code(data_dir)
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha, "spots": same_spots(read(data_dir)[0], page)}
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    with open(folder(data_dir) / "frozen.json", "x", encoding="utf-8") as f:       # never a second time
        json.dump(out, f)
    return out


def judge(data_dir, page, now=time.time, read=load, every=learned, times=TIMES):
    try:
        kept = json.loads((folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise lock.Locked("nothing is frozen yet") from None
    if kept["marks"] != marks(page):
        raise lock.Locked("the page or the code is not the frozen one")
    same_code(data_dir)
    if choice.listed(data_dir)[1] != kept["games"]:
        raise lock.Locked("the list of games is not the frozen one")
    data, _ = read(data_dir)
    if same_spots(data, page) != kept["spots"]:
        raise lock.Locked("the spots are not the frozen ones")
    with open(folder(data_dir) / "result.json", "x", encoding="utf-8") as f:       # taken before the first score: one run
        out = {"at": now(), "commit": kept["commit"], **score(data, every, times)}
        json.dump(out, f, indent=1)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count", "cost", "freeze", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--page")
    ap.add_argument("--who", default="")
    ap.add_argument("--commit", default="")
    a = ap.parse_args()
    if a.what == "count":
        data, left = load(a.data)
        out = {**count(data, left), "offers": len(data["offers"]["y"]), "new items": int(data["items"]["y"].sum()), "fingerprints": contents(data)}
    elif a.what == "cost":
        start = time.time()
        data = shuffled(load(a.data)[0])
        read = time.time() - start
        out = {"SHUFFLED ANSWERS, says nothing about players": score(data), "seconds": [round(read), round(time.time() - start)],
               "megabytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}
    else:
        out = freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze" else judge(a.data, a.page)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
