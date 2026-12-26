"""The 4-2 test pointed at five other rounds, on made-up games."""
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tftlab import choice, choices, lock, season

from .test_choice import rnd

LABELS = [f"{s}-{n}" for s in (2, 3, 4) for n in (1, 2, 3, 5, 6, 7)] + ["5-1", "5-2"]


def game(i=0, player="p0", **more):
    """more: {"r3_1": {...}} changes round 3-1. Experience goes up by the free 2 each round."""
    rounds = [rnd(k, xp=2 * j) for j, k in enumerate(LABELS)]
    for r in rounds:
        r.update(more.get("r" + r["r"].replace("-", "_"), {}))
    return {"id": f"g{i:04}", "player": player, "place": 1 + i % 8, "ended": choice.UNTIL - 1000 - i, "rounds": rounds,
            "stamp": {"period": "19.2b", "uncertain": False}}


def world(n=600, players=40, seed=3):
    """In every round: healthy players level, the others roll, some do both or nothing."""
    rng, out = random.Random(seed), []
    for i in range(n):
        g = game(i, f"p{rng.randrange(players)}")
        at, xp = {r["r"]: r for r in g["rounds"]}, 0
        for r in g["rounds"]:
            r.update(hp1=rng.randint(20, 100), gold=rng.randint(10, 60), lvl=7)
        for now, last in choices.ROUNDS.items():
            level = rng.random() < 1 / (1 + math.exp((60 - at[last]["hp1"]) / 8))
            other = rng.random()
            buys, rolls = (level or other < .1) and other < .9, (not level or other < .1) and other < .9
            at[last]["xp"], at[now]["xp"], at[now]["rolls"] = 10, 12 + 4 * buys, 3 * rolls
        out.append(g)
    return out


class Rounds(unittest.TestCase):
    def test_the_round_before_is_the_one_before_in_the_recording(self):
        for now, last in choices.ROUNDS.items():
            self.assertEqual(LABELS[LABELS.index(now) - 1], last)

    def test_the_spot_is_the_end_of_the_round_before(self):
        for now, last in choices.ROUNDS.items():
            g = game(**{"r" + last.replace("-", "_"): {"hp1": 33, "gold": 41}})
            s = choices.spots([g], now)[0][0]
            streak = sum(not k.endswith("-7") for k in LABELS[:LABELS.index(now)])
            self.assertEqual((s["health"], s["streak"], s["choice"]), (33, streak, "save"), now)
            self.assertEqual(s["gold"], season.paid(41, streak, not last.endswith("-7"), 1))

    def test_nothing_of_the_round_or_later_reaches_the_inputs(self):
        for now in choices.ROUNDS:
            g = game()
            clean = choices.spots([g], now)[0][0]
            for r in g["rounds"][LABELS.index(now):]:
                for f in r:
                    if f != "r":
                        r[f] = {"me": [["DA_Uz19", 3, []]] * 9, "bench": [["DA_Uz19", 2]] * 5, "kind": "PVP"}.get(f, 5)
            g["place"] = 8
            with choices.at(now):
                x = choice.inputs(choice.before(g))
            self.assertEqual(x, {k: v for k, v in clean.items() if k in x}, now)

    def test_the_other_round_is_forgotten_afterwards(self):
        with self.assertRaises(ZeroDivisionError), choices.at("3-2"):
            self.assertEqual((choice.ROUND, choice.LAST), ("3-2", "3-1"))
            1 / 0
        self.assertEqual((choice.ROUND, choice.LAST), ("4-2", "4-1"))

    def test_4_2_gives_the_same_as_choice_itself(self):
        with mock.patch.dict(choices.ROUNDS, {"4-2": "4-1"}):
            self.assertEqual(choices.spots(world(50), "4-2"), choice.spots(world(50)))

    def test_reasons_name_the_right_round(self):
        g = game()
        g["rounds"] = [r for r in g["rounds"] if r["r"] != "4-7"]
        self.assertEqual(list(choices.spots([g], "5-1")[1]), ["no 4-7"])
        g["rounds"] = g["rounds"][:3]
        self.assertEqual(choices.named("4-2 not fully recorded", "4-1"), "4-1 not fully recorded")
        self.assertEqual(choices.named("4-1 not fully recorded", "4-1"), "3-7 not fully recorded")


class TooFew(unittest.TestCase):
    def rows(self, n=500, players=30, **choices_):
        kinds = [c for c, k in choices_.items() for _ in range(k)]
        return [{"player": f"p{i % players}", "choice": kinds[i] if i < len(kinds) else "roll"} for i in range(n)]

    def test_the_limits(self):
        fine = dict(level=30, both=30, save=30)
        self.assertEqual(choices.short(self.rows(**fine)), [])
        self.assertEqual(len(choices.short(self.rows(499, **fine))), 1)
        self.assertEqual(len(choices.short(self.rows(500, 29, **fine))), 1)
        self.assertIn("level: 29 spots", choices.short(self.rows(**dict(fine, level=29)))[0])

    def test_a_choice_from_few_players_is_too_rare(self):
        rows = self.rows(level=30, both=30, save=30)
        for i, s in enumerate(rows[:30]):
            s["player"] = f"p{i % 9}"
        self.assertEqual(len(choices.short(rows)), 1)

    def test_a_round_with_too_few_gets_no_score(self):
        with mock.patch.object(choice, "score", side_effect=AssertionError("scored")):
            out = choices.score(world(60), "4-1")
        self.assertEqual(out["answer"], "can't say yet")
        self.assertNotIn("gain", out)


class Once(unittest.TestCase):
    def test_all_five_alone_and_only_once(self):
        games = world()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(choice.lock, "games", lambda *_: games), \
                mock.patch.object(choice, "DRAWS", 200):
            page = Path(d) / "page.md"
            named = "the rules " + choice.save_list(d)["sha256"]
            sums = choices.contents(games)
            self.assertEqual(len(set(sums.values())), 5)
            good = named + "".join(f"\n| {r} | {s} |" for r, s in sums.items())
            page.write_text(good, encoding="utf-8")
            old = choice.folder(d) / "frozen.json"
            old.write_text(json.dumps({"marks": {**choice.marks(page), "choice.py": "other"}}), encoding="utf-8")
            with self.assertRaises(lock.Locked):            # not the code of the 4-2 test
                choices.freeze(d, page, "someone", "abc")
            old.write_text(json.dumps({"marks": {**choice.marks(page), "page": "another page"}}), encoding="utf-8")
            with self.assertRaises(lock.Locked):            # not frozen yet
                choices.judge(d, page)
            swapped = {**sums, "3-2": sums["3-5"], "3-5": sums["3-2"]}
            for wrong in ({**sums, "5-1": "0" * 64}, swapped):
                page.write_text(named + "".join(f"\n| {r} | {s} |" for r, s in wrong.items()), encoding="utf-8")
                with self.assertRaisesRegex(lock.Locked, "spots"):
                    choices.freeze(d, page, "someone", "abc")
            page.write_text(good, encoding="utf-8")
            choices.freeze(d, page, "someone", "abc")
            with self.assertRaises(FileExistsError):
                choices.freeze(d, page, "someone", "abc")
            text = page.read_text(encoding="utf-8")
            page.write_text(text + " changed", encoding="utf-8")
            with self.assertRaises(lock.Locked):
                choices.judge(d, page)
            page.write_text(text, encoding="utf-8")
            row = next(r for r in games[7]["rounds"] if r["r"] == "4-3")
            row["hp1"] += 1                                 # same ids, one recording read differently
            with self.assertRaisesRegex(lock.Locked, "spots.*4-5"):
                choices.judge(d, page)
            row["hp1"] -= 1
            self.assertFalse((choices.folder(d) / "results").exists())
            out = choices.judge(d, page)
            self.assertEqual(list(out), list(choices.ROUNDS))
            for r, x in out.items():
                self.assertIn(x["answer"], ("trial pass", "fail"), r)
                self.assertEqual(x["answer"] == "trial pass", x["passed"])
                self.assertGreater(x["gain"], 0)            # the made-up choice hangs on health
                self.assertIn(f"Round {r}.", x["table"]["note"])
                self.assertTrue((choices.folder(d) / "results" / f"{r}.json").exists())
            with self.assertRaises(FileExistsError):
                choices.judge(d, page)


if __name__ == "__main__":
    unittest.main()
