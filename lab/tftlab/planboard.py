"""The bot buys, keeps and fields units by the trait steps they really make together, and rolls as often as the player it copies.
One switch, OFF by default; off is the old game to the last digit. A piece of the simulator, not a version of the bot.

    w = planboard.world(games, price, eye, settings, fight, plan=steps.table(...))      only with `plan` is it used
    planboard.play(w, starts, teacher, fight, seed)

At every shop it looks for the best board it could field from the units it owns and the units in this shop. A unit and its stars count
what they count today; a trait counts only at its real steps. What can't be paid is left out. A step one unit short counts by the chance
to see such a unit in the rolls still to come. Positions, augments and encounters are not in it. Simulator, not proven.
"""
import collections
import functools
import itertools
import math

import numpy as np

from . import repairs, season, shop
from .season import stars

ALL = 50_000        # with more boards than this it exchanges one or two units while that helps, instead of looking at every board


@functools.lru_cache(maxsize=48)
def boards(n, k):
    """Every choice of k out of n units, one row each."""
    at = np.array(list(itertools.combinations(range(n), k)), int).reshape(-1, k)
    out = np.zeros((len(at), n), np.float32)
    np.put_along_axis(out, at, 1, 1)
    return out


class Plan:
    """The points of each trait at each number of units. steps: {trait: units needed}, by_star: traits that count stars, not units."""
    MOST = 40

    def __init__(self, steps, eye, by_star=()):
        many = {t for ts in eye.table.values() for t in ts}
        lost = sorted(t for t in many if t not in steps and any(eye.step(t, n) for n in range(2, self.MOST + 1)))
        if lost:
            raise ValueError(f"the fight model has points for them, but no steps are known for {', '.join(lost)}")
        self.t = sorted(steps)
        self.at, self.table, self.by_star = {t: i for i, t in enumerate(self.t)}, eye.table, set(by_star)
        self.points = np.zeros((len(self.t), self.MOST + 1))
        for i, t in enumerate(self.t):
            sums = np.cumsum([eye.step(t, n) for n in range(self.MOST + 1)])                # what n units have today
            for n in range(self.MOST + 1):
                k = max((k for k in steps[t] if k <= n), default=0)
                self.points[i, n] = sums[k]                                                 # real steps, nothing in between
        self.line = np.arange(len(self.t))
        self.jump = np.maximum(0, np.diff(self.points, axis=1)).max(1) if self.t else np.zeros(0)

    def rows(self, units, star):
        out = np.zeros((len(units), len(self.t)), np.float32)
        for k, (u, s) in enumerate(zip(units, star)):
            for t in self.table.get(u, ()):
                if t in self.at:
                    out[k, self.at[t]] = s if t in self.by_star else 1
        return out

    def each(self, count):
        """count: units of each trait in the last axis -> the points of each trait"""
        return self.points[self.line, np.clip(np.rint(count).astype(int), 0, self.MOST)]


class World(repairs.World):
    def __init__(self, *args, plan=None, by_star=(), **more):
        """`plan`: {trait: units needed for each step} of the traits that several units have, needs `Bot`. Without it nothing changes."""
        super().__init__(*args, **more)
        if plan and self.keys:
            raise ValueError("the plan board is not built for units to unlock")
        self.plan = Plan(plan, self.eye, by_star) if plan else None


class Bot(repairs.Bot):
    def __init__(self, world, start, plan, seed):
        self.kept, self.shield, self.ahead, self.saved, self.bill, self.do, self.early = set(), set(), 0, 0, 0, None, False
        super().__init__(world, start, plan, seed)

    # ---------- the plan board ----------

    def places(self):
        return max(self.level, self.ahead)

    def sale(self, u):
        n, c = self.own[u], self.w.price[u]
        return c * n - (n >= 3 and c > 1)

    def safe(self, u):
        """Never sold to pay for the plan board."""
        return u in self.shield or self.own[u] > 3 and self.goes(u)

    def best(self, new=(), gone=None, least=0):
        """The best board of the units owned and, if they can be paid, the `new` ones of this shop. gone: with it, steps one unit
        short count by the rolls to come."""
        own, price, book = sorted(u for u, n in self.own.items() if n), self.w.price, self.w.plan
        new = sorted(set(new) - set(own))
        units, star = own + new, [stars(self.own[u]) for u in own] + [1] * len(new)
        n = len(units)
        if not n:
            return []
        pull = self.teach.set["pull"]
        worth = np.array([self.w.eye.unit(u, s, self.phase) + pull * self.likes.get(u, (0, 0))[0] for u, s in zip(units, star)])
        rows = book.rows(units, star)
        cost = np.array([0] * len(own) + [price[u] for u in new], float)
        back = np.array([0 if self.safe(u) else self.sale(u) for u in own] + [0] * len(new), float)
        purse = self.gold - least + back.sum()
        near = self.near(gone, least) if gone is not None else None

        def top(some):
            """-> (points, the board) of the best payable one"""
            pay = some @ cost
            ok = (pay == 0) | (pay + some @ back <= purse + 1e-6)
            some, pay = some[ok], pay[ok]
            if not len(some):
                return None
            score = some @ worth + book.each(some @ rows).sum(-1) - 1e-9 * pay              # as good and cheaper wins
            if near is None:
                k = int(score.argmax())
                return float(score[k]), some[k]
            got = None
            for k in np.argsort(-score, kind="stable"):
                if got and score[k] + near.most(self.places() - int(some[k].sum())) <= got[0]:
                    break
                x = float(score[k]) + near(some[k] @ rows, rows[some[k] > 0], self.places() - int(some[k].sum()), pay[k],
                                           purse - pay[k] - some[k] @ back, {u for u, y in zip(new, some[k][len(own):]) if y})
                if not got or x > got[0] + 1e-12:
                    got = x, some[k]
            return got

        for size in range(min(self.places(), n), 0, -1):                                    # as many units as it can field
            if math.comb(n, size) <= ALL:
                got = top(boards(n, size))
            else:
                on = np.zeros(n, np.float32)
                on[sorted(range(len(own)), key=lambda i: -worth[i])[:size]] = 1
                got = top(on[None])
                while True:
                    a, b = np.flatnonzero(got[1] > 0), np.flatnonzero(got[1] == 0)
                    some = []
                    for k in (1, 2):
                        out, in_ = (np.array(list(itertools.combinations(x, k)), int).reshape(-1, k) for x in (a, b))
                        x = np.repeat(got[1][None], len(out) * len(in_), 0)
                        np.put_along_axis(x, np.repeat(out, len(in_), 0), 0, 1)
                        np.put_along_axis(x, np.tile(in_, (len(out), 1)), 1, 1)
                        some.append(x)
                    more = top(np.concatenate(some))
                    if not more or more[0] <= got[0] + 1e-9:
                        break
                    got = more
            if got:
                return [u for u, x in zip(units, got[1]) if x]
        return []

    def near(self, gone, least):
        return Near(self, gone, least)

    def nearly(self, on, gone, least):
        """What the steps one unit short are worth beside the board `on` of units it owns."""
        rows = self.w.plan.rows(on, [stars(self.own[u]) for u in on])
        rest = sum(self.sale(u) for u, n in self.own.items() if n and u not in on and not self.safe(u))
        return self.near(gone, least)(rows.sum(0), rows, self.places() - len(on), 0, self.gold - least + rest)

    def to_come(self, gold):
        """The rolls it would still make this round with this much gold, buying nothing more."""
        now, n = (self.gold, self.rolls), 0
        self.gold = gold - self.saved
        while self.again(self.do):
            self.gold -= shop.ROLL
            self.rolls += 1
            n += 1
        self.gold, self.rolls = now
        return n

    def fielded(self):
        if not self.w.plan:
            return super().fielded()
        key = self.places(), self.phase, tuple(sorted(self.own.items()))
        if key != self.last_[0]:
            self.last_ = key, self.best()
        return list(self.last_[1])

    # ---------- buying and selling ----------

    def spare(self, on):
        """First what is no pair, then as always."""
        out = super().spare(on)
        if not self.w.plan:
            return out
        return sorted((u for u in out if u not in self.kept and u not in self.shield), key=lambda u: self.own[u] == 2)

    def one_shop(self, keep, gone):
        if not self.w.plan:
            return super().one_shop(keep, gone)
        out = self.slots(gone)
        if not self.early:
            self.ahead = self.saved = 0                                                     # experience is bought, the level is the real one
        least = max(0, keep - self.teach.set["slack"])
        before, gold, last = dict(self.own), self.gold, self.last_
        self.fill(list(out), least, gone)
        if self.ahead > self.level and self.gold < self.bill:                               # the level would not come: plan without it
            self.own, self.gold, self.last_, self.ahead = collections.Counter(before), gold, last, self.level
            self.fill(list(out), least, gone)
        self.early = False
        if {u: n for u, n in self.own.items() if n} != {u: n for u, n in before.items() if n}:
            self.look()

    def fill(self, out, least, gone):
        """Copies that complete a star, then the plan board, then other copies as today."""
        price, self.kept, self.shield = self.w.price, set(), set()

        def buy(u):
            self.own[u] += 1
            self.gold -= price[u]
            out.remove(u)
            if self.own[u] % 3 == 0:
                self.shield.add(u)

        def copies(which):
            for u in sorted(out, key=self.first):
                low = 0 if self.own[u] > 3 and self.goes(u) else least
                if self.own[u] and which(u) and self.gold - price[u] >= low and self.wanted(u, self.fielded()):
                    buy(u)

        copies(lambda u: self.own[u] % 3 == 2 or self.own[u] > 3 and self.goes(u))
        on = self.best(out, gone, least)
        self.kept = set(on)
        new = sorted((u for u in on if not self.own[u]), key=self.first)
        for u in self.spare(on) if new else ():
            if self.gold - sum(price[x] for x in new) >= least:
                break
            self.sell(u)
        for u in new:
            buy(u)
        copies(lambda u: True)

    # ---------- a round ----------

    def buys(self, do):
        out = super().buys(do)
        if self.w.plan:
            self.do, self.rolls, self.saved, self.ahead, self.early = do, 0, shop.XP_BUY * out, self.level, True
            if self.level < 10:
                self.ahead = min(10, season.experience(self.level, self.xp, shop.XP_BUY * out)[0])
                self.bill = shop.XP_BUY * next(n for n in range(out + 1) if self.ahead <= season.experience(
                    self.level, self.xp, shop.XP_BUY * n)[0])                               # what that level costs
        return out

    def again(self, do):
        """Never more rolls than the copied player, and those really made: units and rolls together use the gold it may go below the
        copied one. Two exceptions stay: a unit close to three stars above 50 gold, and nearly out in stage 4."""
        if not self.w.plan:
            return super().again(do)
        keep = max(0, do["keep"]) if self.teach.set.get("debt") is False else do["keep"]
        left = self.gold - shop.ROLL
        if self.climb() and left >= max(50, keep):
            return True
        if self.rolls < do["rolls"]:
            return left >= max(0, keep - self.teach.set["slack"])
        return bool(self.teach.set.get("empty") and self.teach.low(self.coming, self.hp)) and left >= keep

    def finish(self, keep):
        if self.w.plan:
            self.kept, self.shield, self.ahead, self.saved = set(), set(), 0, 0
        super().finish(keep)


class Near:
    """Steps one unit short, by the chance to see a payable unit that makes them in the rolls to come."""

    def __init__(self, bot, gone, least):
        self.bot, self.gold, self.least, w = bot, bot.gold, least, bot.w
        self.book, self.kept, odds = w.plan, {}, shop.ODDS[min(bot.places(), 10)]
        units, p = [], []
        for c in range(1, 6):
            pool = w.regular[c] + bot.unlocked[c]
            left = [max(0, shop.COPIES[c - 1] - gone[u] - bot.own[u]) for u in pool]
            for u, n in zip(pool, left):
                if n and odds[c - 1] and not bot.own[u]:
                    units.append(u)
                    p.append(odds[c - 1] * n / sum(left))
        self.units, self.p, self.price = units, np.array(p), np.array([w.price[u] for u in units], float)
        self.rows = self.book.rows(units, [1] * len(units))
        self.high = (float((self.rows * self.book.jump).sum(1).max()) * self.seen(self.p.sum(), self.rolls(self.gold))
                     if units else 0.)

    def rolls(self, gold):
        if gold not in self.kept:
            self.kept[gold] = self.bot.to_come(gold)
        return self.kept[gold]

    @staticmethod
    def seen(p, rolls):
        return 1 - (1 - min(1., float(p))) ** (shop.SLOTS * rolls)

    def most(self, free):
        """No board gets more than this."""
        return self.high * max(1, free)

    def __call__(self, count, on, free, pay, purse, new=()):
        """count: units of each trait on the board, on: its rows, pay: what its `new` units cost, purse: gold left for one unit more."""
        rolls = self.rolls(max(self.least, self.gold - pay) if pay else self.gold)
        if not self.high or not rolls:
            return 0.
        now = self.book.each(count)
        gain = self.book.each(count + self.rows) - now
        ok = np.flatnonzero((gain.max(1) > 1e-9) & (self.price <= purse + 1e-6) & np.array([u not in new for u in self.units]))
        if not len(ok):
            return 0.
        gain, p, whole = gain[ok], self.p[ok], gain[ok].sum(1)
        if free <= 0:                                                       # somebody has to leave: whose steps cost the least
            after = self.book.each((count - on)[:, None] + self.rows[ok][None]).sum(-1).max(0) - now.sum()
            whole = np.minimum(whole, after)
        cases = []
        for t in np.flatnonzero((gain > 1e-9).any(0)):
            mine = gain[:, t] > 1e-9
            for g in {float(x) for x in whole[mine] if x > 1e-9}:
                who = mine & (whole >= g - 1e-9)
                cases.append((g * self.seen(p[who].sum(), rolls), int(t), frozenset(np.flatnonzero((gain[who] > 1e-9).all(0)))))
        out, used = 0., set()
        for _ in range(max(1, free)):
            left = [c for c in cases if not c[2] & used]
            if not left:
                break
            x = max(left, key=lambda c: (c[0], -c[1]))
            out += x[0]
            used |= x[2]
        return out


def world(games, price, eye, settings, fight, **switches):
    """`copybot.world` with repairs and the plan board switched on."""
    if settings.get("hurt") and not fight:
        raise ValueError("this version needs the quick fight to know what a defeat costs")
    return World(games, price, eye, settings.get("ends", False), fight if settings.get("hurt") else None, **switches)


def play(world, starts, teacher, fight, seed):
    """`copybot.play` with this bot."""
    if world.ends != bool(teacher.set.get("ends")) or bool(world.hurt) != bool(teacher.set.get("hurt")):
        raise ValueError("this version plays in another world: make it with planboard.world")
    return season.play(world, starts, [{"teacher": teacher}] * len(starts), fight, seed, Bot)
