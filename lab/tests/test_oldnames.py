"""Old unit names in recorded games. Made-up games only."""
import copy
import unittest

from tftlab import costs, oldnames, season

PRICE = {"DA_Taric19": 3, "DA_Leona19": 1, "DA_Vi19": 2}


def round_(me, op=(), bench=(), traits=None, r="3-2"):
    unit = lambda name: [name, 1, []]
    return {"r": r, "me": [unit(u) for u in me], "op": [unit(u) for u in op], "bench": [unit(u) for u in bench],
            "tr": {"Guard": 2} if traits is None else traits, "op_tr": {"Guard": 1}, "mt": .7, "gold": 30}


def game(name, *rounds):
    return {"id": name, "rounds": list(rounds)}


class Joined(unittest.TestCase):
    def setUp(self):
        self.old = game("a", round_(["DA_Taric18"], ["DA_18_Leona"], ["DA_Vi18"], {"Coven": 1}), round_(["DA_Vi19"], traits={"Coven": 2}))
        self.good = game("b", round_(["DA_Taric19", "DA_Vi19"], ["DA_Leona19"]))

    def test_a_unit_under_an_old_name_is_the_unit_of_today_on_every_board(self):
        (a, _), _ = oldnames.join([self.old, self.good], PRICE)
        self.assertEqual([[u[0] for u in a["rounds"][0][k]] for k in ("me", "op", "bench")], [["DA_Taric19"], ["DA_Leona19"], ["DA_Vi19"]])

    def test_it_has_its_price_and_its_copies_again(self):
        (a, _), _ = oldnames.join([self.old, self.good], PRICE)
        r = a["rounds"][0]
        self.assertEqual(season.copies(r["me"] + r["bench"], PRICE), {"DA_Taric19": 1, "DA_Vi19": 1})

    def test_the_stored_traits_and_chance_go_from_every_round_of_such_a_game(self):
        (a, b), found = oldnames.join([self.old, self.good], PRICE)
        self.assertEqual([(r["tr"], r["op_tr"], r["mt"]) for r in a["rounds"]], [({}, {}, None)] * 2)
        self.assertEqual((b["rounds"][0]["tr"], b["rounds"][0]["mt"]), ({"Guard": 2}, .7))
        self.assertEqual(found, {"a"})

    def test_no_trait_of_the_set_before_is_learnt(self):
        table = season.trait_table(oldnames.join([self.old, self.good], PRICE)[0])
        self.assertNotIn("Coven", {t for v in table.values() for t in v})

    def test_an_unknown_name_stops_the_loading_and_all_are_named(self):
        bad = game("c", round_(["DA_Nobody18", "DA_Vi19"], ["DA_Stranger19"]))
        with self.assertRaises(oldnames.Unknown) as stop:
            oldnames.join([self.good, bad], PRICE)
        self.assertIn("DA_Nobody18", str(stop.exception))
        self.assertIn("DA_Stranger19", str(stop.exception))

    def test_what_is_no_unit_is_let_through(self):
        dummy = game("d", round_(["DA_Vi19", "DA_TrainingDummy"], ["DA_GoldenEggCharacter"]))
        self.assertEqual(oldnames.join([dummy], PRICE), ([dummy], set()))

    def test_a_changed_form_of_a_priced_unit_is_known_and_stays_as_it_is(self):
        form = game("f", round_(["DA_Sona19_KDA"]))
        self.assertIs(oldnames.join([form], {**PRICE, "DA_Sona19": 2})[0][0], form)
        with self.assertRaises(oldnames.Unknown):
            oldnames.join([form], PRICE)

    def test_the_games_that_come_in_are_not_changed(self):
        before = copy.deepcopy([self.old, self.good])
        oldnames.join([self.old, self.good], PRICE)
        self.assertEqual([self.old, self.good], before)

    def test_a_game_without_an_old_name_is_the_same_game(self):
        self.assertIs(oldnames.join([self.good], PRICE)[0][0], self.good)

    def test_every_name_of_today_in_the_list_is_there_once(self):
        self.assertEqual((len(oldnames.OLD), len(set(oldnames.OLD.values()))), (24, 24))
        self.assertFalse(set(oldnames.OLD) & set(oldnames.OLD.values()))


if __name__ == "__main__":
    unittest.main()
