"""How far players roll, on made-up games."""
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import choice, choices, lock, rolls

from .test_choices import LABELS, game


def world(n=600, players=40, seed=5):
    """In every judged round: the healthier the player, the fewer rolls; one in six does not roll. Few roll at 3-2 and 3-5."""
    rng, out = random.Random(seed), []
    for i in range(n):
        g = game(i, f"p{rng.randrange(players)}")
        for r in g["rounds"]:
            r.update(hp1=rng.randint(20, 100), gold=rng.randint(10, 60), lvl=7)
        at = {r["r"]: r for r in g["rounds"]}
        for now, last in rolls.BEFORE.items():
            some = rng.random() < (.2 if now.startswith("3") else .84)
            at[now]["rolls"] = max(1, round((110 - at[last]["hp1"]) / 6) + rng.randint(-1, 1)) if some else 0
        out.append(g)
    return out


def rows(n, players=30, **more):
    return [dict({"player": f"p{i % players}", "level": 7, "gold": 45, "rolls": 1 + i % 9, "left": 5, "unsure": False}, **more) for i in range(n)]


class Spots(unittest.TestCase):
    def test_the_round_before_is_the_one_before_in_the_recording(self):
        for now, last in rolls.BEFORE.items():
            self.assertEqual(LABELS[LABELS.index(now) - 1], last)

    def test_only_games_with_a_paid_roll(self):
        g = game(r4_2={"rolls": 4, "gold": 11})
        s = rolls.spots([g], "4-2")[0][0]
        self.assertEqual((s["rolls"], s["left"], s["unsure"]), (4, 11, False))
        self.assertEqual(list(rolls.spots([game()], "4-2")[1]), ["did not roll"])
        self.assertEqual(list(rolls.spots([game(r4_2={"rolls": 4, "hp0": 0})], "4-2")[1]), ["already out"])
        self.assertEqual(list(rolls.spots([game(r4_2={"rolls": None})], "4-2")[1]), ["rolls not recorded"])
        g["rounds"] = [r for r in g["rounds"] if r["r"] != "4-1"]
        self.assertEqual(list(rolls.spots([g], "4-2")[1]), ["round before missing or not fully recorded"])

    def test_unsure_experience_and_unknown_gold_stay_in(self):
        at = LABELS.index("4-2")
        s = rolls.spots([game(r4_2={"rolls": 4, "gold": None, "xp": 2 * at + 1})], "4-2")[0][0]
        self.assertEqual((s["unsure"], s["left"]), (True, None))

    def test_nothing_of_the_round_or_later_reaches_the_inputs(self):
        for now in rolls.BEFORE:
            g = game(**{"r" + now.replace("-", "_"): {"rolls": 3}})
            clean = rolls.spots([g], now)[0][0]
            for r in g["rounds"][LABELS.index(now):]:
                for f in r:
                    if f not in ("r", "rolls"):
                        r[f] = {"me": [["DA_Uz19", 3, []]] * 9, "bench": [["DA_Uz19", 2]] * 5, "kind": "PVP"}.get(f, 5)
            g["place"] = 8
            now_ = rolls.spots([g], now)[0][0]
            for k in set(clean) - {"left", "unsure"}:
                self.assertEqual(now_[k], clean[k], (now, k))

    def test_the_answers_are_not_columns(self):
        s = rolls.spots([game(r4_2={"rolls": 4})], "4-2")[0][0]
        self.assertEqual(choice.numbers(s), choice.numbers(dict(s, rolls=30, left=99, unsure=True, player="other", id="x")))


class Predictors(unittest.TestCase):
    def test_the_table_gives_the_middle_number_of_its_cell(self):
        some = rows(45) + rows(45, level=8, gold=15, rolls=20) + rows(5, level=8, gold=75, rolls=2)
        t = rolls.Table(some, "rolls")
        self.assertEqual(t.predict([some[0], some[50], some[-1]]).tolist(), [5, 20, 20])      # the last: too few, its level
        self.assertEqual(t.predict([dict(some[0], level=4)]).tolist(), [float(np.median([s["rolls"] for s in some]))])
        self.assertEqual(t.ranges([some[0]]).tolist(), [[3, 7]])

    def test_few_players_are_not_enough(self):
        self.assertFalse(rolls.Table(rows(90, players=9), "rolls").enough((7, 4)))

    def test_no_player_is_predicted_from_their_own_games(self):
        some = rows(120, players=12)

        class Spy:
            def __init__(self, training):
                self.known = {s["player"] for s in training}

            def predict(self, asked):
                assert not self.known & {s["player"] for s in asked}
                return [0] * len(asked)
        self.assertEqual(rolls.unseen(Spy, some, 5).tolist(), [0] * 120)

    def test_the_model_never_says_less_than_one_roll_or_no_gold(self):
        some = rolls.spots(world(), "4-2")[0]
        far = [dict(some[0], health=10_000)]
        self.assertEqual(rolls.Model(some, "rolls", .003).predict(far).tolist(), [1])
        self.assertGreaterEqual(rolls.Model(some, "left", .003).predict(far)[0], 0)


class Answers(unittest.TestCase):
    def test_too_few_rolling_games_get_no_score(self):
        self.assertEqual(rolls.short(rows(300)), [])
        self.assertTrue(rolls.short(rows(299)))
        self.assertTrue(rolls.short(rows(300, players=29)))
        with mock.patch.object(rolls, "compare", side_effect=AssertionError("scored")):
            self.assertEqual(rolls.score(world(300), "3-2")["answer"], "no answer")

    def test_each_part_can_fail_alone(self):
        good = {"gain": .05, "range": [.01, .1], "few": {"gain": .01}}
        for change, answer in (({}, "trial pass"), ({"gain": .049}, "fail"), ({"range": [0, .1]}, "fail"), ({"few": {"gain": 0}}, "fail")):
            with mock.patch.object(rolls, "compare", lambda rows_, what: dict(good, **change) if what == "rolls" else {"gain": -1}):
                self.assertEqual(rolls.score(world(500), "4-2")["answer"], answer, change)

    def test_all_rounds_alone_and_only_once(self):
        games = world()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(choice.lock, "games", lambda *_: games), \
                mock.patch.object(choice, "DRAWS", 200):
            page = Path(d) / "page.md"
            named = "the rules " + choice.save_list(d)["sha256"]
            sums = rolls.contents(games)
            self.assertEqual(len(set(sums.values())), 6)
            good = named + "".join(f"\n| {r} | {s} |" for r, s in sums.items())
            page.write_text(good, encoding="utf-8")
            choices.folder(d).mkdir(parents=True)
            old = choices.folder(d) / "frozen.json"
            old.write_text(json.dumps({"marks": {**choices.marks(page), "choice.py": "other"}}), encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "shared code"):
                rolls.freeze(d, page, "someone", "abc")
            old.write_text(json.dumps({"marks": {**choices.marks(page), "page": "another page"}}), encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "nothing is frozen"):
                rolls.judge(d, page)
            swapped = {**sums, "4-1": sums["4-2"], "4-2": sums["4-1"]}
            page.write_text(named + "".join(f"\n| {r} | {s} |" for r, s in swapped.items()), encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "spots"):
                rolls.freeze(d, page, "someone", "abc")
            page.write_text(good, encoding="utf-8")
            rolls.freeze(d, page, "someone", "abc")
            with self.assertRaises(FileExistsError):
                rolls.freeze(d, page, "someone", "abc")
            page.write_text(good + " changed", encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "not the frozen one"):
                rolls.judge(d, page)
            page.write_text(good, encoding="utf-8")
            row = next(r for r in next(g for g in games if rolls.rolled(g, "4-5")[0] != "d")["rounds"] if r["r"] == "4-5")
            row["rolls"] += 1                                   # same ids, one recording read differently
            with self.assertRaisesRegex(lock.Locked, "spots.*4-5"):
                rolls.judge(d, page)
            row["rolls"] -= 1
            self.assertFalse((rolls.folder(d) / "results").exists())
            out = rolls.judge(d, page)
            self.assertEqual(list(out), list(rolls.BEFORE))
            for r, x in out.items():
                self.assertEqual(x["answer"], "no answer" if r.startswith("3") else "trial pass", r)   # the made-up rolls hang on health
                self.assertTrue((rolls.folder(d) / "results" / f"{r}.json").exists())
            self.assertLess(out["4-2"]["rolls, judged"]["small model"]["gain of the small one over the table"], .1)
            with self.assertRaises(FileExistsError):
                rolls.judge(d, page)


if __name__ == "__main__":
    unittest.main()
