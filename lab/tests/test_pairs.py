"""Pairs of similar spots, on made-up spots and one made-up game."""
import unittest

import numpy as np

from tftlab import pairs


def s(n, **more):
    return {"level": 7, "missing": 20, "gold": 40, "health": 60, "streak": 0, "two": 3, "pairs": 2, "parts": 1, "reroll": 0,
            "id": f"g{n}", "player": f"p{n}", "round": "4-2", **more}


def ask(a, b, alike="strict"):
    ok, clear, _ = pairs.compare([dict(s(0), **a), dict(s(1), **b)], pairs.ALIKE[alike])
    return [k for n, k in enumerate(pairs.FACTS) if clear[n, 0, 1]] if ok[0, 1] else None


class Two(unittest.TestCase):
    def test_twins(self):
        self.assertEqual(ask({}, {"gold": 45, "health": 52, "streak": 2}), [])

    def test_each_fact_alone(self):
        for k, v in {"health": 40, "streak": -3, "two": 5, "pairs": 0, "parts": 3, "reroll": 1}.items():
            self.assertEqual(ask({}, {k: v}), [k])

    def test_between_alike_and_clear_is_no_pair(self):
        for k, v in {"health": 47, "two": 4, "pairs": 1, "parts": 2}.items():
            self.assertIsNone(ask({}, {k: v}))
        self.assertIsNone(ask({"streak": 2}, {"streak": 3}))
        self.assertEqual(ask({}, {"two": 4}, "wide"), [])

    def test_what_must_match(self):
        for bad in ({"level": 8}, {"gold": 46}, {"missing": 26}, {"player": "p0"}):
            self.assertIsNone(ask({}, bad))


class Picking(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(1)
        self.rows = [s(n, player=f"p{n % 9}", health=int(rng.integers(20, 90)), two=int(rng.integers(1, 6)),
                       gold=int(rng.integers(30, 50)), reroll=int(rng.integers(0, 2))) for n in range(200)]
        self.got = pairs.together(self.rows, *pairs.compare(self.rows, pairs.ALIKE["strict"]))

    def test_every_spot_once_and_two_players(self):
        used = [p[k] for p in self.got for k in "ab"]
        self.assertGreater(len(used), 50)
        self.assertEqual(len(used), len(set(used)))
        self.assertTrue(all(self.rows[p["a"]]["player"] != self.rows[p["b"]]["player"] for p in self.got))

    def test_the_sort_is_the_number_of_clear_facts(self):
        self.assertTrue(all({"twins": 0, "one": 1, "two": 2}[p["sort"]] == len(p["facts"]) for p in self.got))

    def test_the_same_again(self):
        self.assertEqual(self.got, pairs.together(self.rows, *pairs.compare(self.rows, pairs.ALIKE["strict"])))


class Closed(unittest.TestCase):
    def game(self, now):
        old = {"kind": "PVP", "won": 1, "gold": 30, "lvl": 6, "xp": 10, "xpm": 36, "hp0": 70, "hp1": 70, "rolls": 0,
               "me": [["Cheap", 2, []], ["Dear", 2, []]], "bench": [["Cheap", 1]] * 3,
               "spare": [["DA_Component_ChainVest", 2], ["DA_Consumable_ItemRemover", 5]]}
        return {"id": "g", "player": "p", "place": now["place"],
                "rounds": [dict(old, r="3-7"), dict(old, r="4-1"), dict(old, r="4-2", **now["round"])]}

    def test_the_round_itself_and_the_place_change_nothing(self):
        price = {"Cheap": 1, "Dear": 4}
        a = pairs.spot(self.game({"place": 1, "round": {"lvl": 8, "rolls": 9, "gold": 0}}), "4-2", price)
        b = pairs.spot(self.game({"place": 8, "round": {"lvl": 6, "rolls": 0, "gold": 80}}), "4-2", price)
        self.assertEqual(a, b)
        self.assertEqual((a["parts"], a["reroll"], a["two"]), (2, 1, 2))
        dead = self.game({"place": 8, "round": {}})
        dead["rounds"][1]["hp1"] = 0
        self.assertEqual(pairs.spot(dead, "4-2", price), "already out")
