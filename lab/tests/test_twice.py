"""A match that was recorded twice from the same seat teaches once. Made-up games only."""
import unittest

from tftlab import copybot, season, twice

PRICE = {"DA_Taric19": 3, "DA_Leona19": 1, "DA_Vi19": 2, "DA_Amumu19": 1, "DA_Kayle19": 1}
LABELS = "2-1", "2-2", "2-3", "2-5", "2-6", "2-7"


def round_(label, gold=20, won=0, me=tuple(PRICE), op=("DA_Taric19",)):
    unit = lambda name: [name, 1, []]
    return {"r": label, "me": [unit(u) for u in me], "op": [unit(u) for u in op], "bench": [], "tr": {}, "op_tr": {}, "mt": None, "gold": gold,
            "lvl": 5, "xp": 0, "op_lvl": 1, "rolls": 0, "hp0": 90, "hp1": 85, "kind": "PVP", "won": won}


def game(name, player="p", ended=1000., labels=LABELS, **kw):
    return {"id": name, "player": player, "ended": ended, "place": 4, "rounds": [round_(k, **kw) for k in labels]}


def ids(games):
    return [g["id"] for g in games]


class Twice(unittest.TestCase):
    def test_the_same_seat_teaches_once(self):
        kept, out = twice.once([game("a"), game("b", ended=1001.), game("c", ended=9000.)])
        self.assertEqual((ids(kept), out), (["a", "c"], {"b"}))

    def test_the_good_recording_stays_even_if_it_is_shorter(self):
        kept, out = twice.once([game("a"), game("b", ended=1001., labels=LABELS[:3])], spoiled={"a"})
        self.assertEqual((ids(kept), out), (["b"], {"a"}))

    def test_of_two_good_ones_the_longer_stays(self):
        kept, out = twice.once([game("a", labels=LABELS[:3]), game("b", ended=1001.)])
        self.assertEqual((ids(kept), out), (["b"], {"a"}))

    def test_two_seats_of_one_lobby_both_stay(self):
        games = [game("a"), game("b", player="q", won=1)]
        self.assertEqual(twice.once(games), (games, set()))

    def test_the_next_game_of_a_player_stays(self):
        games = [game("a"), game("b", ended=2500.)]
        self.assertEqual(twice.once(games), (games, set()))

    def test_two_that_end_together_but_differ_stop_the_loading(self):
        with self.assertRaises(twice.Differ):
            twice.once([game("a"), game("b", ended=1001., gold=30)])

    def test_the_bot_and_its_rivals_learn_a_choice_and_a_defeat_once(self):
        others = [game(f"o{n}", player=f"o{n}", ended=9000. + 5000 * n) for n in range(7)]
        kept, _ = twice.once([game("a"), game("b", ended=1001.), *others])
        world = season.World(kept, PRICE, None)
        self.assertEqual((len(world.donors), len(world.lost["2"])), (8, 8 * len(LABELS)))
        teacher = copybot.Teacher(kept, PRICE, copybot.VERSIONS[5])
        self.assertEqual(len(teacher.spots["2-2"][0]), 8)

    def test_a_fight_between_two_seats_is_one_defeat(self):
        others = [game(f"o{n}", player=f"o{n}", ended=9000. + 5000 * n, won=1) for n in range(7)]
        kept, _ = twice.once([game("a", won=0), game("b", player="q", won=1), *others])
        self.assertEqual(len(season.World(kept, PRICE, None).lost["2"]), len(LABELS))


if __name__ == "__main__":
    unittest.main()
