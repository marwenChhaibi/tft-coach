"""The lobby rule of 28 December 2026, on made-up recordings."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tftlab import fights, lobbies

MINUTE = 60.0


def rec(i, minute, player=None, fight=None):
    """A recording with one fight. `fight`: the same word gives the same two boards."""
    word = fight or i
    r = {"r": "3-2", "me": [[f"DA_{word}19", 1, []]], "op": [["DA_Jax19", 1, []]], "tr": {}, "op_tr": {}, "won": True, "mt": None}
    return {"id": i, "ended": minute * MINUTE, "player": player or f"p{i}", "rounds": [r]}


def crew(word, n=8):
    return frozenset(f"{word} {k}" for k in range(n))


class Same(unittest.TestCase):
    def setUp(self):
        # one fight per game, whatever the reader of boards asks for
        p = mock.patch.object(lobbies.stage1, "fights_of", lambda games: [(None, k, g["rounds"][0]) for k, g in enumerate(games)])
        p.start()
        self.addCleanup(p.stop)

    def one(self, a, b, known):
        lobby = lobbies.same([a, b], known)
        return lobby[a["id"]] == lobby[b["id"]]

    def test_six_names_within_25_minutes(self):
        six, five = crew("x", 6) | crew("y", 2), crew("x", 5) | crew("y", 3)
        self.assertTrue(self.one(rec("a", 0), rec("b", 25), {"a": crew("x"), "b": six}))
        self.assertFalse(self.one(rec("a", 0), rec("b", 25), {"a": crew("x"), "b": five}))
        self.assertFalse(self.one(rec("a", 0), rec("b", 25.1), {"a": crew("x"), "b": crew("x")}))

    def test_a_shared_fight_within_an_hour_needs_no_names(self):
        self.assertTrue(self.one(rec("a", 0, fight="f"), rec("b", 60, fight="f"), {}))
        self.assertTrue(self.one(rec("a", 0, fight="f"), rec("b", 60, fight="f"), {"a": crew("x"), "b": crew("y")}))
        self.assertFalse(self.one(rec("a", 0, fight="f"), rec("b", 61, fight="f"), {}))

    def test_the_link_goes_on_through_a_third_recording(self):
        games = [rec("a", 0), rec("b", 20, fight="f"), rec("c", 70, fight="f"), rec("d", 40), rec("e", 21)]
        lobby = lobbies.same(games, {"a": crew("x"), "b": crew("x"), "d": crew("x"), "e": crew("z")})
        self.assertEqual(len({lobby[i] for i in "abcd"}), 1)            # a-b and b-d by names, b-c by a fight
        self.assertNotEqual(lobby["e"], lobby["a"])

    def test_unseen_by_hand(self):
        judged = [rec("j", 1000, "judge"), rec("n", 5000, "judge")]                      # n has no names
        games = [rec("own", 9000, "judge"), rec("twin", 1010), rec("fight", 1050, fight="j"), rec("other", 1010),
                 rec("bare near", 1060), rec("bare far", 1061), rec("by n", 5025), rec("past n", 5026)]
        known = {"j": crew("x"), "twin": crew("x"), **{i: crew(i) for i in ("own", "fight", "other", "by n", "past n")}}
        self.assertEqual(lobbies.unseen(games, judged, known), {"other", "bare far", "past n"})

    def test_a_judging_players_other_recording(self):
        """Not a judged game: it removes nameless recordings within the hour, and has no 25-minute zone of its own."""
        games = [rec("more", 5000, "judge"), rec("bare", 5059), rec("named", 5001)]
        self.assertEqual(lobbies.unseen(games, [rec("j", 0, "judge")], {"j": crew("x"), "named": crew("y")}), {"named"})

    def test_a_link_between_two_teaching_games_counts(self):
        """`far` meets the judged game only through `mid`, which it shares a fight with."""
        games = [rec("mid", 20, fight="f"), rec("far", 70, fight="f")]
        known = {i: crew("x" if i != "far" else "y") for i in ("j", "mid", "far")}
        self.assertEqual(lobbies.unseen(games, [rec("j", 0, "judge")], known), set())


class Names(unittest.TestCase):
    def test_gone_damaged_and_empty_files_have_no_names(self):
        with tempfile.TemporaryDirectory() as d:
            for i, body in (("full", {"n": 8}), ("few", {"n": 5}), ("empty", {"n": 0}), ("bad", None), ("cut", {"n": 8})):
                p = Path(fights.raw_path(d, i))
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"not a zip" if body is None else gzip.compress(json.dumps(body).encode()))
            p.write_bytes(p.read_bytes()[:-9])
            with mock.patch.object(lobbies.exam, "lobby", lambda raw: crew("x", raw["n"]) | {None}):
                self.assertEqual(lobbies.names(d, ["full", "few", "empty", "bad", "cut", "gone"]),
                                 {"full": crew("x"), "few": crew("x", 5)})


if __name__ == "__main__":
    unittest.main()
