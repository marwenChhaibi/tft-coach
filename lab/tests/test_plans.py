"""The simple plans on made-up games."""
import unittest

from tftlab import copybot, plans, season, shop
from tests.test_copybot import games, teacher
from tests.test_hurt import CHEAP, DEAR, board, fight, world
from tests.test_season import PRICE, start

T = teacher(games(), hurt=True)
DO = {"buys": 9, "up": 2, "rolls": 7, "keep": 3, "spare": 4}


def seat(kind, label="3-2", me=None, **more):
    s = plans.KINDS[kind](world(), start(me or board(CHEAP[:4])), {"teacher": T, "kind": kind}, "1")
    s.coming = label
    for k, v in {"level": 5, "xp": 0, "gold": 60, "hp": 80, **more}.items():
        setattr(s, k, v)
    return s


class Levels(unittest.TestCase):
    def test_the_level_that_is_due(self):
        self.assertEqual([plans.due(r) for r in ("2-1", "2-3", "2-5", "3-1", "3-2", "3-6", "3-7", "4-1", "4-2", "4-7", "5-1", "7-1")],
                         [4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9])

    def test_on_time_buys_up_to_the_level_when_ten_gold_is_left(self):
        need = shop.level_price(5, 0, 6)[0]
        self.assertEqual(seat("on time", gold=need + 10).buys(dict(DO)), need // shop.XP_BUY)
        self.assertEqual(seat("on time", gold=need + 9).buys(dict(DO)), 0)

    def test_a_missed_level_is_bought_later(self):
        self.assertGreater(seat("on time", "3-3").buys(dict(DO)), 0)

    def test_saves_for_8_buys_nothing_before_4_2(self):
        self.assertEqual(seat("saves for 8", "3-7", gold=200).buys(dict(DO)), 0)
        self.assertEqual(seat("saves for 8", "4-2", level=7, gold=100).buys(dict(DO)), shop.level_price(7, 0, 8)[0] // shop.XP_BUY)

    def test_the_copied_rolls_and_experience_are_not_used(self):
        do = dict(DO)
        seat("on time", level=6).buys(do)
        self.assertEqual((do["buys"], do["up"], do["rolls"]), (0, 0, 0))
        self.assertEqual(do["spare"], DO["spare"])


class Rolls(unittest.TestCase):
    def test_none_before_4_2(self):
        for kind in ("on time", "saves for 8"):
            self.assertFalse(seat(kind, "4-1", gold=300).again(dict(DO)))

    def test_down_to_the_floor_for_the_health(self):
        for hp, floor in ((39, 4), (59, 10), (60, 20)):
            s = seat("on time", "4-2", level=8, hp=hp)
            s.gold = floor + shop.ROLL
            self.assertTrue(s.again(dict(DO)))
            s.gold -= 1
            self.assertFalse(s.again(dict(DO)))

    def test_stage_5_saves_for_9_unless_in_danger(self):
        self.assertEqual(plans.at_eight("5-2", 8, 80), plans.NEVER)
        self.assertEqual(plans.at_eight("5-2", 8, 39), 4)
        self.assertEqual(plans.at_eight("5-2", 9, 80), 10)
        self.assertEqual(plans.at_eight("6-1", 8, 80), 10)
        self.assertEqual(plans.at_eight("4-5", 8, 80), 50)


class ForThree(unittest.TestCase):
    def reroll(self, unit, n, label="3-2", **more):
        s = seat("reroll", label, **more)
        s.own.clear()
        s.own[unit], s.main = n, unit
        return s

    def test_it_picks_the_cheap_unit_with_most_copies(self):
        s = seat("reroll")
        s.own.clear()
        s.own.update({CHEAP[0]: 2, CHEAP[1]: 4, DEAR[0]: 6 if PRICE[DEAR[0]] > 3 else 1})
        s.pick("3-1")
        self.assertIsNone(s.main)
        s.own.clear()
        s.own.update({CHEAP[0]: 2, CHEAP[1]: 4})
        s.pick("3-2")
        self.assertEqual(s.main, CHEAP[1])

    def test_stays_at_its_level_until_nine_copies_or_stage_6(self):
        u = CHEAP[0]
        stay = PRICE[u] + 4
        self.assertEqual(self.reroll(u, 6).goal("4-2"), stay)
        self.assertEqual(self.reroll(u, 9).goal("4-2"), 8)
        self.assertEqual(self.reroll(u, 6).goal("6-1"), 9)

    def test_its_floors(self):
        s = self.reroll(CHEAP[0], 6)
        self.assertEqual([s.floor(r) for r in ("3-1", "3-2", "3-3", "4-1", "4-2")], [50, 30, 50, 35, 50])
        s.hp = 30
        self.assertEqual((s.floor("3-3"), s.floor("4-2")), (50, 4))

    def test_only_its_unit_goes_to_three_stars_and_is_never_sold_as_spare(self):
        s = self.reroll(CHEAP[0], 4)
        s.own[CHEAP[1]] = 4
        self.assertTrue(s.wanted(CHEAP[0], set()))
        self.assertFalse(s.goes(CHEAP[1]))
        self.assertNotIn(CHEAP[0], s.spare(set()))
        self.assertIn(CHEAP[1], s.spare(set()))


class Lobby(unittest.TestCase):
    def test_two_seats_each_to_the_end_and_twice_the_same(self):
        kinds = [k for k in plans.KINDS for _ in "ab"]
        eight = [[start(board(CHEAP[:4])) for _ in kinds]] * 3
        a, b = ([[(type(s), s.place, len(s.log)) for s in t] for t in plans.lobbies(world(), eight, T, kinds, fight, 3)] for _ in "ab")
        self.assertEqual(a, b)
        for t in a:
            self.assertEqual(sorted(x[1] for x in t), list(range(1, 9)))
            self.assertEqual([x[0] for x in t], [plans.KINDS[k] for k in kinds])
