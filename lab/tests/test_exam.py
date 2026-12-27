"""The exam's question maker, on made-up games: what a question shows, what stays closed, and who may not be learned from."""
import json
import tempfile
import types
import unittest

from tftlab import exam

PRICE = {"Cheap": 1, "Dear": 4}
SALT = "made up"
SECRET = types.SimpleNamespace(SALT=SALT, checks=lambda asked: [
    {"trap": t, "why": "a made-up reason", "leave out": asked[0]["leave out"], "asks": "choice", "facts": asked[0]["facts"]} for t in (True, False)])


def round_(name, **more):
    return {"r": name, "kind": "PVP", "won": 1, "gold": 30, "lvl": 7, "xp": 0, "xpm": 60, "hp0": 70, "hp1": 70, "rolls": 0, "others": [[55, 6], [90, 7]],
            "me": [["Cheap", 2, []], ["Dear", 2, []]], "bench": [["Cheap", 1]], "spare": [["DA_Component_ChainVest", 2]], **more}


def game(n, **more):
    names = [f"{s}-{r}" for s in (2, 3, 4, 5) for r in (1, 2, 3, 5, 6, 7)]
    return {"id": f"game{n}", "player": f"player{n}", "place": n % 8 + 1, "rounds": [round_(r, **{"xp": 2 * i, **more.get(r, {})}) for i, r in enumerate(names)]}


class Seen(unittest.TestCase):
    def test_nothing_from_the_round_or_later_is_shown(self):
        late = {"lvl": 9, "xp": 0, "gold": 0, "rolls": 12, "hp1": 3, "me": [["Dear", 3, []]], "bench": [], "others": [[1, 9]]}
        a, b = game(1), game(1, **{"4-2": late, "4-3": dict(late, hp0=3), "4-5": dict(late, hp0=3), "5-1": dict(late, hp0=3)})
        b["place"] = 8
        self.assertEqual(exam.seen(a, "4-2", PRICE), exam.seen(b, "4-2", PRICE))

    def test_the_round_before_is_shown(self):
        a = exam.seen(game(1), "4-2", PRICE)
        self.assertEqual((a["others' health"], a["loose items"]), ([90, 55], [["DA_Component_ChainVest", 2]]))
        self.assertNotEqual(a, exam.seen(game(1, **{"4-1": {"gold": 12}}), "4-2", PRICE))


class After(unittest.TestCase):
    def test_the_next_round_by_the_same_reader(self):
        self.assertEqual(exam.after(game(1, **{"4-5": {"hp0": 44}}), "4-2", PRICE)["health"], 44)
        for now, then in exam.NEXT.items():
            if then in exam.ROUNDS:
                x, y = exam.after(game(1), now, PRICE), exam.seen(game(1), then, PRICE)
                self.assertEqual([x[k] for k in ("level", "gold", "health")], [y[k] for k in ("level", "gold", "health")])

    def test_dead_by_then(self):
        g = game(1, **{"4-3": {"hp1": 0}})
        g["rounds"] = [r for r in g["rounds"] if r["r"] <= "4-3"]
        self.assertEqual(exam.after(g, "4-2", PRICE), {"out": True, "health": 0})

    def test_a_recording_that_stops_is_not_a_death(self):
        g = game(1)
        g["rounds"] = [r for r in g["rounds"] if r["r"] <= "4-2"]
        self.assertEqual(exam.after(g, "4-2", PRICE), "next round not known")


class Made(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [game(n) for n in range(40)]
        cls.q, cls.key, cls.group, _ = exam.make(cls.games, PRICE, lambda i: None, SECRET)

    def test_every_file_has_questions_and_each_has_its_answer(self):
        for k in ("spots", "pairs", "cards", "checks"):
            self.assertTrue(self.q[k], k)
            self.assertLessEqual({q["q"] for q in self.q[k]}, set(self.key[k]))

    def test_no_game_player_or_reason_in_a_question(self):
        shown = exam.text(self.q)
        for secret in ("game1", "player1", "made-up reason", '"trap"', '"place"', SALT):
            self.assertNotIn(secret, shown)

    def test_a_closed_field_stops_the_maker(self):
        for bad in ({"facts": {"place": 1}}, {"facts": [{"deep": {"player": "x"}}]}, {"why": 1}):
            with self.assertRaises(ValueError):
                exam.clean(bad)

    def test_the_order_and_the_numbers_do_not_follow_the_games(self):
        turned = exam.make(self.games[::-1], PRICE, lambda i: None, SECRET)
        self.assertEqual(self.q["spots"], turned[0]["spots"])
        ids = [self.key["spots"][q["q"]]["id"] for q in self.q["spots"]]
        self.assertNotEqual(ids, sorted(ids))
        self.assertNotEqual(exam.number("another salt", "spot", 1), exam.number(SALT, "spot", 1))

    def test_both_players_of_a_pair_are_left_out(self):
        for q in self.q["pairs"]:
            k = self.key["pairs"][q["q"]]
            both = {self.group[self.key["spots"][k[s]]["id"]] for s in "ab"}
            self.assertEqual(q["leave out"], sorted(both))
            self.assertNotEqual(*(self.key["spots"][k[s]]["player"] for s in "ab"))

    def test_which_spot_is_called_a_is_a_coin_toss(self):
        first = [int(self.key["spots"][k["a"]]["id"][4:]) < int(self.key["spots"][k["b"]]["id"][4:]) for k in self.key["pairs"].values()]
        self.assertTrue(.2 < sum(first) / len(first) < .8, (sum(first), len(first)))

    def test_newer_games_are_not_named(self):
        q, _, group, _ = exam.make([game(90), game(3)], PRICE, lambda i: None, SECRET, older=self.games)
        self.assertNotIn("game90", group)
        self.assertEqual({tuple(s["leave out"]) for s in q["spots"]}, {(), (self.group["game3"],)})

    def test_written_once(self):
        with tempfile.TemporaryDirectory() as d:
            sha = exam.write(d + "/x", self.q, self.key, self.group)
            with open(d + "/x/spots.json", encoding="utf-8") as f:
                self.assertEqual(exam.fingerprint(json.load(f)), sha["spots.json"])
            with self.assertRaises(FileExistsError):
                exam.write(d + "/x", self.q, self.key, self.group)


class Lobby(unittest.TestCase):
    def test_the_same_lobby_leaves_only_paper_b(self):
        names = {"a": frozenset("12345678"), "same": frozenset("123456xy"), "later": frozenset("12345678"), "other": frozenset("12345xyz")}
        ended = {"a": 0, "same": 24 * 60, "later": 26 * 60, "other": 60}
        self.assertEqual(exam.apart(["a"], ["same", "later", "other"], ended, names), ["later", "other"])


if __name__ == "__main__":
    unittest.main()
