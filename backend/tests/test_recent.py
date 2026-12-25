"""Normal games and games only Riot has: shown with ?queues=all, never counted (app/recent.py). Made-up games."""
import json
import tempfile
import threading
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import loader, recent, state
from app.main import create_app
from tftcoach.db import DB

from . import fixtures_api as fx

BOARD = [("DA_A19", 2, [fx.IE, fx.GS]), ("DA_B19", 2, [])]
LAST = 5 + 7 * 2 + 1                      # Riot's counter for 4-2, the last round of fx.game


def recorded(mid, place, ended, queue="1100"):
    t = fx.game(mid, place, ended, "TFTSet19", BOARD)
    t["queue_type"] = queue
    return loader.assign_sets([t])[0]


def riot(db, mid, place, ended, queue=1100, last=LAST, puuid="me"):
    units = [{"id": "DA_A19", "tier": 2, "items": [fx.IE, fx.GS]}, {"id": "DA_B19", "tier": 1, "items": []}]
    db.conn.execute(
        "INSERT INTO boards(match_id, puuid, patch, set_number, queue_id, game_datetime, placement, level, last_round,"
        " units, traits, augments) VALUES(?,?,'16.24',19,?,?,?,8,?,?,'[]','[]')",
        (mid, puuid, queue, ended * 1000, place, last, json.dumps(units)))


class TestCopy(unittest.TestCase):
    def test_a_copy_waits_until_the_write_is_over(self):
        with tempfile.TemporaryDirectory() as d:
            src, to = Path(d) / "tft.db", Path(d) / "copy"
            to.mkdir()
            src.write_bytes(b"half")
            journal = Path(d) / "tft.db-journal"
            journal.write_bytes(b"x")

            def finish():
                src.write_bytes(b"whole file")
                journal.unlink()
            threading.Timer(0.5, finish).start()
            state._copy_whole(src, to)
            self.assertEqual((to / "tft.db").read_bytes(), b"whole file")


class TestRecent(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def client(self, games, rows):
        db = DB(Path(self.tmp.name) / "tft.db")
        with db.conn:
            for r in rows:
                riot(db, *r[:3], **(r[3] if len(r) > 3 else {}))
        db.conn.close()
        h = state.Holder(state.Paths(None, None, self.tmp.name), interval=0)
        h.state = state.build(h.paths, games)
        c = TestClient(create_app(h, watch=False))
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        return c

    def scene(self):
        """Oldest to newest: ranked (both sources), ranked recorded without Riot's id, normal, Riot-only, other mode."""
        t = [fx.T0 + k * 7200 for k in range(6)]
        return self.client(
            [recorded("EUW1_1", 3, t[0]), recorded("no-id", 5, t[1]), recorded("EUW1_3", 8, t[2], "1090")],
            [("EUW1_1", 3, t[0]), ("EUW1_2", 5, t[1] + 600), ("EUW1_3", 8, t[2], {"queue": 1090}),
             ("EUW1_4", 2, t[3]), ("EUW1_5", 1, t[4], {"queue": 6080}), ("EUW1_6", 1, t[5], {"puuid": "someone"})])

    def test_all_queues_lists_every_game_once_newest_first(self):
        rows = self.scene().get("/api/games?queues=all").json()
        self.assertEqual([(g["match_id"], g["queue"], g["recorded"]) for g in rows],
                         [("EUW1_4", "ranked", False), ("EUW1_3", "normal", True), ("no-id", "ranked", True),
                          ("EUW1_1", "ranked", True)])

    def test_nothing_else_changes(self):
        c = self.scene()
        self.assertEqual([g["match_id"] for g in c.get("/api/games").json()], ["no-id", "EUW1_1"])
        self.assertEqual(c.get("/api/summary").json()["games"], 2)
        p = c.get("/api/card/last-game").json()["payload"]
        self.assertEqual((p["match_id"], set(p)), ("no-id", {"match_id", "place", "rounds", "moments", "habit"}))
        self.assertEqual(c.get("/api/games?queues=ranked").status_code, 422)

    def test_a_riot_only_game_has_what_riot_gives(self):
        g = self.scene().get("/api/games/EUW1_4").json()
        self.assertEqual((g["placement"], g["level_end"], g["last_round"], g["rounds"], g["recorded"], g["carry"]),
                         (2, 8, "4-2", [], False, "DA_A19"))
        self.assertEqual([(u["unit"], u["stars"]) for u in g["board"]], [("DA_A19", 2), ("DA_B19", 1)])

    def test_last_game_is_the_newest_of_the_list(self):
        c = self.scene()
        p = c.get("/api/card/last-game?queues=all").json()["payload"]
        self.assertEqual(p["match_id"], c.get("/api/games?queues=all&limit=1").json()[0]["match_id"])
        self.assertEqual((p["place"], p["queue"], p["recorded"], p["level_end"], p["last_round"], p["rounds"]),
                         (2, "ranked", False, 8, "4-2", []))
        self.assertEqual((p["habit"]["counted"], p["habit"]["why_not"]), (False, "no_data"))
        self.assertEqual([u["unit"] for u in p["board"]], ["DA_A19", "DA_B19"])

    def test_last_normal_game_keeps_its_rounds(self):
        t = fx.T0
        c = self.client([recorded("EUW1_1", 3, t), recorded("EUW1_3", 8, t + 7200, "1090")], [("EUW1_1", 3, t)])
        p = c.get("/api/card/last-game?queues=all").json()["payload"]
        self.assertEqual((p["match_id"], p["queue"], p["recorded"]), ("EUW1_3", "normal", True))
        self.assertTrue(p["rounds"])
        self.assertEqual(p["habit"]["why_not"], "not_standard")

    def test_progress_lists_them_as_left_out_and_never_as_missed(self):
        from app import card
        p = card.progress(self.scene().app.state.holder.state, now=fx.T0 + 86400)["payload"]
        self.assertEqual((p["left_out"]["not_standard"], p["left_out"]["no_data"] >= 1), (1, True))
        self.assertEqual(sum(p["left_out"].values()) + sum(b["games"] for b in p["blocks"]), 4)

    def test_another_place_or_round_or_time_is_another_game(self):
        t = recorded("no-id", 5, fx.T0)
        row = {"match_id": "EUW1_9", "queue_id": 1100, "game_datetime": (fx.T0 + 600) * 1000, "placement": 5,
               "set_number": 19, "level": 8, "last_round": LAST, "units": "[]", "augments": "[]"}
        self.assertEqual(recent.riot_only([row], [t]), [])
        for change in ({"placement": 4}, {"last_round": LAST + 1}, {"queue_id": 1090},
                       {"game_datetime": (fx.T0 + 3600) * 1000}):
            self.assertEqual(len(recent.riot_only([{**row, **change}], [t])), 1, change)
