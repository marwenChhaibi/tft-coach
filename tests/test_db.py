"""tft.db with two jobs writing at once (the ladder sync and the coach run side by side)."""
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

from tftcoach.db import DB


class TwoJobs(unittest.TestCase):
    def test_a_second_job_waits_for_the_first(self):
        """The first job holds the file for 7 seconds, longer than sqlite's own 5-second wait."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tft.db"
            DB(path).conn.close()
            held = threading.Event()

            def first():
                con = sqlite3.connect(path, isolation_level=None)
                con.execute("BEGIN EXCLUSIVE")
                con.execute("INSERT INTO meta VALUES('first', '1')")
                held.set()
                time.sleep(7)
                con.execute("COMMIT")
                con.close()

            t = threading.Thread(target=first)
            t.start()
            held.wait()
            try:
                db = DB(path)
                db.set_meta("second", 1)
                self.assertEqual((db.get_meta("first"), db.get_meta("second")), ("1", "1"))
                db.conn.close()
            finally:
                t.join()


if __name__ == "__main__":
    unittest.main()
