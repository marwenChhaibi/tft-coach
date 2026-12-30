"""Repairs of the full game. `season` and the bot stay as they are, so results already told stay true; each repair is a switch, off by
default, and off is the old game to the last digit. Simulator, not proven."""
import collections
import random

from . import copybot, season, shop
from .holders import GLOVES

FIXED = {"4": 7, "5": 10, "6": 12}     # health a defeat costs before the units left standing, counted on 19.2b
NOT_BUILT = ("Reforger", "Unique", "Selector", "Salvager", "HeavenlyPrayer", "ItemChest", "Booster", "Upgrade")


def built(items):
    """The finished items a unit really has. Thief's Gloves show two copies, which are nobody's items."""
    out = [i for i in season.whole(items) if not any(t in i for t in NOT_BUILT)]
    return [i for i in out if GLOVES in i][:1] or out


def shown(items):
    """The copies beside recorded gloves."""
    out = [i for i in season.whole(items) if GLOVES not in i]
    return tuple(out) if len(out) == 2 and any(GLOVES in i for i in items) else None


class World(season.World):
    def __init__(self, games, price, eye, ends=False, hurt=None, late=False, gloves=False,
                 keys=None, room=True, faded=1.0):
        """`late`: a stage with too few recorded defeats for a table of its own takes the last table before it, as always, and pays the
        difference of the fixed part on top. Without it stage 6 can cost what stage 5 does.
        `gloves`: only built items are handed out and counted; the player's own gloves show copies (needs `Season` or `Bot` below).
        `keys`: units behind a condition, needs `Bot`. An object with units, begin(start) -> state, fought(state, round, rnd) and
        rolled(state, label, rnd) -> units that open. `room`: an open unit takes its place from its own cost, or from all costs alike.
        `faded`: how often it comes while none is owned, 1 = like a unit of its cost."""
        super().__init__(games, price, eye, ends, hurt)
        self.late, self.gloves = bool(late), bool(gloves)
        self.keys, self.room, self.faded = keys, bool(room), faded
        if keys:
            self.only_ordinary(games)
        if gloves:
            self.count_built(games)

    def only_ordinary(self, games):
        seen = collections.Counter(u for g in games for r in g["rounds"] for u in {season.form(x[0]) for x in r["me"]}
                                   if u in self.price and u not in self.keys.units)
        self.regular = {c: sorted((u for u in seen if self.price[u] == c), key=lambda u: (-seen[u], u))[:shop.REGULAR[c - 1]]
                        for c in range(1, 6)}

    def count_built(self, games):
        self.pairs, times, wears = collections.defaultdict(list), collections.Counter(), collections.defaultdict(collections.Counter)
        for g in games:
            for r in g["rounds"]:
                for u in r["me"]:
                    times[season.form(u[0])] += 1
                    wears[season.form(u[0])].update(built(u[2]))
                    if shown(u[2]):
                        self.pairs[r["r"][0]].append(shown(u[2]))
        self.wears = collections.defaultdict(collections.Counter, {u: {i: n / times[u] for i, n in c.items()} for u, c in wears.items()})
        for d in self.donors:
            most, d.items = 0, {}
            for k, board in d.board.items():
                most = d.items[k] = max(most, sum(len(built(u[2])) for u in board))

    def copied(self, label, rnd):
        """Two items, as recorded gloves of this stage showed them; of the nearest stage before it when there are none."""
        for s in range(int(label[0]), 1, -1):
            if self.pairs.get(str(s)):
                return list(rnd.choice(self.pairs[str(s)]))
        return []

    def blow(self, label, chance, rnd):
        lost = super().blow(label, chance, rnd)
        used = max((s for s in self.blows if s <= label[0]), default=None)
        now, had = (FIXED.get(str(min(6, int(x)))) if x else None for x in (label[0], used))       # nobody counted it after stage 6
        return lost + now - had if self.late and None not in (now, had) else lost


class Gloves:
    """The player's side of `World.gloves`."""

    def __init__(self, world, start, plan, seed):
        super().__init__(world, start, plan, seed)
        self.seed = seed
        if world.gloves:
            if self.want:
                raise ValueError("a plan with items of its own does not know this repair")
            self.held = [i for u in start["round"]["me"] for i in built(u[2])]

    def items(self, label):
        if not self.w.gloves:
            return super().items(label)
        before = self.luck.items.get(self.label)
        more = max(0, self.luck.items.get(label, 0) - before) if before is not None else 0
        theirs = [i for u in self.luck.board.get(label, []) for i in built(u[2])]
        self.held += [self.rnd.choice(theirs) for _ in range(more if theirs else 0)]

    def board(self):
        if not self.w.gloves:
            return super().board()
        held, gloves = self.held, [i for i in self.held if GLOVES in i]
        self.held = [i for i in held if GLOVES not in i]
        try:
            out = super().board()
        finally:
            self.held = held
        # Gloves fill a unit, so they go to one without items: first where recorded players put them, then the strongest.
        price, rnd = self.w.price, random.Random(f"{self.seed} gloves {self.coming}")          # its own draw: the rest of the game stays
        empty = sorted((u for u in out if u[0] in price and not u[2]),
                       key=lambda u: (-self.w.wears.get(u[0], {}).get(gloves[0], 0) if gloves else 0, -price[u[0]] * u[1], u[0]))
        for u, g in zip(empty, gloves):
            u[2] = [g, *self.w.copied(self.coming, rnd)]
        return out


class Keys:
    """The bot's side of `World.keys`: a locked unit opens when its condition is met, wanted or not. The bot does not plan toward one."""

    def __init__(self, world, start, plan, seed):
        super().__init__(world, start, plan, seed)
        self.fresh, self.firsts, self.shop = [], [], []          # opened but not shown yet; (unit, round, far right?); the last shop
        if world.keys:
            self.free, self.luck_ = False, random.Random(f"{seed} keys")            # its own draw for the parts nobody can see
            self.state = world.keys.begin(start)

    def open(self, units):
        for u in units:
            c = self.w.price[u]
            if u not in self.unlocked[c]:
                self.unlocked[c].append(u)
                self.fresh.append(u)

    def look(self):
        before = {c: list(us) for c, us in self.unlocked.items()}
        super().look()
        if self.w.keys:
            self.unlocked = before                                                  # wanting a unit does not open it

    def shop_phase(self, label):
        if self.w.keys:
            r = {"r": self.label, "won": self.log[-1].get("won"), "lvl": self.level, "gold": self.gold, "me": self.board_}
            self.open(self.w.keys.fought(self.state, r, self.luck_))
            self.free = True                                                        # the first shop of a round is no roll
        super().shop_phase(label)

    def slots(self, gone):
        """-> five places. A freshly opened unit is certain in the far right one of the next shop, several in several."""
        price, odds, out = self.w.price, shop.ODDS[min(self.level, 10)], []

        def left(u):
            return max(0, shop.COPIES[price[u] - 1] - gone[u] - self.own[u] - out.count(u))

        def weight(u):
            return left(u) * (1 if self.own[u] else self.w.faded)

        first = [u for u in self.fresh if left(u)][:shop.SLOTS]
        self.fresh = [u for u in self.fresh if u not in first]
        for _ in range(shop.SLOTS - len(first)):
            if not self.w.room:                                                     # on top: before the cost of the place is drawn
                mine = [u for us in self.unlocked.values() for u in us if u not in first and odds[price[u] - 1]]
                p = [odds[price[u] - 1] * weight(u) / max(1, sum(map(left, self.w.regular[price[u]]))) for u in mine]
                if self.rnd.random() < sum(p):
                    out.append(self.rnd.choices(mine, p)[0])
                    continue
            c = self.rnd.choices(range(1, 6), odds)[0]
            pool = self.w.regular[c] + (self.unlocked[c] if self.w.room else [])
            n = [0 if u in first else left(u) if u in self.w.regular[c] else weight(u) for u in pool]
            if sum(n):
                out.append(self.rnd.choices(pool, n)[0])
        self.firsts += [(u, self.coming, len(out) + len(first) == shop.SLOTS) for u in first]
        return out + first

    def one_shop(self, keep, gone):
        """`CopyBot.one_shop` with its five places drawn by `slots`; buying stays the same."""
        if not self.w.keys:
            return super().one_shop(keep, gone)
        if self.free:
            self.free = False
        elif self.log:
            self.open(self.w.keys.rolled(self.state, self.coming, self.luck_))
        self.shop, price, bought = self.slots(gone), self.w.price, False
        for u in sorted(self.shop, key=self.first):
            least = 0 if self.own[u] > 3 and self.goes(u) else max(0, keep - self.teach.set["slack"])
            if self.gold - price[u] >= least and self.wanted(u, self.fielded()):
                self.own[u] += 1
                self.gold -= price[u]
                bought = True
        if bought:
            self.look()


class Season(Gloves, season.Season):
    def __init__(self, world, start, plan, seed):
        if world.keys:
            raise ValueError("a player with a plan does not know how units are unlocked")
        super().__init__(world, start, plan, seed)


class Bot(Keys, Gloves, copybot.CopyBot):
    pass


def world(games, price, eye, settings, fight, **switches):
    """`copybot.world` with repairs switched on."""
    if settings.get("hurt") and not fight:
        raise ValueError("this version needs the quick fight to know what a defeat costs")
    return World(games, price, eye, settings.get("ends", False), fight if settings.get("hurt") else None, **switches)


def play(world, starts, teacher, fight, seed):
    """`copybot.play` in a repaired world."""
    if world.ends != bool(teacher.set.get("ends")) or bool(world.hurt) != bool(teacher.set.get("hurt")):
        raise ValueError("this version plays in another world: make it with repairs.world")
    return season.play(world, starts, [{"teacher": teacher}] * len(starts), fight, seed, Bot)
