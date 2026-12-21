import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from tftcoach import refresh
from tftcoach.__main__ import main
from tftcoach.db import DB


class RefreshTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.meta = self.tmp / "metatft"
        self.meta.mkdir()
        (self.meta / "1").mkdir()
        (self.meta / "1" / "a").write_bytes(b"x")
        self.db = self.tmp / "academy" / "tft-events.db"
        self.db.parent.mkdir()
        self.db.write_bytes(b"db")
        self.data = self.tmp / "data"

    def fp(self):
        return refresh.fingerprint([str(self.db), str(self.meta)])

    def test_same_files_same_print(self):
        self.assertEqual(self.fp(), self.fp())

    def test_new_or_grown_file_changes_it(self):
        a = self.fp()
        (self.meta / "1" / "b").write_bytes(b"new game")
        b = self.fp()
        (self.db.parent / "tft-events.db-wal").write_bytes(b"w")     # SQLite side file counts too
        c = self.fp()
        self.assertEqual(len({a, b, c}), 3)

    def test_touch_changes_it(self):
        a = self.fp()
        st = (self.meta / "1" / "a").stat()
        os.utime(self.meta / "1" / "a", ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
        self.assertNotEqual(a, self.fp())

    def test_missing_sources_are_fine(self):
        self.assertEqual(refresh.fingerprint([None, str(self.tmp / "nope"), str(self.tmp / "x" / "y.db")]),
                         refresh.fingerprint([]))

    def test_stamp(self):
        fp = self.fp()
        self.assertFalse(refresh.unchanged(self.data, fp))
        refresh.mark(self.data, fp)
        self.assertTrue(refresh.unchanged(self.data, fp))
        self.assertFalse(refresh.unchanged(self.data, "other"))

    def _rounds(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                main(["--data-dir", str(self.data), "rounds", "--if-changed",
                      "--db", str(self.db), "--metatft", str(self.meta)])
            except (SystemExit, Exception):
                pass  # the fake recorder files hold no games: getting past the check is the point
        return out.getvalue()

    def test_cli_skips_when_nothing_changed(self):
        DB(self.data / "tft.db")  # every command opens it, so it is part of the print
        refresh.mark(self.data, refresh.fingerprint([str(self.db), str(self.meta), str(self.data / "tft.db")]))
        self.assertIn("no new games since the last run", self._rounds())
        self.assertFalse((self.data / "reports").exists())

    def test_new_riot_game_rebuilds_pages(self):
        # an L1 sync or report stores games in tft.db; the round pages must then gain their link
        db = DB(self.data / "tft.db")
        refresh.mark(self.data, refresh.fingerprint([str(self.db), str(self.meta), str(self.data / "tft.db")]))
        db.set_meta("last_sync", 1)
        db.conn.close()
        self.assertNotIn("no new games since the last run", self._rounds())
