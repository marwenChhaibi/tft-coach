"""The combined fight model's own arithmetic, with a made-up simulator in place of the real ones."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from tftlab import fightmix as fm

# answers like a simulator: the side with more stars wins, with the chance growing with the gap
FAKE = '''#!/usr/bin/env python3
import json, sys
name = sys.argv[-1]
for line in sys.stdin:
    j = json.loads(line)
    if name.endswith("traits.ts"):
        print(json.dumps([{"T_A": len(b), "T_unknown": 1} for b, _ in j]), flush=True)
        continue
    if not j[2] or not j[3]:
        print(json.dumps({"id": j[0], "r": j[1], "error": "empty side"}), flush=True)
        continue
    a, b = (sum(u["tier"] for u in x) for x in j[2:4])
    p = a / (a + b)
    print(json.dumps({"id": j[0], "r": j[1], "sim": p, "mir": p, "notes": ["collab unknown"], "n": [1, 1],
                      "sim_hp": [(1 - p) * 10, p * 10], "mir_hp": [(1 - p) * 10, p * 10]}), flush=True)
'''


class Recipe:
    def win(self, rows):
        self.rows = rows
        return [0.5 for _ in rows]


def folder(d, weights):
    d = Path(d)
    (d / "bin").mkdir()
    (d / "two").mkdir()
    (d / "bin" / "node").write_text(FAKE, encoding="utf-8")
    os.chmod(d / "bin" / "node", 0o755)
    (d / "two" / "trait-names.json").write_text(json.dumps({"T_A": "Alpha"}), encoding="utf-8")
    (d / "places.json").write_text(json.dumps({"X": {"A4": 9, "A3": 1}, "Y": {"A4": 5, "D1": 5}}), encoding="utf-8")
    (d / "frozen.json").write_text(json.dumps({"weights": {p: weights for p in ("early", "middle", "late")}, "damage": {
        "best": "b hao", "stages": {str(s): [7.0, 1.0, 0.5] for s in range(2, 7)}}}), encoding="utf-8")
    return d


class Arithmetic(unittest.TestCase):
    def test_turned_around_gives_the_other_chance(self):
        w = {"a": .6, "b": .9}
        self.assertAlmostEqual(fm.mixed({"a": .8, "b": .3}, w) + fm.mixed({"a": .2, "b": .7}, w), 1)
        self.assertAlmostEqual(fm.mixed({"a": .8}, {"a": 1}), .8)

    def test_a_simulator_that_always_wins_is_not_certain(self):
        self.assertLess(fm.mixed({"a": 1.0}, {"a": 1}), 1)

    def test_health(self):
        d = {"best": "b hao", "stages": {str(s): [7.0, 1.0, 0.5] for s in range(2, 7)}}
        self.assertAlmostEqual(fm.cost(.4, .5, 6.0, 200, 4, d), .6 * 12)            # 6 a fight, half lost: 12 a loss
        self.assertAlmostEqual(fm.cost(.4, 1.0, 0.0, 200, 4, d), .6 * 7)             # no loss seen: the stage's average
        self.assertAlmostEqual(fm.cost(.4, .5, 6.0, 200, 9, dict(d, best="c line")), .6 * 7)
        self.assertAlmostEqual(fm.cost(1.0, .5, 6.0, 200, 4, d), 0)

    def test_phases(self):
        self.assertEqual([fm.phase(x) for x in ("2-1", "3-7", "4-1", "5-1", "7-2")],
                         ["early", "early", "middle", "late", "late"])


class PlacesTest(unittest.TestCase):
    def setUp(self):
        self.p = fm.Places({"X": {"A4": 9, "A3": 1}, "Y": {"A4": 5, "D1": 5}})

    def test_clearest_habit_first_and_no_cell_twice(self):
        got = {u["unit"]: u["loc"] for u in self.p.put([["Y", 1, []], ["X", 1, []], ["Z", 1, []]])}
        self.assertEqual((got["X"], got["Y"]), ("A4", "D1"))
        self.assertEqual(len(set(got.values())), 3)

    def test_given_cells_stay(self):
        board = [{"unit": "Q", "tier": 1, "items": [], "loc": "A_4"}, {"unit": "X", "tier": 1, "items": []}]
        got = self.p.put(board)
        self.assertEqual([u["loc"] for u in got], ["A_4", "A3"])
        self.assertNotIn("loc", board[1])                                            # the caller's board is not changed


class Batch(unittest.TestCase):
    def ask(self, weights, a, b, stage="4-2", **k):
        with tempfile.TemporaryDirectory() as d:
            recipe = Recipe()
            with fm.Fights(folder(d, weights), None, seeds=100, processes=3, recipe=recipe) as f:
                return f.win(a, b, stage, **k), recipe

    def test_answers_keep_their_order(self):
        a = [[["X", i, []]] for i in (1, 2, 3, 4, 1, 2, 3)]
        out, _ = self.ask({"hao": 1.0, "v2": 1.0}, a, [[["Y", 2, []]]] * 7)
        for want, got in zip((1/3, .5, .6, 2/3, 1/3, .5, .6), out):
            self.assertAlmostEqual(got["win"], want)
            self.assertAlmostEqual(got["lost_a"], (1 - want) * 10)
            self.assertAlmostEqual(got["lost_b"], want * 10)
            self.assertEqual(got["notes"], [])

    def test_the_recipe_gets_whole_boards_and_known_traits_only(self):
        _, r = self.ask({"hao": 1.0, "v2": 1.0}, [[["X", 2, ["I"]]]], [[["Y", 1, []], ["Z", 1, []]]], "3-2")
        self.assertEqual(r.rows, [("3-2", [["X", 2, ["I"]]], {"Alpha": 1}, [["Y", 1, []], ["Z", 1, []]], {"Alpha": 2}, None)])

    def test_a_fight_that_cannot_be_played_says_so(self):
        out, _ = self.ask({"hao": 1.0, "v2": 1.0}, [[], [["X", 1, []]]], [[["Y", 1, []]]] * 2)
        self.assertIsNone(out[0]["win"])
        self.assertIn("hao: empty side", out[0]["notes"])
        self.assertIsNotNone(out[1]["win"])

    def test_one_rival_per_board(self):
        with self.assertRaises(ValueError):
            self.ask({"hao": 1.0, "v2": 1.0}, [[["X", 1, []]]], [])

    def test_an_ingredient_without_a_program_is_refused(self):
        with self.assertRaises(ValueError):
            self.ask({"other": 1.0, "v2": 1.0}, [], [])


if __name__ == "__main__":
    unittest.main()
