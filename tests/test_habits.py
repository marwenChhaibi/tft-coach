import unittest

from tftcoach import habits, report
from tests.test_academy import rnd, timeline

WEEK = 7 * 86400
MON = 1765756800          # Mon 15 Dec 2025 00:00 UTC


def name(x):
    return x


def game(bank, place, ts=MON, bench=None):
    rs = [rnd("2-1", gold=10, bench=bench), rnd("3-1", gold=65 if bank else 20, hp_end=90)]
    t = timeline(rs, placement=place)
    t["started_at"] = ts
    return t


class HabitsTest(unittest.TestCase):
    def test_gap_and_rank(self):
        gs = [game(True, p) for p in (6, 7, 8, 5, 6)] + [game(False, p) for p in (1, 2, 3, 4, 2, 3)]
        h = habits.habits(gs, {}, name)
        bank = next(x for x in h["habits"] if x["key"] == "bank")
        self.assertEqual((bank["hit"], bank["games"]), (5, 11))
        self.assertAlmostEqual(bank["place_with"], 6.4)
        self.assertAlmostEqual(bank["place_without"], 2.5)
        self.assertAlmostEqual(bank["gap"], 3.9)
        self.assertAlmostEqual(bank["per_game"], 3.9 * 5 / 11)
        self.assertEqual(h["habits"][0]["key"], "bank")         # the only habit with a gap ranks first

    def test_too_few_games_no_gap(self):
        h = habits.habits([game(True, 8)] + [game(False, 2)] * 6, {}, name)
        bank = next(x for x in h["habits"] if x["key"] == "bank")
        self.assertIsNone(bank["gap"])
        self.assertIsNone(bank["per_game"])
        self.assertEqual(bank["share"], 1 / 7)

    def test_held_counts_only_games_with_item_bench(self):
        idle = [("C", 1)]
        gs = [game(False, 3, bench=None), game(False, 3, bench=idle)]
        h = habits.habits(gs, {}, name)
        held = next((x for x in h["habits"] if x["key"] == "held"), None)
        self.assertEqual(held["games"], 1)
        self.assertIsNone(next((x for x in h["habits"] if x["key"] == "passed"), None))   # no shops anywhere

    def test_weeks(self):
        gs = ([game(True, 7, MON - 7 * WEEK)]
              + [game(True, 6, MON + i * WEEK) for i in range(7)]
              + [game(False, 2, MON + 6 * WEEK + 3600)])
        w = habits.habits(gs, {}, name)["weeks"]
        self.assertEqual(len(w), habits.WEEKS)                       # oldest weeks dropped
        self.assertEqual(w[0]["week"], "2025-W52")
        self.assertEqual(w[0]["monday"], "22 Dec")
        self.assertEqual((w[-1]["games"], w[-1]["avg_place"], w[-1]["share"]["bank"]), (2, 4.0, 0.5))

    def test_index_block(self):
        gs = [game(True, p, MON) for p in (6, 7, 8, 5, 6)] + [game(False, p, MON + WEEK) for p in (1, 2, 3, 4, 2)]
        html = report._habits_block(habits.habits(gs, {}, name))
        self.assertIn("Your habits, costliest first", html)
        self.assertIn("Lost fights holding 60+ gold", html)
        self.assertIn("<b>+2.00</b>", html)                          # (6.4 - 2.4) * 5/10
        self.assertIn("Week by week", html)
        self.assertIn("<th class='num'>15 Dec</th><th class='num'>22 Dec</th>", html)
        self.assertEqual(report._habits_block(None), "")
