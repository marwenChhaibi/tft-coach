import itertools
import unittest

from tftcoach import tempo
from tftlab import patches, shop, shop_check


def by_hand(level, cost, need, gold, own=0):
    """Every path written out, one slot at a time: slow, and shares no code with `hit` but `slot`."""
    def go(g, have):
        if have == need:
            return 1.0
        if g < shop.ROLL + cost:
            return 0.0
        out = 0.0
        for slots in itertools.product((0, 1), repeat=shop.SLOTS):
            p, k = 1.0, 0
            for s in slots:
                q = shop.slot(level, cost, own + have + k)
                p *= q if s else 1 - q
                k += s
            b = min(k, need - have, (g - shop.ROLL) // cost)
            out += p * go(g - shop.ROLL - b * cost, have + b)
        return out
    return go(gold, 0)


class Tables(unittest.TestCase):
    def test_odds_add_up(self):
        for level, row in shop.ODDS.items():
            self.assertAlmostEqual(sum(row), 1, 7, level)

    def test_same_experience_table_as_the_app(self):
        self.assertEqual(shop.XP_NEXT, tempo.XP_NEXT)

    def test_stale_after_a_patch(self):
        self.assertFalse(shop.stale("19.2"))
        self.assertTrue(shop.stale("19.3"))
        self.assertEqual(shop.SOURCE["patch"], patches.TABLE[-1][0], "new patch: check the shop numbers, then SOURCE")

    def test_regular_units_and_the_rest_fill_the_cost(self):
        full = [shop.REGULAR[c] * shop.slot(8, c + 1) * (1 - shop.TAKEN[c]) for c in range(5)]
        for c, x in enumerate(full):
            self.assertAlmostEqual(x + shop.ODDS[8][c] * shop.LOCKED[c], shop.ODDS[8][c])


class Shops(unittest.TestCase):
    def test_no_copy_left(self):
        self.assertEqual(shop.slot(8, 4, 10), 0)
        self.assertEqual(shop.slot(8, 4, 12), 0)
        self.assertEqual(shop.hit(8, 4, 1, 100, own=4, others=6)["chance"], 0)

    def test_never_more_than_the_copies_left(self):
        p = shop.shown(8, 4, 8)
        self.assertAlmostEqual(sum(p), 1)
        self.assertGreater(p[2], 0)
        self.assertEqual(p[3:], (0, 0, 0))

    def test_odds_the_level_does_not_have(self):
        self.assertEqual(shop.slot(5, 5), 0)
        for bad in (lambda: shop.slot(12, 1), lambda: shop.slot(8, 6), lambda: shop.hit(8, 4, 1, -1)):
            self.assertRaises(ValueError, bad)


class Hit(unittest.TestCase):
    def test_same_as_by_hand(self):
        for case in ((8, 4, 1, 12), (8, 4, 2, 16), (7, 3, 3, 15), (6, 2, 2, 12)):
            self.assertAlmostEqual(shop.hit(*case)["chance"], by_hand(*case), 12, case)

    def test_one_roll(self):
        p = shop.hit(8, 4, 1, 7)                       # 7 gold: one roll and the unit, no second one
        self.assertAlmostEqual(p["chance"], 1 - (1 - shop.slot(8, 4)) ** 5)
        self.assertEqual(p["rolls"], 1)

    def test_too_little_gold_does_not_roll(self):
        p = shop.hit(8, 4, 1, 5)
        self.assertEqual((p["chance"], p["rolls"], p["gold"]), (0, 0, 5))

    def test_keep_is_kept(self):
        p = shop.hit(8, 4, 9, 60, keep=50)
        self.assertGreaterEqual(p["gold"], 50)
        self.assertEqual(shop.hit(8, 4, 1, 20, keep=50)["gold"], 20)

    def test_nothing_needed(self):
        self.assertEqual(shop.hit(8, 4, 0, 30), {"chance": 1, "bought": [1], "gold": 30, "rolls": 0})

    def test_adds_up_and_moves_the_right_way(self):
        p = shop.hit(8, 4, 3, 50)
        self.assertAlmostEqual(sum(p["bought"]), 1)
        self.assertLess(p["chance"], shop.hit(8, 4, 3, 60)["chance"])
        self.assertGreater(p["chance"], shop.hit(8, 4, 3, 50, others=3)["chance"])
        self.assertGreater(p["chance"], shop.hit(7, 4, 3, 50)["chance"])

    def test_gold_is_accounted_for(self):
        p = shop.hit(8, 4, 3, 50)
        copies = sum(k * x for k, x in enumerate(p["bought"]))
        self.assertAlmostEqual(p["gold"] + 2 * p["rolls"] + 4 * copies, 50)


class Rolldown(unittest.TestCase):
    def test_agrees_with_the_exact_one(self):
        for level, cost, need, gold in ((8, 4, 2, 40), (7, 3, 3, 40), (6, 2, 4, 30)):
            a = shop.hit(level, cost, need, gold)
            b = shop.rolldown(level, [{"cost": cost, "need": need}], gold)
            self.assertAlmostEqual(a["chance"], b["all"], delta=.015)
            self.assertAlmostEqual(a["gold"], b["gold"], delta=.4)

    def test_several_units(self):
        r = shop.rolldown(8, [{"cost": 4, "need": 2}, {"cost": 4, "need": 2}, {"cost": 3, "need": 1}], 50)
        self.assertLessEqual(r["all"], min(r["each"]))
        self.assertGreaterEqual(r["any"], max(r["each"]))
        self.assertRaises(ValueError, shop.rolldown, 8, [], 50)


class Gold(unittest.TestCase):
    def test_income(self):
        self.assertEqual([shop.income(g) for g in (0, 9, 10, 49, 50, 90)], [5, 5, 6, 9, 10, 10])
        self.assertEqual([shop.streak_gold(s) for s in (0, 1, 2, 4, 5, 6, 9, -1, -3, -6)], [0, 0, 1, 1, 2, 3, 3, 0, 1, 3])

    def test_level_price(self):
        self.assertEqual(shop.level_price(7, 0, 8), (60, 0))
        self.assertEqual(shop.level_price(6, 2, 7), (36, 2))       # 34 missing: nine buys, 2 left over
        self.assertEqual(shop.level_price(7, 0, 7), (0, 0))
        self.assertEqual(shop.level_price(6, 0, 8), (96, 0))
        self.assertRaises(ValueError, shop.level_price, 10, 0, 11)

    def test_wait(self):
        self.assertEqual(shop.wait(7, 0, 50, 2), (7, 4, 70))
        self.assertEqual(shop.wait(7, 58, 28, 1), (8, 0, 35))      # the free experience of a round levels you

    def test_plans(self):
        rows = shop.plans(7, 0, 50, [{"cost": 4, "need": 3}])
        self.assertEqual([(r["wait"], r["level"], r["up"]) for r in rows],
                         [(0, 7, 0), (0, 8, None), (1, 7, 0), (1, 8, 60), (2, 7, 0), (2, 8, 56)])
        self.assertIsNone(rows[1]["all"])
        text = shop.say(rows, [{"cost": 4, "need": 3}])
        self.assertIn("not enough gold", text)
        self.assertIn("Fights are not in it", text)

    def test_plans_for_two_units(self):
        rows = shop.plans(8, 0, 50, [{"cost": 4, "need": 1}, {"cost": 3, "need": 1}], rounds=0, n=500)
        self.assertEqual(len(rows[0]["each"]), 2)


class Check(unittest.TestCase):
    """The checker on small made-up games."""
    def game(self, **b):
        a = {"level": 7, "gold": 50, "kind": "PVP", "outcome": "victory", "rolls": 1, "xp_buys": 0, "own": [("A", 2)],
             "slots": []}
        return [a, dict(a, rolls=0, gold=61, **b)]

    def test_quiet_round(self):
        self.assertEqual(list(shop_check.quiet([self.game()])), [(10, 10, 1)])
        self.assertEqual(list(shop_check.quiet([self.game(own=[])])), [])

    def test_only_rolled_full_shops_and_bought_copies_count(self):
        s = [[("A", True)] + [("B", False)] * 4, [("A", False)] * 5, [("A", False)] * 4]
        self.assertEqual([(l, own["A"], len(x)) for l, own, x in shop_check.rolled([self.game(slots=s)])], [(7, 4, 5)])
        self.assertEqual(list(shop_check.rolled([self.game(slots=s, level=8)])), [])


if __name__ == "__main__":
    unittest.main()
