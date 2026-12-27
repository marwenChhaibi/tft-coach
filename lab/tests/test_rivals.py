"""The one question about early rivals, on made-up games."""
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import leads, madeup_rivals, rivals

JAX, SERA, OTHER = ["DA_Jax19", 1, []], ["DA_Seraphine19_Indie", 1, []], ["DA_Ua19", 1, []]


def game(i, seen=False, missing=0, mine=True, player="p", place=4, late=False, hp=80):
    me = [JAX, SERA] if mine else [OTHER]
    rounds = [{"r": r, "hp1": hp, "gold": 20, "lvl": 5, "xp": 0, "me": me, "bench": [],
               "op": [] if n < missing else [JAX if seen and r == "3-1" else OTHER]} for n, r in enumerate(rivals.EARLY)]
    rounds.append({**rounds[-1], "r": "3-2", "op": [JAX if late else OTHER]})
    return {"id": str(i), "ended": 1000.0 + i, "player": player, "place": place, "rounds": rounds,
            "stamp": {"period": "19.2b", "uncertain": False}}


def many(n, gap, seed=1):
    rng, out = random.Random(seed), []
    for i in range(n):
        seen, mine = rng.random() < .45, rng.random() < .3
        place = round(4.2 + gap * (seen and mine) + rng.gauss(0, 1.8))
        out.append(game(i, seen, mine=mine, player=f"p{rng.randrange(30)}", place=min(8, max(1, place)),
                        hp=rng.randint(60, 100)))
    return out


class Reading(unittest.TestCase):
    def test_what_a_start_is(self):
        for held, yes in (({"jax": 1, "seraphineindie": 1}, True), ({"jax": 3}, True), ({"jax": 2}, False),
                          ({"seraphineindie": 2, "seraphinerisingstar": 1}, True), ({"seraphineindie": 2}, False),
                          ({}, False)):
            self.assertEqual(rivals.start(held), yes, held)

    def test_a_rival_counts_up_to_3_1_and_not_later(self):
        rows, _ = rivals.table([game(0, seen=True), game(1, late=True), game(2)])
        self.assertEqual([s["seen"] for s in rows], [True, False, False])

    def test_starts_with_two_boards_missing_are_left_out_seen_or_not(self):
        rows, out = rivals.table([game(0, True, 2), game(1, False, 2), game(2, True, 1), game(3, False, 1),
                                  game(4, True, 6, mine=False)])
        self.assertEqual((sorted(s["id"] for s in rows), out), (["2", "3", "4"], 2))

    def test_other_starts_never_count_as_seen(self):
        self.assertFalse(rivals.table([game(0, True, mine=False)])[0][0]["seen"])


class Measuring(unittest.TestCase):
    def test_worse_passes_and_better_does_not(self):
        worse, better = (rivals.measure(rivals.table(many(1500, g))[0]) for g in (1.5, -1.5))
        self.assertTrue(worse["passes"])
        self.assertAlmostEqual(worse["gap"], 1.4, delta=.4)
        self.assertLess(better["gap"], -1)
        self.assertFalse(better["passes"])

    def test_too_few_starts_say_nothing(self):
        one = rivals.measure(rivals.table(many(100, 5))[0])
        self.assertEqual((one["gap"], one["passes"]), (None, False))


class OneLook(unittest.TestCase):
    def test_when_it_may_open(self):
        n, t = rivals.ENOUGH, rivals.LOOK
        self.assertIsNone(rivals.may_open(n, t, False, "yes"))
        self.assertIn("used", rivals.may_open(n, t, True, "yes"))
        self.assertIn("OK", rivals.may_open(n, t, False, " "))
        self.assertIn("early", rivals.may_open(9999, t - 1, False, "yes"))
        self.assertIn("not run", rivals.may_open(n - 1, t, False, "yes"))
        self.assertGreater(t, leads.UNTIL)

    def test_a_refusal_opens_nothing_and_a_crash_uses_the_look(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lab").mkdir()
            with mock.patch.object(leads, "fresh", return_value=["a"] * rivals.ENOUGH), \
                    mock.patch.object(rivals.lock, "opened", side_effect=RuntimeError) as opened:
                with self.assertRaises(SystemExit):
                    rivals.judge(d, "", now=lambda: rivals.LOOK)
                opened.assert_not_called()
                with self.assertRaises(RuntimeError):
                    rivals.judge(d, "yes", now=lambda: rivals.LOOK)
                with self.assertRaises(SystemExit):
                    rivals.judge(d, "yes", now=lambda: rivals.LOOK)
                opened.assert_called_once()


class MadeUp(unittest.TestCase):
    def test_the_gap_put_in_comes_out_and_the_rows_carry_no_place(self):
        games = many(1500, 0)
        made = madeup_rivals.pool(games)
        turned = madeup_rivals.pool([{**g, "place": 9 - g["place"]} for g in games])
        self.assertEqual(made[0], turned[0])
        rng = np.random.default_rng(1)
        for gap in (0, 1):
            found = np.mean([rivals.measure(madeup_rivals.draw(made, 2500, gap, 0, rng))["gap"] for _ in range(40)])
            self.assertAlmostEqual(found, gap, delta=.12)

    def test_places_are_about_as_common_as_the_real_ones(self):
        made = madeup_rivals.pool(many(1500, 0))
        rows = madeup_rivals.draw(made, 20000, 0, 0, np.random.default_rng(2))
        found = np.bincount([s["place"] for s in rows], minlength=9)[1:] / len(rows)
        self.assertLess(abs(found - made[1]).max(), .06)

    def test_the_rule_written_before_the_run(self):
        zero, uneven, big = madeup_rivals.SETTINGS[:3]

        def ask(z, u, b):
            return madeup_rivals.decide({zero: z, uneven: u, big: b})
        self.assertEqual(ask((.02, .05), (.03, .05), (.7, .8)), ("plain", True))
        self.assertEqual(ask((.02, .05), (.03, .051), (.8, .9)), ("careful", True))
        self.assertEqual(ask((.02, .06), (.03, .05), (.79, .9)), ("careful", False))


if __name__ == "__main__":
    unittest.main()
