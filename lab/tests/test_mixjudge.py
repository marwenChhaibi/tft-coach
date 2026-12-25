"""The mix's single judging, on made-up games: one opening for both models, fixed files, fixed marks."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tests import test_stage1b as base
from tftlab import lock, mixjudge, stage1b

WEIGHTS = {p: {"hao": .8, "v2": .3} for p in ("early", "middle", "late")}


def knows(r):
    d = sum(base.POWER[u[0]] for u in r["me"]) - sum(base.POWER[u[0]] for u in r["opponent"])
    return float(1 / (1 + np.exp(-d)))


def simulators(d):
    """A made-up simulators' folder, frozen. Returns the mark of its frozen.json."""
    d = Path(d)
    (d / "sim" / ".git").mkdir(parents=True)
    (d / "sim" / "code.txt").write_text("fight")
    (d / "sim" / ".git" / "log").write_text("1")
    (d / "one.txt").write_text("x")
    (d / "frozen.json").write_text(json.dumps({"weights": WEIGHTS, "version 2": stage1b.FROZEN,
                                               "files": {n: mixjudge.tree(d / n) for n in ("sim", "one.txt")}}))
    return stage1b._sha(d / "frozen.json")


class Frozen(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        p = mock.patch.object(mixjudge, "FROZEN", simulators(self.d))
        p.start()
        self.addCleanup(p.stop)

    def test_unchanged_is_taken_and_git_history_does_not_count(self):
        (self.d / "sim" / ".git" / "log").write_text("2")
        self.assertEqual(mixjudge.frozen(self.d)["weights"], WEIGHTS)

    def test_a_changed_new_or_lost_file_is_refused(self):
        for change in (lambda: (self.d / "sim" / "code.txt").write_text("fighT"), lambda: (self.d / "sim" / "more").write_text(""),
                       lambda: (self.d / "one.txt").unlink()):
            with self.subTest():
                self.setUp()
                change()
                with self.assertRaisesRegex(lock.Locked, "changed since"):
                    mixjudge.frozen(self.d)

    def test_another_frozen_file_or_version_2_is_refused(self):
        with mock.patch.object(stage1b, "FROZEN", "other"), self.assertRaisesRegex(lock.Locked, "another version 2"):
            mixjudge.frozen(self.d)
        (self.d / "frozen.json").write_text("{}")
        with self.assertRaisesRegex(lock.Locked, "not the committed mix"):
            mixjudge.frozen(self.d)


def rows(n=600, meta=.5):
    out = []
    for i in range(n):
        out.append({"f": (f"{2 + i % 4}-2", [], {}, [], {}, i % 2), "hint": meta, "lobby": i // 6, "key": f"g {i}"})
    return out


class Score(unittest.TestCase):
    def test_without_an_answer_version_2_stands_alone(self):
        got = mixjudge.chances(["2-1", "4-2"], [.7, .7], [None, .7], WEIGHTS)
        self.assertAlmostEqual(got[0], .7)
        self.assertNotAlmostEqual(got[1], .7)

    def run_with(self, gap, meta=.5):
        """The mix against a version 2 that knows nothing and a MetaTFT of `meta`, moved by a fixed difference."""
        r = rows(meta=meta)
        sim = {x["key"]: .9 if x["f"][5] else .1 for x in r}
        with mock.patch.object(mixjudge, "spread", side_effect=lambda d, l: {"n": len(d), "lobbies": 9, "by": gap[0], "range": gap[1]}):
            return mixjudge.score(r, [.5] * len(r), sim, WEIGHTS)

    def test_the_marks_at_their_edges(self):
        for by, span, one, two in ((-.001, [-.01, .005], True, False), (-.001, [-.01, .0051], False, False),
                                   (.0001, [-.01, .001], False, False), (-.01, [-.02, -.0001], True, True), (-.01, [-.02, 0], True, False)):
            o = self.run_with((by, span))
            self.assertEqual(list(o["marks"].values()), [one, two], (by, span))
            self.assertEqual(o["state"], "ok" if one and two else "off")

    def test_numbers_parts_and_missing_ones(self):
        r = rows()
        r[0]["hint"] = None
        sim = {x["key"]: .9 if x["f"][5] else .1 for x in r}
        sim["g 1"] = None
        o = mixjudge.score(r, [.5] * len(r), sim, WEIGHTS)
        self.assertEqual((o["n"], o["not played"], o["no MetaTFT number"]), (600, 1, 1))
        self.assertEqual([(k, v["minus MetaTFT"]["n"], v["minus version 2"]["n"]) for k, v in o["parts"].items()],
                         [("all", 599, 600), ("early", 299, 300), ("middle", 150, 150), ("late", 150, 150)])
        self.assertEqual(o["parts"]["all"]["minus version 2"]["lobbies"], 100)
        self.assertAlmostEqual(o["parts"]["all"]["brier"]["version 2"], .25)
        self.assertEqual(o["state"], "ok")

    def test_the_range_draws_whole_lobbies(self):
        d = np.repeat(np.random.default_rng(1).normal(0, 1, 50), 20)
        whole, single = mixjudge.spread(d, np.repeat(np.arange(50), 20)), mixjudge.spread(d, np.arange(1000))
        wide = lambda x: x["range"][1] - x["range"][0]
        self.assertGreater(wide(whole), 3 * wide(single))

    def test_late_worse_is_said(self):
        r = rows(meta=.5)
        for x in r:
            x["hint"] = (.99 if x["f"][5] else .01) if x["f"][0][0] == "5" else .5
        o = mixjudge.score(r, [.5] * len(r), {x["key"]: .8 if x["f"][5] else .2 for x in r}, WEIGHTS)
        self.assertTrue(any("LATE IS WORSE" in x for x in mixjudge.lines(o)))
        self.assertEqual(o["state"], "ok")                                    # late is shown, not judged
        self.assertFalse(any("LATE" in x for x in mixjudge.lines(self.run_with((-.1, [-.2, -.05])))))


class Once(base.Judging):
    """The whole judging, next to version 2's. Its own tests are not run a second time."""

    def prepared(self, sim, folder):
        ready = self.ready()
        d, at = ready.__enter__()
        self.addCleanup(ready.__exit__, None, None, None)
        p = mock.patch.object(mixjudge, "FROZEN", simulators(folder))
        p.start()
        self.addCleanup(p.stop)
        listed = json.loads((at / "new-fights.json").read_text())
        (at / mixjudge.ANSWERS).write_text(json.dumps({r["key"]: sim(r) for r in listed}))
        return d, at

    def with_folder(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        return t.name

    def test_both_models_in_one_opening(self):
        folder, said = self.with_folder(), []
        d, at = self.prepared(knows, folder)
        mixjudge.judge(d, folder, "SAMI", "go", said.append)
        self.assertEqual([o["why"] for o in lock.openings(d)], [stage1b.WHY] * 2)
        mine = json.loads((at / mixjudge.RESULT).read_text())
        two = json.loads((at / "result.json").read_text())
        self.assertEqual(mine["n"], two["n"])
        self.assertAlmostEqual(mine["parts"]["all"]["brier"]["version 2"], two["brier"])
        self.assertTrue(mine["marks"]["better than version 2"], said)
        self.assertTrue(said[0].startswith("VERSION 2") and any(x.startswith("THE MIX") for x in said))
        with self.assertRaisesRegex(lock.Locked, "already judged"):
            mixjudge.judge(d, folder, "SAMI", "go")

    def test_what_is_wrong_stops_it_before_anything_is_opened(self):
        folder = self.with_folder()
        d, at = self.prepared(lambda r: .5, folder)
        good = json.loads((at / mixjudge.ANSWERS).read_text())
        for bad in (dict(list(good.items())[1:]), dict(good, more=.5), dict(good, **{next(iter(good)): 1.2})):
            (at / mixjudge.ANSWERS).write_text(json.dumps(bad))
            with self.assertRaisesRegex(lock.Locked, "not the listed fights"):
                mixjudge.judge(d, folder, "SAMI", "go")
        (at / mixjudge.ANSWERS).write_text(json.dumps(good))
        (Path(folder) / "one.txt").write_text("y")
        with self.assertRaisesRegex(lock.Locked, "changed since"):
            mixjudge.judge(d, folder, "SAMI", "go")
        self.assertEqual(lock.openings(d), [])
        self.assertFalse((at / "begun.json").exists())

    def test_a_crash_of_the_mix_leaves_version_2_whole_and_shows_nothing(self):
        folder, said = self.with_folder(), []
        d, at = self.prepared(lambda r: .5, folder)
        with mock.patch.object(mixjudge, "score", side_effect=ValueError("Brier 0.1")):
            mixjudge.judge(d, folder, "SAMI", "go", said.append)
        self.assertTrue((at / "result.json").exists())
        self.assertFalse((at / mixjudge.RESULT).exists())
        self.assertIn("ValueError", said[-1])
        self.assertNotIn("0.1", said[-1])

    def test_collect_takes_the_mean_and_marks_the_missing(self):
        folder = self.with_folder()
        d, at = self.prepared(lambda r: .5, folder)
        (at / mixjudge.ANSWERS).unlink()
        keys = [r["key"] for r in json.loads((at / "new-fights.json").read_text())]
        name = lambda k: dict(zip(("id", "r"), k.split(" ")))
        got = [dict(name(keys[0]), sim=.4, mir=.6), dict(name(keys[1]), error="x"), {"id": "other", "r": "2-1", "sim": 1, "mir": 1}]
        with mock.patch.object(mixjudge.blocks, "read", return_value=got):
            mixjudge.collect(d, "x", lambda x: None)
        out = json.loads((at / mixjudge.ANSWERS).read_text())
        self.assertEqual((out[keys[0]], out[keys[1]], out[keys[2]], len(out)), (.5, None, None, len(keys)))


for _name in [n for n in dir(base.Judging) if n.startswith("test_")]:
    setattr(Once, _name, None)                      # those run in test_stage1b


if __name__ == "__main__":
    unittest.main()
