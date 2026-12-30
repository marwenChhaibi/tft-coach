"""Work in saved blocks: a stopped run gives the same result as an unbroken one, and other work is never mixed in."""
import re
import tempfile
import unittest
from pathlib import Path

from tftlab import blocks

SCRIPT = Path("/repo/scripts/idle.ps1")


def tell(item, seed):
    return [item, seed]


def fails(item, seed):
    if item == 7:
        raise ValueError("seven")
    return item


class Blocks(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.out = Path(self.dir.name)

    def go(self, name, items=range(53), work=tell, **kw):
        kw = {"size": 5, "processes": 2, "stop": lambda: "", "log": lambda *_: None, **kw}
        return blocks.run(items, work, self.out / name, **kw)

    def test_order_and_seeds(self):
        self.assertTrue(self.go("a"))
        got = blocks.read(self.out / "a")
        self.assertEqual([x for x, _ in got], list(range(53)))
        self.assertEqual(len({s for _, s in got}), 53)
        self.assertTrue(self.go("b", processes=1, size=9))
        self.assertEqual(blocks.read(self.out / "b"), got)            # neither the block nor the process matters

    def test_stopped_and_continued(self):
        self.go("whole")
        asked = iter(["", "a game"])
        self.assertFalse(self.go("cut", stop=lambda: next(asked)))
        with self.assertRaises((FileNotFoundError, ValueError)):
            for f in list((self.out / "cut").glob("block-*.json"))[:1]:
                f.unlink()                                            # at least one block is missing
            blocks.read(self.out / "cut")
        (self.out / "cut" / "block-00003.new").write_text("[1, 2")     # cut off while writing
        self.assertTrue(self.go("cut"))
        self.assertEqual(blocks.read(self.out / "cut"), blocks.read(self.out / "whole"))

    def test_done_blocks_are_not_done_again(self):
        self.go("a")
        before = {f.name: f.stat().st_mtime_ns for f in (self.out / "a").glob("block-*")}
        self.assertTrue(self.go("a", work=fails))                     # would fail if it ran
        self.assertEqual(before, {f.name: f.stat().st_mtime_ns for f in (self.out / "a").glob("block-*")})

    def test_other_work_is_refused(self):
        self.go("a")
        for change in ({"items": range(54)}, {"version": "2"}, {"size": 6}):
            with self.subTest(change), self.assertRaises(blocks.Mixed):
                self.go("a", **change)
        (self.out / "a" / "plan.json").unlink()
        with self.assertRaises(blocks.Mixed):
            self.go("a")

    def test_a_mistake_is_not_hidden(self):
        with self.assertRaisesRegex(ValueError, "seven"):
            self.go("a", work=fails)

    def test_the_file_of_the_script(self):
        self.assertEqual(blocks.watch(self.out / "none")(), "")
        sign = self.out / "alive"
        sign.write_text("1")
        stop = blocks.watch(sign)
        self.assertEqual(stop(), "")
        sign.unlink()
        self.assertTrue(stop())
        self.assertFalse(self.go("a", stop=stop))


@unittest.skipUnless(SCRIPT.exists(), "the repository is not mounted")
class Script(unittest.TestCase):
    """What can be read in the script. Its rules are tried with -Check, on the PC."""

    def setUp(self):
        self.text = SCRIPT.read_text(encoding="utf-8")

    def test_containers(self):
        for flag in ("'--rm'", "'--network', 'none'", "'--pull', 'never'", "'--memory'", "'--cpus'"):
            self.assertIn(flag, self.text)
        self.assertEqual(re.findall(r'-ArgumentList "([^"]+)"', self.text), ["update --cpus $cap $id", "kill $id"])   # besides run, and
        self.assertEqual(self.text.count("if (Test-Path $job.cid) {"), 2)                 # only on the container it started itself
        self.assertNotRegex(self.text, r"docker (stop|rm|compose|system)|taskkill|Stop-Process")

    def test_plain_text(self):
        self.assertTrue(self.text.isascii())     # Windows PowerShell reads other letters wrong without a mark

    def test_it_looks_often_enough(self):
        self.assertLessEqual(int(re.search(r"\$EVERY = (\d+)", self.text)[1]), 5)
        self.assertIn("$QuietSeconds = 600", self.text)

    def test_a_job_without_enough_memory_waits_and_one_killed_twice_stops(self):
        self.assertEqual(re.search(r"\$MOST_STUCK = (\d+)", self.text)[1], "2")
        for part in ("Get-Room (Get-Gb $wants.memory_gb $free) $wants.gb_least", "Get-Stuck $code $stuck $job.had $has",
                     "Test-Again $code $said2 $times $stuck", "without one more finished piece"):
            self.assertIn(part, self.text)


if __name__ == "__main__":
    unittest.main()
