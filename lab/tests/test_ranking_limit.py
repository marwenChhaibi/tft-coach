"""Made-up boards only."""
import types
import unittest

from tftlab import steps

LEFT = {"early": .2, "middle": .04, "late": -.08}


class Limit(unittest.TestCase):
    def test_points_in_an_even_fight(self):
        self.assertAlmostEqual(steps.points(.2, 1), 4.983, 3)
        self.assertAlmostEqual(steps.points(-.08, 1), -1.999, 3)
        self.assertEqual(steps.points(.2, 0), 0)

    def test_same_boards_may_be_ranked(self):
        a = {"2-5": [1, 3], "4-2": [4], "5-1": [5, 6]}
        rows, ok = steps.limit(a, a, LEFT)
        self.assertTrue(ok)
        self.assertEqual([r["stage"] for r in rows], ["early", "middle", "late"])
        self.assertEqual([r["points"] for r in rows], [0, 0, 0])

    def test_one_stage_is_enough_to_stop_it(self):
        a, b = {"3-2": [3], "4-2": [4], "5-1": [6]}, {"3-2": [3], "4-2": [4], "5-1": [5]}
        rows, ok = steps.limit(a, b, LEFT)
        self.assertFalse(ok)
        self.assertEqual([r["ok"] for r in rows], [True, True, False])
        self.assertTrue(steps.limit(b, b, LEFT)[1])
        self.assertFalse(steps.limit(b, a, LEFT)[1])            # from either side

    def test_opposite_stages_do_not_cancel(self):
        a, b = {"3-2": [4], "4-2": [4], "5-1": [7]}, {"3-2": [3], "4-2": [4], "5-1": [5]}
        self.assertFalse(steps.limit(a, b, LEFT)[1])

    def test_round_for_round(self):
        """A bot that lives longer has more late boards. That alone is no difference in steps."""
        a = {"3-2": [3], "4-2": [4], "5-1": [5], "6-1": [9] * 50}
        b = {"3-2": [3], "4-2": [4], "5-1": [5] * 50, "6-1": [9]}
        rows, ok = steps.limit(a, b, LEFT)
        self.assertTrue(ok)
        self.assertEqual(rows[2]["difference"], 0)

    def test_a_stage_that_cannot_be_checked_allows_nothing(self):
        a = {"3-2": [3], "4-2": [4]}
        rows, ok = steps.limit(a, a, LEFT)
        self.assertFalse(ok)
        self.assertIsNone(rows[2]["difference"])

    def test_print(self):
        a, b = {"3-2": [3], "4-2": [4], "5-1": [6]}, {"3-2": [3], "4-2": [4], "5-1": [5]}
        out = "\n".join(steps.ranking_lines("new", a, "old", b, "mix"))
        self.assertIn("no ranking", out)
        self.assertNotIn("ranking allowed", out)
        self.assertEqual(steps.ranking_lines("new", a, "old", a, "mix")[-1], "ranking allowed")
        with self.assertRaises(KeyError):
            steps.ranking_lines("new", a, "old", b, "no such model")

    def test_boards_are_kept_and_nothing_else_moves(self):
        class Seat:
            def __init__(self):
                self.log, self.board_ = [], [["a", 2, ["x"]]]

            def note(self):
                self.log.append({"r": "4-2", "gold": 5})

        s, old = steps.keeping(Seat)(), Seat()
        s.note(), old.note()
        s.board_[0][2].append("y")
        self.assertEqual(s.log[0].pop("units"), [["a", 2, ["x"]]])
        self.assertEqual(s.log, old.log)

    def test_the_round_a_game_ends_in_is_left_out(self):
        log = [{"r": "4-2", "units": 1, "won": 1}, {"r": "4-3", "units": 2, "won": 0}, {"r": "4-5", "units": 3}]
        self.assertEqual(steps.boards([types.SimpleNamespace(log=log)]), [("4-2", 1)])

    def test_the_far_end_of_a_range_gives_the_third_answer(self):
        far = {"early": (.1, .3), "middle": (-.03, .11), "late": (-.15, .02)}
        b = {"3-2": [3], "4-2": [4], "5-1": [5]}
        def ask(early=0, middle=0, late=0):
            return steps.answer({"3-2": [3 + early], "4-2": [4 + middle], "5-1": [5 + late]}, b, LEFT, far)
        self.assertEqual(ask()[1], "ranking allowed")
        self.assertEqual(ask(early=.1)[1], "ranking allowed")         # far end .75 points
        self.assertEqual(ask(early=.15)[1], steps.HANGS)              # middle value .75, far end 1.12
        self.assertEqual(ask(early=-.15)[1], steps.HANGS)
        self.assertEqual(ask(late=.4)[1], steps.HANGS)                # the far end is the low one here
        self.assertEqual(ask(early=.3)[1], "no ranking")
        self.assertEqual(ask(early=.3, late=.4)[1], "no ranking")     # the harder answer wins
        self.assertEqual(steps.answer({"3-2": [3]}, b, LEFT, far)[1], "no ranking")

    def test_the_third_answer_is_printed(self):
        b = {"3-2": [3], "4-2": [4], "5-1": [5]}
        out = steps.ranking_lines("new", {**b, "3-2": [3.15]}, "old", b, "quick")
        self.assertEqual(out[-1], "order hangs on the trait error of the fight model")
        self.assertIn("far end", out[1])

    def test_every_range_holds_its_middle_value(self):
        for model, left in steps.LEFTOVER.items():
            for stage, x in left.items():
                low, high = steps.RANGE[model][stage]
                self.assertTrue(low < x < high)


if __name__ == "__main__":
    unittest.main()
