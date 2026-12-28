"""GET /api/card/game-open: only a fresh, clear answer is a yes or a no."""
import os
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import game_open, state
from app.main import create_app


class GameOpen(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def write(self, word, age=0):
        p = self.data / game_open.FILE
        p.write_text(word, encoding="utf-8")
        os.utime(p, (time.time() - age,) * 2)

    def test_a_fresh_look_is_passed_on(self):
        for word in "yes", "no", "unknown":
            self.write(word, age=12)
            self.assertEqual(game_open.look(self.data), word)

    def test_no_look_is_unknown(self):
        self.assertEqual(game_open.look(self.data), "unknown")
        self.assertEqual(game_open.look(self.data / "nowhere"), "unknown")

    def test_an_old_look_is_unknown_whatever_it_says(self):
        for word in "yes", "no":
            for age in 40, 3600, -40:                   # -40: the clocks of the PC and the container disagree
                self.write(word, age=age)
                self.assertEqual(game_open.look(self.data), "unknown")

    def test_a_broken_look_is_unknown(self):
        for word in "", "0", "No game", "é":
            self.write(word)
            self.assertEqual(game_open.look(self.data), "unknown")

    def test_the_route_needs_no_games(self):
        h = state.Holder(None)
        h.state, h.interval = state.State([], self.data, store={}), 0
        with TestClient(create_app(h, watch=False)) as c:
            self.assertEqual(c.get("/api/card/game-open").json(), {"game_open": "unknown"})
            self.write("no")
            self.assertEqual(c.get("/api/card/game-open").json(), {"game_open": "no"})
            self.write("yes")
            r = c.get("/api/card/game-open")
            self.assertEqual((r.json(), r.headers.get("cache-control")), ({"game_open": "yes"}, "no-store"))


if __name__ == "__main__":
    unittest.main()
