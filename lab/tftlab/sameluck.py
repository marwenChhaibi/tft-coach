"""The same luck for two choices. A switch, off by default: off is the old game, to the last digit.

To see what a choice leads to, one spot is played on once per choice. With one stream of random numbers a single roll more moves
every number after it, and most of the gap between the two games is plain luck. On, every number has a name (seed and seat, round,
purpose, number in that round) and comes from a hash of that name, so nothing one player does moves the luck of anything else.

What comes out has the odds of the old game. Not covered, and stopped with an error: units that must be unlocked, whole lobbies.
"""
import contextlib
import functools
import hashlib
import itertools
import math

from tftlab import copybot, season


def number(*name):
    """From 0 up to 1, always the same for one name, on every machine."""
    return (int.from_bytes(hashlib.sha256("|".join(map(str, name)).encode()).digest()[:8], "big") >> 11) / 2 ** 53


def key(x):
    """What a thing to choose from is called: a recorded game by its id, this player by "me", the rest by itself."""
    return "me" if x is None else getattr(x, "id", x)


class Named:
    """Stands where the stream stood. `at` says what is drawn next; a draw nobody named is an error, not a silent number.
    `race`: choose by what the things are, not by their place in the list: every one has its own number and the lowest wins. As even
    as before, and when the list changes a little the choice mostly stays."""

    def __init__(self, name):
        self.name = name
        self.at()

    def at(self, *where, race=False):
        self.where, self.race, self.n, self.place, self.open = where, race, 0, 0, False

    @contextlib.contextmanager
    def named(self, *where, race=False):
        old = self.where, self.race, self.n, self.place, self.open
        self.at(*where, race=race)
        try:
            yield
        finally:
            self.where, self.race, self.n, self.place, self.open = old

    def get(self, *more):
        if not self.where:
            raise ValueError("a random number without a name")
        return number(self.name, *self.where, *more)

    def next(self):
        self.n += 1
        return self.n - 1

    def random(self):
        if self.where[1:2] == ("shop",):                                    # drawn before the cost of a place: that place begins here
            self.place, self.open = self.place + 1, True
            return self.get(self.place, "before")
        return self.get(self.next())

    def choice(self, some):
        if self.race:
            n = self.next()
            return min(some, key=lambda x: self.get(n, key(x)))
        return some[int(self.random() * len(some))]

    def randrange(self, a, b=None):
        a, b = (0, a) if b is None else (a, b)
        n = self.next()
        return min(range(a, b), key=lambda k: self.get(n, k))

    def randint(self, a, b):
        return self.randrange(a, b + 1)

    def shuffle(self, some):
        n = self.next()
        some.sort(key=lambda x: self.get(n, key(x)))

    def sample(self, some, k):
        n = self.next()
        return sorted(some, key=lambda x: self.get(n, key(x)))[:k]

    def choices(self, some, weights):
        """A place in the shop. First its cost: one number laid on the odds, cheap to dear. Then the unit: a race in which twice the
        copies are twice as fast, so a copy less of one unit moves no other."""
        if isinstance(some, range):
            self.place, self.open = self.place + (not self.open), False
            x, sums = self.get(self.place, "cost") * sum(weights), itertools.accumulate(weights)
            return [next(c for c, s, w in zip(some, sums, weights) if w and x < s)]
        return [min((-math.log(self.get(self.place, u) or 2 ** -54) / w, k, u) for k, (u, w) in enumerate(zip(some, weights)) if w)[2]]

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        raise ValueError(f"no name can be given to a draw of the kind {name!r}")


class SameLuck:
    """In front of a player class: it says what is drawn, the player's own code draws."""

    def __init__(self, world, start, plan, seed):
        if getattr(world, "keys", None):
            raise ValueError("same luck does not know units that must be unlocked")
        if plan.get("swap"):
            raise ValueError("same luck does not know swapped parts")
        self.named_, self.shops = Named(seed), 0
        with self.named_.named("start", "start"):
            super().__init__(world, start, plan, seed)

    rnd = property(lambda self: self.named_, lambda self, stream: None)     # the stream the player makes for itself is not used

    @property
    def table(self):
        return None

    @table.setter
    def table(self, seats):
        if seats is not None:
            raise ValueError("same luck does not know whole lobbies")

    def pairs(self):
        with self.rnd.named(self.label, "meets", race=True):
            return super().pairs()

    def rival(self):
        with self.rnd.named(self.label, "meets", race=True):
            return super().rival()

    def rivals_fought(self, pairs, chances):
        before = list(self.health)
        for (a, b, copy), chance in zip(pairs, chances):
            with self.rnd.named(self.label, "rivals", *sorted((a, b))):
                super().rivals_fought([(a, b, copy)], [chance])
        self.before = before
        self.rnd.at(self.label, "lost")                                     # drawn next, by the round itself: what this fight costs

    def after(self, chance, lost):
        self.rnd.at(self.label, "fight")
        try:
            return super().after(chance, lost)
        finally:
            self.rnd.at()

    def shop_phase(self, label):
        self.shops = 0
        with self.rnd.named(label, "whom", race=True):
            super().shop_phase(label)

    def one_shop(self, keep, gone):
        with self.rnd.named(self.coming, "shop", self.shops):
            self.shops += 1
            super().one_shop(keep, gone)

    def items(self, label):
        with self.rnd.named(label, "items"):
            super().items(label)

    def goes(self, unit):
        with self.rnd.named("game", "three stars", unit):
            yes = super().goes(unit)
        if self.rnd.where[1:2] == ("give up",):                             # the draw that follows is about this unit
            self.rnd.at(self.coming, "give up", unit)
        return yes

    def give_up(self):
        with self.rnd.named(self.coming, "give up"):
            super().give_up()


@functools.lru_cache(None)
def player(cls):
    return type(f"Same{cls.__name__}", (SameLuck, cls), {})


def play(world, starts, teacher, fight, seed, same=False, cls=copybot.CopyBot):
    """`copybot.play` with the switch. Two choices are compared with the same starts in the same order, the same seed, and one class
    of player each."""
    if world.ends != bool(teacher.set.get("ends")) or bool(world.hurt) != bool(teacher.set.get("hurt")):
        raise ValueError("this version plays in another world: make it with copybot.world")
    return season.play(world, starts, [{"teacher": teacher}] * len(starts), fight, seed, player(cls) if same else cls)
