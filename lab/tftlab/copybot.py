"""The copy bot: at every round it does what players in the most similar recorded spots did.

A simulated player for `season.play` that follows no plan made at the start. At each round it looks at where it stands now:
- money: among the recorded spots of the same round that are closest in level, experience, gold, units held, health and streak,
  one is drawn, and its whole round is copied together: experience bought, rolls, gold left and spare units kept;
- units: the boards most like what it holds, and what those players had on the board a few rounds later, say what it wants.

Every version is frozen in VERSIONS with its settings, so an old one can always be played again. Settings are chosen on teaching
players only. PARTIAL GAME, NOT PROVEN: no augments chosen (their gold and units arrive as extra gold drawn from recorded games),
no encounters, no positions. It only ever plays inside this simulator.
"""
from __future__ import annotations

import collections
import math
import types

import numpy as np

from . import season, shop, stage1, strength

# Money
#   near   how many similar spots the money choice is drawn from
#   scale  what counts as one step apart in level, gold, gold held in units, health and streak
#   stay   how many copies count as one step apart in the most copies held of one unit that costs up to 3. Who goes for three stars
#          of a cheap unit stays a level lower and rolls; without it the money choice does not know what the units are for
#   more   roll up to this many times the copied number of rolls, as long as the copied gold is left
#   late   from stage 4 it may roll at least this often on gold above the copied gold
#   save   sell units off the board worth up to this much to end on the copied interest step
#   cap    gold this far above both 50 and the copied gold goes into experience
#   over   leave a level alone when it takes more than this many buys beyond what the copied player needed
# Units
#   like, ahead  how many similar boards are asked, and how many rounds later they are read
#   buy    part of them that fielded a unit from which it is always bought; new: the same for a unit that helps the board now
#   third  part of them with three stars from which a fourth copy is bought
#   pull   points a unit that all of them fielded gets on top of its strength when the board is chosen
#   slack  gold by which buying units may go under the copied gold
#   hold   gold kept in units off the board, as a multiple of what the copied player kept
#   known  nothing is bought that none of the similar boards had; pairs: units already held are bought first
# lobby: the seven rivals finished in seven different places
# sure: the quick fight model's win chances are pulled towards one half by this much (1: as it says them). Measured, not tuned:
#       the slope of real results against what it said, on the teaching players' fights. Opponents recorded one unit short were
#       counted for version 2 (.68, .148). Version 3 has both from whole boards alone. The two belong together
# edge: added to the log-odds of every fight. Rivals are recorded players' own boards, and those are stronger than the opponents
#       the players really met. Measured, not tuned: real wins against what is said for the same real boards. It is right only for
#       one simulated player against recorded rivals: where simulated players meet each other it must be 0
# ends: rivals also play the round they went out in (`world` below)
# hurt: a defeat costs what recorded players lost in defeats that looked as likely, and rivals carry health and go out when their own
#       fights have used it up. Off: a random recorded loss, and rivals go out when their players did
# climb: going for three stars of a unit that costs up to 3 is a plan of its own (`Climbs` below). Nothing in it is set by hand
# danger: in stage 4 with this much health or less, a round is copied only from players who had no more than that either
# empty: in those rounds no limit on the rolls but the copied gold
# debt: False: never roll with gold it does not have. Version 1 could go a few gold below 0 (37 of 458 trial games)
# apart: a game that ended within the hour of the one played teaches nothing in it and sends no rival: it may be the same lobby
VERSIONS = {
    1: {"change": "first copy bot",
        "near": 12, "scale": (.2, 8, 10, 15, 2.5), "more": 2, "late": 4, "save": 10, "cap": 0, "over": 3,
        "like": 12, "ahead": 3, "buy": .25, "new": .01, "third": .3, "pull": 0, "slack": 10, "hold": 2, "known": True, "pairs": False,
        "lobby": True},
}
VERSIONS[2] = {**VERSIONS[1], "change": "fight chances corrected, looks 5 rounds ahead, no debt, no game of the same hour, rivals play their last round",
               "ahead": 5, "sure": .68, "edge": .148, "debt": False, "apart": True, "ends": True}
VERSIONS[3] = {**VERSIONS[2], "change": "fights decide the health lost, rivals carry health, knows how far its best cheap unit is from three stars, fight corrections from whole boards",
               "hurt": True, "stay": 2, "sure": .91, "edge": .297}
VERSIONS[4] = {**VERSIONS[3], "change": "goes for three stars of a cheap unit, buys every copy and gives up as often as recorded players did; "
                                      "copies only players who did the same, and without such a unit only players without one",
               "climb": True}
VERSIONS[5] = {**VERSIONS[4], "change": "at 20 health or less in stage 4 it copies only players who had no more than that, and rolls until the copied "
                                      "gold is left",
               "danger": 20, "empty": True}

# The four decisions a later bot can take over. A switch ("swap" in the plan) hands one of them back to the copy bot, so that
# what each one is worth can be measured: the methods named here are then the copy bot's own, whatever the later bot does.
PARTS = {
    "levels": ("buys", "overflow"),
    "rolling": ("again",),
    "buying": ("wanted", "first", "clear", "spare", "reach"),
    "board": ("adds", "fielded", "board"),
}


def most_copies(own, price):
    """The most copies held of one unit that costs up to 3."""
    return max((n for u, n in own.items() if price.get(u, 9) <= 3), default=0)


def climbing(own, price, least=5):
    """What the unit costs that is nearest to three stars, from `least` copies on. 0: none."""
    return max(((n, price[u]) for u, n in own.items() if price.get(u, 9) <= 3 and least <= n < 9), default=(0, 0))[1]


class Climbs:
    """How recorded players went for three stars of a unit that costs up to 3, by stage, cost and copies held.
    `take`: the part they bought of the copies the shops should have shown them. Not the part that ended with nine: who tried and
    failed also went for it. From four copies on, only of those who kept what they had.
    `quits`: how often they had fewer copies one round later: they gave up."""
    FEW = 20

    def __init__(self, games, price):
        n = collections.defaultdict(lambda: [0, 0, 0, 0])
        for g in games:
            rs = [r for r in g["rounds"] if season.real_round(r["r"]) and season.known(r)]
            held = [season.copies(r["me"] + r["bench"], price) for r in rs]
            for had, has, r in zip(held, held[1:], rs[1:]):
                for u, k in had.items():
                    c = price.get(u, 9)
                    if c <= 3 <= k < 9:
                        shown = min(9 - k, shop.SLOTS * (r["rolls"] + 1) * shop.slot(int(r["lvl"]), c, k))
                        less = has[u] < k
                        kept = k == 3 or not less
                        for key in ((r["r"][0], c, min(k, 6)), (c, min(k, 6))):
                            for i, x in enumerate((1, max(0, has[u] - k), shown * kept, less)):
                                n[key][i] += x
        self.part = {k: (rows, got / shown if shown else 0, less / rows) for k, (rows, got, shown, less) in n.items()}

    def at(self, label, cost, copies):
        """A stage with too few such spots takes all stages together."""
        key = cost, min(copies, 6)
        here = self.part.get((label[0], *key), (0, 0, 0))
        return here if here[0] >= self.FEW else self.part.get(key, (0, 0, 0))

    def take(self, label, cost, copies):
        return self.at(label, cost, copies)[1]

    def quits(self, label, cost, copies):
        return self.at(label, cost, copies)[2]


def step(level, xp):
    """Level plus the part of the experience to the next one."""
    need = shop.level_price(level, 0, level + 1)[0] if level < 10 else 0
    return level + min(.99, xp / need if need else 0)


class Teacher:
    """What the recorded games teach. `skip`: games whose money choices are not copied (levels cost less in them)."""

    def __init__(self, games, price, settings, skip=()):
        self.price, self.set = price, settings
        self.scale = np.array((*settings["scale"], *([settings["stay"]] if settings.get("stay") else [])))
        self.place = {g["id"]: g["place"] for g in games if g["place"]}
        self.ended = {g["id"]: g["ended"] for g in games}
        self.climbs = Climbs(games, price) if settings.get("climb") else None
        spots, boards = collections.defaultdict(list), collections.defaultdict(list)
        for g in games:
            rs = [r for r in g["rounds"] if season.real_round(r["r"]) and season.known(r)]
            held = [season.copies(r["me"] + r["bench"], price) for r in rs]
            on = [{season.form(u[0]): u[1] for u in r["me"] if u[0] in price} for r in rs]
            for n, r in enumerate(rs):
                later = on[min(n + settings["ahead"], len(rs) - 1)]
                boards[r["r"]].append((g["id"], held[n], later))
            if g["id"] in skip:
                continue
            before, streak = None, 0
            for r in g["rounds"]:
                if before and season.known(before) and season.known(r) and season.real_round(before["r"]) and season.real_round(r["r"]):
                    spots[r["r"]].append((g["id"], *self.spot(before, r, streak)))
                if r["kind"] == "PVP" and r["won"] is not None:
                    streak = season.next_streak(streak, r["won"])
                before = r
        self.spots = {k: ([x[0] for x in v], np.array([x[1] for x in v]) / self.scale, [x[2] for x in v]) for k, v in spots.items()}
        self.units = sorted({u for v in boards.values() for _, h, on in v for u in (*h, *on)})
        self.at = {u: n for n, u in enumerate(self.units)}
        self.boards = {k: ([x[0] for x in v], np.array([self.shape(x[1]) for x in v]), [x[2] for x in v]) for k, v in boards.items()}

    def spot(self, before, r, streak):
        """-> where the player stood when the shop opened, and what they did with it"""
        have = season.value(before["me"] + before["bench"], self.price)
        level, xp = season.experience(before["lvl"], before["xp"], shop.FREE_XP)
        more = season.total_xp(r["lvl"], r["xp"]) - season.total_xp(level, xp)
        buys = max(0, round(more / shop.XP_BUY))
        left = r["gold"] - season.win_gold(r)
        gold = left + shop.ROLL * r["rolls"] + shop.XP_BUY * buys + season.value(r["me"] + r["bench"], self.price) - have
        on = {season.form(u[0]) for u in r["me"]}
        spare = season.value([u for u in r["bench"] if season.form(u[0]) not in on], self.price)
        now = (step(level, xp), gold, have, r["hp0"], streak)
        if self.set.get("stay"):
            now += (most_copies(season.copies(before["me"] + before["bench"], self.price), self.price),)
        did = {"buys": buys, "up": max(0, r["lvl"] - level) if buys else 0, "rolls": r["rolls"], "keep": left, "spare": spare}
        if self.climbs:
            did["climb"] = climbing(season.copies(before["me"] + before["bench"], self.price), self.price)
        if self.set.get("danger"):
            did["low"] = self.low(r["r"], r["hp0"])
        return now, did

    def low(self, label, health):
        """In stage 4 and nearly out: such players spend what they saved and empty the bench."""
        return label[0] == "4" and health <= self.set["danger"]

    def closed(self, start):
        """The games that may teach nothing in this one: itself and, with `apart`, whatever may be its lobby seen by another."""
        out = {start.get("id")}
        if self.set.get("apart"):
            out |= {i for i, e in self.ended.items() if abs(e - start["ended"]) <= stage1.GAP}
        return out

    def shape(self, held):
        v = np.zeros(len(self.units))
        for u, n in held.items():
            if u in self.at:
                v[self.at[u]] = (n * self.price.get(u, 0)) ** .5
        return v / (np.linalg.norm(v) or 1)

    def round(self, table, label):
        """The round itself, or the last one before it that enough players reached."""
        good = [k for k in table if k <= label and len(table[k][0]) >= season.ENOUGH]
        return table[max(good, default=min(table))]

    def money(self, label, now, closed, rnd, climb=0):
        """One of the most similar spots, drawn at random. Never one of the `closed` games. `climb`: what the unit costs that goes
        for three stars; then only from players with such a unit, if there are enough of them: of that cost, or else of any.
        0: no unit does, and then only from players without one, who had no reason to stay on a low level."""
        ids, x, did = self.round(self.spots, label)
        far = ((x - np.array(now) / self.scale) ** 2).sum(1)
        order = [i for i in np.argsort(far, kind="stable") if ids[i] not in closed]
        if self.set.get("danger") and self.low(label, now[3]):
            some = [i for i in order if did[i]["low"]]
            order = some if len(some) >= self.set["near"] else order
        if self.climbs:
            for some in ([i for i in order if did[i]["climb"] == climb], [i for i in order if did[i]["climb"]] if climb else []):
                if len(some) >= self.set["near"]:
                    order = some
                    break
        return dict(did[rnd.choice(order[:self.set["near"]])])                # a copy: the one who asked may change it, the taught game stays

    def wants(self, label, held, closed):
        """-> {unit: (part of the similar games with it on the board later, part with three stars)}"""
        ids, x, later = self.round(self.boards, label)
        order = [i for i in np.argsort(-(x @ self.shape(held)), kind="stable") if ids[i] not in closed][:self.set["like"]]
        out = collections.defaultdict(lambda: [0, 0])
        for i in order:
            for u, stars in later[i].items():
                out[u][0] += 1 / len(order)
                out[u][1] += (stars >= 3) / len(order)
        return dict(out)


class CopyBot(season.Season):
    def __init__(self, world, start, plan, seed):
        super().__init__(world, start, {"want": {}, "level": {}, "rolls": {}}, seed)
        self.teach, self.likes, self.most = plan["teacher"], {}, 0
        self.closed, self.drawn, self.left = self.teach.closed(start), {}, set()
        for part in plan.get("swap", ()):
            for name in PARTS[part]:
                setattr(self, name, types.MethodType(getattr(CopyBot, name), self))
        if self.teach.set.get("apart"):
            self.others = [d for d in self.others if d.id not in self.closed]
            if self.luck.id in self.closed:
                self.luck = self.rnd.choice(self.others)
        if self.teach.set["lobby"]:
            self.rivals = self.lobby()

    def lobby(self):
        """Seven rivals who finished in seven different places. Recorded players do better than the lobbies they play in, so
        seven of them drawn freely are too strong. The place left out is drawn too: nothing is known of this game's own."""
        by = collections.defaultdict(list)
        for d in self.others:
            by[self.teach.place.get(d.id)].append(d)
        mine = self.rnd.choice(sorted(self.teach.place.values()))
        return [self.rnd.choice(by[p] or self.others) for p in range(1, 9) if p != mine]

    # ---------- which units ----------

    def adds(self, unit, star, has):
        return self.w.eye.adds(unit, star, self.phase, has) + self.teach.set["pull"] * self.likes.get(unit, (0, 0))[0]

    def look(self):
        """What similar boards became. Asked again whenever what is held has changed."""
        self.likes, self.last_ = self.teach.wants(self.coming, self.own, self.closed), (None, [])
        # Units that must be unlocked first are in the shop once enough similar players had them.
        for u, (like, _) in self.likes.items():
            c = self.w.price.get(u)
            if c and like >= self.teach.set["buy"] and u not in self.w.regular[c] and u not in self.unlocked[c]:
                self.unlocked[c].append(u)

    def goes(self, unit):
        """Is it taking this unit to three stars? Two draws for a unit in a game: one for its fourth copy, one for going on."""
        n, c = self.own[unit], self.w.price.get(unit, 9)
        if not self.teach.climbs or c > 3 or not 3 <= n < 9:
            return False
        if unit in self.left:
            return False
        if unit not in self.drawn:
            self.drawn[unit] = self.rnd.random(), self.rnd.random()
        return self.drawn[unit][n > 3] < self.teach.climbs.take(self.coming, c, n)

    def climb(self):
        """What the unit costs that goes for three stars and is nearest to it. 0: none does."""
        return climbing({u: n for u, n in self.own.items() if n > 3 and self.goes(u)}, self.w.price, 4) if self.teach.climbs else 0

    def give_up(self):
        """Once a round, as often as recorded players did: it stops going for a unit for good and sells the copies above three."""
        for u in sorted(self.own):
            if self.own[u] > 3 and self.goes(u) and self.rnd.random() < self.teach.climbs.quits(self.coming, self.w.price[u], self.own[u]):
                self.left.add(u)
                self.gold += self.w.price[u] * (self.own[u] - 3)
                self.own[u] = 3

    def spare(self, on):
        c = self.w.price
        return sorted((u for u, n in self.own.items() if n and u not in on and not (n > 3 and self.goes(u))),
                      key=lambda u: (self.likes.get(u, (0, 0))[0] + .2 * (self.own[u] == 2), c[u] * self.own[u], u))

    def wanted(self, unit, on):
        like, third = self.likes.get(unit, (0, 0))
        n = self.own[unit]
        if n >= 3 and self.teach.climbs and self.w.price[unit] <= 3:
            return self.goes(unit)
        if n >= 3:
            return n < 9 and third >= self.teach.set["third"]
        if len(on) < self.level or unit in on or n and like > 0 or like >= self.teach.set["buy"] or like >= self.teach.set["new"] and self.useful(unit, on):
            return True
        # Anything else only while the bench holds less than those players had on theirs.
        return self.off_board(on) + self.w.price[unit] <= self.most and (n > 0 or like > 0 or not self.teach.set["known"])

    def first(self, u):
        """The order in which a shop is bought from: what makes a star first, then what similar players had most."""
        return (-(self.own[u] > 3 and self.goes(u)), -(self.own[u] % 3 == 2), -(self.teach.set["pairs"] and self.own[u] > 0), -self.likes.get(u, (0, 0))[0], -self.w.price[u], u)

    def off_board(self, on):
        return sum(self.w.price[u] * n for u, n in self.own.items() if u not in on)

    def one_shop(self, keep, gone):
        """`keep`: gold that must be left after buying."""
        out, price = [], self.w.price
        for _ in range(shop.SLOTS):
            c = self.rnd.choices(range(1, 6), shop.ODDS[min(self.level, 10)])[0]
            pool = self.w.regular[c] + self.unlocked[c]
            left = [max(0, shop.COPIES[c - 1] - gone[u] - self.own[u] - out.count(u)) for u in pool]
            if sum(left):
                out.append(self.rnd.choices(pool, left)[0])
        bought = False
        for u in sorted(out, key=self.first):
            least = 0 if self.own[u] > 3 and self.goes(u) else max(0, keep - self.teach.set["slack"])    # its copies are never saved on
            if self.gold - price[u] >= least and self.wanted(u, self.fielded()):
                self.own[u] += 1
                self.gold -= price[u]
                bought = True
        if bought:
            self.look()

    def clear(self, most):
        """Sell what is not on the board, least wanted first, down to `most` gold of it."""
        c, off = self.w.price, self.spare(self.fielded())
        held = sum(c[u] * self.own[u] for u in off)
        for u in off:
            if held - c[u] * self.own[u] / 2 < most:                    # as near to it as whole units allow
                continue
            held -= c[u] * self.own[u]
            self.sell(u)

    def sell(self, u):
        n, c = self.own.pop(u), self.w.price[u]
        self.gold += c * n - (n >= 3 and c > 1)

    # ---------- a round ----------

    def buys(self, do):
        """How often to buy experience. Who reached a level by buying is copied in that: buy up to the level, or not at all when
        it takes over `over` buys more than it took them. Who bought without reaching one is copied in the number of buys."""
        if self.level >= 10 or not do["up"]:
            return do["buys"] if self.level < 10 else 0
        need = shop.level_price(self.level, self.xp, min(10, self.level + do["up"]))[0] // shop.XP_BUY
        return need if need <= do["buys"] + self.teach.set["over"] and shop.XP_BUY * need <= self.gold else 0

    def again(self, do):
        """Roll once more? Up to `more` times the copied rolls while the copied gold is left."""
        most = max(do["rolls"] * self.teach.set["more"], self.teach.set["late"] if self.coming >= "4" else 0)
        keep = max(0, do["keep"]) if self.teach.set.get("debt") is False else do["keep"]
        if self.climb() and self.gold - shop.ROLL >= max(50, keep):
            return True
        if self.teach.set.get("empty") and self.teach.low(self.coming, self.hp):
            most = math.inf
        return self.rolls < most and self.gold - shop.ROLL >= keep

    def shop_phase(self, label):
        self.phase, self.coming = strength.phase(label), label
        if label not in self.luck.board:
            self.luck = self.rnd.choice([d for d in self.others if label in d.board] or [self.luck])
        self.gold = max(0, season.paid(self.gold, self.streak, label) + round(self.luck.extra.get(label, 0)))
        self.level, self.xp = season.experience(self.level, self.xp, shop.FREE_XP)
        if self.teach.climbs:
            self.give_up()
        held = sum(self.w.price[u] * n for u, n in self.own.items())
        now = (step(self.level, self.xp), self.gold, held, self.hp, self.streak)
        if self.teach.set.get("stay"):
            now += (most_copies(self.own, self.w.price),)
        do = self.teach.money(label, now, self.closed, self.rnd, *([self.climb()] if self.teach.climbs else []))
        gone = self.gone(label)
        self.look()
        self.most = do["spare"] * self.teach.set["hold"]
        buys = self.buys(do)
        self.one_shop(do["keep"] + shop.XP_BUY * buys + shop.ROLL * do["rolls"], gone)
        self.clear(self.most)
        for _ in range(buys):
            if self.gold >= shop.XP_BUY and self.level < 10:
                self.gold -= shop.XP_BUY
                self.level, self.xp = season.experience(self.level, self.xp, shop.XP_BUY)
        self.rolls = 0
        while self.again(do):
            self.gold -= shop.ROLL
            self.rolls += 1
            self.one_shop(do["keep"] + shop.ROLL * max(0, do["rolls"] - self.rolls), gone)
            self.clear(self.most)
        self.finish(do["keep"])
        self.items(label)
        self.label, self.board_ = label, self.board()

    def finish(self, keep):
        """`keep`: gold the copied player ended on."""
        self.reach(keep)
        self.overflow(keep)

    def reach(self, keep):
        """Reach the copied interest step by selling units off the board, if few are enough."""
        goal = min(50, keep // 10 * 10)
        if 0 < goal - self.gold <= self.teach.set["save"]:
            for u in self.spare(self.fielded()):
                if self.gold >= goal:
                    break
                self.sell(u)

    def overflow(self, keep):
        """Gold above 50 earns nothing more: it goes into experience, or into rolls (`again`) while a unit goes for three stars."""
        if self.climb():
            return
        while self.level < 10 and self.gold - shop.XP_BUY >= max(50, keep) + self.teach.set["cap"]:
            self.gold -= shop.XP_BUY
            self.level, self.xp = season.experience(self.level, self.xp, shop.XP_BUY)

    def after(self, chance, lost):
        """Without a count of what the winner had left (`lost`), the chance is the quick model's, which is too sure of itself."""
        sure, edge = self.teach.set.get("sure", 1), self.teach.set.get("edge", 0)
        if lost is None and (sure != 1 or edge) and 0 < chance < 1:
            chance = 1 / (1 + math.exp(-sure * math.log(chance / (1 - chance)) - edge))
        return super().after(chance, lost)

    def fair(self, chance):
        """Between two recorded boards: pulled like any other fight, and no edge for either."""
        sure = self.teach.set.get("sure", 1)
        return 1 / (1 + (1 / chance - 1) ** sure) if 0 < chance < 1 else chance

    def off(self):
        """Gold in units with no copy on the board."""
        return self.off_board({u[0] for u in self.board_})

    def note(self):
        super().note()
        p, sold = self.w.price, [u for u in self.board_ if u[0] in self.w.price]
        self.log[-1].update(off=self.off(), held=sum(p[u] * n for u, n in self.own.items()), two=sum(u[1] >= 2 for u in sold),
                            on=len(self.board_), cost=sum(p[u[0]] for u in sold) / max(1, len(sold)))


def world(games, price, eye, settings, fight=None):
    """The simulated world this version plays in. `fight`: the quick fight, for a version whose rivals carry health (`hurt`)."""
    if settings.get("hurt") and not fight:
        raise ValueError("this version needs the quick fight to know what a defeat costs")
    return season.World(games, price, eye, settings.get("ends", False), fight if settings.get("hurt") else None)


def play(world, starts, teacher, fight, seed):
    if world.ends != bool(teacher.set.get("ends")) or bool(world.hurt) != bool(teacher.set.get("hurt")):
        raise ValueError("this version plays in another world: make it with copybot.world")
    return season.play(world, starts, [{"teacher": teacher}] * len(starts), fight, seed, CopyBot)


def lobbies(world, tables, teachers, fight, seed):
    """Whole lobbies of eight live seats on one pool. `teachers`: one for every seat, or one for all of them."""
    if isinstance(teachers, Teacher):
        teachers = [[teachers] * 8] * len(tables)
    if any(bool(t.set.get("hurt")) != bool(world.hurt) for ts in teachers for t in ts):
        raise ValueError("this version plays in another world: make it with copybot.world")
    return season.lobbies(world, tables, [[{"teacher": t} for t in ts] for ts in teachers], fight, seed, CopyBot)
