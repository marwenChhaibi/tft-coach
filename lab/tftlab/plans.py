"""Three simple plans that follow a table instead of copying anybody's money choices: levels on time, reroll, saves for 8.

They look for mistakes in the simulator: a plan this simple should not beat bots that copy strong players by much. If one does,
the simulator pays for something the game does not. They are not advice, and nothing here has been compared with real games.

A plan decides experience and rolls, and which units go to three stars. All the rest is the copy bot's: which units it likes, what
it buys and sells, the board. SIMULATOR, NOT PROVEN: augments are only extra gold, positions are the usual cells, encounters are
missing.
"""
from __future__ import annotations

import math

from . import copybot, season, shop

LEFT = 10                                       # a level is bought when this much gold is left after it
LEVELS = {"2-1": 4, "2-5": 5, "3-2": 6, "3-7": 7, "4-2": 8, "5-1": 9}
NEVER = math.inf


def due(label):
    """The level a player on time has in this round."""
    return max((x for r, x in LEVELS.items() if r <= label), default=0)


def at_eight(label, level, hp):
    """Gold to roll down to once level 8 is reached or should have been."""
    if hp < 40:
        return 4
    if label[0] >= "6" or level >= 9:
        return LEFT
    if label == "4-2":
        return 10 if hp < 60 else 20
    return NEVER if label[0] == "5" and level == 8 else 50      # stage 5: it saves for level 9


class Plan(copybot.CopyBot):
    """`goal` and `floor` are the plan: the level to buy up to, and the gold to roll down to (NEVER: no rolls)."""

    def goal(self, label):
        raise NotImplementedError

    def floor(self, label):
        raise NotImplementedError

    def goes(self, unit):
        return False                                            # no cheap unit is taken to three stars

    def give_up(self):
        pass

    def climb(self):
        return 0

    def money(self, do):
        """The copied round with its experience, rolls and gold left replaced by the plan's."""
        up = min(10, self.goal(self.coming)) - self.level
        need = shop.level_price(self.level, self.xp, self.level + up)[0] // shop.XP_BUY if up > 0 else 0
        buys = need if self.gold - shop.XP_BUY * need >= LEFT else 0
        keep = max(0, do["keep"])                               # only for buying units: they are bought as the copied player did
        return {**do, "buys": buys, "up": up if buys else 0, "rolls": 0, "keep": max(keep, LEFT) if buys else keep}

    def buys(self, do):
        do.update(self.money(do))
        return do["buys"]

    def again(self, do):
        floor = self.floor(self.coming)
        if self.gold - shop.ROLL < floor:
            return False
        do["keep"] = min(do["keep"], floor)                     # what it rolls for it may also buy
        return True

    def overflow(self, keep):
        """Gold above 50 earns nothing: into experience, as the copy bot does, but never past the plan's next level."""
        while self.level < self.top() and self.gold - shop.XP_BUY >= 50:
            self.gold -= shop.XP_BUY
            self.level, self.xp = season.experience(self.level, self.xp, shop.XP_BUY)

    def top(self):
        return 10


class OnTime(Plan):
    """Levels on time: 4 at 2-1, 5 at 2-5, 6 at 3-2, 7 at 3-7, 8 at 4-2, 9 from 5-1, each when 10 gold is left after it, else at the
    next round where it is. No rolls before 4-2."""

    def goal(self, label):
        return due(label)

    def floor(self, label):
        return at_eight(label, self.level, self.hp) if label >= "4-2" else NEVER


class ForEight(Plan):
    """Saves for 8: buys no level and no roll before 4-2, only gold above 50 goes into experience. Then as `OnTime`."""

    def goal(self, label):
        return due(label) if label >= "4-2" else 0

    floor = OnTime.floor


class Reroll(Plan):
    """Picks at 3-2 the unit costing up to 3 it holds most copies of, stays at the level where its cost shows up most, and rolls for
    three stars. After them, or from stage 6 on, it goes on as `OnTime`."""

    main = None

    def stays(self):
        return self.w.price[self.main] + 4                      # level 5 for a unit that costs 1, 6 for 2, 7 for 3

    def goes(self, unit):
        return unit == self.main and 3 <= self.own[unit] < 9

    def rolling(self, label):
        return self.main is not None and self.own[self.main] < 9 and label < "6"

    def pick(self, label):
        if self.main is None and label >= "3-2":
            cheap = [u for u, n in self.own.items() if n and self.w.price.get(u, 9) <= 3]
            self.main = max(cheap, key=lambda u: (self.own[u], self.w.price[u], u), default=None)

    def shop_phase(self, label):
        self.pick(label)
        super().shop_phase(label)

    def wanted(self, unit, on):
        return unit == self.main and self.own[unit] < 9 or super().wanted(unit, on)

    def first(self, u):
        return (u != self.main, *super().first(u))

    def spare(self, on):
        return [u for u in super().spare(on) if u != self.main]

    def goal(self, label):
        return min(due(label), self.stays()) if self.rolling(label) else due(label)

    def floor(self, label):
        if not self.rolling(label):
            return OnTime.floor(self, label)
        if self.hp < 40 and label >= "4":
            return 4
        return {"3-2": 30, "4-1": 35}.get(label, 50)

    def top(self):
        return self.stays() if self.rolling(self.coming) else 10


KINDS = {"copy": copybot.CopyBot, "on time": OnTime, "reroll": Reroll, "saves for 8": ForEight}


def lobbies(world, tables, teacher, kinds, fight, seed):
    """Whole lobbies on one pool; `kinds`: which of KINDS sits in each of the eight seats."""
    return season.lobbies(world, tables, [[{"teacher": teacher, "kind": k} for k in kinds]] * len(tables), fight, seed,
                          lambda w, start, plan, s: KINDS[plan["kind"]](w, start, plan, s))
