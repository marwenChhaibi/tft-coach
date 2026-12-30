"""The same luck for two choices: a switch. Off is the old game; on, every number has a name and one arm never moves the other's."""
import collections
import math
import random
import unittest

from tests.test_copybot import games, teacher
from tests.test_planboard import STEPS
from tests.test_season import PRICE, UNITS, game, model, start
from tftlab import copybot, planboard, repairs, sameluck, season, shop

HALF = lambda asked: [(.5, None)] * len(asked)


def world(hurt=False, cls=season.World, **more):
    table = {u: [("X", "Y")[k % 2]] for k, u in enumerate(sorted(PRICE))}
    eye = season.Eye(model(None, {f"{t} {n}": 2 for t in STEPS for n in (2, 3, 4)}), table)
    w = cls([game(i) for i in range(season.ENOUGH)], PRICE, eye, **more)
    if hurt:
        w.hurt = HALF
        w.blows = {s: ([k / 90 for k in range(90)], [3 + k * 7 % 11 for k in range(90)]) for s in "234"}
    return w


def starts(n=6):
    return [start([[u, 1, []] for u in UNITS[k:k + 4]], label="2-1", gold=30) for k in range(n)]


class More(copybot.CopyBot):
    """An arm: `extra` paid rolls more in the shop before round `at`."""
    at, extra = "3-2", 0

    def __init__(self, *a):
        super().__init__(*a)
        self.saw, self.used, self.asked = collections.defaultdict(list), 0, {}

    def again(self, do):
        if super().again(do):
            return True
        if self.coming == self.at and self.used < self.extra and self.gold >= shop.ROLL:
            self.used += 1
            return True
        return False

    def note(self):
        super().note()
        self.log[-1].update(own=dict(self.own), held=list(self.held), health=list(getattr(self, "health", [])))


class Rolls(More):
    extra = 2


def play(player, same=True, seed=5, hurt=True, w=None):
    t = teacher(games(), debt=False, hurt=bool(w is None and hurt))
    return sameluck.play(w or world(hurt), starts(), t, HALF, seed, same, player)


class Off(unittest.TestCase):
    def test_off_is_the_old_game(self):
        for hurt in (False, True):
            t = teacher(games(), debt=False, hurt=hurt)
            old = season.play(world(hurt), starts(), [{"teacher": t}] * 6, HALF, 5, copybot.CopyBot)
            off = sameluck.play(world(hurt), starts(), t, HALF, 5)
            self.assertEqual([(x.log, x.place, x.own) for x in off], [(x.log, x.place, x.own) for x in old])
            on = sameluck.play(world(hurt), starts(), t, HALF, 5, same=True)
            self.assertNotEqual([x.log for x in on], [x.log for x in old])

    def test_on_repeats_itself(self):
        a, b, c = play(More), play(More), play(More, seed=6)
        self.assertEqual([x.log for x in a], [x.log for x in b])
        self.assertNotEqual([x.log for x in a], [x.log for x in c])


class TwoArms(unittest.TestCase):
    def test_identical_up_to_the_spot_and_not_after(self):
        for hurt in (False, True):
            a, b = play(More, hurt=hurt), play(Rolls, hurt=hurt)
            for x, y in zip(a, b):
                early = [r for r in x.log if r["r"] < More.at]
                self.assertTrue(early)
                self.assertEqual(early, [r for r in y.log if r["r"] < More.at])
                self.assertEqual([d.id for d in x.rivals], [d.id for d in y.rivals])
            self.assertTrue(any(y.used == 2 for y in b))
            self.assertNotEqual([x.log for x in a], [y.log for y in b])

    def test_after_the_spot_a_name_keeps_its_number(self):
        """Every number either arm used, by name: the names both used carry one number, and one arm's rolls only add names."""
        said = {}
        for player in (More, Rolls):
            seen = said[player] = {}
            old = sameluck.number

            def spy(*name):
                seen[name] = old(*name)
                return seen[name]
            sameluck.number = spy
            try:
                play(player)
            finally:
                sameluck.number = old
        a, b = said[More], said[Rolls]
        both = a.keys() & b.keys()
        self.assertEqual({k: a[k] for k in both}, {k: b[k] for k in both})
        rounds = {k[1] for k in both if len(k) > 1}
        self.assertTrue({"3-3", "3-5", "4-1"} <= rounds)                    # rounds after the spot use the same names too
        for purpose in ("shop", "fight", "meets", "rivals", "lost", "whom"):
            late = [k for k in both if len(k) > 2 and k[1] >= "3-3" and k[2] == purpose]
            self.assertTrue(late, purpose)

    def test_a_forgotten_draw_is_an_error(self):
        x = play(More)[0]
        for draw in (x.rnd.random, lambda: x.rnd.choice([1, 2]), lambda: x.rnd.shuffle([1, 2]), lambda: x.rnd.sample([1, 2], 1),
                     lambda: x.rnd.gauss(0, 1), lambda: x.rnd.randrange(3)):
            with self.assertRaises(ValueError):
                draw()


class Numbers(unittest.TestCase):
    def test_fixed_for_good(self):
        """sha256, so the same on every machine and in every run. Worked out by hand from the first 53 bits."""
        import hashlib
        by_hand = int(hashlib.sha256(b"5 0|3-2|shop|1|2").hexdigest(), 16) >> 203
        self.assertEqual(sameluck.number("5 0", "3-2", "shop", 1, 2), by_hand / 2 ** 53)

    def test_even(self):
        x = [sameluck.number("a", k) for k in range(20000)]
        tens = collections.Counter(int(10 * v) for v in x)
        self.assertLess(sum((tens[k] - 2000) ** 2 / 2000 for k in range(10)), 27.9)            # once in a thousand


class Shops(unittest.TestCase):
    def named(self, n=0, *where):
        rnd = sameluck.Named(f"s{n}")
        rnd.at("4-2", "shop", *where)
        return rnd

    def test_costs_come_as_often_as_the_odds_say(self):
        got = collections.Counter(self.named(n).choices(range(1, 6), shop.ODDS[7])[0] for n in range(20000))
        for c, p in zip(range(1, 6), shop.ODDS[7]):
            p /= sum(shop.ODDS[7])
            self.assertLess(abs(got[c] / 20000 - p), 4 * math.sqrt(p * (1 - p) / 20000) + 1e-9)

    def test_units_come_as_often_as_their_copies(self):
        left = [10, 0, 5, 1, 24]
        got = collections.Counter(self.named(n).choices("abcde", left)[0] for n in range(20000))
        self.assertEqual(got["b"], 0)
        for u, n in zip("abcde", left):
            p = n / 40
            self.assertLessEqual(abs(got[u] / 20000 - p), 4 * math.sqrt(p * (1 - p) / 20000))

    def test_a_higher_level_never_turns_a_place_cheaper(self):
        for n in range(500):
            costs = [self.named(n).choices(range(1, 6), shop.ODDS[lvl])[0] for lvl in (6, 7, 8, 9)]
            self.assertEqual(costs, sorted(costs))

    def test_one_unit_bought_does_not_move_the_others(self):
        for n in range(2000):
            a, b = (self.named(n).choices("abcde", [w, 8, 8, 8, 8])[0] for w in (8, 5))
            self.assertTrue(a == b or a == "a")

    def test_an_empty_place_does_not_move_the_next(self):
        """A cost with no copies left uses no unit number: the places after it must stay."""
        a, b = self.named(), self.named()
        a.choices(range(1, 6), shop.ODDS[7])
        a.choices("abc", [1, 1, 1])
        b.choices(range(1, 6), shop.ODDS[7])
        self.assertEqual([a.choices(range(1, 6), shop.ODDS[7]), a.choices("abc", [1, 1, 1])],
                         [b.choices(range(1, 6), shop.ODDS[7]), b.choices("abc", [1, 1, 1])])


class Draws(unittest.TestCase):
    def test_every_player_can_be_met_alike(self):
        x = play(More)[0]
        x.health, x.label = [50, 50, 0, 50, 50, 50, 50], "3-5"
        met, copies = collections.Counter(), 0
        for n in range(6000):
            x.rnd.name = f"m{n}"
            who, copy, pairs = x.pairs()
            met[who] += 1
            copies += copy
            self.assertEqual(len(pairs), 3)
        self.assertEqual(set(met), {0, 1, 3, 4, 5, 6})
        self.assertLess(max(met.values()) - min(met.values()), 200)
        self.assertLess(abs(copies / 6000 - 1 / 7), .03)                     # only when this player is the odd one of seven

    def test_the_spot_to_copy_is_even_and_stays_when_the_list_moves(self):
        got = collections.Counter()
        for n in range(6000):
            rnd = sameluck.Named(f"w{n}")
            rnd.at("4-2", "whom", race=True)
            first = rnd.choice(list(range(12)))
            rnd.at("4-2", "whom", race=True)
            second = rnd.choice([11, *range(1, 11), 77])                     # one spot left the list, another came in
            self.assertTrue(first == second or first == 0 or second == 77)
            got[first] += 1
        self.assertLess(sum((got[k] - 500) ** 2 / 500 for k in range(12)), 31.3)

    def test_giving_up_is_drawn_by_unit(self):
        """A unit more in the hands of one arm does not move the draw of another unit."""
        names = []
        for own in ({UNITS[1]: 5}, {UNITS[0]: 5, UNITS[1]: 5}):
            x = play(More)[0]
            x.own, x.coming, x.left, seen = collections.Counter(own), "4-2", set(), {}
            asks = type("C", (), {"take": lambda *a: 1, "quits": lambda *a: 0})()
            x.teach, x.drawn = type("T", (), {"climbs": asks, "set": x.teach.set})(), {}
            old = sameluck.number
            sameluck.number = lambda *name: seen.setdefault(name, old(*name))
            try:
                x.give_up()
            finally:
                sameluck.number = old
            names.append({k: v for k, v in seen.items() if UNITS[1] in k})
        self.assertTrue(any("give up" in k for k in names[0]))
        self.assertEqual(*names)


class Others(unittest.TestCase):
    def test_the_repaired_and_the_plan_board_player(self):
        for w, player in ((world(cls=repairs.World, gloves=True), repairs.Bot), (world(cls=planboard.World, plan=STEPS), planboard.Bot)):
            a, b = (play(player, w=w) for _ in range(2))
            self.assertEqual([x.log for x in a], [x.log for x in b])

    def test_what_is_not_built_stops(self):
        class K:
            units, begin = {}, staticmethod(lambda s: None)
        w = world(cls=repairs.World)
        w.keys = K()
        with self.assertRaisesRegex(ValueError, "must be unlocked"):
            play(repairs.Bot, w=w)
        t = teacher(games(), debt=False, hurt=True)
        with self.assertRaisesRegex(ValueError, "whole lobbies"):
            season.lobbies(world(True), [starts(8)], [[{"teacher": t}] * 8], HALF, 1, sameluck.player(copybot.CopyBot))


if __name__ == "__main__":
    unittest.main()
