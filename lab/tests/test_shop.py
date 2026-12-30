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


class Unlocked(unittest.TestCase):
    """Units that must be unlocked first. Riot's 19.1 notes give the rules; what they give without a number stays a range."""
    def by_hand(self, level, cost, need, gold, own, weight, room, fresh=False):
        def go(g, have, first):
            if have == need:
                return 1.0
            if g < shop.ROLL + cost:
                return 0.0
            gift = first and fresh
            out = 0.0
            for slots in itertools.product((0, 1), repeat=shop.SLOTS - gift):
                p, k = 1.0, int(gift)
                for s in slots:
                    q = shop.unlocked_slot(level, cost, own + have + k, weight(own + have), room)
                    p *= q if s else 1 - q
                    k += s
                b = min(k, need - have, (g - shop.ROLL) // cost)
                out += p * go(g - shop.ROLL - b * cost, have + b, False)
            return out
        return go(gold, 0, True)

    def test_one_slot_with_and_without_room_taken(self):
        c, full = 3, shop.REGULAR[3] * (1 - shop.TAKEN[3])
        self.assertAlmostEqual(shop.unlocked_slot(8, 4, room=False), shop.ODDS[8][c] / full)
        self.assertAlmostEqual(shop.unlocked_slot(8, 4, room=True), shop.ODDS[8][c] / (full + 1))
        self.assertAlmostEqual(shop.unlocked_slot(8, 4, 5, room=False), shop.ODDS[8][c] / full / 2)
        self.assertEqual(shop.unlocked_slot(8, 4, 10), 0)
        self.assertEqual(shop.unlocked_slot(8, 4, weight=0), 0)

    def test_both_ends_by_hand(self):
        r = shop.unlocked(8, 4, 2, 16, players=1)
        self.assertAlmostEqual(r["low"], self.by_hand(8, 4, 2, 16, 0, lambda h: 1 if h else .2, True), 12)
        self.assertAlmostEqual(r["high"], self.by_hand(8, 4, 2, 16, 0, lambda h: 1, False), 12)

    def test_once_owned_only_the_room_question_is_left(self):
        r = shop.unlocked(8, 4, 2, 16, own=1)
        self.assertAlmostEqual(r["low"], self.by_hand(8, 4, 2, 16, 1, lambda h: 1, True), 12)
        self.assertAlmostEqual(r["high"], self.by_hand(8, 4, 2, 16, 1, lambda h: 1, False), 12)
        self.assertNotIn("fades", r["open"])
        self.assertIn("fades", shop.unlocked(8, 4, 2, 16)["open"])

    def test_the_sure_copy(self):
        r = shop.unlocked(3, 4, 1, 6, fresh=True)                     # level 3 has no 4-costs, but the promised copy comes
        self.assertEqual((r["low"], r["high"]), (1, 1))
        self.assertEqual(shop.unlocked(8, 4, 1, 5, fresh=True)["high"], 0)      # a roll and the unit cost 6
        r = shop.unlocked(8, 4, 2, 16, fresh=True)
        self.assertAlmostEqual(r["low"], self.by_hand(8, 4, 2, 16, 0, lambda h: 1 if h else .2, True, True), 12)
        self.assertEqual(shop.unlocked(8, 4, 1, 50, others=10, players=2, fresh=True)["high"], 0)       # no copy left
        self.assertRaises(ValueError, shop.unlocked, 8, 4, 1, 50, own=1, fresh=True)

    def test_few_players_past_three_copies_has_no_low_end(self):
        r = shop.unlocked(8, 4, 3, 50, own=3, players=1)
        self.assertIsNone(r["low"])
        self.assertIsNotNone(r["high"])
        self.assertIn("rarer", r["open"])
        r = shop.unlocked(8, 4, 4, 50, own=1, players=3)
        self.assertIsNone(r["low"])
        self.assertEqual(r["third"], tuple(shop.unlocked(8, 4, 2, 50, own=1, players=3)[k] for k in ("low", "high")))
        for known in (shop.unlocked(8, 4, 3, 50, own=3, players=4), shop.unlocked(7, 3, 3, 50, own=3, players=1),
                      shop.unlocked(8, 4, 2, 50, own=1, players=1)):
            self.assertIsNotNone(known["low"])
            self.assertIsNone(known["third"])

    def test_copies_are_shared_by_those_who_unlocked(self):
        self.assertLess(shop.unlocked(8, 4, 1, 30, others=4, players=2)["high"], shop.unlocked(8, 4, 1, 30, players=2)["high"])
        self.assertRaises(ValueError, shop.unlocked, 8, 4, 1, 30, others=1, players=1)
        for players in (0, 9):
            self.assertRaises(ValueError, shop.unlocked, 8, 4, 1, 30, players=players)

    def test_above_five_gold(self):
        self.assertEqual(shop.unlocked_slot(9, 7, 9), 0)                                   # nine copies
        self.assertAlmostEqual(shop.unlocked_slot(9, 7), shop.unlocked_slot(9, 5))
        self.assertEqual(shop.unlocked(9, 7, 1, 8)["high"], 0)                             # it costs 7 and the roll 2
        self.assertIn("odds", shop.unlocked(9, 7, 1, 20)["open"])
        self.assertRaises(ValueError, shop.unlocked_slot, 9, 6)

    def test_low_is_never_above_high(self):
        for own, need, players in itertools.product((0, 1, 2), (1, 2), (1, 4)):
            if own + need <= 3:
                r = shop.unlocked(8, 5, need, 40, own=own, players=players)
                self.assertLessEqual(r["low"], r["high"])

    def test_plans_say_the_range_and_what_is_not_known(self):
        w = [{"cost": 4, "need": 2, "players": 2, "others": 1}]
        rows = shop.plans(8, 0, 40, w)
        r = shop.unlocked(8, 4, 2, 40, others=1, players=2)
        self.assertEqual(rows[0]["each"], [(r["low"], r["high"])])
        text = shop.say(rows, w)
        self.assertIn(f"{100 * r['low']:.0f} to {100 * r['high']:.0f}%", text)
        for x in ("how fast it fades", "room", "not known"):
            self.assertIn(x, text)
        self.assertNotIn("Regular units only", text)
        w = [{"cost": 4, "need": 3, "own": 2, "players": 1}]
        text = shop.say(shop.plans(8, 0, 40, w), w)
        self.assertIn("at most", text)
        self.assertIn("how much rarer", text)
        w = [{"cost": 4, "need": 1, "players": 1, "fresh": True}]
        self.assertEqual({r["wait"] for r in shop.plans(8, 0, 40, w)}, {0})                # the sure copy is in the next shop
        self.assertRaises(ValueError, shop.plans, 8, 0, 40, [w[0], {"cost": 3, "need": 1}])
        self.assertIn("Regular units only", shop.say(shop.plans(8, 0, 40, [{"cost": 4, "need": 1}]), [{"cost": 4, "need": 1}]))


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
