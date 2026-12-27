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

import numpy as np

from . import season, shop, strength

# Money
#   near   how many similar spots the money choice is drawn from
#   scale  what counts as one step apart in level, gold, gold held in units, health and streak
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
VERSIONS = {
    1: {"change": "first copy bot",
        "near": 12, "scale": (.2, 8, 10, 15, 2.5), "more": 2, "late": 4, "save": 10, "cap": 0, "over": 3,
        "like": 12, "ahead": 3, "buy": .25, "new": .01, "third": .3, "pull": 0, "slack": 10, "hold": 2, "known": True, "pairs": False,
        "lobby": True},
}


def step(level, xp):
    """Level plus the part of the experience to the next one."""
    need = shop.level_price(level, 0, level + 1)[0] if level < 10 else 0
    return level + min(.99, xp / need if need else 0)


class Teacher:
    """What the recorded games teach. `skip`: games whose money choices are not copied (levels cost less in them)."""

    def __init__(self, games, price, settings, skip=()):
        self.price, self.set, self.scale = price, settings, np.array(settings["scale"])
        self.place = {g["id"]: g["place"] for g in games if g["place"]}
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
        return (step(level, xp), gold, have, r["hp0"], streak), {"buys": buys, "up": max(0, r["lvl"] - level) if buys else 0, "rolls": r["rolls"], "keep": left, "spare": spare}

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

    def money(self, label, now, own, rnd):
        """One of the most similar spots, drawn at random. Never one of the game the start is from."""
        ids, x, did = self.round(self.spots, label)
        far = ((x - np.array(now) / self.scale) ** 2).sum(1)
        order = [i for i in np.argsort(far, kind="stable") if ids[i] != own][:self.set["near"]]
        return did[rnd.choice(order)]

    def wants(self, label, held, own):
        """-> {unit: (part of the similar games with it on the board later, part with three stars)}"""
        ids, x, later = self.round(self.boards, label)
        order = [i for i in np.argsort(-(x @ self.shape(held)), kind="stable") if ids[i] != own][:self.set["like"]]
        out = collections.defaultdict(lambda: [0, 0])
        for i in order:
            for u, stars in later[i].items():
                out[u][0] += 1 / len(order)
                out[u][1] += (stars >= 3) / len(order)
        return dict(out)


class CopyBot(season.Season):
    def __init__(self, world, start, plan, seed):
        super().__init__(world, start, {"want": {}, "level": {}, "rolls": {}}, seed)
        self.teach, self.id, self.likes, self.most = plan["teacher"], start.get("id"), {}, 0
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
        self.likes, self.last_ = self.teach.wants(self.coming, self.own, self.id), (None, [])
        # Units that must be unlocked first are in the shop once enough similar players had them.
        for u, (like, _) in self.likes.items():
            c = self.w.price.get(u)
            if c and like >= self.teach.set["buy"] and u not in self.w.regular[c] and u not in self.unlocked[c]:
                self.unlocked[c].append(u)

    def spare(self, on):
        c = self.w.price
        return sorted((u for u, n in self.own.items() if n and u not in on),
                      key=lambda u: (self.likes.get(u, (0, 0))[0] + .2 * (self.own[u] == 2), c[u] * self.own[u], u))

    def wanted(self, unit, on):
        like, third = self.likes.get(unit, (0, 0))
        n = self.own[unit]
        if n >= 3:
            return n < 9 and third >= self.teach.set["third"]
        if len(on) < self.level or unit in on or n and like > 0 or like >= self.teach.set["buy"] or like >= self.teach.set["new"] and self.useful(unit, on):
            return True
        # Anything else only while the bench holds less than those players had on theirs.
        return self.off_board(on) + self.w.price[unit] <= self.most and (n > 0 or like > 0 or not self.teach.set["known"])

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
        for u in sorted(out, key=lambda u: (-(self.own[u] % 3 == 2), -(self.teach.set["pairs"] and self.own[u] > 0), -self.likes.get(u, (0, 0))[0], -price[u], u)):
            if self.gold - price[u] >= max(0, keep - self.teach.set["slack"]) and self.wanted(u, self.fielded()):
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

    def shop_phase(self, label):
        self.phase, self.coming = strength.phase(label), label
        if label not in self.luck.board:
            self.luck = self.rnd.choice([d for d in self.others if label in d.board] or [self.luck])
        self.gold = max(0, season.paid(self.gold, self.streak, label) + round(self.luck.extra.get(label, 0)))
        self.level, self.xp = season.experience(self.level, self.xp, shop.FREE_XP)
        held = sum(self.w.price[u] * n for u, n in self.own.items())
        do = self.teach.money(label, (step(self.level, self.xp), self.gold, held, self.hp, self.streak), self.id, self.rnd)
        gone = collections.Counter()
        for d in self.rivals:
            gone.update(d.taken.get(label, {}))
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
        most = max(do["rolls"] * self.teach.set["more"], self.teach.set["late"] if label >= "4" else 0)
        while self.rolls < most and self.gold - shop.ROLL >= do["keep"]:
            self.gold -= shop.ROLL
            self.rolls += 1
            self.one_shop(do["keep"] + shop.ROLL * max(0, do["rolls"] - self.rolls), gone)
            self.clear(self.most)
        self.finish(do["keep"])
        self.items(label)
        self.label, self.board_ = label, self.board()

    def finish(self, keep):
        """`keep`: gold the copied player ended on. Reach its interest step by selling units off the board, if few are enough.
        Gold above 50 earns nothing more: it goes into experience."""
        goal = min(50, keep // 10 * 10)
        if 0 < goal - self.gold <= self.teach.set["save"]:
            for u in self.spare(self.fielded()):
                if self.gold >= goal:
                    break
                self.sell(u)
        while self.level < 10 and self.gold - shop.XP_BUY >= max(50, keep) + self.teach.set["cap"]:
            self.gold -= shop.XP_BUY
            self.level, self.xp = season.experience(self.level, self.xp, shop.XP_BUY)

    def off(self):
        """Gold in units with no copy on the board."""
        return self.off_board({u[0] for u in self.board_})

    def note(self):
        super().note()
        p, sold = self.w.price, [u for u in self.board_ if u[0] in self.w.price]
        self.log[-1].update(off=self.off(), held=sum(p[u] * n for u, n in self.own.items()), two=sum(u[1] >= 2 for u in sold),
                            on=len(self.board_), cost=sum(p[u[0]] for u in sold) / max(1, len(sold)))


def play(world, starts, teacher, fight, seed):
    return season.play(world, starts, [{"teacher": teacher}] * len(starts), fight, seed, CopyBot)
