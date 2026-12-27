"""Where units stand, on made-up boards."""
import collections
import json
import tempfile
import unittest
from pathlib import Path

from tftlab import places

KNOWN = {"Wall": {"cost": 1, "role": "Tank", "reach": 1}, "Rock": {"cost": 4, "role": "Tank", "reach": 1},
         "Bow": {"cost": 2, "role": "Marksman", "reach": 4}, "Mage": {"cost": 4, "role": "Caster", "reach": 4},
         "Fist": {"cost": 3, "role": "Fighter", "reach": 2}, "Doll": {"cost": 0, "role": "Tank", "reach": 0}}
PART, SWORD = "DA_Component_Sword", "DA_Sword"


def unit(name, loc, items=(), tier=1):
    return {"unit": name, "loc": loc, "items": list(items), "tier": tier}


def board(*some):
    return places.units([unit(*u) for u in some], KNOWN)


class Cells(unittest.TestCase):
    def test_both_ways_of_writing_a_cell(self):
        self.assertEqual((places.cell("A1"), places.cell("D_7")), ((0, 0), (3, 6)))
        self.assertEqual([places.cell(x) for x in ("E1", "A8", "", None, "A10")], [None] * 5)

    def test_neighbours_of_a_cell(self):
        cells = [(r, c) for r in range(4) for c in range(7)]
        near = lambda a: {c for c in cells if places.steps(a, c) == 1}
        self.assertEqual(near((1, 3)), {(0, 3), (0, 4), (1, 2), (1, 4), (2, 3), (2, 4)})       # B stands half a cell to the right
        self.assertEqual(near((2, 3)), {(1, 2), (1, 3), (2, 2), (2, 4), (3, 2), (3, 3)})
        self.assertEqual(near((3, 6)), {(2, 6), (3, 5)})

    def test_steps_are_the_same_both_ways_and_count_rows(self):
        cells = [(r, c) for r in range(4) for c in range(7)]
        self.assertTrue(all(places.steps(a, b) == places.steps(b, a) for a in cells for b in cells))
        self.assertEqual((places.steps((0, 0), (3, 0)), places.steps((0, 0), (0, 6))), (3, 6))


class Boards(unittest.TestCase):
    def test_reasons(self):
        self.assertEqual(board(("Bow", "D1"), ("Who", "A1")), "a unit nobody knows")
        self.assertEqual(board(("Bow", None)), "a unit without a cell")
        self.assertEqual(board(("Bow", "D1"), ("Wall", "D1")), "two units on one cell")
        self.assertEqual((board(), places.units(None, KNOWN)), ("no board", "no board"))

    def test_things_without_a_price_are_no_units(self):
        self.assertEqual([u["unit"] for u in board(("Bow", "D1"), ("Doll", "D1"), ("DA_VoidSpawn", "A1"))], ["Bow"])

    def test_carry_by_finished_items_then_parts_then_stars_then_cost(self):
        pick = lambda *some: places.main_one(board(*some), False)["unit"]
        self.assertEqual(pick(("Bow", "D1", [SWORD]), ("Mage", "D2", [PART, PART], 3)), "Bow")
        self.assertEqual(pick(("Bow", "D1", [SWORD, PART]), ("Mage", "D2", [SWORD], 3)), "Bow")
        self.assertEqual(pick(("Bow", "D1", [SWORD], 2), ("Mage", "D2", [SWORD], 1)), "Bow")
        self.assertEqual(pick(("Bow", "D1", [SWORD]), ("Mage", "D2", [SWORD])), "Mage")

    def test_not_clear(self):
        self.assertIsNone(places.main_one(board(("Bow", "D1", [SWORD]), ("Bow", "D2", [SWORD])), False))
        self.assertIsNone(places.main_one(board(("Bow", "D1"), ("Wall", "A1", [SWORD])), False))

    def test_a_tank_is_never_the_carry(self):
        b = board(("Bow", "D1", [PART]), ("Wall", "A1", [SWORD, SWORD]), ("Rock", "A2", [SWORD]))
        self.assertEqual((places.main_one(b, False)["unit"], places.main_one(b, True)["unit"]), ("Bow", "Wall"))


class Look(unittest.TestCase):
    def test_a_board(self):
        x = places.look(board(("Bow", "D1", [SWORD]), ("Mage", "D2"), ("Wall", "A4", [SWORD]), ("Rock", "A6")))
        self.assertEqual((x["reach"], x["carry row"], x["carry side"], x["tank row"], x["tank side"]), ("ranged", "D", "left", "A", "middle"))
        self.assertTrue(x["carry in a corner"] and x["carry in the back row"] and x["tank in the front row"] and x["tank in the middle three columns"])
        self.assertFalse(x["tank in a corner"] or x["carry touches nobody"] or x["clumped"])
        self.assertIsNone(x["carry on the tank's side"])                                        # the tank stands in the middle

    def test_mirrored_board_swaps_the_sides_and_nothing_else(self):
        one = places.look(board(("Fist", "A1", [SWORD]), ("Wall", "A7", [SWORD])))
        two = places.look(board(("Fist", "A7", [SWORD]), ("Wall", "A1", [SWORD])))
        self.assertEqual((one["reach"], one["carry side"], two["carry side"]), ("melee", "left", "right"))
        self.assertFalse(one["carry on the tank's side"] or two["carry on the tank's side"])
        self.assertEqual([one[k] for k in ("spread", "clumped", "carry in a corner")], [two[k] for k in ("spread", "clumped", "carry in a corner")])

    def test_clumped_and_spread(self):
        x = places.look(board(("Bow", "A1"), ("Mage", "A2"), ("Wall", "A3")))
        self.assertEqual((x["clumped"], round(x["spread"], 3)), (1.0, 1.333))
        self.assertEqual(places.look(board(("Bow", "A1"), ("Mage", "A3")))["clumped"], 0.0)
        self.assertIsNone(places.look(board(("Bow", "A1")))["spread"])

    def test_the_middle_column_is_no_side(self):
        self.assertEqual([places.side((0, c)) for c in range(7)], ["left"] * 3 + ["middle"] + ["right"] * 3)


class Reading(unittest.TestCase):
    def test_first_record_of_a_round_and_reasons(self):
        s = lambda r, b: {"match_info": {"round_type": {"stage": r}}, "matchup_boards": {"player_board": b} if b is not None else None}
        out = collections.Counter()
        raw = {"stage_data": json.dumps([s("2-5", [unit("Bow", "D1")]), s("2-5", [unit("Bow", "A1")]), s("3-2", None), s("3-3", [unit("Bow", "D1")])])}
        rows = places.read(raw, "p", KNOWN, out)
        self.assertEqual([(x["round"], x["units"]) for x in rows], [("2-5", 1)])
        self.assertEqual(dict(out), {("3-2", "no board"): 1})

    def test_units_file(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "set.json"
            src.write_text(json.dumps({"units": [{"id": "Bow", "cost": 2, "role": {"cls": "Marksman"}, "stats": {"range": 4}}, {"id": "Egg", "cost": 0, "stats": {"range": 0}}]}))
            places.make_units(d, src)
            self.assertEqual(json.loads(places.known_path(d).read_text())["Bow"], {"cost": 2, "role": "Marksman", "reach": 4})


def rows(player, n, yes, r="4-2", reach="ranged"):
    """n made-up boards of a player, `yes` of them with the carry in a corner."""
    return [dict.fromkeys(places.YES) | {"round": r, "reach": reach, "player": player, "units": 7, "clumped": 1.0, "spread": 2.0, "carry in a corner": i < yes} for i in range(n)]


class Counting(unittest.TestCase):
    def test_by_round_and_by_player(self):
        s = places.part_of(rows("a", 90, 90) + rows("b", 10, 0), "carry in a corner")
        self.assertEqual((s["boards"], s["players"], s["by round"], s["by player"]), (100, 2, .9, .5))

    def test_size_is_taken_away(self):
        theirs, mine = rows("a", 4, 0), rows("you", 1, 0)
        theirs[0]["spread"], mine[0]["spread"] = 6.0, 3.5
        places.level_out(theirs, mine)
        self.assertAlmostEqual(mine[0]["spread, for its size"], .5)
        self.assertAlmostEqual(sum(x["spread, for its size"] for x in theirs), 0)

    def test_a_size_no_challenger_had_has_no_answer(self):
        mine = [dict(rows("you", 1, 0)[0], units=3)]
        places.level_out(rows("a", 4, 0), mine)
        self.assertIsNone(mine[0]["clumped, for its size"])

    def compared(self, n, yes):
        theirs = [x for i in range(30) for x in rows(f"p{i}", 20, 14 + i % 5)]
        mine = rows("you", n, yes)
        places.level_out(theirs, mine)
        return next(x for x in places.compare(theirs, mine) if x["what"] == "carry in a corner")

    def test_words(self):
        self.assertEqual(self.compared(40, 2)["word"], "clear")
        self.assertEqual(self.compared(40, 26)["word"], "hint")
        self.assertEqual(self.compared(15, 0)["word"], "hint")                                  # however large, 15 boards give no firm word
        self.assertEqual(self.compared(15, 12)["word"], "can't say")
        self.assertEqual(self.compared(400, 320)["word"], "no difference seen")

    def test_few_boards_say_nothing(self):
        self.assertEqual((self.compared(9, 0)["word"], self.compared(10, 0)["word"]), ("can't say", "hint"))

    def test_the_same_answer_every_time_still_has_a_range(self):
        theirs, mine = [x for i in range(30) for x in rows(f"p{i}", 20, 0)], rows("you", 18, 0)
        for i, x in enumerate(theirs):
            x["clumped"] = float(i % 20 == 0)
        for x in mine:
            x["clumped"] = 0.0
        places.level_out(theirs, mine)
        x = next(x for x in places.compare(theirs, mine) if x["what"] == "clumped, for its size")
        self.assertGreater(x["range"][1], 0)                                                    # none of 18 is no sign when 1 in 20 is usual
        self.assertEqual(x["word"], "can't say")

    def test_the_gap_and_its_range(self):
        x = self.compared(40, 24)
        self.assertAlmostEqual(x["gap"], .6 - .8)
        self.assertTrue(x["range"][0] < x["gap"] < x["range"][1] and x["strict range"][0] < x["range"][0])

    def test_equal_habits_rarely_look_different(self):
        import numpy as np
        rng, said = np.random.default_rng(1), 0
        for _ in range(60):
            theirs = [x for i in range(20) for x in rows(f"p{i}", 15, int(rng.binomial(15, .7)))]
            mine = rows("you", 30, int(rng.binomial(30, .7)))
            places.level_out(theirs, mine)
            said += next(x for x in places.compare(theirs, mine) if x["what"] == "carry in a corner")["word"] in ("hint", "clear")
        self.assertLessEqual(said, 8)

    def test_one_side_habit(self):
        side = lambda p, n, left: [{"player": p, "carry side": "left" if i < left else "right"} for i in range(n)]
        self.assertEqual(places.habit(side("a", 10, 9) + side("b", 10, 1) + side("c", 10, 5) + side("d", 5, 5)),
                         {"players": 3, "mostly left": 1, "mostly right": 1})


if __name__ == "__main__":
    unittest.main()
