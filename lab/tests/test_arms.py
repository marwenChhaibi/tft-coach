"""Two choices from one spot, on made-up games: does each forced part do exactly what its question says, and nothing else?"""
import collections
import unittest

from tests.test_copybot import games, teacher
from tests.test_sameluck import HALF, world
from tests.test_season import PRICE, UNITS, game, round_
from tftlab import arms, season, shop

DEAR = next(u for u in UNITS if PRICE[u] == 4)


def one(at="3-2", gold=60, before=50, hp=70, lvl=5, xp=0, won=None, streak=0, i=0):
    """A made-up game with one spot of interest: the shop of `at` opens on `gold`, after a run of `streak` wins or losses."""
    g = game(i)
    n = next(n for n, r in enumerate(g["rounds"]) if r["r"] == at)
    me, rounds = g["rounds"][0]["me"], g["rounds"]
    past = [k for k, r in enumerate(rounds[:n]) if r["kind"] == "PVP"]
    for k, m in enumerate(past):
        run = k >= len(past) - abs(streak)
        rounds[m] = round_(rounds[m]["r"], me, won=(streak > 0) if run else (streak < 0) if streak else k % 2)
    rounds[n - 1] = {**rounds[n - 1], "gold": before, "lvl": lvl, "xp": xp}
    level, left = season.experience(lvl, xp, shop.FREE_XP)
    rounds[n] = {**round_(at, me, hp=hp, gold=gold, lvl=level, xp=left, won=0), "won": rounds[n]["won"] if won is None else won}
    if rounds[n]["kind"] == "PVP" and rounds[n]["won"] == 1:
        rounds[n]["gold"] += 1                                              # recorded after the fight, with the gold of the win
    return g


def play(question, side, g=None, at="3-2", lucks=3, hurt=True, w=None, fight=HALF, **more):
    g = g or one(at, **more)
    q = {**arms.QUESTIONS[question]}
    s = arms.start(g, at, PRICE, q)
    return arms.play(w or world(hurt), [s], teacher(games(), debt=False, hurt=hurt), fight, 7, lucks, question, side, DEAR)


class Spots(unittest.TestCase):
    def test_opening_gold_is_what_the_shop_opened_on(self):
        s = arms.start(one(gold=43), "3-2", PRICE, arms.QUESTIONS[2])
        self.assertEqual((s["opens"]["gold"], s["round"]["r"], s["round"]["hp0"]), (43, "3-2", 70))
        spent = one(gold=43)
        r = next(r for r in spent["rounds"] if r["r"] == "3-2")
        r.update(rolls=4, gold=r["gold"] - 8 - 3, bench=[[next(u for u in UNITS if PRICE[u] == 3), 1, []]])
        self.assertEqual(arms.start(spent, "3-2", PRICE, arms.QUESTIONS[2])["opens"]["gold"], 43)

    def test_who_fits(self):
        fits = lambda q, at, **m: at in arms.fits(q, one(at, **m), PRICE)
        self.assertTrue(fits(2, "4-2", gold=34))
        self.assertFalse(fits(2, "4-2", gold=33))
        self.assertTrue(fits(1, "4-2", gold=40))
        self.assertFalse(fits(1, "4-2", gold=39))
        self.assertTrue(fits(8, "3-3", gold=19))
        self.assertFalse(fits(8, "3-5", gold=60))                           # only the first three rounds of the stage
        self.assertTrue(fits(9, "4-2", hp=21))
        self.assertFalse(fits(9, "4-2", hp=20))
        self.assertTrue(fits(4, "3-2", streak=3))
        self.assertFalse(fits(4, "3-2", streak=2))
        self.assertFalse(fits(4, "3-2", streak=-4))
        self.assertTrue(fits(17, "3-2", streak=-3))
        self.assertTrue(fits(7, "3-2", streak=-2, lvl=5, xp=0, gold=20))    # 20 needed, 2 free: 18 are five buys
        self.assertFalse(fits(7, "3-2", streak=-2, lvl=5, xp=0, gold=19))
        self.assertFalse(fits(7, "3-3", streak=-2, gold=60))
        self.assertTrue(fits(11, "3-2", streak=2, gold=60))
        self.assertFalse(fits(11, "3-2", streak=1, gold=60))

    def test_no_fight_against_monsters_is_forced(self):
        self.assertNotIn("2-7", arms.fits(4, one("2-7", streak=4), PRICE))

    def test_one_spot_a_game_and_the_same_for_twins(self):
        for a, b in ((5, 14), (11, 15), (2, 2)):
            g = [one("4-1", streak=3, gold=60, i=i) for i in range(12)]
            x, y = ({k["id"]: arms.pick(q, k, PRICE) for k in g} for q in (a, b))
            self.assertEqual(x, y)
        self.assertGreater(len({arms.pick(5, one("4-1", i=i), PRICE) for i in range(30)}), 3)


class Forced(unittest.TestCase):
    def test_another_name_changes_nothing(self):
        x, y = play(12, "x"), play(12, "y")
        self.assertEqual([(a.log, a.place, a.own) for a in x], [(a.log, a.place, a.own) for a in y])
        self.assertNotEqual(type(x[0]), type(y[0]))

    def test_other_luck_is_other_luck_and_the_same_start(self):
        x, y = play(3, "x", lucks=8), play(3, "y", lucks=8)
        self.assertEqual({a.opened for a in x}, {a.opened for a in y})
        self.assertNotEqual([a.log for a in x], [a.log for a in y])
        self.assertEqual([a.log for a in x], [a.log for a in play(12, "x", lucks=8)])

    def test_thirty_gold_less_and_twenty_health_less(self):
        self.assertEqual([play(1, s)[0].opened for s in "xy"], [(60, 70), (30, 70)])
        self.assertEqual([play(9, s)[0].opened for s in "xy"], [(60, 50), (60, 70)])

    def test_buys_nothing(self):
        for a in play(2, "x"):
            self.assertEqual((a.log[0]["r"], a.log[0]["rolls"], a.log[0]["lvl"]), ("3-2", 0, 5))
            self.assertEqual(a.spent, 0)
            self.assertGreaterEqual(a.kept, 60)                             # giving up a third star may add some

    def test_spends_the_purse_and_nothing_more(self):
        for q, purse in ((2, 34), (8, 19), (13, 29)):
            for a, b in zip(play(q, "x"), play(q, "y")):
                self.assertIn(a.kept - b.kept, (purse - 1, purse))
                self.assertEqual(b.spent, a.kept - b.kept)
                self.assertEqual(b.log[0]["lvl"], a.log[0]["lvl"])
                self.assertGreater(sum(PRICE[u] * n for u, n in b.first_own.items()) + 2 * b.log[0]["rolls"],
                                   sum(PRICE[u] * n for u, n in a.first_own.items()))

    def test_one_level_and_only_this_round(self):
        for q in (7, 11, 15):
            for a, b in zip(play(q, "x", streak=2), play(q, "y", streak=2)):
                self.assertEqual((a.log[0]["lvl"], b.log[0]["lvl"]), (5, 6))
                self.assertEqual((a.levelled, b.levelled), (0, 20))         # 18 missing: five buys of four

    def test_level_is_bought_even_when_the_bot_would_have_spent_the_gold(self):
        for b in play(7, "y", gold=20, lucks=10):
            self.assertEqual(b.log[0]["lvl"], 6)

    def test_the_fight_goes_as_said(self):
        for q, x, y in ((4, 0, 1), (17, 1, 0)):
            for a, b in zip(play(q, "x", streak=3), play(q, "y", streak=3)):
                self.assertEqual((a.log[0]["r"], a.log[0]["won"], b.log[0]["won"]), ("3-2", x, y))
                self.assertEqual(a.log[0]["board"], b.log[0]["board"])
        some = [a.log[1]["won"] for a in play(4, "y", streak=3, lucks=40) if len(a.log) > 1]
        self.assertEqual(set(some), {0, 1})                                 # the next one is open again

    def test_interest_is_what_the_rules_pay(self):
        for q, y in ((5, 5), (14, 4)):
            self.assertEqual([arms.measure(q, a) for a in play(q, "x")], [5] * 3)
            self.assertEqual([arms.measure(q, a) for a in play(q, "y")], [y] * 3)


class Cards(unittest.TestCase):
    def test_twenty_rolls_and_nothing_bought(self):
        for q in (6, 10, 16):
            for side in "xy":
                for a in play(q, side):
                    self.assertEqual((sum(a.shown.values()), a.gold), (100, 0))
                    self.assertEqual(a.level, dict(arms.QUESTIONS[q][side])["level"])
                    self.assertEqual(a.own, season.copies(one()["rounds"][0]["me"], PRICE))

    def test_the_odds_of_the_table(self):
        shows = lambda q, side, c: sum(n for a in play(q, side, lucks=300) for u, n in a.shown.items() if PRICE[u] == c) / 30000
        self.assertAlmostEqual(shows(16, "x", 1), shop.ODDS[5][0], delta=.012)
        self.assertAlmostEqual(shows(16, "y", 1), shop.ODDS[8][0], delta=.012)
        self.assertAlmostEqual(shows(10, "y", 5), shop.ODDS[9][4], delta=.012)

    def test_rivals_hold_none_or_six(self):
        x, y = play(6, "x"), play(6, "y")
        self.assertEqual({a.away[DEAR] for a in x}, {0})
        self.assertEqual({a.away[DEAR] for a in y}, {6})
        rest = lambda a: {u: n for u, n in a.away.items() if u != DEAR and n}
        self.assertEqual([rest(a) for a in x], [rest(a) for a in y])
        self.assertEqual(arms.measure(6, x[0], PRICE, DEAR), x[0].shown[DEAR])


class Measures(unittest.TestCase):
    def test_the_next_rounds_are_played_ones(self):
        self.assertEqual(arms.after_("3-2", 5), ["3-3", "3-5", "3-6", "3-7", "4-1"])
        self.assertEqual(arms.after_("2-6", 5), ["2-7", "3-1", "3-2", "3-3", "3-5"])
        self.assertEqual(arms.after_("3-3", 1), ["3-5"])

    def lone(self, q, at, hps, incomes=(), place=None, hp=70):
        a = arms.Arm.__new__(arms.Arm)
        a.at, a.opened, a.hps, a.incomes, a.place = at, (60, hp), dict(hps), {k: v for k, v in incomes}, place
        return arms.measure(q, a, PRICE, DEAR)

    def test_health_lost_to_the_end_of_the_stage(self):
        self.assertEqual(self.lone(2, "4-2", {"4-2": 60, "4-3": 55, "4-6": 50, "5-1": 20}), 20)
        self.assertEqual(self.lone(2, "4-2", {"4-2": 60, "4-3": -4}, place=8), 70)       # out: everything they had
        self.assertEqual(self.lone(2, "4-2", {"4-2": 60, "4-6": 50, "5-1": -3}, place=7), 20)
        self.assertEqual(self.lone(4, "3-2", {"3-2": 60, "3-3": 55, "3-5": 50, "3-6": 40, "3-7": 35, "4-1": 9}), 35)

    def test_gold_over_the_next_five(self):
        got = [(k, (n, 10 * n)) for n, k in enumerate(("3-3", "3-5", "3-6", "3-7", "4-1", "4-2"), 1)]
        self.assertEqual(self.lone(15, "3-2", {}, got), 1 + 2 + 3 + 4 + 5)
        self.assertEqual(self.lone(7, "3-2", {}, got), 150)
        self.assertIsNone(self.lone(7, "3-2", {}, got[:4], place=8))        # out before the fifth
        self.assertEqual(self.lone(7, "2-6", {}, [("2-7", (0, 1)), ("3-1", (0, 1)), ("3-2", (0, 1)), ("3-3", (0, 1)), ("3-5", (0, 1))]), 5)

    def test_the_place_is_the_place(self):
        for q in (1, 3, 9, 12):
            for a in play(q, "x"):
                self.assertTrue(1 <= arms.measure(q, a) <= 8)

    def test_stopping_early_changes_no_number(self):
        for q, m in ((2, {}), (8, {}), (4, {"streak": 3}), (7, {"streak": -2}), (15, {"streak": 2})):
            for side in "xy":
                short = play(q, side, lucks=12, **m)
                old, arms.STOP = arms.STOP, False
                try:
                    whole = play(q, side, lucks=12, **m)
                finally:
                    arms.STOP = old
                self.assertEqual([arms.measure(q, a) for a in short], [arms.measure(q, a) for a in whole])
                self.assertLess(sum(len(a.log) for a in short), sum(len(a.log) for a in whole))


class Fights(unittest.TestCase):
    def test_the_same_fight_is_asked_once(self):
        asked = []

        def fight(some):
            asked.extend(some)
            return [(.4, None)] * len(some)
        once = arms.Once(fight)
        a, b = ("3-2", [[UNITS[0], 1, []]], [[UNITS[1], 1, []]], 5, 5), ("3-3", [[UNITS[0], 1, []]], [[UNITS[1], 1, []]], 5, 5)
        self.assertEqual(once([a, b, a]), [(.4, None)] * 3)
        once([b, a])
        self.assertEqual(len(asked), 2)

    def test_a_model_that_says_the_health_lost(self):
        """The slow model's kind of answer: chance and health of a defeat."""
        for q in arms.QUESTIONS:
            for side in "xy":
                fight = lambda some: [(.5, 9.)] * len(some)
                for a in play(q, side, fight=fight, streak=-3 if q in (7, 17) else 3):
                    arms.measure(q, a, PRICE, DEAR)
        a = play(4, "x", fight=lambda some: [(.5, 9.)] * len(some), streak=3)[0]
        self.assertEqual(a.hps["3-2"], 70 - 9)


class Range(unittest.TestCase):
    def test_spot_first_then_players(self):
        rows = {"a": [1, 3], "b": [5], "c": [None, 7]}
        mean, low, high = arms.spread(rows, {"a": "p", "b": "p", "c": "q"}, 1, times=400)
        self.assertAlmostEqual(mean, (2 + 5 + 7) / 3)
        self.assertEqual((low, high), (3.5, 7))


if __name__ == "__main__":
    unittest.main()
