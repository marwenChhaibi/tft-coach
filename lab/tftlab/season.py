"""Play a game forward from a real spot: gold, experience, shops, units, items, fights and health, round by round.

    python -m tftlab.season check [--at 3-2] [--games 200] [--times 4]

`check` starts from real challenger spots, levels when that player did and rolls down to the gold they kept, and compares
gold, level, health, board, rolls and places with what really happened. NOT PROVEN: until that check and the fight check both
pass, nothing from here is advice.

What is exact: income, interest, streaks, experience and shop odds (`shop.py`). What is taken from recorded games: loot and other
extra gold, how many items come in, the seven rivals (whole games of recorded players, own boards only), health lost.
What is a guess: which units a player buys and fields (`Eye`: the strongest together, by the points of our own fight model).
Not there at all: augments, positions.

The fight is a function you hand in: fight([(round, my board, rival board, my level, rival level)]) -> [(chance to win, health
lost in a defeat or None)]. A board is [[unit, stars, [items]]]. `Quick` is the fast one, from the frozen version 2 fight model.
"""
from __future__ import annotations

import argparse
import collections
import random
import statistics

import numpy as np

from . import costs, lock, shop, strength

PERIOD = "19.2b"
WANTED = .2              # points a unit of the plan gets on top when the player chooses whom to field
GAIN = 0.0               # a unit outside the plan is bought when, with two stars, it would add more points than this
WORST = 30               # more health than this in one defeat is a recording that ends the game, not a fight
LATE = 10                # gold a player keeps once the recorded game is over
SHOWN = ("gold", "lvl", "hp0", "board", "rolls")
JUDGED = ("gold", "lvl", "hp0")     # these three decide: the average gap, at every round up to UNTIL, is at most PART of the
PART, UNTIL = .25, "6-1"            # distance between the real 10% and 90% (at least 1)


def form(unit):
    return costs.FORMS.get(unit, unit)


def stars(copies):
    return 3 if copies >= 9 else 2 if copies >= 3 else 1


def whole(items):
    """Finished items only."""
    return [i for i in items if "Component" not in i and "Consumable" not in i]


def known(r):
    return None not in (r["gold"], r["xp"], r["lvl"], r["rolls"], r["hp0"]) and r["me"]


def real_round(label):
    return label[0].isdigit() and label >= "2-1"


def fought(label):
    """Every seventh round is against monsters."""
    return not label.endswith("-7")


def value(units, price):
    """Gold in units: [[unit, stars, ...]]"""
    return sum(price.get(u[0], 0) * 3 ** (u[1] - 1) for u in units)


def next_streak(streak, won):
    return max(streak, 0) + 1 if won else min(streak, 0) - 1


def paid(gold, streak, was_fight, won):
    """Gold after the income that follows a round."""
    gold += shop.WIN * bool(was_fight and won)
    return gold + shop.income(gold, streak if was_fight else 0)


def experience(level, xp, more):
    xp += more
    while level in shop.XP_NEXT and xp >= shop.XP_NEXT[level]:
        xp, level = xp - shop.XP_NEXT[level], level + 1
    return level, xp


def total_xp(level, xp):
    return xp + sum(v for k, v in shop.XP_NEXT.items() if k < level)


class Donor:
    """What one recorded game gives a simulated one: a rival for every round, extra gold, items coming in."""

    def __init__(self, game, price):
        self.id, self.board, self.level, self.extra, self.items, self.taken = game["id"], {}, {}, {}, {}, {}
        before, streak = None, 0
        for r in game["rounds"]:
            if real_round(r["r"]) and known(r):
                k = r["r"]
                self.board[k] = [u for u in r["me"]]
                self.level[k] = r["lvl"]
                self.items[k] = max([sum(len(whole(u[2])) for u in r["me"]), *self.items.values()])    # sold units give back
                self.taken[k] = copies(r["me"] + r["bench"], price)
                if before and known(before) and real_round(before["r"]):
                    b = before
                    gold = paid(b["gold"], streak, b["kind"] == "PVP", b["won"])
                    buys = max(0, round((total_xp(r["lvl"], r["xp"]) - total_xp(b["lvl"], b["xp"]) - shop.FREE_XP)
                                        / shop.XP_BUY))
                    self.extra[k] = (r["gold"] - gold + shop.ROLL * r["rolls"] + shop.XP_BUY * buys
                                     + value(r["me"] + r["bench"], price) - value(b["me"] + b["bench"], price))
            if r["kind"] == "PVP" and r["won"] is not None:
                streak = next_streak(streak, r["won"])
            before = r
        self.last = max(self.board, default="")


def copies(units, price):
    out = collections.Counter()
    for u in units:
        if u[0] in price:
            out[form(u[0])] += 3 ** (u[1] - 1)
    return out


class Eye:
    """How strong a player thinks units are together: the points the fight model gives units, stars and trait steps."""

    def __init__(self, model, table):
        self.w, self.cost, self.table = {k: v * strength.GROUP_SCALE[k[0]] for k, v in zip(
            sorted(model.index, key=model.index.get), model.w)}, model.cost, table
        self.kept = {}

    def unit(self, u, star, ph):
        k = u, star, ph
        if k not in self.kept:
            c = self.cost.get(u, 0)
            self.kept[k] = (self.w.get(("stars", f"{c}-cost {star}*"), 0) + self.w.get(("stars", f"{c}-cost {star}* {ph}"), 0)
                            + self.w.get(("units", u), 0) * 1.8 ** (star - 2))
        return self.kept[k]

    def step(self, trait, n):
        """What the n-th unit of a trait adds."""
        return .5 * self.w.get(("traits", f"{trait} {n}"), 0) if n > 1 else 0

    def adds(self, u, star, ph, has):
        """What a unit adds to a board that has these traits already."""
        return self.unit(u, star, ph) + sum(self.step(t, has[t] + 1) for t in self.table.get(u, ()))


class World:
    """Everything the simulated games draw from: donors, health lost, prices, the round labels."""

    def __init__(self, games, price, eye):
        self.price, self.eye = price, eye
        self.donors = [d for d in (Donor(g, price) for g in games) if len(d.board) >= 5]
        if len(self.donors) < 7:
            raise ValueError("a lobby needs seven rivals")
        self.labels = sorted({k for d in self.donors for k in d.board})
        self.lost = collections.defaultdict(list)
        held = collections.defaultdict(list)
        self.wears = collections.defaultdict(collections.Counter)         # {unit: {item: how often it carries it}}
        times = collections.Counter()
        seen = collections.Counter()
        for g in games:
            for r in g["rounds"]:
                held[r["r"]].append(value(r["bench"], price))
                for u in r["me"]:
                    times[form(u[0])] += 1
                    self.wears[form(u[0])].update(whole(u[2]))
                if r["kind"] == "PVP" and r["won"] == 0 and None not in (r["hp0"], r["hp1"]):
                    d = r["hp0"] - r["hp1"]
                    if r["hp1"] > 0 and 0 < d <= WORST:
                        self.lost[r["r"][0]].append(d)
                on = sorted({form(u[0]) for u in r["me"] if u[0] in price})
                seen.update(on)
        for u, c in self.wears.items():
            self.wears[u] = {i: n / times[u] for i, n in c.items()}
        self.bench = {k: statistics.mean(v) for k, v in held.items()}
        # The units everybody can find in the shop: the most played of each cost, as many as `shop` counts.
        self.regular = {c: [u for u, _ in sorted(((u, n) for u, n in seen.items() if price.get(u) == c),
                                                 key=lambda x: (-x[1], x[0]))[:shop.REGULAR[c - 1]]] for c in range(1, 6)}

    def damage(self, label, rnd):
        for s in range(int(label[0]), 1, -1):
            if self.lost.get(str(s)):
                return rnd.choice(self.lost[str(s)])
        return 5


class Season:
    """One simulated game. plan = {"want": {unit: [stars, [items]]}, "level": {round: level}, "rolls": {round: rolls},
    "keep": {round: gold not to go below while rolling}, "fixed": [units that stay whatever the shop brings]}. A round the plan
    does not name: the level stays, no rolls. No "fixed": every unit of the plan stays."""

    def __init__(self, world, start, plan, seed):
        self.w, self.plan, self.rnd = world, plan, random.Random(seed)
        r = start["round"]
        self.label, self.level, self.xp, self.gold, self.hp = r["r"], r["lvl"], r["xp"], r["gold"], r["hp0"]
        self.streak = start.get("streak", 0)
        self.own = copies(r["me"] + r["bench"], world.price)
        self.other = [u for u in r["me"] if u[0] not in world.price]        # what no shop sells stays where it is
        self.held = whole([i for u in r["me"] for i in u[2]])
        self.others = others = [d for d in world.donors if d.id != start.get("id") and r["r"] in d.board]
        self.rivals = self.rnd.sample(others, 7)
        self.luck = self.rnd.choice(others)                                 # one game's loot, so it hangs together
        self.phase = strength.phase(self.label)
        self.want = {form(u): v for u, v in plan["want"].items()}
        self.fixed = {form(u) for u in plan.get("fixed", plan["want"])}
        # Units that must be unlocked first: those of the plan and those held at the start are in this player's shop.
        self.unlocked = {c: sorted(u for u in {*self.want, *self.own} if world.price.get(u) == c and u not in world.regular[c])
                         for c in range(1, 6)}
        self.board_ = [[u[0], u[1], list(u[2])] for u in r["me"]]           # the first fight is with the real board
        self.last_ = None, []
        self.log, self.place, self.rolls = [], None, r["rolls"]

    # ---------- the shop ----------

    def missing(self, unit):
        return 3 ** (self.want[unit][0] - 1) - self.own[unit] if unit in self.want else 0

    def adds(self, unit, star, has):
        return self.w.eye.adds(unit, star, self.phase, has) + WANTED * (unit in self.want)

    def has(self, on):
        return collections.Counter(t for u in on for t in self.w.eye.table.get(u, ()))

    def fielded(self):
        """The strongest units together: one after the other what adds most, then every single swap that still helps."""
        key = self.level, self.phase, tuple(sorted(self.own.items()))
        if key != self.last_[0]:
            off, on = sorted(u for u, n in self.own.items() if n), []
            while off and len(on) < self.level:
                has = self.has(on)
                on.append(max(off, key=lambda u: self.adds(u, stars(self.own[u]), has)))
                off.remove(on[-1])
            for k in range(len(on)):
                has = self.has(on[:k] + on[k + 1:])
                best = max([on[k], *off], key=lambda u: self.adds(u, stars(self.own[u]), has))
                if best != on[k]:
                    off[off.index(best)], on[k] = on[k], best
            self.last_ = key, on
        return list(self.last_[1])

    def useful(self, unit, on):
        """Would it make the board with two stars?"""
        if unit in on or not on:
            return True
        star, best = max(2, stars(self.own[unit])), -99
        for k, u in enumerate(on):
            has = self.has(on[:k] + on[k + 1:])
            best = max(best, self.adds(unit, star, has) - self.adds(u, stars(self.own[u]), has))
        return best > GAIN

    def settle(self):
        """Players go with what they find: a pair takes the place in the plan of a unit of the same cost with fewer copies."""
        price = self.w.price
        for u in sorted((u for u, n in self.own.items() if n >= 2 and u not in self.want), key=lambda u: (-self.own[u], u)):
            less = [x for x in self.want if x not in self.fixed and price.get(x) == price[u]
                    and self.own[x] < min(3, self.own[u])]
            if less:
                self.want[u] = self.want.pop(min(less, key=lambda x: (self.own[x], x)))

    def one_shop(self, keep, gone):
        self.settle()
        out, price = [], self.w.price
        for _ in range(shop.SLOTS):
            c = self.rnd.choices(range(1, 6), shop.ODDS[min(self.level, 10)])[0]
            pool = self.w.regular[c] + self.unlocked[c]
            left = [max(0, shop.COPIES[c - 1] - gone[u] - self.own[u] - out.count(u)) for u in pool]
            if not sum(left):
                continue
            out.append(self.rnd.choices(pool, left)[0])
        for u in sorted(out, key=lambda u: (u not in self.want, -price[u])):
            if self.gold < price[u]:
                continue
            on = self.fielded()
            if (self.missing(u) > 0 or len(on) < self.level
                    or self.gold - price[u] >= keep and self.own[u] < 3 and self.useful(u, on)):
                self.own[u] += 1
                self.gold -= price[u]
        self.settle()

    def sell(self, label):
        """Sold: what would not make the board even with a second star, then the least gold in copies, down to the bench
        players hold. A unit of the plan with all its stars that is not on the board is sold too and leaves the plan, unless it
        is a main unit."""
        on = self.fielded()
        c = self.w.price
        off = sorted((u for u, n in self.own.items() if n and u not in on), key=lambda u: (u in self.want, c[u] * self.own[u], u))
        held = sum(c[u] * self.own[u] for u in off)
        for u in off:
            n = self.own[u]
            done = u in self.want and u not in self.fixed and n >= 3 and self.missing(u) <= 0
            if held > self.w.bench.get(label, 0) or done or u not in self.want and (n >= 3 or not self.useful(u, on)):
                self.gold += c[u] * n - (n >= 3 and c[u] > 1)
                held -= c[u] * n
                del self.own[u]
                if done:
                    del self.want[u]

    # ---------- a round ----------

    def shop_phase(self, label, won):
        was, self.phase = fought(self.label), strength.phase(label)
        if label not in self.luck.board:                                    # that game is over: go on with one that is not
            self.luck = self.rnd.choice([d for d in self.others if label in d.board] or [self.luck])
        self.gold = paid(self.gold, self.streak, was, won) + round(self.luck.extra.get(label, 0))
        self.gold = max(0, self.gold)
        self.level, self.xp = experience(self.level, self.xp, shop.FREE_XP)
        keep = self.plan.get("keep", {}).get(label, 0)
        gone = collections.Counter()
        for d in self.rivals:
            gone.update(d.taken.get(label, {}))
        self.one_shop(keep, gone)
        self.sell(label)
        aim = min(self.plan["level"].get(label, self.level), 10)
        if aim > self.level:
            cost, xp = shop.level_price(self.level, self.xp, aim)
            if cost <= self.gold:
                self.gold, self.level, self.xp = self.gold - cost, aim, xp
        self.rolls = 0
        while self.rolls < self.plan["rolls"].get(label, 0) and self.gold - shop.ROLL >= keep:
            self.gold -= shop.ROLL
            self.rolls += 1
            self.one_shop(keep, gone)
            self.sell(label)
        self.items(label)
        self.label, self.board_ = label, self.board()

    def items(self, label):
        """Items come as fast as in the donor's game. The plan's own items first, then whatever the donor had."""
        before = self.luck.items.get(self.label)
        more = max(0, self.luck.items.get(label, 0) - before) if before is not None else 0
        wish = collections.Counter(i for _, its in self.want.values() for i in whole(its))
        wish.subtract(self.held)
        on = {i for u in self.fielded() if u in self.want for i in whole(self.want[u][1])}
        todo = [i for i, n in sorted(wish.items()) for _ in range(max(0, n))]
        theirs = [i for u in self.luck.board.get(label, []) for i in whole(u[2])]
        for _ in range(more):
            if todo:
                now = [i for i in todo if i in on] or todo          # first for the units already there
                self.held.append(self.rnd.choice(now))
                todo.remove(self.held[-1])
            elif theirs:
                self.held.append(self.rnd.choice(theirs))

    def board(self):
        on, left = self.fielded(), collections.Counter(self.held)
        out = {u: [u, stars(self.own[u]), []] for u in on}
        for u in on:
            for i in whole(self.want.get(u, (0, []))[1]):
                if left[i] and len(out[u][2]) < 3:
                    out[u][2].append(i)
                    left[i] -= 1
        # The others: the unit that usually carries most takes its three first, those it carries most often.
        def carries(u):
            return self.w.price[u] ** .5 * stars(self.own[u]) * sum(self.w.wears.get(u, {}).values())

        for u in sorted(on, key=lambda u: (-carries(u), u)):
            while len(out[u][2]) < 3 and +left:
                i = max(sorted(+left), key=lambda i: self.w.wears.get(u, {}).get(i, 0))
                out[u][2].append(i)
                left[i] -= 1
        return list(out.values()) + self.other

    def rival(self):
        """A rival still in the game at this round, or None: you are the last one."""
        alive = [d for d in self.rivals if self.label in d.board]
        return self.rnd.choice(alive) if alive else None

    def note(self):
        self.log.append({"r": self.label, "gold": self.gold, "lvl": self.level, "hp0": self.hp, "rolls": self.rolls,
                         "board": value(self.board_, self.w.price)})

    def after(self, chance, lost):
        """The fight is over. -> won"""
        won = self.rnd.random() < chance
        self.streak = next_streak(self.streak, won)
        self.log[-1].update(won=int(won), chance=chance)
        if not won:
            self.hp -= self.w.damage(self.label, self.rnd) if lost is None else lost
        if self.hp <= 0:
            later = sum(d.last > self.label for d in self.rivals)
            same = sum(d.last == self.label for d in self.rivals)
            self.place = 1 + later + self.rnd.randint(0, same)
        return won


def play(world, starts, plans, fight, seed=19):
    """Play every start with its plan. All games move together, so a slow fight program gets a whole round at once."""
    all_ = [Season(world, s, p, f"{seed} {i}") for i, (s, p) in enumerate(zip(starts, plans))]
    by = collections.defaultdict(list)
    for s in all_:
        by[s.label].append(s)
    for n, label in enumerate(world.labels):
        now, asked = by.pop(label, []), []
        for s in now:
            s.note()
            d = s.rival()
            if d is None:
                s.place = 1
            elif fought(label):
                asked.append((s, d))
        got = fight([(label, s.board_, d.board[label], s.level, d.level[label]) for s, d in asked]) if asked else []
        won = {id(s): s.after(*x) for (s, _), x in zip(asked, got)}
        for s in now:
            if s.place is None and n + 1 < len(world.labels):
                s.shop_phase(world.labels[n + 1], won.get(id(s), True))
                by[world.labels[n + 1]].append(s)
            elif s.place is None:
                s.place = 1
    return all_


# ---------- a fast fight ----------

def trait_table(games):
    """{unit: traits} read off recorded boards: the traits a unit is almost always seen with, once the others are explained."""
    rows = [r for g in games for r in g["rounds"] if r["me"] and r["tr"]
            and not any("Emblem" in i for u in r["me"] for i in u[2])]
    if not rows:
        return {}
    units = sorted({u[0] for r in rows for u in r["me"]})
    names = sorted({t for r in rows for t in r["tr"]})
    ui, ti = {u: k for k, u in enumerate(units)}, {t: k for k, t in enumerate(names)}
    x, y = np.zeros((len(rows), len(units))), np.zeros((len(rows), len(names)))
    for k, r in enumerate(rows):
        for u in r["me"]:
            x[k, ui[u[0]]] = 1
        for t, n in r["tr"].items():
            y[k, ti[t]] = n
    w = np.linalg.solve(x.T @ x + .5 * np.eye(len(units)), x.T @ y)
    return {u: [t for t in names if w[ui[u], ti[t]] > .5] for u in units}


def traits(board, table):
    out = collections.Counter()
    for u in {u[0] for u in board}:
        out.update(table.get(u, []))
    return dict(out)


class Quick:
    """The frozen version 2 fight model. It has seen the games it was learned on, so it only tests the loop, not the fights."""

    def __init__(self, model, table):
        self.model, self.table = model, table

    def __call__(self, asked):
        def sold(b):
            return [u for u in b if u[0] in self.model.cost]
        rows = [(k, sold(a), traits(a, self.table), sold(b), traits(b, self.table), None) for k, a, b, *_ in asked]
        return [(float(p), None) for p in self.model.win(rows)]


def slow(fights):
    """The same for `fightmix.Fights`, once its weights are frozen. A fight it cannot play is an error, not a coin toss."""
    def fight(asked):
        got = fights.win([a[1] for a in asked], [a[2] for a in asked], [a[0] for a in asked],
                         [a[3] for a in asked], [a[4] for a in asked])
        bad = next((g["notes"] for g in got if g["win"] is None), None)
        if bad:
            raise ValueError(f"a fight could not be played: {bad}")
        return [(g["win"], g["lost_a"] / max(1 - g["win"], 1e-6)) for g in got]
    return fight


# ---------- does it look like real games? ----------

def start_of(game, at):
    streak = 0
    for r in game["rounds"]:
        if r["r"] == at:
            return {"id": game["id"], "round": r, "streak": streak} if known(r) else None
        if r["kind"] == "PVP" and r["won"] is not None:
            streak = next_streak(streak, r["won"])
    return None


def same_choices(game, price):
    """The plan that does what this player did: their last board, their levels, and rolling down to the gold they kept. No unit
    is fixed: their last board is what they found, not what they had planned."""
    rs = [r for r in game["rounds"] if real_round(r["r"]) and known(r)]
    want = {}
    for u in rs[-1]["me"]:
        if u[0] in price and u[1] >= want.get(u[0], [0])[0]:
            want[u[0]] = [min(u[1], 3), whole(u[2])]
    rounds = [f"{s}-{k}" for s in range(2, 9) for k in range(1, 8)]
    return {"want": want, "fixed": [], "level": {r["r"]: r["lvl"] for r in rs}, "rolls": dict.fromkeys(rounds, 99),
            "keep": {**dict.fromkeys(rounds, LATE), **{r["r"]: r["gold"] for r in rs}}}


def middle(v):
    return statistics.quantiles(v, n=10)[::4]          # 10%, half, 90%


def compare(real, sims, price, labels):
    """{round: {what: (real 10/50/90%, simulated 10/50/90%, average gap)}} over the players still in the game."""
    out = {}
    for k in labels:
        a = [dict(r, board=value(r["me"], price)) for g in real for r in g["rounds"] if r["r"] == k and known(r)]
        b = [x for s in sims for x in s.log if x["r"] == k]
        if min(len(a), len(b)) >= 20:
            out[k] = {"left": (len(a) / len(real), len(b) / len(sims))}
            for w in SHOWN:
                p, q = [x[w] for x in a], [x[w] for x in b]
                out[k][w] = middle(p), middle(q), statistics.mean(q) - statistics.mean(p)
    return out


def misses(table):
    """[(round, what, gap, allowed)] for each judged number too far from the real one."""
    out = []
    for k, x in table.items():
        for w in JUDGED:
            p, _, gap = x[w]
            allowed = PART * max(1, p[2] - p[0])
            if k <= UNTIL and abs(gap) > allowed:
                out.append((k, w, round(gap, 1), round(allowed, 1)))
    return out


def halves(games):
    """The older half gives the rivals and the loot, the later half the spots."""
    games = sorted(games, key=lambda g: (g["ended"], g["id"]))
    return games[:len(games) // 2], games[len(games) // 2:]


def main():
    from .stage1b import Explainer
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("what", choices=["check"])
    a.add_argument("--at", default="3-2")
    a.add_argument("--games", type=int, default=200)
    a.add_argument("--times", type=int, default=4)
    a.add_argument("--data", default="/data")
    a = a.parse_args()
    games = [g for g in lock.games(a.data, "challengers") if g["stamp"]["period"] == PERIOD]
    price = costs.load(a.data)
    old, late = halves(games)
    late = [g for g in late if g["place"] and start_of(g, a.at)][-a.games:]
    model, table = Explainer(a.data).model, trait_table(old)
    fight, world = Quick(model, table), World(old, price, Eye(model, table))
    starts = [start_of(g, a.at) for g in late for _ in range(a.times)]
    plans = [same_choices(g, price) for g in late for _ in range(a.times)]
    sims = play(world, starts, plans, fight)
    print(f"NOT PROVEN. {len(late)} real spots at {a.at}, each played {a.times} times with that player's levels, gold kept "
          "and last board.")
    print("round  still in      " + "".join(f"{w + ' real / simulated (10%, half, 90%), gap':<58}" for w in SHOWN))
    table = compare(late, sims, price, [k for k in world.labels if k > a.at])
    for k, x in table.items():
        print(f"{k}   {x['left'][0]:4.0%} /{x['left'][1]:4.0%}   " + "".join(
            f"{' '.join(f'{v:.0f}' for v in p) + ' / ' + ' '.join(f'{v:.0f}' for v in q) + f'  {d:+.1f}':<58}"
            for p, q, d in (x[w] for w in SHOWN)))
    far = misses(table)
    print("gold, level and health: " + ("close enough at every round" if not far else "too far off at " + ", ".join(
        f"{k} {w} {g:+} (allowed {b})" for k, w, g, b in far)))
    got = [statistics.mean(s.place for s in sims[i * a.times:(i + 1) * a.times]) for i in range(len(late))]
    real = [g["place"] for g in late]
    print(f"average place: real {statistics.mean(real):.2f}, simulated {statistics.mean(got):.2f}; "
          f"link between the two {np.corrcoef(real, got)[0, 1]:.2f}")


if __name__ == "__main__":
    main()
