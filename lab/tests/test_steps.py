"""Made-up boards only."""
import random
import unittest

from tftlab import steps
from tftlab.strength import Strength

TABLE = {"Red": [2, 4], "Green": [3, 5], "Solo": [1], "Heart": [1, 3]}
COST = {u: 1 for u in "abcdefgh"}


def fights(n=600):
    """The side with more steps wins 4 times in 5; the units are the same."""
    rnd, out = random.Random(3), []
    board = [["a", 2, []], ["b", 2, []]]
    for _ in range(n):
        x, y = rnd.choice([({"Red": 4}, {"Red": 3}), ({"Red": 3}, {"Red": 1}), ({"Green": 3}, {"Green": 2}), ({"Green": 2}, {"Green": 1})])
        more = steps.count(x, TABLE) > steps.count(y, TABLE)
        won = rnd.random() < (.8 if more else .5)
        out.append(("4-2", board, x, board, y, float(won)))
    return out


class Steps(unittest.TestCase):
    def test_table_keeps_shared_traits_under_our_names(self):
        data = {"traits": [{"id": "r", "tiers": [{"min": 4}, {"min": 2}]}, {"id": "s", "tiers": [{"min": 1}]},
                           {"id": "nobody", "tiers": [{"min": 2}]}]}
        self.assertEqual(steps.table(data, {"r": "Red", "s": "Solo"}), {"Red": [2, 4]})

    def test_count(self):
        shared = {t: s for t, s in TABLE.items() if t != "Solo"}
        self.assertEqual(steps.count({"Red": 5, "Green": 2, "Heart": 1, "Solo": 1, "Unknown": 9}, shared), 3)
        self.assertEqual(steps.count(None, shared), 0)

    def test_a_unit_between_two_steps_is_worth_nothing(self):
        m = steps.StepStrength(COST, TABLE, c=.2).fit(fights())
        b = [["a", 2, []]]
        two, three, four = m.scores([("4-2", b, {"Red": n}) for n in (2, 3, 4)])
        self.assertAlmostEqual(two, three, 12)
        self.assertGreater(four, three + .1)

    def test_a_step_never_seen_borrows_from_the_others(self):
        m = steps.StepStrength(COST, TABLE, c=.2).fit(fights())
        self.assertNotIn(("traits", "Green step 5"), m.index)
        low, high = m.scores([("4-2", [["a", 2, []]], {"Green": n}) for n in (3, 5)])
        self.assertGreater(high, low)

    def test_without_traits_it_is_the_old_recipe(self):
        rnd = random.Random(1)
        rows = [("4-2", [[rnd.choice("abcd"), rnd.choice((1, 2)), []]], {}, [[rnd.choice("abcd"), 1, []]], {}, float(rnd.random() < .6))
                for _ in range(300)]
        old, new = Strength(COST, c=.2).fit(rows), steps.StepStrength(COST, TABLE, c=.2).fit(rows)
        self.assertEqual(list(old.win(rows)), list(new.win(rows)))

    def test_both_sides_are_treated_alike_and_parts_add_up(self):
        rows = fights()
        m = steps.StepStrength(COST, TABLE, c=.2).fit(rows)
        f = rows[0]
        self.assertAlmostEqual(m.win([f])[0] + m.win([(f[0], f[3], f[4], f[1], f[2], None)])[0], 1, 12)
        self.assertAlmostEqual(sum(m.explain(*f[:3]).values()), m.scores([f[:3]])[0], 12)

    def test_kept_and_read_again(self):
        rows = fights()
        m = steps.StepStrength(COST, TABLE, c=.2).fit(rows)
        self.assertEqual(list(m.win(rows)), list(steps.unpacked(m.packed()).win(rows)))

    def test_boards_outside_the_test(self):
        self.assertEqual(steps.below([1, 3, 6, 2], [2, 2, 4, 5]), {"boards": 4, "fewer steps than any tested": 1,
                                                                   "fewer steps than 95% of the tested": 1})


if __name__ == "__main__":
    unittest.main()
