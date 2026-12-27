"""/api/after-game: which augments and encounter Marwen noted after a finished game (app/after_game.py). Made-up games."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import after_game, state
from app.main import create_app

from .test_two_habits import T, played

NAMES = {"DA_19_A": "First Thing", "DA_B": "Second Thing", "DA_BPlus": "Second Thing", "DA_C": "Third Thing", "DA_X": None}
FULL = {"encounter": "Item Forge", "augments": {"2-1": "First Thing", "3-2": "Second Thing", "4-2": "Third Thing"}}
NOTHING = {"encounter": None, "augments": {"2-1": None, "3-2": None, "4-2": None}}


class TestAfterGame(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data, self.notes = Path(tmp.name) / "data", Path(tmp.name) / "notes"
        (self.data / "assets").mkdir(parents=True)
        self.notes.mkdir()
        (self.data / "assets" / "catalog.json").write_text(json.dumps(
            {"cd": {"augment": {"TFT9_Old": {"name": "Old Thing"}}},
             "dd": {"augment": {k: {"name": v} for k, v in NAMES.items()}}}), encoding="utf-8")

    def client(self, games, base="http://127.0.0.1:8780"):
        for t in games:
            t.update(set_n=19, set_from="recorder")
        h = state.Holder(None)
        h.state, h.interval = state.State(games, self.data, store={}), 0
        c = TestClient(create_app(h, watch=False, notes=self.notes), base_url=base)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        return c

    def file(self):
        return self.notes / after_game.FILE

    def in_game(self, ts):
        p = self.data / after_game.IN_GAME
        p.write_text("", encoding="utf-8")
        os.utime(p, (ts, ts))

    def test_no_finished_game_asks_nothing(self):
        out = self.client([]).get("/api/after-game").json()
        self.assertEqual((out["games"], out["in_game"]), ([], False))

    def test_lists_ranked_games_newest_first_and_the_names(self):
        out = self.client([played(0), played(1), played(2, queue="1090")]).get("/api/after-game").json()
        self.assertEqual([g["match_id"] for g in out["games"]], ["EUW1_1", "EUW1_0"])
        self.assertEqual([g["answer"] for g in out["games"]], [None, None])
        self.assertEqual(out["augments"], ["First Thing", "Second Thing", "Third Thing"])     # once each, this set only
        self.assertEqual(len({e for g in out["encounters"] for e in g["names"]}), 25)
        self.assertEqual(out["rounds"], ["2-1", "3-2", "4-2"])
        self.assertFalse(self.file().exists())                                              # looking writes nothing

    def test_an_answer_is_kept_and_can_be_changed(self):
        c = self.client([played(0), played(1)])
        self.assertEqual(c.put("/api/after-game/EUW1_0", json=FULL).status_code, 200)
        c.put("/api/after-game/EUW1_0", json={**FULL, "encounter": "Golden Gala"})
        games = {g["match_id"]: g["answer"] for g in self.client([played(0), played(1)]).get("/api/after-game").json()["games"]}
        self.assertEqual(games, {"EUW1_0": {**FULL, "encounter": "Golden Gala"}, "EUW1_1": None})
        self.assertEqual([p.name for p in self.notes.iterdir()], [after_game.FILE])

    def test_every_field_can_be_left_out(self):
        c = self.client([played(0), played(1)])
        self.assertEqual(c.put("/api/after-game/EUW1_0", json={}).json()["answer"], NOTHING)
        one = c.put("/api/after-game/EUW1_1", json={"augments": {"3-2": "First Thing"}}).json()["answer"]
        self.assertEqual(one, {"encounter": None, "augments": {"2-1": None, "3-2": "First Thing", "4-2": None}})

    def test_only_known_games_and_listed_names(self):
        c = self.client([played(0)])
        self.assertEqual(c.put("/api/after-game/EUW1_7", json=FULL).status_code, 404)
        for bad in ({"encounter": "Nope"}, {"augments": {"2-1": "Old Thing"}}, {"augments": {"5-1": "First Thing"}},
                    {"augments": ["First Thing"]}, {"note": "x"}):
            self.assertEqual(c.put("/api/after-game/EUW1_0", json=bad).status_code, 422, bad)
        self.assertFalse(self.file().exists())

    def test_nothing_during_a_game(self):
        c = self.client([played(0)])
        ended, now = T, T + 1000
        self.in_game(ended + 600)
        self.assertTrue(after_game.playing(self.data, ended, now))
        self.assertFalse(after_game.playing(self.data, ended + 700, now))      # that game is over: ask at once
        self.assertFalse(after_game.playing(self.data, ended, now + 3600))     # an old sign says nothing
        import time
        self.in_game(time.time())
        out = c.get("/api/after-game").json()
        self.assertEqual((out["in_game"], out["games"]), (True, []))
        self.assertEqual(c.put("/api/after-game/EUW1_0", json=FULL).status_code, 409)

    def test_only_on_this_pc(self):
        """The optional public link reaches the same API under its own name: no answers go out or come in there."""
        c = self.client([played(0)], base="https://some-words.trycloudflare.com")
        self.assertEqual(c.get("/api/after-game").status_code, 404)
        self.assertEqual(c.put("/api/after-game/EUW1_0", json=FULL).status_code, 404)
        self.assertFalse(self.file().exists())
        self.assertEqual(self.client([played(0)], base="http://localhost:8780").get("/api/after-game").status_code, 200)

    def test_a_broken_file_is_never_written_over(self):
        self.file().write_text("{half", encoding="utf-8")
        c = self.client([played(0)])
        self.assertEqual(c.get("/api/after-game").status_code, 503)
        self.assertEqual(c.put("/api/after-game/EUW1_0", json=FULL).status_code, 503)
        self.assertEqual(self.file().read_text(encoding="utf-8"), "{half")

    def test_a_game_that_changed_its_id_keeps_its_answer(self):
        """The two recorders name a game differently; the end time tells it is the same one."""
        self.client([played(0, mid="one-id")]).put("/api/after-game/one-id", json=FULL)
        c = self.client([played(0, mid="EUW1_0"), played(1)])
        self.assertEqual([g["answer"] for g in c.get("/api/after-game").json()["games"]], [None, FULL])
        c.put("/api/after-game/EUW1_0", json={})
        self.assertEqual(len(json.loads(self.file().read_text(encoding="utf-8"))["games"]), 1)


if __name__ == "__main__":
    unittest.main()
