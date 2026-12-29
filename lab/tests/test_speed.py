"""When the next speed step is proven, by the real records and the request log."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tftcoach import challengers, gate
from tftlab import daily, ranks


class Proven(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d, self.t = Path(tmp.name), gate.BEGAN + 30000

    def run_(self, n, job="fights", start=None, end=True, other=0, code=200):
        """n answers in one run, one a minute."""
        start = self.t if start is None else start
        path = challengers.record_path(self.d) if job == "fights" else ranks._file(self.d, "record.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            for t, what in ((start, "start"), (start + n * 60 + 1, "finish"))[:2 if end else 1]:
                f.write(json.dumps({"t": t, "run": start, "job": job, "what": what, "why": "complete", "new": n, "failed": 0}) + "\n")
        self.log([start + 60 * k for k in range(n)], job, code)
        self.log([start + 60 * k + 1 for k in range(other)], "games", 200)
        self.t = start + n * 60 + 100

    def log(self, times, job, code):
        for t in times:
            f = gate.log_file(self.d, t)
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as out:
                out.write(json.dumps({"t": t, "job": job, "kind": "game", "id": None, "code": code}) + "\n")

    def why(self, since=gate.BEGAN):
        return daily.unproven(self.d, since, self.t)

    def test_a_finished_run_of_300(self):
        for job in ("fights", "ranks"):
            with self.subTest(job=job):
                self.setUp()
                self.assertIn("no finished run", self.why())
                self.run_(299, job)
                self.assertIn("no finished run", self.why())
                self.run_(300, job)
                self.assertEqual(self.why(), "")

    def test_two_short_runs_are_not_one_long_one(self):
        self.run_(200)
        self.run_(200)
        self.assertIn("no finished run", self.why())

    def test_a_run_that_is_still_going_or_crashed_does_not_count(self):
        self.run_(400, end=False)
        self.assertIn("no finished run", self.why())
        self.run_(10)
        self.assertIn("no finished run", self.why(), "nor does its start belong to the next end")

    def test_requests_of_other_jobs_and_without_an_answer_do_not_count(self):
        self.run_(200, other=200)
        self.assertIn("no finished run", self.why())
        self.run_(400, code=None)
        self.assertIn("no finished run", self.why())

    def test_only_runs_of_the_present_step_count(self):
        self.run_(400)
        self.assertIn("no finished run", self.why(since=gate.BEGAN + 30001))

    def test_a_refusal_since_the_step_began(self):
        self.run_(400)
        for code in (429, 401, 403, 451):
            with self.subTest(code=code):
                self.log([self.t], "global", code)
                self.t += 1
                self.assertIn("refused", self.why())
                self.assertEqual(self.why(since=gate.BEGAN), self.why())
        self.assertIn("no finished run", self.why(since=self.t))

    def test_the_ranks_reckon_with_the_present_step(self):
        noon = self.t - self.t % 86400 + 43200
        said = {}
        for step in (1, 2):
            gate.set_speed(self.d, step, "x", "y", lambda since: "", noon - 1)
            said[step] = ranks.most_an_hour(self.d, noon), ranks.room(self.d, noon), ranks.left(self.d, noon)
        self.assertEqual((said[1][0], said[2][0]), (30, 60))
        self.assertGreater(said[2][1], said[1][1], "2880 instead of 2000 in 24 hours, and more of the next list falls in them")
        self.assertGreater(said[2][2], said[1][2])

    def command(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["daily", *args, "--data", str(self.d)]), mock.patch("time.time", lambda: self.t), \
                mock.patch.object(gate, "_free", return_value=1e12), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                daily.main()
            except SystemExit as exc:
                return exc.code, out.getvalue()
        return 0, out.getvalue()

    def test_the_command(self):
        self.assertNotEqual(self.command("speed", "--step", "2", "--who", "x")[0], 0)
        code, said = self.command("speed", "--step", "2", "--who", "x", "--why", "y")
        self.assertNotEqual(code, 0)
        self.assertIn("no finished run", said)
        self.assertFalse(gate.speed_file(self.d).exists())
        self.run_(300)
        code, said = self.command("speed", "--step", "2", "--who", "x", "--why", "y")
        self.assertEqual(code, 0, said)
        self.assertIn("speed: step 2 of 4", said)
        self.assertIn("120 in the last hour", said)
        self.assertEqual(gate.speed(self.d)["step"], 2)
        self.assertNotEqual(self.command("speed", "--step", "3", "--who", "x", "--why", "y")[0], 0, "the run was one of step 1")


if __name__ == "__main__":
    unittest.main()
