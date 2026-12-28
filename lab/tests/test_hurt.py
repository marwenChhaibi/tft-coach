"""Rivals who carry health, and defeats that cost what recorded defeats cost (`World.hurt`), on made-up games."""
import random
import statistics
import unittest

from tftlab import season
from tests.test_season import PRICE, UNITS, game, model, plan, start

CHEAP, DEAR = [u for u in UNITS if PRICE[u] == 1], [u for u in UNITS if PRICE[u] == 5]


def board(units, stars=1):
    return [[u, stars, []] for u in units]


def taught(i):
    """A recorded game whose defeats cost 5 against an equal board and 15 against one that is far stronger."""
    g = game(i)
    for n, r in enumerate(g["rounds"]):
        strong = (n // 2 + i) % 2
        r.update(op=board(DEAR[:5], 2) if strong else r["me"], op_lvl=5, hp0=90)
        r["hp1"] = 90 - (0 if r["won"] else 15 if strong else 5)
    return g


def fight(asked):
    """The board worth more gold wins more often."""
    worth = lambda b: sum(PRICE[u] * 3 ** (stars - 1) for u, stars, _ in b)
    return [(worth(a) ** 2 / (worth(a) ** 2 + worth(b) ** 2), None) for _, a, b, *_ in asked]


def world(n=30, on=True):
    m = model()
    return season.World([taught(i) for i in range(n)], PRICE, season.Eye(m, {}), hurt=fight if on else None)


def places(me, n=60, w=None):
    w = w or world()
    return [s.place for s in season.play(w, [start(me)] * n, [plan()] * n, fight, 19)]


class Hurt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = world()

    def test_off_unless_asked_for(self):
        w = world(on=False)
        self.assertIsNone(w.hurt)
        self.assertEqual(w.blows, {})

    def test_a_defeat_by_a_far_stronger_board_costs_more(self):
        rnd = random.Random(1)
        far, near = ([self.w.blow("3-2", c, rnd) for _ in range(200)] for c in (0, .5))
        self.assertEqual((set(far), set(near)), ({15}, {5}))

    def test_a_defeat_with_units_missing_from_the_recording_teaches_nothing(self):
        games = [taught(i) for i in range(30)]
        self.assertTrue(season.blows(games, PRICE, fight))
        for side, level in (("op", "op_lvl"), ("me", "lvl")):
            for gap in ({side: board(CHEAP[:4])}, {level: None} if side == "op" else {level: 6}):
                short = [{**g, "rounds": [{**r, **gap} for r in g["rounds"]]} for g in games]
                self.assertEqual(season.blows(short, PRICE, fight), {}, gap)

    def test_a_stronger_board_finishes_higher(self):
        weak, strong = places(board(CHEAP[:5]), w=self.w), places(board(DEAR[:5], 3), w=self.w)
        self.assertLess(statistics.mean(strong) + 1, statistics.mean(weak))

    def test_always_winning_is_first_and_always_losing_is_last(self):
        n = 20
        me = board(DEAR[:5], 3)
        won = season.play(self.w, [start(me)] * n, [plan()] * n, lambda a: [(1, None)] * len(a), 19)
        lost = season.play(self.w, [start(me)] * n, [plan()] * n, lambda a: [(0, None)] * len(a), 19)
        self.assertTrue(all(1 <= s.place <= 8 for s in won + lost))
        self.assertTrue(all(s.hp > 0 for s in won))
        self.assertLess(statistics.mean(s.place for s in won), statistics.mean(s.place for s in lost))

    def test_everybody_fights_once_and_only_the_odd_one_out_meets_a_copy(self):
        s = season.Season(self.w, start(board(CHEAP[:5])), plan(), 3)
        s.gather()
        for out in range(7):
            for k in range(7):
                s.health[k] = 0 if k < out else 50
            for _ in range(30):
                met, copy, pairs = s.pairs()
                left = set(s.alive())
                real = [x for a, b, c in pairs for x in ((a,) if c else (a, b))]
                seen = real + ([] if copy and met in real else [met])
                self.assertEqual(set(seen), left)
                self.assertEqual(len(real), len(set(real)))
                self.assertEqual(sum(c for *_, c in pairs) + copy, (len(left) + 1) % 2)

    def test_the_last_one_left_is_first(self):
        s = season.Season(self.w, start(board(CHEAP[:5])), plan(), 3)
        s.health = [0] * 7
        self.assertEqual(s.pairs(), (None, False, []))

    def test_same_seed_same_game(self):
        me = board(CHEAP[:5])
        self.assertEqual(places(me, 10, w=self.w), places(me, 10, w=self.w))


if __name__ == "__main__":
    unittest.main()
