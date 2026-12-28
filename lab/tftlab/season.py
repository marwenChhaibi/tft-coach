"""Play a game forward from a real spot: gold, experience, shops, units, items, fights and health, round by round.

    python -m tftlab.season list                       (once: which games are the older half; refuses to replace the list)
    python -m tftlab.season check [--at 3-2] [--times 6] [--plan now|start] [--draw 19]

`check` starts from real challenger spots and compares gold, level, health, board, rolls and places with what really happened.
It uses the older half of the games only. The later half was judged once and is not to be judged again.
`--plan now` levels when that player did, rolls down to the gold they kept and wants their last board: that is hindsight.
`--plan start` knows only what was held at the start: units, levels and gold come from similar games (`Past`).
NOT PROVEN: until that check and the fight check both pass, nothing from here is advice. `ranking` says what may be said about comps:
no order from a start before 4-2, only a trial from 4-2 on. Whatever hands on a comp's place from here must print it.

What is exact: income, interest, streaks, experience and shop odds (`shop.py`). What is taken from recorded games: loot and other
extra gold, how many items come in, the seven rivals (whole games of recorded players, own boards only), health lost.
What is a guess: which units a player buys and fields (`Eye`: the strongest together, by the points of our own fight model).
Not there at all: augments, positions.

The fight is a function you hand in: fight([(round, my board, rival board, my level, rival level)]) -> [(chance to win, health
lost in a defeat or None)]. A board is [[unit, stars, [items]]]. `Quick` is the fast one, from the frozen version 2 fight model.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import math
import random
import statistics
from pathlib import Path

import numpy as np

from . import costs, lock, shop, stage1, strength

PERIOD = "19.2b"
ROUNDS = [f"{s}-{k}" for s in range(2, 9) for k in range(1, 8)]
WANTED = .2              # points a unit of the plan gets on top when the player chooses whom to field
GAIN = 0.0               # a unit outside the plan is bought when, with two stars, it would add more points than this
WORST = 30               # more health than this in one defeat is a recording that ends the game, not a fight
NEAREST = 30             # recorded defeats a loss of health is drawn from
ENOUGH = 20              # real players a round needs before anything is read off it
ALIKE = 10               # similar games a plan is made of
ITEMS = .3               # what the same finished items count for, next to the same units, when games are compared
TRIAL = "4-2"             # from here on a plan from similar games beats a random one; before it, it does not
SHOWN = ("gold", "lvl", "hp0", "board", "rolls", "third")
JUDGED = ("gold", "lvl", "hp0")     # these three decide: the average gap on the spots still in on both sides, at every
PART, UNTIL = .25, "6-1"            # round up to UNTIL, is at most PART of the distance between the real 10% and 90% (at least 1)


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


def paid(gold, streak, label):
    """Gold after the income that opens round `label`. `gold` holds the win of the fight before, as in the recordings. The
    streak pays after monsters too."""
    return gold + shop.income(gold, streak) - (label == "2-2")


def win_gold(r):
    """The part of a recorded round's gold that came with its win: it was not there yet in the shop."""
    return shop.WIN * (r["kind"] == "PVP" and r["won"] == 1)


def experience(level, xp, more):
    xp += more
    while level in shop.XP_NEXT and xp >= shop.XP_NEXT[level]:
        xp, level = xp - shop.XP_NEXT[level], level + 1
    return level, xp


def total_xp(level, xp):
    return xp + sum(v for k, v in shop.XP_NEXT.items() if k < level)


class Donor:
    """What one recorded game gives a simulated one: a rival for every round, extra gold, items coming in."""

    def __init__(self, game, price, ends=False):
        self.id, self.board, self.level, self.extra, self.items, self.taken = game["id"], {}, {}, {}, {}, {}
        self.health = {r["r"]: r["hp0"] for r in game["rounds"] if r["hp0"] is not None}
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
                    gold = paid(b["gold"], streak, k)
                    buys = max(0, round((total_xp(r["lvl"], r["xp"]) - total_xp(b["lvl"], b["xp"]) - shop.FREE_XP)
                                        / shop.XP_BUY))
                    self.extra[k] = (r["gold"] - win_gold(r) - gold + shop.ROLL * r["rolls"] + shop.XP_BUY * buys
                                     + value(r["me"] + r["bench"], price) - value(b["me"] + b["bench"], price))
            if r["kind"] == "PVP" and r["won"] is not None:
                streak = next_streak(streak, r["won"])
            before = r
        # The boards a simulated player meets. Recordings do not say the gold of a player's last round, so `known` leaves out the
        # round they went out in, and as rivals they would leave a round early. `ends` lets them play it.
        self.fights, end = dict(self.board), game["rounds"][-1] if game["rounds"] else None
        if ends and end and real_round(end["r"]) and end["r"] not in self.fights and end["me"] and end["lvl"] is not None:
            self.fights[end["r"]], self.level[end["r"]] = list(end["me"]), end["lvl"]
            self.taken[end["r"]] = copies(end["me"] + end["bench"], price)
        self.last = max(self.fights, default="")

    def at(self, label):
        """The round whose board this player stands with at `label`: that one, or the last one recorded before it."""
        return label if label in self.fights else max((k for k in self.fights if k < label), default=min(self.fights))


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

    def __init__(self, games, price, eye, ends=False, hurt=None):
        """`ends`: rivals also play the round they went out in. `hurt`: a quick fight. With it a defeat costs what recorded players
        lost in defeats that looked as likely, and rivals carry health and go out when their own fights have used it up."""
        self.price, self.eye, self.ends, self.hurt = price, eye, bool(ends), hurt
        self.blows = blows(games, price, hurt) if hurt else {}
        self.donors = [d for d in (Donor(g, price, ends) for g in games) if len(d.board) >= 5]
        if len(self.donors) < 7:
            raise ValueError("a lobby needs seven rivals")
        self.labels = sorted({k for d in self.donors for k in d.fights})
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

    def blow(self, label, chance, rnd):
        """Health lost in a defeat that had this chance to be a win: one of the NEAREST recorded defeats of the stage."""
        for s in range(int(label[0]), 1, -1):
            if str(s) in self.blows:
                x, lost = self.blows[str(s)]
                n = min(NEAREST, len(x))
                mid = (bisect.bisect_left(x, chance) + bisect.bisect_right(x, chance)) // 2
                i = max(0, min(len(x) - n, mid - n // 2))
                return lost[rnd.randrange(i, i + n)]
        return self.damage(label, rnd)


def blows(games, price, fight):
    """{stage: ([chance the fight gave the loser, rising], [health lost])} from recorded defeats, both boards whole: a
    board with fewer units than its level is a gap in the recording, and the fight would take it for a weak one."""
    asked, lost = [], []
    for g in games:
        for r in g["rounds"]:
            if (r["kind"] == "PVP" and r["won"] == 0 and real_round(r["r"]) and known(r) and r["me"] and r["op"]
                    and r["op_lvl"] and len(r["me"]) >= r["lvl"] and len(r["op"]) >= r["op_lvl"] and r["hp1"] is not None and r["hp1"] > 0
                    and 0 < r["hp0"] - r["hp1"] <= WORST):
                asked.append((r["r"], r["me"], r["op"], r["lvl"], r["op_lvl"]))
                lost.append(r["hp0"] - r["hp1"])
    by = collections.defaultdict(list)
    for a, (chance, _), d in zip(asked, fight(asked) if asked else [], lost):
        by[a[0][0]].append((chance, d))
    return {k: tuple(zip(*sorted(v))) for k, v in by.items() if len(v) >= 2 * NEAREST}


class Season:
    """One simulated game. plan = {"want": {unit: [stars, [items]]}, "level": {round: level}, "rolls": {round: rolls},
    "keep": {round: gold not to go below while rolling}, "fixed": [units that stay whatever the shop brings]}. A round the plan
    does not name: the level stays, no rolls. No "fixed": every unit of the plan stays."""

    def __init__(self, world, start, plan, seed):
        self.w, self.plan, self.rnd = world, plan, random.Random(seed)
        r = start["round"]
        self.label, self.level, self.xp, self.gold, self.hp = r["r"], r["lvl"], r["xp"], r["gold"] - win_gold(r), r["hp0"]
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
        self.coming = self.label                                            # the round whose shop is open
        self.due, self.met = None, None                                     # `World.hurt` only: the loss at stake, the rival met
        self.table = None                                                   # `lobbies` only: the eight seats, this one included

    # ---------- rivals with health (`World.hurt`) ----------

    def gather(self):
        """Every rival starts with the health its player had at this round."""
        self.health = [d.health.get(d.at(self.label), self.hp) for d in self.rivals]

    def alive(self):
        return [n for n, h in enumerate(self.health) if h > 0]

    def pairs(self):
        """-> (the rival met or None, a copy only?, [(rival, rival, the second only a copy?)]). An odd one out meets a copy of
        somebody else's board, and that somebody loses nothing."""
        left = self.alive()
        if not left:
            return None, False, []
        people = [None, *left]
        self.rnd.shuffle(people)
        pairs = [(people[n], people[n + 1], False) for n in range(0, len(people) - 1, 2)]
        if len(people) % 2:
            pairs.append((people[-1], self.rnd.choice(people[:-1] if people[-1] is None else [p for p in people[:-1] if p is not None]), True))
        mine = next(p for p in pairs if None in p[:2])
        return (mine[1] if mine[0] is None else mine[0]), mine[2], [p for p in pairs if p is not mine]

    def fair(self, chance):
        """The chance in a fight between two rivals."""
        return chance

    def rivals_fought(self, pairs, chances):
        """Fights among rivals. Health before the round decides who of those who go out together is placed higher."""
        self.before = list(self.health)
        for (a, b, copy), chance in zip(pairs, chances):
            if self.rnd.random() >= self.fair(chance):
                self.health[a] -= self.w.blow(self.label, chance, self.rnd)
            elif not copy:
                self.health[b] -= self.w.blow(self.label, 1 - chance, self.rnd)

    def gone(self, label):
        """{unit: copies} in the hands of rivals still in, which the shop does not have."""
        out = collections.Counter()
        if self.table is not None:                                          # what the other seats really hold now
            for s in self.table:
                if s is not self and s.place is None:
                    out.update(s.own)
            return out
        for n, d in enumerate(self.rivals):
            if not self.w.hurt:
                out.update(d.taken.get(label, {}))
            elif self.health[n] > 0:
                out.update(d.taken.get(d.at(label), {}))
        return out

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

    def spare(self, on):
        """What is not on the board, in the order it is sold: outside the plan first, then the least gold in copies."""
        c = self.w.price
        return sorted((u for u, n in self.own.items() if n and u not in on), key=lambda u: (u in self.want, c[u] * self.own[u], u))

    def room(self, unit):
        """Would one more copy of it stay? Not if the bench players hold is full of what is sold after it: then buying it only
        to sell it again changes nothing."""
        self.own[unit] += 1
        on, c = self.fielded(), self.w.price
        off = self.spare(on)
        stays = unit in on or sum(c[u] * self.own[u] for u in off[off.index(unit):]) <= self.w.bench.get(self.coming, 0)
        self.own[unit] -= 1
        return stays

    def settle(self):
        """Players go with what they find: a pair takes the place in the plan of a unit of the same cost they hold none of."""
        price = self.w.price
        for u in sorted((u for u, n in self.own.items() if n >= 2 and u not in self.want), key=lambda u: (-self.own[u], u)):
            less = [x for x in self.want if x not in self.fixed and price.get(x) == price[u] and not self.own[x]]
            if less:
                self.want[u] = self.want.pop(min(less))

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
                    or self.gold - price[u] >= keep and self.own[u] < 3 and self.useful(u, on) and self.room(u)):
                self.own[u] += 1
                self.gold -= price[u]
        self.settle()

    def sell(self, label):
        """Sold: what would not make the board even with a second star, then the least gold in copies, down to the bench
        players hold. A unit of the plan with all its stars that is not on the board is sold too and leaves the plan, unless it
        is a main unit."""
        on = self.fielded()
        c = self.w.price
        off = self.spare(on)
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

    def shop_phase(self, label):
        self.phase, self.coming = strength.phase(label), label
        if label not in self.luck.board:                                    # that game is over: go on with one that is not
            self.luck = self.rnd.choice([d for d in self.others if label in d.board] or [self.luck])
        self.gold = paid(self.gold, self.streak, label) + round(self.luck.extra.get(label, 0))
        self.gold = max(0, self.gold)
        self.level, self.xp = experience(self.level, self.xp, shop.FREE_XP)
        keep = self.plan.get("keep", {}).get(label, 0)
        gone = self.gone(label)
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
        alive = [d for d in self.rivals if self.label in d.fights]
        return self.rnd.choice(alive) if alive else None

    def note(self):
        self.log.append({"r": self.label, "gold": self.gold, "lvl": self.level, "hp0": self.hp, "rolls": self.rolls,
                         "board": value(self.board_, self.w.price), "third": third(self.board_, self.w.price)})

    def after(self, chance, lost):
        """The fight is over. -> won"""
        won, mine = self.rnd.random() < chance, self.hp
        self.streak = next_streak(self.streak, won)
        self.gold += shop.WIN * won
        self.log[-1].update(won=int(won), chance=chance, gold=self.gold)
        if not won:
            self.hp -= self.w.damage(self.label, self.rnd) if lost is None and self.due is None else self.due if lost is None else lost
        elif self.met is not None:
            self.health[self.met[0]] -= self.met[1]
        if self.hp <= 0 and self.w.hurt:
            self.place = 1 + sum(h > 0 or b > 0 and (b, self.rnd.random()) > (mine, .5) for h, b in zip(self.health, self.before))
        elif self.hp <= 0:
            later = sum(d.last > self.label for d in self.rivals)
            same = sum(d.last == self.label for d in self.rivals)
            self.place = 1 + later + self.rnd.randint(0, same)
        return won


def play(world, starts, plans, fight, seed=19, player=None):
    """Play every start with its plan. All games move together, so a slow fight program gets a whole round at once."""
    all_ = [(player or Season)(world, s, p, f"{seed} {i}") for i, (s, p) in enumerate(zip(starts, plans))]
    by = collections.defaultdict(list)
    for s in all_:
        by[s.label].append(s)
        if world.hurt:
            s.gather()
    for n, label in enumerate(world.labels):
        now, asked = by.pop(label, []), []
        if world.hurt:
            hurt_round(world, label, now, fight, n + 1 == len(world.labels))
        for s in now if not world.hurt else ():
            s.note()
            d = s.rival()
            if d is None:
                s.place = 1
            elif fought(label):
                asked.append((s, d))
        got = fight([(label, s.board_, d.fights[label], s.level, d.level[label]) for s, d in asked]) if asked else []
        for (s, _), x in zip(asked, got):
            s.after(*x)
        for s in now:
            if s.place is None and n + 1 < len(world.labels):
                s.shop_phase(world.labels[n + 1])
                by[world.labels[n + 1]].append(s)
            elif s.place is None:
                s.place = 1
    return all_


def lobbies(world, tables, plans, fight, seed=19, player=None):
    """Whole lobbies: eight simulated seats that draw from one pool and fight each other. No recorded board is met and no
    recorded rival holds a unit; a seat that goes out gives its units back. `tables`: eight starts each, all at one round, and
    `plans`: a plan for every seat. -> [[eight seats]]. The seats shop one after the other, in a new order every round."""
    if not world.hurt:
        raise ValueError("seats that fight each other need a world whose fights decide the health lost")
    if any(len(t) != 8 or len({x["round"]["r"] for x in t}) != 1 for t in tables):
        raise ValueError("a lobby is eight starts at the same round")
    out = [[(player or Season)(world, s, p, f"{seed} {n} {i}") for i, (s, p) in enumerate(zip(t, ps))] for n, (t, ps) in enumerate(zip(tables, plans))]
    rnds = [random.Random(f"{seed} {n}") for n in range(len(out))]
    for t in out:
        for s in t:
            s.table = t
    for n, label in enumerate(world.labels):
        now = [(t, rnd) for t, rnd in zip(out, rnds) if t[0].label <= label and any(s.place is None for s in t)]
        met = [table_pairs(t, rnd) for t, rnd in now]
        for t, _ in now:
            for s in t:
                if s.place is None:
                    s.note()
        if fought(label):
            asked = [(label, a.board_, b.board_, a.level, b.level) for pairs in met for a, b, _ in pairs]
            got = iter(fight(asked) if asked else [])
            for (t, rnd), pairs in zip(now, met):
                table_round(world, label, t, rnd, [(*p, next(got)[0]) for p in pairs])
        for t, rnd in now:
            left = [s for s in t if s.place is None]
            if len(left) > 1 and n + 1 < len(world.labels):
                for s in rnd.sample(left, len(left)):
                    s.shop_phase(world.labels[n + 1])
            else:
                rank(left, {s: s.hp for s in left}, rnd, 1)
    return out


def table_pairs(table, rnd):
    """-> [(seat, seat, the second only a copy?)] for the seats still in"""
    left = [s for s in table if s.place is None]
    rnd.shuffle(left)
    pairs = [(left[k], left[k + 1], False) for k in range(0, len(left) - 1, 2)]
    if len(left) % 2 and len(left) > 1:
        pairs.append((left[-1], rnd.choice(left[:-1]), True))
    return pairs


def table_round(world, label, table, rnd, fights):
    """The fights of one lobby in one round, all at the same time. No seat has an edge: they all play alike."""
    before = {s: s.hp for s in table if s.place is None}
    for a, b, copy, chance in fights:
        fair = a.fair(chance)
        won = rnd.random() < fair
        for s, first, says, mine in ((a, won, chance, fair), (b, not won, 1 - chance, 1 - fair)):
            if s is b and copy:
                continue
            s.streak = next_streak(s.streak, first)
            s.gold += shop.WIN * first
            s.hp -= 0 if first else world.blow(label, says, rnd)
            s.log[-1].update(won=int(first), chance=mine, gold=s.gold)
    rank([s for s in before if s.hp <= 0], before, rnd, 1 + sum(s.hp > 0 for s in before))


def rank(seats, health, rnd, place):
    """Places from `place` on, the most health first."""
    for k, s in enumerate(sorted(seats, key=lambda s: (-health[s], rnd.random()))):
        s.place = place + k


def hurt_round(world, label, now, fight, last):
    """One round of `play` with rivals who carry health."""
    mine, among = [], []
    for s in now:
        s.note()
        met, copy, pairs = s.pairs()
        if met is None:
            s.place = 1
        elif fought(label):
            mine.append((s, met, copy))
            among.append(pairs)
    board = lambda s, n: (s.rivals[n].fights[s.rivals[n].at(label)], s.rivals[n].level[s.rivals[n].at(label)])
    asked = []
    for (s, met, _), pairs in zip(mine, among):
        for a, b in ((s.board_, s.level), board(s, met)), *((board(s, x), board(s, y)) for x, y, _ in pairs):
            asked.append((label, a[0], b[0], a[1], b[1]))
    got = iter(fight(asked) if asked else [])
    for (s, met, copy), pairs in zip(mine, among):
        chance, lost = next(got)
        s.rivals_fought(pairs, [next(got)[0] for _ in pairs])
        s.due = world.blow(label, chance, s.rnd)
        s.met = None if copy else (met, world.blow(label, 1 - chance, s.rnd))
        s.after(chance, lost)
        s.log[-1]["left"] = len(s.alive())
    for s in now:
        if last and s.place is None:
            s.place = 1 + sum(h > s.hp for h in s.health)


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
            return {"id": game["id"], "ended": game["ended"], "round": r, "streak": streak} if known(r) else None
        if r["kind"] == "PVP" and r["won"] is not None:
            streak = next_streak(streak, r["won"])
    return None


def kept(games):
    """{round: the middle gold of the players still in}. A round with too few of them takes the one before it."""
    gold = collections.defaultdict(list)
    for g in games:
        for r in g["rounds"]:
            if real_round(r["r"]) and known(r):
                gold[r["r"]].append(r["gold"] - win_gold(r))
    out, last = {}, None
    for k in ROUNDS:
        if len(gold[k]) >= ENOUGH:
            last = statistics.median_low(gold[k])
        if last is not None:
            out[k] = last
    return out


def same_choices(game, price, late):
    """The plan that does what this player did: their last board, their levels, and rolling down to the gold they kept. No unit
    is fixed: their last board is what they found, not what they had planned. `late` (see `kept`) goes on where the recording stops."""
    rs = [r for r in game["rounds"] if real_round(r["r"]) and known(r)]
    want = {}
    for u in rs[-1]["me"]:
        if u[0] in price and u[1] >= want.get(u[0], [0])[0]:
            want[u[0]] = [min(u[1], 3), whole(u[2])]
    return {"want": want, "fixed": [], "level": {r["r"]: r["lvl"] for r in rs}, "rolls": dict.fromkeys(ROUNDS, 99),
            "keep": {**late, **{r["r"]: r["gold"] - win_gold(r) for r in rs}}}


def normed(counts):
    size = math.sqrt(sum(v * v for v in counts.values())) or 1
    return {k: v / size for k, v in counts.items()}


class Past:
    """Plans without hindsight: from what is held at the start, and what other games that held much the same there ended on."""

    def __init__(self, games, price, at, late):
        self.price, self.late, self.rows = price, late, []
        for g in games:
            s = start_of(g, at)
            if s:
                p = same_choices(g, price, late)
                there = {r["r"] for r in g["rounds"] if real_round(r["r"]) and known(r)}
                self.rows.append({"id": g["id"], "ended": g["ended"], "held": self.held(s["round"]), "want": p["want"],
                                  "level": p["level"], "keep": {k: v for k, v in p["keep"].items() if k in there}})

    def held(self, r):
        units = normed({u: math.sqrt(n) for u, n in copies(r["me"] + r["bench"], self.price).items()})
        items = normed(collections.Counter(whole([i for u in r["me"] for i in u[2]])))
        return units, items

    def others(self, start):
        """Every game but this one and its lobby: whoever sat in it, their game ended within the hour."""
        return [x for x in self.rows if x["id"] != start["id"] and abs(x["ended"] - start["ended"]) > stage1.GAP]

    def alike(self, start):
        """[(how alike, game)], the most alike first."""
        mine = self.held(start["round"])

        def near(x):
            return sum(w * sum(v * b.get(k, 0) for k, v in a.items()) for w, a, b in zip((1, ITEMS), mine, x["held"]))
        return sorted(((near(x), x) for x in self.others(start)), key=lambda y: (-y[0], y[1]["id"]))[:ALIKE]

    def plan(self, start, some=None):
        return blend(some or self.alike(start), self.late)


def blend(some, late):
    """One plan from several games, [(weight, game)]: the units most of them ended on, as many as they had, each with its usual
    stars and items, and the middle level and gold at every round. `late` (see `kept`) is the gold where none of them was still in."""
    votes, seen = collections.Counter(), collections.defaultdict(list)
    for w, x in some:
        for u, v in x["want"].items():
            votes[u] += w
            seen[u].append(v)
    size = round(statistics.mean(len(x["want"]) for _, x in some))
    want = {}
    for u in sorted(votes, key=lambda u: (-votes[u], u))[:size]:
        n, items = len(seen[u]), collections.Counter()
        for _, its in seen[u]:
            items.update({(i, k) for i, m in collections.Counter(its).items() for k in range(m)})
        most = sorted((x for x in items if 2 * items[x] >= n), key=lambda x: (-items[x], x))
        want[u] = [int(statistics.median_low(v[0] for v in seen[u])), [i for i, _ in most[:3]]]
    level, top = {}, 0
    keep = dict(late)
    for k in ROUNDS:
        lv = [x["level"][k] for _, x in some if k in x["level"]]
        if lv:
            top = level[k] = max(top, statistics.median_low(lv))
            keep[k] = statistics.median_low(x["keep"][k] for _, x in some if k in x["keep"])
    return {"want": want, "fixed": [], "level": level, "rolls": dict.fromkeys(ROUNDS, 99), "keep": keep}


def middle(v):
    return statistics.quantiles(v, n=10)[::4]          # 10%, half, 90%


def compare(real, sims, price, labels):
    """{round: {what: (real 10/50/90%, simulated 10/50/90%, average gap)}}. `sims` holds the plays of the first real game, then
    those of the second... A round counts the spots that are still in on both sides, each of them once: a play that outlives
    its recorded game has no gold to follow there, so its number says nothing. "left" is how many are in on each side, "all" the
    gap between everybody who is, "most" the widest limit: the one all the real games would give."""
    out, times = {}, len(sims) // max(1, len(real))
    for k in labels:
        a = {i: dict(r, board=value(r["me"], price), third=third(r["me"], price))
             for i, g in enumerate(real) for r in g["rounds"] if r["r"] == k and known(r)}
        b = collections.defaultdict(list)
        for j, s in enumerate(sims):
            b[j // times].extend(x for x in s.log if x["r"] == k)
        both = [i for i in a if b[i]]
        if len(both) >= ENOUGH:
            every = [x for v in b.values() for x in v]
            out[k] = {"left": (len(a) / len(real), len(every) / len(sims)), "spots": len(both), "all": {}, "most": {}}
            for w in SHOWN:
                p, q = [a[i][w] for i in both], [x[w] for i in both for x in b[i]]
                out[k][w] = middle(p), middle(q), statistics.mean(statistics.mean(x[w] for x in b[i]) - a[i][w] for i in both)
                theirs = [x[w] for x in a.values()]
                out[k]["all"][w] = statistics.mean(x[w] for x in every) - statistics.mean(theirs)
                out[k]["most"][w] = allowed(middle(theirs))
    return out


def allowed(spread):
    return PART * max(1, spread[2] - spread[0])


def misses(table):
    """[(round, what, gap, allowed)] for each judged number too far from the real one."""
    out = []
    for k, x in table.items():
        for w in JUDGED:
            p, _, gap = x[w]
            most = min(allowed(p), x.get("most", {}).get(w, math.inf))
            if k <= UNTIL and abs(gap) > most:
                out.append((k, w, round(gap, 1), round(most, 1)))
    return out


def third(board, price):
    """Third stars among the units a shop sells."""
    return sum(u[1] >= 3 for u in board if u[0] in price)


def parts(real, sims, times, price, labels):
    """The same comparison for the games whose real player ended with a third star, and for the others. The real last board
    decides who is in which group, so it is hindsight: it shows where the gap is, and neither group can pass or fail."""
    out = []
    for name, has in (("third star on the real last board", True), ("no third star there", False)):
        on = [i for i, g in enumerate(real)
              if (third([r["me"] for r in g["rounds"] if real_round(r["r"]) and known(r)][-1], price) > 0) == has]
        mine = [s for i in on for s in sims[i * times:(i + 1) * times]]
        if on:
            out.append((name, len(on), statistics.mean(real[i]["place"] for i in on), statistics.mean(s.place for s in mine),
                        compare([real[i] for i in on], mine, price, labels)))
    return out


def ranking(at):
    """What may be said about comps from this start. (may they be put in order, the line to print)."""
    if at < TRIAL:
        return False, (f"NO RANKING OF COMPS from {at}: the simulator does not tell a good plan from a random one there, "
                       "and a comp without shared traits does as well as a real one.")
    return True, f"TRIAL ONLY from {at}: an order of comps from here is not proven."


def list_path(data_dir):
    return Path(data_dir) / "lab" / "season-games.json"


def make_list(data_dir, games):
    old, late = halves(games)
    with open(list_path(data_dir), "x", encoding="utf-8") as f:
        json.dump({"period": PERIOD, "older": [g["id"] for g in old], "later": [g["id"] for g in late]}, f)


def older(data_dir, games):
    """The older half as it was listed once, in two parts: (the world's games, the starting spots). Games downloaded later
    are in neither, whenever they were played."""
    try:
        ids = json.loads(list_path(data_dir).read_text(encoding="utf-8"))["older"]
    except FileNotFoundError:
        raise SystemExit("no list of games yet: run `season list` first") from None
    by = {g["id"]: g for g in games}
    if not set(ids) <= set(by):
        raise SystemExit("games of the older half are missing")
    return halves([by[i] for i in ids])


def halves(games):
    """The older half gives the rivals and the loot, the later half the spots."""
    games = sorted(games, key=lambda g: (g["ended"], g["id"]))
    return games[:len(games) // 2], games[len(games) // 2:]


def main():
    from .stage1b import Explainer
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("what", choices=["list", "check"])
    a.add_argument("--at", default="3-2")
    a.add_argument("--times", type=int, default=6)
    a.add_argument("--plan", choices=["now", "start"], default="now")
    a.add_argument("--draw", default="19")
    a.add_argument("--data", default="/data")
    a = a.parse_args()
    games = [g for g in lock.games(a.data, "challengers") if g["stamp"]["period"] == PERIOD]
    if a.what == "list":
        return make_list(a.data, games)
    price = costs.load(a.data)
    old, spots = older(a.data, games)
    late = kept(old)
    past = Past(old + spots, price, a.at, late)
    spots = [g for g in spots if g["place"] and start_of(g, a.at)]
    model, table = Explainer(a.data).model, trait_table(old)
    fight, world = Quick(model, table), World(old, price, Eye(model, table))
    starts = [start_of(g, a.at) for g in spots]
    plans = [same_choices(g, price, late) if a.plan == "now" else past.plan(s) for g, s in zip(spots, starts)]
    sims = play(world, [s for s in starts for _ in range(a.times)], [p for p in plans for _ in range(a.times)], fight, a.draw)
    how = ("that player's levels, gold kept and last board (hindsight)" if a.plan == "now"
           else "a plan from similar games, by what was held at the start")
    print(f"NOT PROVEN. {len(spots)} real spots at {a.at}, older half of the games, each played {a.times} times with {how}.")
    print(ranking(a.at)[1])
    print("The gaps are those of the spots still in on both sides, each counted once.")
    print("round  still in     spots  " + "".join(f"{w + ' real / simulated (10%, half, 90%), gap':<58}" for w in SHOWN))
    labels = [k for k in world.labels if k > a.at]
    table = compare(spots, sims, price, labels)
    for k, x in table.items():
        print(f"{k}   {x['left'][0]:4.0%} /{x['left'][1]:4.0%}  {x['spots']:5}  " + "".join(
            f"{' '.join(f'{v:.0f}' for v in p) + ' / ' + ' '.join(f'{v:.0f}' for v in q) + f'  {d:+.1f}':<58}"
            for p, q, d in (x[w] for w in SHOWN)))
    far = misses(table)
    print("gold, level and health: " + ("close enough at every round" if not far else "too far off at " + ", ".join(
        f"{k} {w} {g:+} (allowed {b})" for k, w, g, b in far)))
    print("gold gap between everybody still in, not judged (many plays outlive their recorded game): "
          + ", ".join(f"{k} {x['all']['gold']:+.1f}" for k, x in table.items() if "5-1" <= k <= UNTIL))
    got = [statistics.mean(s.place for s in sims[i * a.times:(i + 1) * a.times]) for i in range(len(spots))]
    real = [g["place"] for g in spots]
    print(f"average place: real {statistics.mean(real):.2f}, simulated {statistics.mean(got):.2f}; "
          f"link between the two {np.corrcoef(real, got)[0, 1]:.2f}")
    print("\nThe same games in two groups. Only the overall result above is judged: the real last board decides the group, so "
          "neither group\ncan be used to claim a pass.")
    for name, n, r, q, t in parts(spots, sims, a.times, price, labels):
        print(f"{name}: {n} games, place real {r:.2f}, simulated {q:.2f}; average gap " + "; ".join(
            f"{k} " + ", ".join(f"{w} {t[k][w][2]:+.1f}" for w in ("gold", "lvl", "hp0", "board"))
            + f", third stars {t[k]['third'][2]:+.2f}"
            for k in ("4-2", "5-1", "5-5", "6-1") if k in t))


if __name__ == "__main__":
    main()
