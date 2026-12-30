"""scripts/second_copy.py on made-up files."""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "second_copy.py"
NOW = 1_800_000_000.0


@unittest.skipUnless(SCRIPT.exists(), "the whole repo is not in this image")
class TestSecondCopy(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("second_copy", SCRIPT)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data, self.to = Path(tmp.name) / "data", Path(tmp.name) / "copy"
        self.to.mkdir()
        self.put("raw/challengers/a.json.gz", b"one")
        self.put("raw/ranks/b.json.gz", b"two")
        self.put("game-look", b"no")
        self.asked(NOW - 700)

    def put(self, name, what, at=NOW):
        p = self.data / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(what)
        os.utime(p, (at, at))

    def asked(self, t):
        self.put("requests/2026-12-30.jsonl", (json.dumps({"t": t, "job": "fights", "code": 200}) + "\n").encode())

    def run_(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = self.tool.main(["--data", str(self.data), "--to", str(self.to)], now=lambda: self.now)
        self.now += 1
        return code, out.getvalue()

    now = NOW

    def kept(self):
        return {p.relative_to(self.to / "raw").as_posix(): p.read_bytes() for p in (self.to / "raw").rglob("*") if p.is_file()}

    def test_it_copies_everything_and_proves_it(self):
        code, said = self.run_()
        self.assertEqual(code, 0, said)
        self.assertEqual(self.kept(), {"challengers/a.json.gz": b"one", "ranks/b.json.gz": b"two"})
        self.assertIn("recordings 2 files, 6 bytes; copy 2 files; added 2; same print 2; different 0; missing 0", said)
        sheet, = (self.to / "prints").iterdir()
        self.assertEqual(len(sheet.read_text().splitlines()), 2)

    def test_again_adds_only_what_is_new(self):
        self.run_()
        old = self.to / "raw/challengers/a.json.gz"
        os.utime(old, (5, 5))
        self.put("raw/challengers/c.json.gz", b"three")
        code, said = self.run_()
        self.assertEqual((code, len(self.kept())), (0, 3))
        self.assertIn("added 1;", said)
        self.assertEqual(old.stat().st_mtime, 5, "an old file was written again")
        self.assertEqual(len(list((self.to / "prints").iterdir())), 2, "each run has its own sheet")

    def test_a_different_file_is_reported_and_both_stay(self):
        self.run_()
        self.put("raw/challengers/a.json.gz", b"ONE")            # as long as before
        self.put("raw/ranks/d.json.gz", b"four")
        code, said = self.run_()
        self.assertEqual(code, 1)
        self.assertIn("DIFFERENT, nothing changed: challengers/a.json.gz", said)
        self.assertEqual(self.kept()["challengers/a.json.gz"], b"one")
        self.assertEqual((self.data / "raw/challengers/a.json.gz").read_bytes(), b"ONE")
        self.assertIn("ranks/d.json.gz", self.kept(), "new files are still added")

    def test_a_file_gone_from_the_recordings_stays_in_the_copy(self):
        self.run_()
        (self.data / "raw/ranks/b.json.gz").unlink()
        code, said = self.run_()
        self.assertEqual((code, self.kept()["ranks/b.json.gz"]), (0, b"two"))
        self.assertIn("only in the copy 1", said)

    def test_half_a_file_never_counts_as_a_copy(self):
        half = self.to / "raw/challengers/a.json.gz.part"
        half.parent.mkdir(parents=True)
        half.write_bytes(b"o")
        self.put("raw/challengers/x.tmp", b"the download is still writing this")
        self.assertEqual(self.run_()[0], 0)
        self.assertEqual(self.kept(), {"challengers/a.json.gz": b"one", "ranks/b.json.gz": b"two"})

    def test_a_copy_that_arrives_damaged_gets_no_name(self):
        real = self.tool.sha
        with mock.patch.object(self.tool, "sha", lambda p: "x" if str(p).endswith(".part") else real(p)):
            with self.assertRaisesRegex(OSError, "whole"):
                self.run_()
        self.assertEqual([n for n in self.kept() if not n.endswith(".part")], [])

    def test_not_during_a_game_or_a_download(self):
        cases = {"game open": lambda: self.put("game-look", b"yes"),
                 "no answer": lambda: self.put("game-look", b"unknown"),
                 "old look": lambda: self.put("game-look", b"no", NOW - 31),
                 "no look": lambda: (self.data / "game-look").unlink(),
                 "download": lambda: self.put("lab/daily-alive", b"1", NOW - 5),
                 "another job": lambda: self.asked(NOW - 500),
                 "log not readable": lambda: self.put("requests/2026-12-31.jsonl", b"{half")}
        for name, change in cases.items():
            with self.subTest(name):
                self.setUp()
                self.now = NOW
                change()
                code, said = self.run_()
                self.assertEqual(code, 2, said)
                self.assertFalse((self.to / "raw").exists())

    def test_a_dead_sign_of_life_does_not_hold_it_back(self):
        self.put("lab/daily-alive", b"1", NOW - 3600)
        self.assertEqual(self.run_()[0], 0)

    def test_a_game_that_starts_ends_it_and_the_rest_comes_later(self):
        answers = iter(["", "", "a game is open"])
        with mock.patch.object(self.tool, "busy", lambda *a: next(answers)):
            code, said = self.run_()
        self.assertEqual((code, len(self.kept())), (2, 1))
        self.assertIn("stopped after 1 new files: a game is open", said)
        self.assertEqual((self.run_()[0], len(self.kept())), (0, 2))

    def test_a_wrong_folder_is_refused(self):
        for to in (self.data / "raw", self.data / "raw" / "copy", self.data):
            with self.subTest(str(to)), self.assertRaisesRegex(ValueError, "outside"):
                self.tool.copy(self.data / "raw", to)
        with self.assertRaisesRegex(ValueError, "no recordings"):
            self.tool.copy(self.to, self.data / "elsewhere")
        self.to.rmdir()
        self.assertEqual(self.run_()[0], 2)


if __name__ == "__main__":
    unittest.main()
