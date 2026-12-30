"""Buying by trait steps really made, and rolling as often as the copied player: one switch, off means the old game."""
import collections
import itertools
import random
import unittest
from unittest import mock

import numpy as np

from tests.test_copybot import games, teacher
from tests.test_season import PRICE, game, model, start
from tftlab import copybot, planboard, repairs, season, shop

ONE = [u for u in sorted(PRICE) if PRICE[u] == 1]
TWO = [u for u in sorted(PRICE) if PRICE[u] == 2]
FIVE = [u for u in sorted(PRICE) if PRICE[u] == 5]
STEPS = {"X": [2, 4], "Y": [2]}
NONE = collections.Counter()


def world(table=None, on=True, points=None, units=None, **more):
    eye = season.Eye(model(units, points or {f"{t} {n}": 4 for t in STEPS for n in (2, 3, 4)}), table or {})
    return planboard.World(games(), PRICE, eye, plan=STEPS if on else None, **more)


def bot(own, w=None, gold=20, lvl=2, copied=None, label="4-2", hp=60, **more):
    """`own`: {unit: copies}. Similar players want nothing, so only the plan board and the rules for copies speak."""
    t = teacher(games(), **{"danger": 20, "empty": True, "debt": False, **more})
    b = planboard.Bot(w or world(), start([]), {"teacher": t}, "1")
    b.own, b.gold, b.level, b.xp, b.hp, b.coming, b.phase = collections.Counter(own), gold, lvl, 0, hp, label, "mid"
    b.look = lambda: setattr(b, "last_", (None, []))
    b.likes, b.rolls, b.do = {}, 0, copied or {"rolls": 0, "keep": 0, "buys": 0, "up": 0, "spare": 0}
    b.look()
    return b


def offer(b, units, keep=10):
    with mock.patch.object(b, "slots", lambda gone: list(units)):
        b.one_shop(keep, NONE)
    return {u for u, n in b.own.items() if n}


class Steps(unittest.TestCase):
    def test_a_real_step_beats_a_unit_that_makes_none(self):
        a, b_, c, d = ONE[:4]
        table = {a: ["X"], b_: ["Y"], c: ["X"]}
        b = bot({a: 1, b_: 1}, world(table))
        self.assertIn(c, offer(b, [c, d]))
        self.assertNotIn(d, b.own)
        self.assertEqual(set(b.fielded()), {a, c})

    def test_the_third_unit_between_two_steps_brings_nothing(self):
        a, b_, c, d = ONE[:4]
        table = {a: ["X"], b_: ["X"], c: ["X"]}
        units = {d: 1.0}                                                       # a little stronger alone than the third X unit
        w, off = world(table, units=units), world(table, on=False, units=units)
        self.assertEqual(set(bot({a: 1, b_: 1, c: 1, d: 1}, w, lvl=3).fielded()), {a, b_, d})
        self.assertEqual(set(bot({a: 1, b_: 1, c: 1, d: 1}, off, lvl=3).fielded()), {a, b_, c})

    def test_a_step_has_the_points_it_has_today(self):
        w = world({}, points={"X 2": 1, "X 3": 2, "X 4": 3, "Y 2": 5})
        x = w.plan.points[w.plan.at["X"]]
        self.assertEqual([round(float(v), 6) for v in x[:7]], [round(v * w.eye.step("X", 2), 6) for v in (0, 0, 1, 1, 6, 6, 6)])

    def test_units_and_stars_keep_their_points(self):
        a, c = ONE[0], TWO[0]
        self.assertEqual(bot({a: 3, c: 1}, lvl=1).fielded(), bot({a: 3, c: 1}, world(on=False), lvl=1).fielded())

    def test_a_trait_that_counts_stars(self):
        a, c, d = ONE[:3]
        w = planboard.World(games(), PRICE, season.Eye(model(None, {"X 2": 9}), {a: ["X"]}), plan={"X": [2]}, by_star=("X",))
        one, two = (w.plan.rows([a], [s])[0].sum() for s in (1, 2))
        self.assertEqual((one, two), (1, 2))

    def test_points_without_known_steps_are_refused(self):
        table = {ONE[0]: ["Q"], ONE[1]: ["Q"]}
        with self.assertRaises(ValueError):
            world(table, points={"Q 2": 1})
        self.assertNotIn("Q", world(table).plan.at)                            # no points today: nothing to count

    def test_the_search_finds_the_best_of_all_boards(self):
        rnd = random.Random(5)
        table = {u: rnd.sample(["X", "Y"], rnd.randint(0, 2)) for u in PRICE}
        for k in range(20):
            us = rnd.sample(sorted(PRICE), 9)
            w = world(table)
            b = bot({u: rnd.choice([1, 2, 3]) for u in us}, w, lvl=5)

            def worth(on):
                n = collections.Counter(t for u in on for t in table[u])
                return sum(w.eye.unit(u, season.stars(b.own[u]), b.phase) for u in on) + sum(w.plan.points[w.plan.at[t]][n[t]] for t in STEPS)
            best = max(map(worth, itertools.combinations(us, 5)))
            self.assertAlmostEqual(worth(b.fielded()), best, 6)
            with mock.patch.object(planboard, "ALL", 0):                       # many units: exchanges instead of every board
                b.look()
                self.assertLessEqual(worth(b.fielded()), best + 1e-6)
                self.assertGreater(worth(b.fielded()), best - 1)


class Price(unittest.TestCase):
    def test_what_it_cannot_pay_is_left_out(self):
        a, b_, c = ONE[0], ONE[1], TWO[0]
        table = {a: ["X"], c: ["X"]}
        b = bot({a: 1, b_: 1}, world(table), gold=0)
        b.clear(99)
        self.assertEqual(offer(b, [c], keep=0), {a, b_})                       # selling b_ brings 1 gold, the unit costs 2
        self.assertEqual(b.gold, 0)

    def test_never_below_the_lowest_gold(self):
        a, b_, c = ONE[0], ONE[1], TWO[0]
        table = {a: ["X"], c: ["X"]}
        for gold, bought in ((21, False), (22, True)):
            b = bot({a: 1}, world(table, units={a: 5.0}), gold=gold)
            self.assertEqual(c in offer(b, [c], keep=30), bought)              # 10 below what the copied player kept
            self.assertGreaterEqual(b.gold, 20)

    def test_a_sale_may_pay_for_it(self):
        a, b_, c = ONE[0], TWO[0], TWO[1]
        table = {a: ["X"], c: ["X"]}
        b = bot({a: 1, b_: 1}, world(table), gold=0)
        self.assertEqual(offer(b, [c], keep=0), {a, c})
        self.assertEqual(b.gold, 0)

    def test_a_pair_is_sold_last(self):
        a, pair, lone, c = ONE[0], ONE[1], TWO[0], TWO[1]
        table = {a: ["X"], c: ["X"]}
        b = bot({a: 1, pair: 2, lone: 1}, world(table), gold=0)
        self.assertEqual(offer(b, [c], keep=0), {a, pair, c})

    def test_the_star_just_completed_is_not_sold(self):
        a, d, star, new = TWO[0], TWO[1], ONE[0], FIVE[0]
        table = {a: ["X"], d: ["X"], new: ["X"]}
        # the two-star is worth 3 gold and is not on the plan board; only its sale could pay the 5-cost
        b = bot({a: 1, star: 2}, world(table), gold=3, lvl=2)
        self.assertNotIn(new, offer(b, [star, new], keep=0))
        self.assertEqual(b.own[star], 3)

    def test_the_copies_of_a_three_star_are_not_sold(self):
        a, up, new = TWO[0], ONE[0], FIVE[0]
        table = {a: ["X"], new: ["X"]}
        for going in (True, False):
            b = bot({a: 1, up: 5}, world(table), gold=1, lvl=2)
            b.goes = lambda u: going and u == up
            b.teach.climbs = mock.Mock()
            self.assertEqual(new in offer(b, [new], keep=0), not going)


class Copies(unittest.TestCase):
    def test_a_star_comes_before_the_plan_board(self):
        a, b_, pair, new = ONE[0], ONE[1], ONE[2], ONE[3]
        table = {a: ["X"], new: ["X"]}
        b = bot({a: 1, b_: 1, pair: 2}, world(table), gold=1, lvl=3)
        b.likes = {pair: (.5, 0)}
        with mock.patch.object(b, "spare", lambda on: []):
            offer(b, [new, pair], keep=0)
        self.assertEqual(b.own[pair], 3)

    def test_a_unit_off_the_plan_board_is_not_bought_however_much_it_is_liked(self):
        a, c, d = ONE[:3]
        table = {a: ["X"], c: ["X"]}
        b = bot({a: 1, c: 1}, world(table))
        b.likes = {d: (.9, 0)}
        self.assertTrue(b.wanted(d, [a, c]))                                   # today it would be
        self.assertNotIn(d, offer(b, [d]))

    def test_a_second_copy_as_today(self):
        a, c = ONE[:2]
        b = bot({a: 1, c: 1})
        b.likes = {a: (.5, 0)}
        offer(b, [a])
        self.assertEqual(b.own[a], 2)

    def test_every_unit_of_the_plan_board_stays(self):
        a, b_, c = ONE[:3]
        table = {a: ["X"], c: ["X"]}
        b = bot({a: 1, b_: 1}, world(table))
        offer(b, [c])
        b.clear(0)
        self.assertEqual({u for u, n in b.own.items() if n}, {a, c})


class Short(unittest.TestCase):
    """A step that is one unit short."""

    def extra(self, own, table, rolls=3, lvl=None, gold=40, points=None, left=NONE, price_only=None):
        w = world(table, points=points)
        b = bot(own, w, gold=gold, lvl=lvl or len(own), copied={"rolls": rolls, "keep": 0, "buys": 0, "up": 0, "spare": 0})
        return b.nearly(sorted(own), left, 0), b

    def chance(self, b, units, rolls):
        c = PRICE[units[0]]
        pool = b.w.regular[c] + b.unlocked[c]
        have = {u: shop.COPIES[c - 1] - b.own[u] for u in pool}
        p = shop.ODDS[b.level][c - 1] * sum(have[u] for u in units) / sum(have.values())
        return 1 - (1 - p) ** (shop.SLOTS * rolls)

    def setUp(self):
        w = world()
        self.one = sorted(w.regular[1])
        self.assertGreaterEqual(len(self.one), 6)

    def test_nothing_without_rolls(self):
        a, b_, c = self.one[:3]
        self.assertEqual(self.extra({a: 1, b_: 1}, {a: ["X"], c: ["X"]}, rolls=0)[0], 0)

    def test_the_chance_times_the_points(self):
        a, b_, c, d = self.one[:4]
        got, b = self.extra({a: 1, b_: 1}, {a: ["X"], c: ["X"], d: ["X"]}, rolls=3)
        self.assertAlmostEqual(got, self.chance(b, [c, d], 3) * b.w.eye.step("X", 2), 6)

    def test_copies_that_rivals_hold_lower_it(self):
        a, b_, c = self.one[:3]
        table = {a: ["X"], c: ["X"]}
        self.assertLess(self.extra({a: 1, b_: 1}, table, left=collections.Counter({c: 20}))[0], self.extra({a: 1, b_: 1}, table)[0])
        self.assertEqual(self.extra({a: 1, b_: 1}, table, left=collections.Counter({c: 30}))[0], 0)

    def test_two_units_short_is_nothing(self):
        a, b_, c, d = self.one[:4]
        self.assertEqual(self.extra({a: 1, b_: 1}, {c: ["X"], d: ["X"]})[0], 0)

    def test_what_it_could_not_pay_does_not_count(self):
        a, b_, c = self.one[:3]
        table = {a: ["X"], c: ["X"]}
        w = world(table)
        b = bot({a: 1, b_: 1}, w, gold=12, copied={"rolls": 1, "keep": 20, "buys": 0, "up": 0, "spare": 0})
        self.assertEqual(b.nearly([a, b_], NONE, 12), 0)
        self.assertGreater(b.nearly([a, b_], NONE, 11), 0)

    def test_on_a_full_board_the_step_lost_is_taken_off(self):
        a, b_, c, d = self.one[:4]
        table = {a: ["X"], b_: ["Y"], c: ["Y"], d: ["X"]}
        points = {"X 2": 4, "Y 2": 1}
        got, b = self.extra({a: 1, b_: 1, c: 1}, table, points=points)
        self.assertAlmostEqual(got, self.chance(b, [d], 3) * (b.w.eye.step("X", 2) - b.w.eye.step("Y", 2)), 6)
        self.assertEqual(self.extra({a: 1, b_: 1, c: 1}, table, points={"X 2": 1, "Y 2": 4})[0], 0)       # below zero is nothing

    def test_on_a_full_board_every_exchange_is_looked_at(self):
        a, b_, c = self.one[:3]
        table = {a: ["X"], c: ["X"]}
        for own in ({a: 1, b_: 1}, {a: 1}):                                    # without `a` there is no step; only `b_` can make room
            got, b = self.extra(own, table)
            self.assertAlmostEqual(got, self.chance(b, [c], 3) * b.w.eye.step("X", 2) * (len(own) > 1), 6)

    def test_with_a_free_place_nothing_is_taken_off(self):
        a, b_, c, d = self.one[:4]
        table = {a: ["X"], b_: ["Y"], c: ["Y"], d: ["X"]}
        got, b = self.extra({a: 1, b_: 1, c: 1}, table, lvl=4, points={"X 2": 1, "Y 2": 4})
        self.assertAlmostEqual(got, self.chance(b, [d], 3) * b.w.eye.step("X", 2), 6)

    def test_several_steps_count_as_often_as_there_are_free_places(self):
        a, b_, e, c, d = self.one[:5]
        table = {a: ["X"], b_: ["Y"], c: ["X"], d: ["Y"]}
        points = {"X 2": 4, "Y 2": 2}
        own = {a: 1, b_: 1, e: 1}
        full, b = self.extra(own, table, points=points)
        x, y = (self.chance(b, [c], 3) * b.w.eye.step(t, 2) for t in "XY")
        self.assertAlmostEqual(full, x, 6)
        for lvl, both in ((4, False), (5, True)):
            got, b = self.extra(own, table, lvl=lvl, points=points)
            x, y = (self.chance(b, [u], 3) * b.w.eye.step(t, 2) for u, t in ((c, "X"), (d, "Y")))
            self.assertAlmostEqual(got, x + y * both, 6)

    def test_one_unit_for_two_steps_is_one_case(self):
        a, b_, e, c = self.one[:4]
        table = {a: ["X"], b_: ["Y"], c: ["X", "Y"]}
        got, b = self.extra({a: 1, b_: 1, e: 1}, table)
        self.assertAlmostEqual(got, self.chance(b, [c], 3) * 2 * b.w.eye.step("X", 2), 6)
        got, b = self.extra({a: 1, b_: 1, e: 1}, table, lvl=5)
        self.assertAlmostEqual(got, self.chance(b, [c], 3) * 2 * b.w.eye.step("X", 2), 6)


    def test_a_unit_already_on_the_board_is_not_waited_for(self):
        a, b_, c = self.one[:3]
        b = bot({a: 1}, world({a: ["X"], b_: ["X"], c: ["X"]}, points={"X 3": 4, "X 4": 4}), lvl=4,
                copied={"rolls": 3, "keep": 0, "buys": 0, "up": 0, "spare": 0})
        b.w.plan.points[:] = np.minimum(np.maximum(0, np.arange(41) - 1), 1)    # the second X unit makes the step
        near, rows = b.near(NONE, 0), b.w.plan.rows([a], [1])
        both = near(rows.sum(0), rows, 3, 0, 20)
        self.assertAlmostEqual(near(rows.sum(0), rows, 3, 0, 20, {b_}), self.chance(b, [c], 3), 6)
        self.assertAlmostEqual(both, self.chance(b, [b_, c], 3), 6)


class Level(unittest.TestCase):
    """The first shop comes before the experience it has already decided to buy."""

    def test_the_first_shop_counts_the_level_of_this_rounds_fight(self):
        a, b_, c = ONE[:3]
        for buys, places in ((0, 3), (1, 4)):
            b = bot({a: 1, b_: 1, c: 1}, lvl=3, gold=30)
            b.xp = shop.XP_NEXT[3] - shop.XP_BUY
            b.level, b.teach.set["ahead"] = 3, 0
            with mock.patch.object(copybot.CopyBot, "buys", lambda s, do: buys):
                b.buys({"rolls": 1, "keep": 0, "buys": buys, "up": 0, "spare": 0})
            self.assertEqual(b.places(), places)
            self.assertEqual(len(offer(b, [ONE[3]], keep=0)), places)
            offer(b, [], keep=0)                                               # the next shop: only the level it really has
            self.assertEqual(b.places(), b.level)

    def first(self, own, units, gold, keep=0, buys=1):
        """The first shop of a round in which one buy brings the next level."""
        b = bot(own, lvl=3, gold=gold)
        b.xp = shop.XP_NEXT[3] - shop.XP_BUY
        with mock.patch.object(copybot.CopyBot, "buys", lambda s, do: buys):
            b.buys({"rolls": 0, "keep": keep, "buys": buys, "up": 0, "spare": 0})
        offer(b, units, keep=keep + shop.XP_BUY * buys)
        return b

    def test_a_level_the_units_would_use_up_is_not_counted(self):
        own, new = dict.fromkeys(ONE[:3], 1), ONE[3]
        for gold, bought in ((shop.XP_BUY + 1, True), (shop.XP_BUY, False)):
            b = self.first(own, [new], gold)
            self.assertEqual((b.own[new], b.gold, b.places()), (int(bought), shop.XP_BUY, 3 + bought))

    def test_second_copies_may_still_take_the_gold_of_a_level(self):
        """As today, but then no place is planned for that level."""
        own = dict.fromkeys(ONE[:3], 1)
        with mock.patch.object(planboard.Bot, "wanted", lambda s, u, on: True):
            b = self.first(own, [ONE[0], ONE[3]], shop.XP_BUY + 1)
        self.assertEqual((b.own[ONE[3]], b.own[ONE[0]], b.places()), (0, 2, 3))


class Rolling(unittest.TestCase):
    def do(self, rolls, keep):
        return {"rolls": rolls, "keep": keep, "buys": 0, "up": 0, "spare": 0}

    def test_never_more_than_the_copied_player(self):
        for on, more in ((True, False), (False, True)):                        # today: twice as many, at least four from stage 4
            b = bot({ONE[0]: 1}, world(on=on), gold=50)
            b.rolls = 2
            self.assertEqual(b.again(self.do(2, 10)), more)

    def test_the_copied_rolls_are_made_down_to_ten_below(self):
        for on, gold, made in ((True, 22, True), (True, 21, False), (False, 22, False), (False, 32, True)):
            b = bot({ONE[0]: 1}, world(on=on), gold=gold)
            self.assertEqual(b.again(self.do(1, 30)), made)

    def test_units_and_rolls_share_that_ten(self):
        a, c = ONE[0], FIVE[0]
        b = bot({a: 1}, world({a: ["X"], c: ["X"]}), gold=27, copied=self.do(1, 30))
        self.assertIn(c, offer(b, [c], keep=30 + shop.ROLL - 2))
        self.assertEqual(b.gold, 22)
        self.assertTrue(b.again(b.do))
        b.gold -= shop.ROLL
        b.rolls = 1
        self.assertFalse(b.again(b.do))
        self.assertGreaterEqual(b.gold, 20)

    def test_nearly_out_in_stage_4_rolls_on(self):
        for hp, on in ((20, True), (21, False)):
            b = bot({ONE[0]: 1}, gold=14, hp=hp)
            self.assertEqual(b.again(self.do(0, 10)), on)
        b = bot({ONE[0]: 1}, gold=11, hp=20)
        self.assertFalse(b.again(self.do(0, 10)))                              # beyond the copied rolls the copied gold stays, as today

    def test_a_three_star_with_more_than_fifty_rolls_on(self):
        for gold, on in ((52, True), (51, False)):
            b = bot({ONE[0]: 1}, gold=gold)
            b.climb = lambda: 1
            self.assertEqual(b.again(self.do(0, 10)), on)

    def test_rolls_still_to_come_are_those_it_would_make(self):
        for gold, rolls in ((50, 3), (24, 2), (21, 0)):
            b = bot({ONE[0]: 1}, gold=gold, copied=self.do(3, 30))
            self.assertEqual(b.to_come(gold), rolls)


class Whole(unittest.TestCase):
    def play(self, on, cls=planboard, **more):
        g = [game(i) for i in range(season.ENOUGH)]
        table = {u: [("X", "Y")[k % 2]] for k, u in enumerate(sorted(PRICE))}
        eye = season.Eye(model(None, {f"{t} {n}": 2 for t in STEPS for n in (2, 3, 4)}), table)
        t = teacher(games(), debt=False)
        w = planboard.World(g, PRICE, eye, plan=STEPS if on else None, **more) if cls is planboard else season.World(g, PRICE, eye)
        return cls.play(w, [start([[u, 1, []] for u in ONE[:3]])] * 6, t, lambda f: [(.5, None)] * len(f), 3)

    def test_off_is_the_old_game(self):
        old, off = self.play(False, copybot), self.play(False)
        self.assertEqual([x.log for x in off], [x.log for x in old])
        self.assertNotEqual([x.log for x in self.play(True)], [x.log for x in old])

    def test_on_twice_is_the_same_game_and_never_owes_gold(self):
        a, b = self.play(True), self.play(True)
        self.assertEqual([x.log for x in a], [x.log for x in b])
        for x in a:
            for r in x.log:
                self.assertGreaterEqual(r["gold"], 0)
                self.assertLessEqual(r["on"], 10)

    def test_with_gloves_it_works_and_with_locked_units_it_is_refused(self):
        self.assertTrue(self.play(True, gloves=True))
        with self.assertRaises(ValueError):
            self.play(True, keys=mock.Mock(units=set()))

    def test_no_round_has_more_rolls_than_copied(self):
        made = []
        real = planboard.Bot.finish

        def look(b, keep):
            made.append((b.rolls, b.do["rolls"], b.climb(), b.teach.set.get("empty")))
            return real(b, keep)
        with mock.patch.object(planboard.Bot, "finish", look):
            self.play(True)
        self.assertTrue(made)
        for rolls, copied, climb, empty in made:
            if not climb and not empty:
                self.assertLessEqual(rolls, copied)


if __name__ == "__main__":
    unittest.main()
