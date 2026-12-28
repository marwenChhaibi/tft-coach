"""The judging script on made-up games: the last-round rule, the answer, and what a run refuses."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from judging import judge
from tests.test_season import PRICE, UNITS, game
from tftlab import season


def logged(label, fight=True, **more):
    return {"r": label, "gold": 20, "lvl": 5, "hp0": 80, "off": 0, "fight": fight, **more}


class LastRound(unittest.TestCase):
    def test_a_real_game_loses_its_last_round_even_where_it_is_known(self):
        g = game(1, last=6)
        labels = [r["r"] for r in g["rounds"]]
        self.assertEqual([r["r"] for r in judge.recorded(g, PRICE)], labels[:-1])
        self.assertEqual([r["r"] for r in judge.recorded(g, PRICE, last=True)], labels)

    def test_only_the_last_logged_round_goes_when_an_earlier_one_is_unknown(self):
        g = game(1, last=6)
        g["rounds"][-2]["gold"] = None
        labels = [r["r"] for r in g["rounds"]]
        self.assertEqual([r["r"] for r in judge.recorded(g, PRICE)], labels[:-2])

    def test_a_simulated_game_loses_its_last_fight_and_what_follows(self):
        a = [logged("2-2"), logged("2-3"), logged("2-5"), logged("2-6", fight=False)]
        b = [logged("2-2", fight=False)]
        self.assertEqual([[r["r"] for r in x] for x in judge.before_the_end([a, b])], [["2-2", "2-3"], ["2-2"]])

    def test_units_without_a_copy_on_the_board(self):
        g = game(1, last=3)
        on = g["rounds"][0]["me"][0][0]
        other = next(u for u in UNITS if u not in {x[0] for x in g["rounds"][0]["me"]})
        g["rounds"][0]["bench"] = [[on, 1, []], [other, 2, []]]
        r = judge.recorded(g, PRICE)[0]
        self.assertEqual((r["off"], r["bench"]), (3 * PRICE[other], 3 * PRICE[other] + PRICE[on]))

    def test_both_sides_and_everyone_follow_the_rule(self):
        """`result` hands the marks cut rows for its answer, and full rows for the count that is not judged."""
        games, seen = [game(i, last=6) for i in range(4)], []
        sims = {k: [[logged(r["r"]) for r in g["rounds"]] for g in games] for k in ("bot", "plan")}

        def karim(everyone):
            seen.append(everyone)
            return "marks"

        def score(marks, real, said):
            seen.extend([judge.grid(real), judge.grid(said["bot"]), judge.grid(said["plan"])])
            return {"answer": "pass" if len(seen) <= 4 else "fail", "bot": {}, "start-only plan": {}}
        with mock.patch.object(judge, "karim", karim), mock.patch.object(judge, "score", score), \
                np.testing.suppress_warnings() as quiet:
            quiet.filter(RuntimeWarning)
            res = judge.result(games[2:], games[:2], PRICE, sims)
        end = judge.ROUNDS.index(games[0]["rounds"][-1]["r"])
        there = [bool((~np.isnan(v[:, end, 0])).any()) for v in seen]
        self.assertEqual(there, [False] * 4 + [True] * 4)
        self.assertEqual([len(v) for v in seen[:4]], [4, 2, 4, 4])
        self.assertEqual((res["answer"], res["NOT JUDGED, with every logged round"]["answer"]), ("pass", "fail"))
        self.assertTrue(np.isnan(list(res["real gold in all bench units"].values())[end]))


class Answer(unittest.TestCase):
    def say(self, missed, mine, its):
        side = lambda n, m: {"rounds missed": ["x"] * n, "misses": {"1 average": m}}
        return judge.answer(side(missed, mine), side(9, its))

    def test_pass_near_fail(self):
        self.assertEqual([self.say(*x) for x in ((0, 0, 3), (0, 0, 0), (1, 0, 3), (6, 1, 3), (7, 1, 3))],
                         ["pass", "pass", "near", "near", "fail"])

    def marks(self, **more):
        n, k = len(judge.ROUNDS), len(judge.WHAT)
        v = {"gap": np.zeros((n, k)), "inside": np.zeros((n, k)), "wide": np.ones((n, k)), "still": np.zeros(n),
             "step": np.ones((n - 1, k))}
        for name, (at, x) in more.items():
            v[name][at] = x
        return lambda bot, real: (v["gap"], v["inside"], v["wide"], v["still"], v["step"])

    def missed(self, **more):
        return judge.judged(self.marks(**more), None, None)["rounds missed"]

    def test_each_mark_can_fail_a_round(self):
        r = judge.ROUNDS
        self.assertEqual(self.missed(), [])
        self.assertEqual(self.missed(gap=((3, 0), -.21)), [r[3]])
        self.assertEqual(self.missed(gap=((3, 0), .2)), [])
        self.assertEqual(self.missed(inside=((4, 1), -.13)), [r[4]])
        self.assertEqual(self.missed(inside=((4, 1), .5)), [])
        self.assertEqual(self.missed(wide=((5, 2), 1.6)), [r[5]])
        self.assertEqual(self.missed(still=(6, .11)), [r[6]])
        self.assertEqual(self.missed(step=((6, 0), .4)), [r[7]])        # the change belongs to the later round

    def test_the_24_rounds(self):
        self.assertEqual((len(judge.ROUNDS), judge.ROUNDS[0], judge.ROUNDS[-1]), (24, "2-2", "6-1"))
        self.assertFalse([r for r in judge.ROUNDS if r.endswith("-4")])


class Split(unittest.TestCase):
    def test_a_rehearsal_never_holds_a_judging_player(self):
        games = [{"player": f"p{i}"} for i in range(50) for _ in range(2)]
        taught, played = judge.split("run", games)
        judges = {g["player"] for g in played}
        self.assertEqual((len(judges), len(taught)), (20, 60))
        a, b = judge.split("rehearse", games)
        self.assertEqual(({g["player"] for g in a + b} & judges, len({g["player"] for g in b})), (set(), 10))
        self.assertFalse({g["player"] for g in a} & {g["player"] for g in b})

    def test_another_number_of_games_stops_a_run(self):
        with mock.patch.object(judge, "opened", lambda: [{"player": f"p{i}"} for i in range(50)]):
            with self.assertRaises(ValueError):
                judge.sides("run")
            self.assertEqual(len(judge.sides("rehearse")[1]), 10)

    def test_a_later_download_does_not_move_the_split(self):
        games = [{"id": f"g{i}", "player": f"p{i}"} for i in range(50)]
        with tempfile.TemporaryDirectory() as d:
            at = Path(d, "lab", "copybot")
            at.mkdir(parents=True)
            (at / "games-995.json").write_text(json.dumps({"ids": [g["id"] for g in games]}))
            newer = games + [{"id": f"n{i}", "player": f"q{i}"} for i in range(30)]
            with mock.patch.object(judge, "DATA", d):
                with mock.patch.object(judge.lock, "games", lambda data, store: newer):
                    self.assertEqual(judge.opened(), games)
                with mock.patch.object(judge.lock, "games", lambda data, store: newer[1:]):
                    with self.assertRaises(ValueError):
                        judge.opened()

    def test_the_replay_model_sees_no_lobby_of_a_judging_player(self):
        games = [{"id": i, "player": f"p{i}", "ended": 0.0, "rounds": []} for i in "abcd"]
        names = {i: frozenset(f"{'one' if i in 'ab' else i} {n}" for n in range(8)) for i in "abcd"}
        rows = [{"game": i, "lobby": i} for i in "abcd"]
        with mock.patch.object(judge.stage1, "lobbies", lambda g: {"a": "a", "b": "b", "c": "a", "d": "d"}), \
                mock.patch.object(judge.stage1b, "rows_of", lambda g: rows):
            self.assertEqual(judge.unseen_rows(games, [games[0]], names), rows[3:])      # b by its names, c by a shared fight

    def test_the_replay_model_gets_the_names_of_both_sides(self):
        games, asked = [{"id": "a"}, {"id": "b"}], []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "frozen.json").write_text(json.dumps({"games": ["a"]}))
            with mock.patch.object(judge.stage1b, "Explainer"), mock.patch.object(judge.stage1b, "folder", lambda data: Path(d)), \
                    mock.patch.object(judge.stage1, "load", lambda data: games), \
                    mock.patch.object(judge.lobbies, "names", lambda data, ids: asked.append(set(ids)) or "names"), \
                    mock.patch.object(judge, "unseen_rows", lambda *got: got), \
                    mock.patch.object(judge.stage1b, "learn", lambda rows, cost: rows):
                self.assertEqual(judge.fight_model("replay", [{"id": "j"}]), ([{"id": "a"}], [{"id": "j"}], "names"))
        self.assertEqual(asked, [{"a", "j"}])


class Tries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out, self.now = Path(tmp.name), {"code": {"season": "1"}, "script": "2", "inputs": {"games": "3"}}
        for name, value in (("OUT", tmp.name), ("fingerprints", lambda: json.loads(json.dumps(self.now)))):
            p = mock.patch.object(judge, name, value)
            p.start()
            self.addCleanup(p.stop)

    def used(self, n, answer="near", version="2"):
        (self.out / f"judged-try{n}.json").write_text(json.dumps({"answer": answer, "version": version}))

    def test_what_was_announced_may_run_once(self):
        said = judge.announce("2", "1", "abc", "def")
        self.assertEqual([said[k] for k in ("commit", "bot commit", "plays", "seed")], ["abc", "def", judge.PLAYS, judge.SEED])
        self.assertTrue(judge.allowed("run", "2", "1").endswith("judged-try1.json"))
        self.used(1)
        for ask in (lambda: judge.allowed("run", "2", "1"), lambda: judge.announce("2", "1", "abc", "def")):
            with self.assertRaises(ValueError):
                ask()

    def test_nothing_runs_unannounced(self):
        with self.assertRaises(FileNotFoundError):
            judge.allowed("run", "2", "1")

    def test_an_announcement_is_never_overwritten(self):
        judge.announce("2", "1", "abc", "def")
        with self.assertRaises(FileExistsError):
            judge.announce("2", "1", "def", "def")

    def test_any_change_after_the_announcement_stops_the_run(self):
        judge.announce("2", "1", "abc", "def")
        for key, value in (("code", {"season": "9"}), ("script", "9"), ("inputs", {"games": "9"})):
            with mock.patch.dict(self.now, {key: value}), self.assertRaisesRegex(ValueError, key):
                judge.allowed("run", "2", "1")

    def test_tries_come_in_order_and_there_are_three(self):
        judge.announce("3", "2", "abc", "def")
        with self.assertRaises(ValueError):
            judge.allowed("run", "3", "2")
        self.used(1)
        self.assertTrue(judge.allowed("run", "3", "2"))
        for n in ("0", "4"):
            with self.assertRaises(ValueError):
                judge.announce("3", n, "abc", "def")

    def test_only_a_pass_is_replayed(self):
        judge.announce("2", "1", "abc", "def")
        with self.assertRaises(FileNotFoundError):
            judge.allowed("replay", "2", "1")
        self.used(1, "near")
        with self.assertRaises(ValueError):
            judge.allowed("replay", "2", "1")
        self.used(1, "pass")
        self.assertTrue(judge.allowed("replay", "2", "1").endswith("judged-try1-replay.json"))

    def test_changed_marks_stop_the_run(self):
        p = self.out / "arithmetic.py"
        p.write_text("other marks")
        with mock.patch.object(judge, "MARKS", str(p)), self.assertRaises(ValueError):
            judge.karim(None)


if __name__ == "__main__":
    unittest.main()
