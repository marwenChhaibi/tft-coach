"""Lobbies of eight simulated seats on one shared pool (`season.lobbies`), on made-up games."""
import collections
import random
import statistics
import unittest

from tftlab import copybot, season, shop
from tests.test_copybot import settings
from tests.test_hurt import CHEAP, DEAR, board, fight, taught, world
from tests.test_season import PRICE, plan, start

EVEN = lambda asked: [(.5, None)] * len(asked)


def table(*boards, **more):
    return [start(b, **more) for b in boards]


class Watch(season.Season):
    """Counts, before and after every shop phase, what all seats hold together."""
    most, gave = collections.Counter(), []

    def shop_phase(self, label):
        gone = self.gone(label)
        for s in self.table:
            if s.place is not None:
                Watch.gave.append(all(gone[u] == sum(x.own[u] for x in self.table if x is not self and x.place is None) for u in s.own))
        super().shop_phase(label)
        held = sum((s.own for s in self.table if s.place is None), collections.Counter())
        for u, n in held.items():
            Watch.most[u] = max(Watch.most[u], n)


class Alone(season.Season):
    """Reading a recorded rival would be an error."""

    def __init__(self, *a):
        super().__init__(*a)
        self.rivals = None


class Lobby(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = world()

    def run_(self, tables, fight=fight, seed=5, player=None, p=None):
        return season.lobbies(self.w, tables, [[p or plan()] * 8 for _ in tables], fight, seed, player)

    def test_eight_places_every_time(self):
        for t in self.run_([table(*[board(CHEAP[:5])] * 8)] * 10, EVEN):
            self.assertEqual(sorted(s.place for s in t), list(range(1, 9)))

    def test_nobody_meets_or_counts_a_recorded_rival(self):
        seats = self.run_([table(*[board(CHEAP[:5])] * 8)], EVEN, player=Alone)[0]
        for s in seats:
            s.place = None
        self.assertEqual(seats[0].gone("3-2"), sum((s.own for s in seats[1:]), collections.Counter()))

    def test_the_pool_is_never_overdrawn_and_the_dead_give_back(self):
        Watch.most, Watch.gave = collections.Counter(), []
        want = {**plan(), "want": {CHEAP[0]: (3, [])}, "rolls": {k: 9 for k in season.ROUNDS}}
        self.run_([table(*[board(CHEAP[:5])] * 8, hp=30)] * 4, EVEN, player=Watch, p=want)
        self.assertTrue(Watch.gave and all(Watch.gave))
        self.assertTrue(Watch.most)
        for u, n in Watch.most.items():
            self.assertLessEqual(n, shop.COPIES[PRICE[u] - 1], u)

    def test_a_unit_all_held_elsewhere_is_never_offered(self):
        t = self.run_([table(*[board(CHEAP[:5])] * 8)], EVEN)[0]
        for s in t:
            s.place = None
            s.own = collections.Counter()
        me, other = t[0], t[1]
        u = CHEAP[0]
        other.own[u] = shop.COPIES[0]
        me.level, me.gold, me.want, me.fixed = 5, 10 ** 6, {CHEAP[0]: (3, [])}, {u}          # a pair of another unit may not take its place
        for _ in range(300):
            me.one_shop(0, me.gone("3-2"))
        self.assertEqual(me.own[u], 0)
        other.place = 8
        for _ in range(300):
            me.one_shop(0, me.gone("3-2"))
        self.assertGreater(me.own[u], 0)

    def test_a_stronger_seat_finishes_higher_wherever_it_sits(self):
        weak, strong = board(CHEAP[:5]), board(DEAR[:5], 3)
        for at in (0, 7):
            seats = [weak] * 8
            seats[at] = strong
            got = self.run_([table(*seats)] * 40)
            self.assertLess(statistics.mean(t[at].place for t in got), 3)

    def test_equal_seats_share_the_places_evenly(self):
        got = self.run_([table(*[board(CHEAP[:5])] * 8)] * 300, EVEN)
        for at in range(8):                                                 # 2.29 / 300 ** .5 = .13 for one seat
            self.assertAlmostEqual(statistics.mean(t[at].place for t in got), 4.5, delta=.55)

    def test_a_seat_meets_a_copy_only_when_the_number_is_odd(self):
        t = self.run_([table(*[board(CHEAP[:5])] * 8)], EVEN)[0]
        rnd = random.Random(1)
        for n in range(2, 9):
            for k, s in enumerate(t):
                s.place = None if k < n else 8
            for _ in range(20):
                pairs = season.table_pairs(t, rnd)
                real = [s for a, b, copy in pairs for s in ((a,) if copy else (a, b))]
                self.assertEqual(collections.Counter(map(id, real)), collections.Counter(map(id, t[:n])))
                self.assertEqual(sum(c for *_, c in pairs), n % 2)
                self.assertTrue(all(a is not b for a, b, _ in pairs))

    def test_every_seat_in_play_shops_every_round(self):
        shops = collections.defaultdict(list)

        class Count(season.Season):
            def shop_phase(self, label):
                shops[label].append((id(self), sum(s.place is None for s in self.table)))
                super().shop_phase(label)
        self.run_([table(*[board(CHEAP[:5])] * 8, hp=30)], EVEN, player=Count)
        self.assertGreater(len({n for x in shops.values() for _, n in x}), 1)                     # some went out before the end
        for x in shops.values():
            self.assertEqual({n for _, n in x}, {len(x)})
            self.assertEqual(len({i for i, _ in x}), len(x))

    def test_same_seed_same_lobby_and_one_lobby_does_not_touch_another(self):
        one = table(*[board(CHEAP[:5])] * 8)
        look = lambda t: [(s.place, s.log) for s in t]
        a, b = self.run_([one] * 2), self.run_([one] * 2)
        self.assertEqual([look(t) for t in a], [look(t) for t in b])
        self.assertEqual(look(self.run_([one])[0]), look(a[0]))

    def test_what_is_not_a_lobby_is_refused(self):
        eight = table(*[board(CHEAP[:5])] * 8)
        with self.assertRaises(ValueError):
            self.run_([eight[:7]])
        late = {**eight[0], "round": {**eight[0]["round"], "r": "4-1"}}
        with self.assertRaises(ValueError):
            self.run_([[*eight[:7], late]])
        with self.assertRaises(ValueError):
            season.lobbies(world(on=False), [eight], [[plan()] * 8], fight)

    def test_copy_bots_play_a_whole_lobby(self):
        t = copybot.Teacher([taught(i) for i in range(30)], PRICE, settings(hurt=True, near=3, like=3))
        eight = [table(*[board(CHEAP[:5])] * 8)]
        got = copybot.lobbies(self.w, eight, t, fight, 1)[0]
        self.assertEqual(sorted(s.place for s in got), list(range(1, 9)))
        self.assertTrue(all(isinstance(s, copybot.CopyBot) and s.teach is t for s in got))
        with self.assertRaises(ValueError):
            copybot.lobbies(world(on=False), eight, t, fight, 1)


if __name__ == "__main__":
    unittest.main()
