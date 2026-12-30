"""The long run in small pieces, on made-up games: a stop, a lost process, a mistake, another order or more processors change nothing,
and nobody sees an answer before every piece is there."""
import json
import os
import re
import signal
import tempfile
import unittest
from pathlib import Path

from tests import test_arms, test_copybot
from tftlab import arms, blocks, pieces

IMAGE = "0123456789ab"
AT = {1: "4-2", 2: "4-1", 3: "4-2", 5: "4-1", 6: "4-5", 12: "4-2", 14: "4-1"}


def fight(asked):
    return test_arms.HALF(asked)


class Trap:
    """The fight model, but the first time (or every time) something goes wrong."""

    def __init__(self, folder, how, always=False):
        self.path, self.how, self.always = Path(folder) / "sprung", how, always

    def __call__(self, asked):
        if self.always or not self.path.exists():
            self.path.write_text("x")
            if self.how == "kill":
                os.kill(os.getpid(), signal.SIGKILL)
            raise ValueError("a secret: 40 health")
        return fight(asked)


class Pieces(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.at = Path(self.dir.name)

    def table(self, numbers=(3, 12), quick=fight, folds=2, games=22):
        world, teacher = test_arms.world(True), test_copybot.teacher(test_copybot.games(), debt=False, hurt=True)
        start = lambda q, i: arms.start(test_arms.one(AT[q], gold=60, i=i), AT[q], test_arms.PRICE, arms.QUESTIONS[q])
        some = range(0, games, 7)
        return pieces.Table({"quick": [(world, teacher, quick, test_arms.DEAR)] * folds},
                            {q: [{i: start(q, i) for i in some} for _ in range(folds)] for q in numbers},
                            [[k * 100 + i // 7 for i in range(games)] for k in range(folds)], test_arms.PRICE, 9)

    def go(self, name, numbers=(3, 12), quick=fight, processes=2, stop=lambda: "", turned=False, lucks=20):
        done = pieces.run(self.table(numbers, quick), list(numbers), lucks, IMAGE, self.at / name, processes, stop, turned)
        return done, self.at / name

    def test_every_spot_and_luck_once(self):
        numbers = (1, 2, 3, 5, 6, 12, 14)
        table = self.table(numbers)
        seen = [(q, k, i, n) for _, _, group, k, first, lucks in pieces.plan(table, numbers, 30) for q in group for n in lucks
                for i in table.starts[q][k] if first <= i < first + pieces.GAMES]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), {(q, k, i, n) for q in numbers for k in range(2) for i in table.starts[q][k]
                                     for n in range(200 if q == 6 else 30)})

    def test_all_questions_are_in_a_group_once(self):
        self.assertEqual(sorted(q for g in pieces.GROUPS for q in g), sorted(arms.QUESTIONS))

    def test_processors_and_order_change_nothing(self):
        one = pieces.rows(self.go("one", processes=1)[1])
        self.assertEqual(one, pieces.rows(self.go("four", processes=4)[1]))
        self.assertEqual(one, pieces.rows(self.go("turned", turned=True)[1]))
        self.assertEqual(len(one), 2 * 2 * 2 * 4 * 20)
        self.assertGreater(len({x[-2] for x in one}), 1)                    # the numbers differ, so the comparison can fail

    def test_the_same_plan_on_the_same_luck_is_the_same_game(self):
        got = {tuple(x[1:6]): x[6] for x in pieces.rows(self.go("a")[1])}
        for (q, side, *spot), value in got.items():
            if (q, side) != (3, "y"):
                self.assertEqual(value, got[12, "x", *spot])

    def test_stopped_and_gone_on(self):
        whole = pieces.rows(self.go("whole")[1])
        out = self.at / "cut"
        there = lambda: "stopped" if len(list((out / "pieces").glob("block-*.json"))) >= 2 else ""
        self.assertFalse(self.go("cut", stop=there, processes=1)[0])
        kept = {p.name: p.stat().st_mtime_ns for p in (out / "pieces").glob("block-*.json")}
        self.assertGreater(len(kept), 0)
        with self.assertRaises(SystemExit):
            pieces.open_once(out)
        self.assertFalse((out / "results.txt").exists())
        (out / "pieces" / "block-00007.new").write_text("[[half a pie")     # cut off while it was being written
        self.assertTrue(self.go("cut")[0])
        self.assertEqual(pieces.rows(out), whole)
        for name, when in kept.items():
            self.assertEqual((out / "pieces" / name).stat().st_mtime_ns, when)      # not played again

    def test_a_lost_process_and_a_mistake_are_played_again_with_the_same_luck(self):
        whole = pieces.rows(self.go("whole")[1])
        for how, says in (("kill", r"a process was lost, time 1: its piece is played again\n"), ("raise", r"piece \d+, try 1: ValueError\n")):
            folder = self.at / how
            folder.mkdir()
            done, out = self.go(how, quick=Trap(folder, how), processes=1)
            self.assertTrue(done)
            self.assertEqual(pieces.rows(out), whole)
            self.assertRegex((out / "failures.txt").read_text(), rf"\A{says}\Z")

    def test_a_piece_that_always_fails_ends_the_run(self):
        (self.at / "bad").mkdir()
        with self.assertRaisesRegex(RuntimeError, "failed 3 times"):
            self.go("bad", quick=Trap(self.at / "bad", "raise", always=True), processes=1)

    def test_the_log_shows_no_answer(self):
        _, out = self.go("log")
        for line in (out / "log.txt").read_text().splitlines():
            self.assertRegex(line, r"\Apiece \d+ \| \d+ s \| \d+ fights\Z")

    def test_other_work_is_refused(self):
        self.go("a")
        with self.assertRaises(blocks.Mixed):
            self.go("a", lucks=30)

    def test_opened_once_and_the_numbers(self):
        _, out = self.go("a", numbers=(3, 12, 14))
        text = pieces.open_once(out)
        lines = {int(x.split(" | ")[1]): x.split(" | ") for x in text.splitlines()[1:]}
        self.assertEqual(lines[12][2:4], ["+0.0000", "+0.0000 to +0.0000"])
        self.assertEqual(lines[14][2], "-1.0000")                         # 40 gold against 50: one interest less
        self.assertEqual(lines[3][4:7], ["8 of 8", "20", "8"])
        got = {tuple(x[1:6]): x[6] for x in pieces.rows(out)}
        by = [got[3, "y", *s] - got[3, "x", *s] for s in {k[2:] for k in got if k[0] == 3}]
        self.assertAlmostEqual(float(lines[3][2]), sum(by) / len(by), delta=1e-4)       # printed with four places
        with self.assertRaises(SystemExit):
            pieces.open_once(out)

    def test_not_without_the_written_word(self):
        out = self.at / "real"
        out.mkdir()
        call = ["play", "no_such_setup", "all", "30", IMAGE, str(out)]
        for text in (None, "yes", f"yes, image {IMAGE}", "yes, 30 lucks", f"yes, image {IMAGE}, 130 lucks"):
            if text:
                (out / "OK-NOUR.txt").write_text(text)
            with self.assertRaisesRegex(SystemExit, "no written word"):
                pieces.main(call)
        (out / "OK-NOUR.txt").write_text(f"Yes, image {IMAGE}, 30 lucks.")
        with self.assertRaises(ModuleNotFoundError):                         # past the door: only the set-up is missing
            pieces.main(call)
        with self.assertRaisesRegex(SystemExit, "no written word"):
            pieces.main(["play", "no_such_setup", "3,9", "30", IMAGE, str(self.at / "other")])


if __name__ == "__main__":
    unittest.main()
