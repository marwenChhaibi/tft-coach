import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tftlab import fights, table
from tftlab.patches import utc


class Table(unittest.TestCase):
    def test_counts_come_from_the_files(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        for sub in ("collect", "challengers"):
            (d / sub).mkdir()
        (d / "challengers" / "boards.json").write_text(json.dumps({"url": {"a": "u", "b": "u"}}))
        with closing(sqlite3.connect(d / "collect" / "collect.db")) as db, db:
            db.execute("CREATE TABLE matches(match_id, set_number, queue_id, game_datetime, patch)")
            db.execute("CREATE TABLE recordings(recording_id, set_number, ended_at)")
            db.execute("CREATE TABLE players(puuid, tier)")
            db.executemany("INSERT INTO matches VALUES(?,19,?,?,'unknown')", [
                ("m1", 1100, utc(2026, 12, 3) * 1000), ("m2", 1090, utc(2026, 12, 22) * 1000),
                ("m3", 1100, utc(2026, 12, 18, 12) * 1000)])
            db.executemany("INSERT INTO players VALUES(?,?)", [("1", "CHALLENGER"), ("2", "GOLD")])
        b = [["TFT19_A", 1, []]]

        def rnd(op, won=1, kind="PVP"):
            return {"r": "2-1", "kind": kind, "won": won, "me": b, "op": op, "tr": {}, "op_tr": {}}

        def game(i, player, rounds, set_="TFTSet19", day=22):
            return {"id": i, "player": "p_" + player * 12, "set": set_, "ended": utc(2026, 12, day), "rounds": rounds}
        fights.write(d, "challengers", [game("a", "a", [rnd(b), rnd(b, 0), rnd(b, None), rnd(b, 1, "PVE")]),
                                        game("b", "b", [rnd([])])])
        fights.write(d, "mine", [game("x", "c", [rnd(b)], day=3), game("y", "c", [rnd(b)], "TFTSet18")])
        rows = {k: v for k, v, _ in table.lines(table.facts(d))}
        self.assertEqual(rows["Marwen's recordings, round by round"], "2 games (1 Set 19, 1 Set 18), 2 fights")
        self.assertEqual(rows["...downloaded, with both boards"],
                         "**1 games, 2 players, 2 fights** (1 more without both boards)")
        self.assertEqual(rows["Set 19 fights usable"],
                         "**3 from 3 games** (19.1: 1, 19.2: 0, 19.2b: 2, uncertain: 0)")
        self.assertEqual(rows["Riot matches, final boards only"],
                         "3 (2 ranked Set 19: 19.1: 1, 19.2: 0, 19.2b: 0, uncertain: 1)")
        self.assertTrue(rows["Patch stamps"].startswith("7 of 7 rows marked: 5 sure, 2 uncertain."))


if __name__ == "__main__":
    unittest.main()
