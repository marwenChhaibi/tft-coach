import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tftlab import fights, lock, patches, stamps
from tftlab.patches import stamp, utc


def got(*when, set_=19):
    m = stamp(set_, utc(*when))
    return m["patch"], m["period"], m["uncertain"]


class Stamps(unittest.TestCase):
    def test_far_from_a_change_the_stamp_is_sure(self):
        self.assertEqual(got(2026, 12, 3), ("19.1", "19.1", False))
        self.assertEqual(got(2026, 12, 14, 12), ("19.1", "19.1", False))
        self.assertEqual(got(2026, 12, 16, 10), ("19.2", "19.2", False))
        self.assertEqual(got(2026, 12, 22), ("19.2", "19.2b", False))

    def test_around_a_change_it_is_uncertain_not_guessed(self):
        self.assertEqual(got(2026, 12, 14, 14), (None, None, True))
        self.assertEqual(got(2026, 12, 15, 19), (None, None, True))
        self.assertEqual(got(2026, 12, 16, 8), (None, None, True))      # may have started before the window closed
        self.assertEqual(got(2026, 12, 18, 12), ("19.2", None, True))   # the patch is sure, the mid-patch is not

    def test_no_table_no_guess(self):
        for m in (stamp(18, utc(2026, 12, 3)), stamp(None, utc(2026, 12, 3)), stamp(19, None),
                  stamp(19, utc(2026, 11, 20)), stamp(19, utc(2027, 1, 8))):
            self.assertTrue(m["uncertain"] and m["why"] and m["patch"] is None)

    def test_the_set_is_read_from_every_form(self):
        self.assertEqual([patches.set_number(x) for x in (19, "19", "TFTSet19", None, "x")], [19, 19, 19, None, None])

    def test_the_cut_time(self):
        self.assertEqual(patches.side(utc(2026, 12, 15, 18)), "19.1")
        self.assertEqual(patches.side(utc(2026, 12, 15, 19)), "19.2")
        self.assertEqual(patches.side(utc(2026, 12, 18, 19)), "19.2b")


class Lock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "collect").mkdir()
        self.t0 = utc(2026, 12, 20)
        with closing(sqlite3.connect(self.d / "collect" / "collect.db")) as db, db:
            db.execute("CREATE TABLE matches(match_id, set_number, game_datetime)")
            db.execute("CREATE TABLE recordings(recording_id, set_number, ended_at)")
            db.executemany("INSERT INTO matches VALUES(?,19,?)", [(f"m{i}", (self.t0 + i) * 1000) for i in range(10)])
            db.executemany("INSERT INTO recordings VALUES(?,19,?)", [(f"c{i}", self.t0 + i) for i in range(12)])
        self.put("challengers", "c", 10)
        self.put("mine", "y", 5)

    def put(self, src, letter, n):
        fights.write(self.d, src, [{"id": f"{letter}{i}", "player": "p_" + "0" * 12, "set": "TFTSet19",
                                    "ended": self.t0 + i} for i in range(n)])

    def test_nothing_is_given_before_there_is_a_lock(self):
        with self.assertRaises(lock.Locked):
            lock.games(self.d, "mine")

    def test_the_newest_fifth_is_left_out(self):
        lock.make(self.d)
        self.assertEqual([g["id"] for g in lock.games(self.d, "challengers")], [f"c{i}" for i in range(8)])
        self.assertEqual([g["id"] for g in lock.games(self.d, "mine")], [f"y{i}" for i in range(4)])
        self.assertEqual(len(lock.matches(self.d)), 8)
        self.assertEqual(lock.games(self.d, "mine")[0]["stamp"]["period"], "19.2b")

    def test_the_same_game_is_locked_in_both_stores(self):
        lock.make(self.d)
        self.assertEqual([g["id"] for g in lock.matches(self.d, "recordings")], [f"c{i}" for i in range(8)])

    def test_a_locked_game_is_refused_by_id(self):
        lock.make(self.d)
        self.assertEqual(lock.get(self.d, "challengers", "c7")["id"], "c7")
        with self.assertRaises(lock.Locked):
            lock.get(self.d, "challengers", "c8")

    def test_a_newer_game_downloaded_later_is_locked_too(self):
        lock.make(self.d)
        self.put("challengers", "c", 14)
        self.assertEqual(len(lock.games(self.d, "challengers")), 8)

    def test_opening_needs_a_reason_and_is_logged(self):
        lock.make(self.d)
        with self.assertRaises(lock.Locked):
            lock.opened(self.d, "challengers", "checker", " ")
        self.assertEqual(lock.openings(self.d), [])
        self.assertEqual(len(lock.opened(self.d, "challengers", "checker", "rule 1")), 2)
        lock.opened(self.d, "mine", "checker", "rule 1")
        self.assertEqual([(x["store"], x["games"], x["why"]) for x in lock.openings(self.d)],
                         [("challengers", 2, "rule 1"), ("mine", 1, "rule 1")])

    def test_a_lock_is_never_replaced(self):
        lock.make(self.d)
        before = lock.path(self.d).read_text()
        with self.assertRaises(FileExistsError):
            lock.make(self.d)
        self.assertEqual(lock.path(self.d).read_text(), before)

    def test_every_game_has_a_row(self):
        self.assertEqual(stamps.make(self.d), 10 + 12 + 10 + 5)
        self.assertEqual(stamps.load(self.d, "matches")["m3"]["period"], "19.2b")


if __name__ == "__main__":
    unittest.main()
