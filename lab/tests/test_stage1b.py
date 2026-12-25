"""Stage 1b on made-up games: whole boards only, nothing seen before the single judging, and one judging."""
import contextlib
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import fights, lock, stage1, stage1b
from tftlab.samespot import CLEAN_FROM

COST = {f"unit {a}{b}": 1 + i % 5 for i, (a, b) in enumerate((a, b) for a in "abcde" for b in "vwxyz")}
OLD, LOCKED = CLEAN_FROM - 5 * 86400, CLEAN_FROM - 86400
POWER = dict(zip(COST, np.random.default_rng(0).normal(0, .8, len(COST))))


def made(n, start, seed, name, truth=1.0):
    """Units have a hidden strength. Every third fight misses opponent units, and the list of units seen tells so."""
    rng, out = np.random.default_rng(seed), []
    for g in range(n):
        rounds = []
        for k in range(12):
            me, op = ([[str(u), 2, []] for u in rng.choice(list(COST), 5, replace=False)] for _ in range(2))
            d = truth * (sum(POWER[u[0]] for u in me) - sum(POWER[u[0]] for u in op))
            p = 1 / (1 + np.exp(-d))
            rounds.append({"r": f"{2 + k // 4}-{1 + k % 4}", "kind": "PVP", "won": int(rng.random() < p), "hp0": 90, "lvl": 5,
                           "gold": 10, "me": me, "op": op[:2] if k % 3 == 2 else op, "tr": {}, "op_tr": {},
                           "mt": round(float(p), 3), "seen": [5, 5]})
        who = "p_" + hashlib.sha256(f"{name}{g % 30}".encode()).hexdigest()[:12]
        out.append({"id": f"{name}{g:03}", "player": who, "place": 1 + g % 8, "ended": start + g * 600, "set": "TFTSet19",
                    "rounds": rounds})
    return out


def stored(folder, new_truth=1.0):
    lab = Path(folder) / "lab"
    (lab / "stage1").mkdir(parents=True)
    old, new = made(240, OLD, 1, "o"), made(120, CLEAN_FROM, 2, "n", new_truth)
    between = made(5, LOCKED + 600, 3, "b")
    fights.write(folder, "challengers", old + between + new)
    fights.write(folder, "mine", [])
    part = {"from": LOCKED, "of": 0, "ids": []}
    (lab / "lock.json").write_text(json.dumps({"stores": {s: part for s in lock.STORES}}))
    (lab / "costs.json").write_text(json.dumps(COST))
    weak = stage1.learn(stage1.fights(stage1.load(folder))[:300], COST, False)
    (lab / "stage1" / "strength.json").write_text(json.dumps(
        {"results": {"weights": {f"{g}|{k}": float(weak.w[j]) for (g, k), j in weak.index.items()}}}))
    return lab / "stage1b"


class Judging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keep = stage1.SHUFFLES, stage1.DRAWS, stage1.MIN_SAID, stage1b.WAIT
        stage1.SHUFFLES, stage1.DRAWS, stage1.MIN_SAID, stage1b.WAIT = 10, 200, 20, 900
        cls.first = tempfile.TemporaryDirectory()
        cls.home = stored(cls.first.name)
        cls.kept = stage1b.freeze(cls.first.name, lambda x: None)

    @classmethod
    def tearDownClass(cls):
        stage1.SHUFFLES, stage1.DRAWS, stage1.MIN_SAID, stage1b.WAIT = cls.keep
        cls.first.cleanup()

    @contextlib.contextmanager
    def ready(self, sim=lambda r: .5):
        """A fresh copy with the list and the simulator's file, one step before the judging."""
        import shutil
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(self.first.name, d, dirs_exist_ok=True)
            at = Path(d) / "lab" / "stage1b"
            stage1b.make_list(d, lambda x: None)
            rows = json.loads((at / "new-fights.json").read_text()) + self.kept["older"]
            (at / "simulator.json").write_text(json.dumps({r["key"]: sim(r) for r in rows}))
            with mock.patch.object(stage1b, "FROZEN", stage1b._sha(at / "frozen.json")):
                yield d, at

    def test_it_learns_from_whole_boards_of_open_games_only(self):
        self.assertEqual(self.kept["fights"], 240 * 8)
        self.assertEqual(self.kept["all_fights"], 240 * 12)
        self.assertEqual({i[0] for i in self.kept["games"]}, {"o"})
        self.assertEqual(len(self.kept["older"]), 240 * 8)

    def test_the_frozen_model_is_the_learned_one(self):
        rows = stage1b.rows_of(stage1.load(self.first.name))
        p = stage1b.learn(rows, self.kept["cost"]).win([r["f"] for r in rows])
        q = stage1b.unpacked(self.kept["v2"], self.kept["cost"]).win([r["f"] for r in rows])
        self.assertLess(abs(p - q).max(), 1e-9)

    def test_older_chances_come_from_a_model_without_that_lobby(self):
        rows, saw = stage1b.rows_of(stage1.load(self.first.name)), []
        real = stage1b.learn

        class Spy:
            def __init__(self, some):
                self.lobbies, self.model = {r["lobby"] for r in some}, real(some, COST)

            def win(self, fs):
                saw.append((self.lobbies, fs))
                return self.model.win(fs)

        with mock.patch.object(stage1b, "learn", lambda some, cost: Spy(some)):
            stage1b.unseen(rows, COST)
        home = {json.dumps(r["f"]): r["lobby"] for r in rows}
        self.assertEqual(sum(len(fs) for _, fs in saw), len(rows))
        for known, fs in saw:
            self.assertFalse(known & {home[json.dumps(f)] for f in fs})

    def test_it_speaks_only_about_whole_boards(self):
        e, r = stage1b.Explainer(self.first.name), made(1, OLD, 9, "x")[0]["rounds"][0]
        self.assertAlmostEqual(sum(e.why(r).values()), float(np.log(e.say(r) / (1 - e.say(r)))), places=6)
        for other in (dict(r, op=r["op"][:4]), dict(r, seen=None), {k: v for k, v in r.items() if k != "seen"},
                      dict(r, me=[["unit unknown", 1, []], *r["me"]])):
            self.assertIsNone(e.say(other))
            self.assertIsNone(e.why(other))

    def test_the_result_and_metatfts_number_do_not_move_the_chance(self):
        e, r = stage1b.Explainer(self.first.name), made(1, OLD, 9, "x")[0]["rounds"][0]
        r = dict(r, tr={"t": 3}, op_tr={"t": 2})
        self.assertEqual(e.say(r), e.say(dict(r, won=1 - r["won"], mt=.99)))

    def test_nothing_before_the_judging_shows_a_result(self):
        with self.ready() as (d, at):
            text = (at / "new-fights.json").read_text()
            self.assertEqual(set(json.loads(text)[0]), {"key", "round", "me", "traits", "opponent", "opponent_traits"})
            self.assertEqual({r["f"][5] for r in stage1b.new_rows(d)}, {0})
            self.assertEqual({r["hint"] for r in stage1b.new_rows(d)}, {.5})
            self.assertEqual({r["key"][0] for r in json.loads(text)}, {"n"})      # not the locked games before 26 December
            self.assertEqual(lock.openings(d), [])

    def test_the_list_needs_enough_fights_and_is_made_once(self):
        with self.ready() as (d, at):
            with self.assertRaises(FileExistsError):
                stage1b.make_list(d, lambda x: None)
            (at / "new-fights.json").unlink()
            with mock.patch.object(stage1b, "WAIT", 120 * 8 + 1), self.assertRaises(lock.Locked):
                stage1b.make_list(d, lambda x: None)
            self.assertFalse((at / "new-fights.json").exists())

    def test_games_of_an_uncertain_patch_are_left_out(self):
        g = dict(made(1, CLEAN_FROM, 4, "n")[0], stamp={"uncertain": False, "period": "19.2b"})
        self.assertTrue(stage1b.usable(g))
        self.assertFalse(stage1b.usable(dict(g, ended=CLEAN_FROM - 1)))
        self.assertFalse(stage1b.usable(dict(g, stamp={"uncertain": True, "period": "19.2b"})))
        self.assertFalse(stage1b.usable(dict(g, stamp={"uncertain": False, "period": "19.2"})))

    def test_a_better_model_passes_and_a_good_simulator_helps(self):
        def sim(r):                                                     # knows the truth, but not exactly
            d = sum(POWER[u[0]] for u in r["me"]) - sum(POWER[u[0]] for u in r["opponent"])
            return float(1 / (1 + np.exp(-d)))
        said = []
        with self.ready(sim) as (d, at):
            out = stage1b.judge(d, "SAMI", "go", said.append)
            self.assertEqual(json.loads((at / "result.json").read_text())["n"], 120 * 8)
            self.assertEqual([(o["why"], o["games"]) for o in lock.openings(d)], [(stage1b.WHY, 0), (stage1b.WHY, 120)])
        self.assertTrue(out["marks"]["beats board cost"], said)
        self.assertTrue(out["marks"]["better than v1_judged"], said)
        self.assertEqual(set(out["marks"]), {"beats board cost", "a stated 70% holds", "shuffled knows nothing",
                                             "better than v1_judged", "better than v1_same_games"})
        t = out["three"]
        self.assertEqual(t["n"], 120 * 8)
        self.assertGreater(t["weights"][1], t["weights"][0])
        self.assertTrue(t["lower by"]["with simulator than version 2"]["yes"])
        self.assertFalse(t["lower by"]["version 2 than MetaTFT"]["yes"])
        self.assertTrue(any("THREE CHANCES" in x for x in said))

    def test_where_boards_say_nothing_it_does_not_pass(self):
        with tempfile.TemporaryDirectory() as d:
            at = stored(d, new_truth=0.0)
            kept = stage1b.freeze(d, lambda x: None)
            stage1b.make_list(d, lambda x: None)
            keys = [r["key"] for r in json.loads((at / "new-fights.json").read_text()) + kept["older"]]
            (at / "simulator.json").write_text(json.dumps(dict.fromkeys(keys, .4)))
            with mock.patch.object(stage1b, "FROZEN", stage1b._sha(at / "frozen.json")):
                out = stage1b.judge(d, "SAMI", "go", lambda x: None)
        self.assertEqual(out["state"], "off")
        self.assertFalse(out["marks"]["beats board cost"])

    def test_it_is_judged_once(self):
        with self.ready() as (d, at):
            stage1b.judge(d, "SAMI", "go", lambda x: None)
            for name in ("begun.json", "result.json"):
                (at / name).unlink()                                     # the opening log alone still blocks it
            with self.assertRaisesRegex(lock.Locked, "already judged"):
                stage1b.judge(d, "SAMI", "go")

    def test_what_is_missing_stops_it_before_anything_is_opened(self):
        def without(at):
            sim = json.loads((at / "simulator.json").read_text())
            sim.popitem()
            (at / "simulator.json").write_text(json.dumps(sim))

        def not_a_chance(at):
            sim = json.loads((at / "simulator.json").read_text())
            sim[next(iter(sim))] = 55
            (at / "simulator.json").write_text(json.dumps(sim))

        def other_model(at):
            (at / "frozen.json").write_text((at / "frozen.json").read_text() + " ")

        def short(at):
            rows = json.loads((at / "new-fights.json").read_text())
            (at / "new-fights.json").write_text(json.dumps(rows[:500]))

        def other_board(at):
            rows = json.loads((at / "new-fights.json").read_text())
            rows[0]["me"] = rows[1]["me"]
            (at / "new-fights.json").write_text(json.dumps(rows))

        for spoil in (without, not_a_chance, other_model, short, other_board):
            with self.subTest(spoil.__name__), self.ready() as (d, at):
                spoil(at)
                with self.assertRaises(lock.Locked):
                    stage1b.judge(d, "SAMI", "go")
                self.assertFalse((at / "begun.json").exists())
                self.assertEqual(lock.openings(d), [])
        with self.ready() as (d, at):
            for who, ok in (("", "go"), ("SAMI", " ")):
                with self.assertRaises(lock.Locked):
                    stage1b.judge(d, who, ok)
            with mock.patch.object(stage1b, "FROZEN", ""), self.assertRaises(lock.Locked):
                stage1b.judge(d, "SAMI", "go")

    def test_each_guard_stops_it_alone(self):
        with self.ready() as (d, at):
            (at / "begun.json").write_text("{}")                         # begun, but the opening log says nothing
            with self.assertRaisesRegex(lock.Locked, "already judged"):
                stage1b.judge(d, "SAMI", "go")
        with self.ready() as (d, at), mock.patch.object(stage1b, "WAIT", 120 * 8 + 1):
            with self.assertRaisesRegex(lock.Locked, "too short"):
                stage1b.judge(d, "SAMI", "go")
        with self.ready() as (d, at):
            file = at.parent / "lock.json"
            late = {"from": CLEAN_FROM + 20 * 600, "of": 0, "ids": []}
            file.write_text(json.dumps({"stores": {s: late for s in lock.STORES}}))
            with self.assertRaisesRegex(lock.Locked, "already open"):
                stage1b.new_rows(d)
            (at / "frozen.json").unlink()
            with self.assertRaisesRegex(lock.Locked, "26 December"):
                stage1b.freeze(d, lambda x: None)

    def test_both_version_1_scores_must_be_beaten(self):
        rows = stage1b.rows_of(stage1.load(self.first.name))[:400]
        sim = {r["key"]: .5 for r in self.kept["older"]}
        for bad in (1, 2, 3, 4):                                         # AUC, Brier for the one version 1, then the other
            calls = iter(range(1, 99))
            with mock.patch.object(stage1b, "better", lambda *a: {"yes": next(calls) != bad}):
                m = stage1b.score(rows, self.kept, sim)
            self.assertEqual([m["marks"]["better than v1_judged"], m["marks"]["better than v1_same_games"]], [bad > 2, bad < 3])
            self.assertEqual(m["state"], "off")

    def test_a_crash_shows_no_result_and_blocks(self):
        said = []
        with self.ready() as (d, at):
            with mock.patch.object(stage1b, "score", side_effect=ValueError("AUC 0.9")):
                with self.assertRaises(RuntimeError) as got:
                    stage1b.judge(d, "SAMI", "go", said.append)
            self.assertNotIn("0.9", str(got.exception))
            self.assertIsNone(got.exception.__cause__)
            self.assertEqual(said, [])
            with self.assertRaisesRegex(lock.Locked, "already judged"):
                stage1b.judge(d, "SAMI", "go")


class Marks(unittest.TestCase):
    def test_better_needs_both_ranges_above_zero(self):
        with mock.patch.object(stage1, "spread", lambda owner, value: [.01, .02] if owner == "l" * 4 else [-.01, .02]):
            self.assertFalse(stage1b.better(lambda w: .01, "l" * 4, "p" * 4)["yes"])
            self.assertFalse(stage1b.better(lambda w: .01, "p" * 4, "l" * 4)["yes"])
            self.assertTrue(stage1b.better(lambda w: .01, "l" * 4, "l" * 4)["yes"])

    def test_less_is_the_drop_in_brier_score(self):
        y, w = np.array([1., 0.]), np.array([1., 3.])
        self.assertAlmostEqual(stage1b.less(np.array([.9, .1]), np.array([.5, .5]), y)(w), .24)

    def test_the_mix_finds_who_knows(self):
        rng = np.random.default_rng(5)
        z = rng.normal(0, 1.5, 4000)
        won = (rng.random(4000) < 1 / (1 + np.exp(-z))).astype(int)
        older = [{"key": str(i), "won": int(v), "v2": .5 + .1 * float(rng.random() - .5)} for i, v in enumerate(won)]
        a, b = stage1b.mix(older, {str(i): float(1 / (1 + np.exp(-v))) for i, v in enumerate(z)})
        self.assertAlmostEqual(b, 1, delta=.15)
        with self.assertRaises(ValueError):
            stage1b.mix(older, dict.fromkeys(map(str, range(4000))))


if __name__ == "__main__":
    unittest.main()
