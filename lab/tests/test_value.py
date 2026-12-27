"""The value of a spot, on made-up games where the truth is known."""
import copy
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import choice, choices, lock, value

from .test_choices import LABELS, game

PRICE = {"DA_Ua19": 2, "DA_Ub19": 1, "DA_Uc19": 3}
OTHERS = [[90, 7], [70, 7], [50, 7], [30, 7], [0, 7], [85, 7], [80, 7]]


def link(g):
    """Each round starts with the health the one before ended with."""
    for a, b in zip(g["rounds"], g["rounds"][1:]):
        b["hp0"] = a["hp1"]
    return g


def full(i=0, player="p0", **more):
    """The board of test_choice has two units; here it is as large as the level."""
    g = game(i, player, **more)
    for r in g["rounds"]:
        r.setdefault("others", OTHERS)
        r["me"] = r["me"] + [["DA_Uc19", 1, []]] * 5 if len(r["me"]) == 2 else r["me"]
    return link(g)


def world(n=700, players=40, seed=5, board=1.0):
    """A hidden strength gives the place. Health shows some of it, the items show the rest, `board` says how much."""
    rng, out = random.Random(seed), []
    for i in range(n):
        g = full(i, f"p{rng.randrange(players)}")
        hp, have = rng.gauss(0, 1), rng.randint(0, 6)
        good = .8 * hp + board * (have - 3) + math.log(1 / rng.random() - 1)
        g["place"] = 1 + sum(good < c for c in (3.6, 2.2, 1.0, 0, -1.0, -2.2, -3.6)) if board else rng.randint(1, 8)
        for r in g["rounds"]:
            r["hp1"], r["gold"] = min(100, max(1, round(60 + 15 * hp))), rng.randint(0, 60)
            r["me"] = [["DA_Uc19", 1, ["DA_Deathblade"] * (k < have)] for k in range(7)]
        out.append(link(g))
    return out


class Reading(unittest.TestCase):
    def test_the_facts(self):
        last = {"hp1": 80, "gold": 30, "me": [["DA_Ua19", 2, ["DA_Deathblade", "DA_Component_BFSword"]], ["DA_Ub19", 3, ["DA_ThiefsGloves", "DA_RedBuff", "DA_BlueBuff"]],
                                              ["DA_Uc19", 1, ["DA_Bard19_UniqueItem", "DA_Mosher19_Emblem"]], ["DA_Uc19", 1, []], ["DA_TrainingDummy", 1, []]]}
        x = value.spot(full(r4_1=last), "4-2", value.costs.prices(PRICE))
        self.assertEqual((x["health"], x["level"], x["board value"], x["units over level"]), (80, 7, 2 * 3 + 9 + 3 + 3, -3))
        self.assertAlmostEqual(x["ahead"], 2 / 7)                    # 90 and 85; 80 is level with the player
        self.assertEqual((x["two-stars"], x["three-stars"], x["finished items"], x["loose components"], x["pairs"]), (1, 1, 3, 2, 1))
        self.assertEqual((x["wins in a row"], x["losses in a row"]), (11, 0))
        self.assertEqual(x["gold"], 30 + 5 + 3 + 3)                  # base, interest, streak: the win is in the 30 already

    def test_the_gold_for_a_win_is_not_added_again(self):
        gold = lambda **last: value.spot(full(r4_1=last), "4-2", PRICE)["gold"]
        self.assertEqual(gold(gold=39, won=1), 39 + 5 + 3 + 3)       # 40 would have paid one more
        self.assertEqual(gold(gold=39, won=1, kind="PVE"), 39 + 5 + 3 + 3)      # a streak pays after monsters too

    def test_health_is_the_one_the_round_starts_with(self):
        g = full(r4_1={"hp1": 81})
        at = {r["r"]: r for r in g["rounds"]}
        at["4-2"]["hp0"] = 75
        x = value.spot(g, "4-2", PRICE)
        self.assertEqual((x["health"], x["health squared"]), (75, 75 ** 2))
        self.assertAlmostEqual(x["ahead"], 3 / 7)
        at["4-2"]["hp0"] = 0
        self.assertEqual(value.spot(g, "4-2", PRICE), "already out")
        at["4-2"]["hp0"] = None
        self.assertEqual(value.spot(g, "4-2", PRICE), "no health at the start of the round")

    def test_things_without_a_price_make_no_pair(self):
        dummies = {"me": [["DA_Uc19", 2, []]] * 7 + [["DA_TrainingDummy", 1, []]] * 2}
        self.assertEqual(value.spot(full(r4_1=dummies), "4-2", value.costs.prices(PRICE))["pairs"], 0)

    def test_every_round_reads_the_end_of_the_round_before_and_nothing_later(self):
        for now, last in value.ROUNDS.items():
            self.assertEqual(LABELS[LABELS.index(now) - 1], last)
            g = full(**{"r" + last.replace("-", "_"): {"hp1": 33}})
            clean = value.spot(g, now, PRICE)
            self.assertEqual(clean["health"], 33)
            other = copy.deepcopy(g)
            other["place"] = object()
            for r in other["rounds"][LABELS.index(now):]:
                r.update({k: object() for k in r if k != "r" and (k, r["r"]) != ("hp0", now)})
            self.assertEqual(value.spot(other, now, PRICE), clean)

    def test_what_is_not_known_is_left_out_with_its_reason(self):
        for last, why in (({"hp1": 0}, "already out"), ({"others": []}, "no other player's health"), ({"me": [["DA_Ua19", 1, []]]}, "board not fully recorded"),
                          ({"me": [["DA_Old", 1, []]] * 7}, "a unit without a known price"), ({"spare": None}, "no item bench"),
                          ({"gold": None}, "4-1 not fully recorded")):
            self.assertEqual(value.spot(full(r4_1=last), "4-2", PRICE), why)

    def test_the_predictors_see_neither_place_nor_name(self):
        s = value.spots([full()], "4-2", PRICE)[0]
        make = value.Ordered.__new__(value.Ordered)
        for facts in (value.FULL, value.BASE):
            make.facts = facts
            self.assertFalse({"place", "player", "id"} & set(facts))
            self.assertTrue((make.read(s) == make.read([dict(s[0], place=8, player="x", id="y")])).all())
        self.assertEqual(set(s[0]), {*value.FULL, "place", "player", "id"})


class Predictor(unittest.TestCase):
    def test_the_slope_is_the_slope(self):
        rng = np.random.default_rng(1)
        x, y, w = rng.normal(size=(60, 3)), rng.integers(0, 8, 60), rng.random(60) + .5
        par = rng.normal(size=10) / 3
        slope = value._error(par, x, y, w, .3)[1]
        for i in range(10):
            step = np.zeros(10)
            step[i] = 1e-6
            near = (value._error(par + step, x, y, w, .3)[0] - value._error(par - step, x, y, w, .3)[0]) / 2e-6
            self.assertAlmostEqual(slope[i], near, 4)

    def test_it_finds_the_weights_that_made_the_places(self):
        rng = np.random.default_rng(2)
        cuts, x = np.array([-3, -2, -1, 0, 1, 2, 3]), rng.normal(size=(6000, 2))
        y = ((1.5 * x[:, 0] + rng.logistic(size=6000))[:, None] > cuts).sum(1)
        rows = [{"a": a, "b": b, "place": int(k) + 1} for (a, b), k in zip(x, y)]
        with mock.patch.object(value, "weights", lambda r, t: np.ones(len(r))):
            m = value.Ordered(rows, 1.0, ("a", "b"))
        self.assertAlmostEqual(m.b[0], 1.5, delta=.1)
        self.assertAlmostEqual(m.b[1], 0, delta=.08)
        self.assertLess(abs(m.cuts - cuts).max(), .15)
        p = m.predict(rows)
        self.assertTrue(np.allclose(p.sum(1), 1) and (p >= 0).all())

    def test_the_error_grows_with_the_distance(self):
        p = np.eye(8)[[2]]
        errors = [value.rps(p, [{"place": k}])[0] for k in range(1, 9)]
        self.assertEqual(errors[2], 0)
        self.assertTrue(errors[3] < errors[4] < errors[7] and errors[1] < errors[0])
        self.assertAlmostEqual(errors[7], 5 / 7)

    def test_every_place_counts_alike(self):
        rows = [{"place": 1}] * 30 + [{"place": k} for k in range(2, 9) for _ in range(5)]
        w = value.weights(rows, rows)
        sums = [w[[s["place"] == k for s in rows]].sum() for k in range(1, 9)]
        self.assertTrue(np.allclose(sums, sums[0]) and math.isclose(w.sum(), len(rows)))

    def test_no_player_is_judged_by_a_model_that_knew_them(self):
        rows, seen = value.spots(world(200, 20), "4-2", PRICE)[0], []

        class Spy:
            def __init__(self, train):
                self.train = {s["player"] for s in train}

            def predict(self, test):
                seen.append(self.train & {s["player"] for s in test})
                return np.full((len(test), 8), 1 / 8)
        value.unseen(Spy, rows, 5)
        self.assertEqual(seen, [set()] * 5)


class Marking(unittest.TestCase):
    def test_the_shortest_run(self):
        self.assertEqual(value.run(np.array([.5, .3, .1, .1, 0, 0, 0, 0]))[:2], (1, 2))
        self.assertEqual(value.run(np.array([0, .1, .1, .2, .5, .1, 0, 0]))[:2], (3, 3))
        self.assertEqual(value.run(np.full(8, 1 / 8))[1], 7)

    def test_false_certainty_is_caught(self):
        rng = np.random.default_rng(3)
        good, y = rng.random(4000), rng.random(4000)
        place = np.where(y < good, rng.integers(1, 5, 4000), rng.integers(5, 9, 4000))
        rows = [{"place": int(k)} for k in place]
        fair = np.column_stack([good / 4] * 4 + [(1 - good) / 4] * 4)
        sure = np.where(good > .5, .97, .03)
        loud = np.column_stack([sure / 4] * 4 + [(1 - sure) / 4] * 4)
        for p, ok in ((fair, True), (loud, False)):
            bands, _ = value.honest(p, np.ones(4000), rows)
            self.assertEqual(all(abs(b["said"] - b["real"]) <= value.OFF for b in bands), ok)

    def test_i_dont_know(self):
        rows = [{"player": f"p{i % 20}", "level": 9 if i < 20 else 8, "place": 1} for i in range(200)]
        p = np.full((200, 8), 1 / 8)
        p[100:] = np.eye(8)[0]
        self.assertEqual([value.unsure(p, rows)[i] for i in (0, 50, 150)], ["few", "open", ""])

    def test_too_few_games_give_no_answer(self):
        self.assertTrue(value.short(value.spots(world(300), "4-2", PRICE)[0]))
        self.assertEqual(value.short([{"player": f"p{i // 8 % 40}", "place": 1 + i % 8} for i in range(800)]), [])

    def test_a_world_where_the_items_matter_passes(self):
        got = value.score(value.spots(world(), "4-2", PRICE)[0])
        self.assertEqual({k: v for k, v in got["parts"].items() if not v}, {})
        self.assertTrue(got["passed"])
        alone = got["shown, not judged"]["one part added to the baseline"]
        self.assertEqual(max(alone, key=alone.get), "items")

    def test_a_world_where_nothing_matters_fails_and_says_i_dont_know(self):
        got = value.score(value.spots(world(board=0), "4-2", PRICE)[0])
        self.assertFalse(got["passed"])
        self.assertFalse(got["parts"]["error at least 5% lower"])
        self.assertEqual(got["the bot may say"], "I don't know")

    def test_a_world_where_only_health_matters_fails_but_keeps_the_baseline(self):
        got = value.score(value.spots(world(board=1e-9), "4-2", PRICE)[0])
        self.assertFalse(got["passed"])
        self.assertEqual(got["the bot may say"], "the spread from health and level alone")


class Once(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.data, self.games = Path(self.dir.name), world(60)
        (self.data / "lab").mkdir()
        (self.data / "lab" / "costs.json").write_text(json.dumps(PRICE))
        for name, f in (("listed", lambda d: (self.games, "abc")), ("score", lambda rows: {"passed": True})):
            p = mock.patch.object(value, name, f)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(choices, "same_code", lambda d: None), mock.patch.object(value, "short", lambda rows: [])):
            p.start()
            self.addCleanup(p.stop)
        self.page = self.data / "page.md"
        sha = value.contents(self.games, value.table(self.data))
        self.page.write_text("abc\n" + "\n".join(f"| {r} | `{s}` |" for r, s in sha.items()))

    def freeze(self):
        return value.freeze(self.data, self.page, "someone", "c0")

    def test_one_run_all_rounds(self):
        with self.assertRaises(lock.Locked):
            value.judge(self.data, self.page, "ok")                 # nothing frozen
        self.freeze()
        with self.assertRaises(FileExistsError):
            self.freeze()
        with self.assertRaises(lock.Locked):
            value.judge(self.data, self.page, " ")                  # nobody said yes
        got = value.judge(self.data, self.page, "someone, today")
        self.assertEqual((list(got["rounds"]), got["C1 stops"]), (list(value.ROUNDS), False))
        with self.assertRaises(FileExistsError):
            value.judge(self.data, self.page, "someone, today")

    def test_a_run_that_breaks_is_used_up(self):
        self.freeze()
        with mock.patch.object(value, "score", side_effect=ArithmeticError), self.assertRaises(ArithmeticError):
            value.judge(self.data, self.page, "ok")
        with self.assertRaises(FileExistsError):
            value.judge(self.data, self.page, "ok")

    def test_changed_page_or_spots_stop_it(self):
        self.freeze()
        text = self.page.read_text()
        self.page.write_text(text + "\n")
        with self.assertRaises(lock.Locked):
            value.judge(self.data, self.page, "ok")
        self.page.write_text(text)
        self.games[0]["place"] = 9 - self.games[0]["place"]
        with self.assertRaises(lock.Locked):
            value.judge(self.data, self.page, "ok")

    def test_a_page_with_other_spots_cannot_be_frozen(self):
        self.page.write_text("abc")
        with self.assertRaises(lock.Locked):
            self.freeze()


if __name__ == "__main__":
    unittest.main()
