"""Level, roll, both or save at 4-2, on made-up games where the truth is known."""
import copy
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import choice, lock, patches

LABELS = ["2-1", "2-2", "2-3", "2-5", "2-6", "2-7", "3-1", "3-2", "3-3", "3-5", "3-6", "3-7", "4-1", "4-2", "4-3"]


def rnd(label, **more):
    return {"r": label, "kind": "PVE" if label.endswith("-7") else "PVP", "won": 1, "hp0": 80, "hp1": 80, "lvl": 7, "gold": 30, "xp": 10, "xpm": 60,
            "rolls": 0, "me": [["DA_Ua19", 2, []], ["DA_Ub19", 1, []]], "bench": [["DA_Ub19", 1]],
            "spare": [["DA_Component_One", 2], ["DA_Consumable_Two", 5]], **more}


def game(i=0, player="p0", last=None, now=None):
    rounds = [rnd(k) for k in LABELS]
    rounds[-3].update(last or {})
    rounds[-2].update({"xp": 12, **(now or {})})
    return {"id": f"g{i:04}", "player": player, "place": 1 + i % 8, "ended": choice.UNTIL - 1000 - i, "rounds": rounds,
            "stamp": {"period": "19.2b", "uncertain": False}}


def world(n=900, players=40, seed=3, depends=True):
    """Players who level when they are healthy and roll when they are not: the table cannot see health."""
    rng, out = random.Random(seed), []
    for i in range(n):
        hp, gold = rng.randint(20, 100), rng.randint(10, 60)
        p = 1 / (1 + math.exp((60 - hp) / 8)) if depends else .5
        now = {"xp": 16} if rng.random() < p else {"rolls": 3}
        out.append(game(i, f"p{min(rng.randrange(players), rng.randrange(players))}", {"hp1": hp, "gold": gold}, now))
    return out


class Reading(unittest.TestCase):
    def test_the_spot_is_the_end_of_4_1_plus_what_surely_arrives(self):
        x = choice.inputs(choice.before(game()))
        self.assertEqual((x["level"], x["missing"], x["health"], x["two"], x["pairs"]), (7, 48, 80, 1, 1))
        self.assertEqual(x["streak"], 11)                       # eleven fights won, the monster rounds do not count
        self.assertEqual(x["gold"], 30 + 5 + 3 + choice.shop.streak_gold(11))   # the recorded 30 already holds the win

    def test_the_gold_at_the_start_of_the_round(self):
        for held in (0, 9, 10, 29, 49, 50, 80):
            won = choice.inputs(choice.before(game(last={"gold": held})))
            lost = choice.inputs(choice.before(game(last={"gold": held, "won": 0})))
            monsters = choice.inputs(choice.before(game(last={"gold": held, "kind": "PVE"})))
            self.assertEqual(won["gold"], held + choice.shop.income(held, 11), held)              # no second win gold
            self.assertEqual(lost["gold"], held + choice.shop.income(held, -1), held)
            self.assertEqual(monsters["gold"], held + choice.shop.income(held, 10), held)         # ten fights won: a streak pays after monsters too
            self.assertGreater(monsters["gold"], held + choice.shop.income(held, 0), held)

    def test_free_experience_can_give_the_level(self):
        x = choice.inputs(choice.before(game(last={"xp": 59})))
        self.assertEqual((x["level"], x["missing"]), (8, 67))

    def test_nothing_of_4_2_or_later_reaches_the_inputs(self):
        g = game()
        clean = choice.inputs(choice.before(g))
        for at in (-2, -1):
            for field in g["rounds"][at]:
                if field == "r":
                    continue
                other = copy.deepcopy(g)
                other["rounds"][at][field] = object()           # any use of it would raise or change something
                self.assertEqual(choice.inputs(choice.before(other)), clean, field)
        other = copy.deepcopy(g)
        other["place"] = object()
        self.assertEqual(choice.inputs(choice.before(other)), clean)
        self.assertEqual([r["r"] for r in choice.before(g)], LABELS[:-2])

    def test_neither_predictor_sees_the_answer_or_the_name(self):
        s = choice.spots([game()])[0][0]
        other = dict(s, choice="save" if s["choice"] != "save" else "roll", player="x", id="x")
        self.assertEqual((choice.numbers(s), choice.cell(s)), (choice.numbers(other), choice.cell(other)))

    def test_the_four_choices(self):
        for now, want in (({}, "save"), ({"xp": 16}, "level"), ({"rolls": 1}, "roll"), ({"xp": 16, "rolls": 4}, "both"),
                          ({"xp": 13}, "unsure experience"), ({"xp": 10}, "unsure experience"), ({"rolls": None}, "4-2 not fully recorded"), ({"hp0": 0, "rolls": 3}, "already out")):
            self.assertEqual(choice.done(game(now=now)), want)

    def test_at_level_8_buying_experience_is_still_called_level(self):
        self.assertEqual(choice.done(game(last={"lvl": 8, "xp": 0}, now={"lvl": 8, "xp": 6})), "level")
        self.assertEqual(choice.done(game(last={"xp": 59}, now={"lvl": 8, "xp": 1})), "save")      # the free ones did it

    def test_a_shorter_bar_is_read_from_the_recording(self):
        g = game(last={"xp": 50, "xpm": 58}, now={"lvl": 8, "xp": 2, "xpm": 66})
        self.assertEqual((choice.inputs(choice.before(g))["missing"], choice.done(g)), (6, "level"))
        g = game(last={"xp": 50}, now={"lvl": 8, "xp": 2, "xpm": 68})
        self.assertEqual((choice.inputs(choice.before(g))["missing"], choice.done(g)), (8, "unsure experience"))
        g = game(last={"xp": 57, "xpm": 58})
        self.assertEqual([choice.inputs(choice.before(g))[k] for k in ("level", "missing")], [8, 65])

    def test_left_out_games_are_counted(self):
        good, out = choice.spots([game(0), game(1, now={"xp": 13}), game(2, last={"gold": None})])
        self.assertEqual((len(good), {k: len(v) for k, v in out.items()}), (1, {"unsure experience": 1, "4-1 not fully recorded": 1}))


class Predicting(unittest.TestCase):
    def test_groups_hold_whole_players_and_do_not_depend_on_order(self):
        names = [s["player"] for s in choice.spots(world())[0]]
        a = choice.groups(names, 5)
        self.assertEqual(a, choice.groups(list(reversed(names)), 5))
        size = [sum(a[p] == k for p in names) for k in range(5)]
        self.assertLess(max(size) - min(size), 60)

    def test_a_spot_is_predicted_without_its_player(self):
        rows, seen = choice.spots(world(200))[0], []

        class Spy:
            def __init__(self, train):
                self.players = {s["player"] for s in train}

            def predict(self, test):
                seen.append(self.players & {s["player"] for s in test})
                return np.full((len(test), 4), .25)
        choice.unseen(Spy, rows, 5)
        self.assertEqual(seen, [set()] * 5)

    def test_the_table_falls_back(self):
        rows = [dict(level=7, gold=35, player=f"p{i % 12}", choice="roll") for i in range(30)]
        rows += [dict(level=7, gold=5, player="p1", choice="save") for _ in range(40)] + [dict(level=9, gold=5, player="p1", choice="save")]
        t = choice.Table(rows, 1)
        self.assertEqual([t.used(dict(level=a, gold=b)) for a, b in ((7, 35), (7, 5), (7, 99), (9, 5), (5, 5))], [(7, 3), 7, 7, None, None])
        self.assertTrue(np.allclose(t.predict(rows).sum(1), 1) and (t.predict(rows) > 0).all())


class Judging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real = choice.score(choice.spots(world())[0])
        cls.none = choice.score(choice.spots(world(depends=False))[0])

    def test_a_real_gain_passes(self):
        self.assertEqual(set(self.real["parts"].values()), {True}, self.real["parts"])
        self.assertTrue(self.real["passed"])

    def test_no_gain_fails(self):
        self.assertFalse(self.none["parts"]["error at least 5% lower"])
        self.assertFalse(self.none["passed"])

    def test_the_small_model_does_not_see_the_board(self):
        s = choice.spots([game()])[0][0]
        other = dict(s, health=1, streak=-3, two=0, pairs=0)
        self.assertEqual(choice.Small.columns, 9)
        self.assertEqual(choice.numbers(s)[:9], choice.numbers(other)[:9])
        self.assertTrue(self.real["small model"]["reading the board adds something"])       # the made-up choice hangs on health

    def test_the_table_says_what_it_does_not_cover(self):
        self.assertIn("Does not cover", self.real["table"]["note"])

    def test_no_band_to_check_is_not_a_pass(self):
        few = choice.score(choice.spots(world(60, players=12))[0])
        self.assertFalse(any(b[1] >= choice.SPOTS for b in few["bands"]))
        self.assertFalse(few["parts"]["chances hold"])

    def test_a_band_counts_a_spot_once(self):
        rows = [{"choice": "roll"}] * 3
        self.assertEqual([b[:2] for b in choice.bands(np.full((3, 4), .25), rows)], [[.2, 3]])
        self.assertEqual([b[0] for b in choice.bands(np.array([[.1, .9, 0, 0]] * 3), rows)], [0, .1, .9])

    def test_same_answer_twice(self):
        self.assertEqual(choice.score(choice.spots(world(300))[0]), choice.score(choice.spots(world(300))[0]))

    def test_every_spot_is_in_the_printed_table(self):
        self.assertEqual(sum(r["games"] for r in self.real["table"]["rows"]), 900)

    def test_the_range_draws_whole_players(self):
        t = np.ones(100)
        m = np.r_[np.zeros(50), np.ones(50)]
        self.assertEqual(choice.spread(m, t, ["a"] * 50 + ["b"] * 50), [0.0, 1.0])


class Once(unittest.TestCase):
    def test_only_the_frozen_page_code_and_games_and_only_once(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(choice.lock, "games", lambda *_: games):
            page, games = Path(d) / "page.md", world(300)
            sha = choice.save_list(d)["sha256"]
            page.write_text("the rules", encoding="utf-8")
            for wrong in (lambda: choice.judge(d, page), lambda: choice.freeze(d, page, "someone", "abc")):
                with self.assertRaises(lock.Locked):            # nothing frozen; then a page without the list's hash
                    wrong()
            page.write_text("the rules " + sha, encoding="utf-8")
            choice.freeze(d, page, "someone", "abc")
            with self.assertRaises(FileExistsError):
                choice.freeze(d, page, "someone", "abc")
            page.write_text("other rules " + sha, encoding="utf-8")
            with self.assertRaises(lock.Locked):
                choice.judge(d, page)
            page.write_text("the rules " + sha, encoding="utf-8")
            games.append(game(999, "p1"))                       # arrived later: not on the frozen list
            self.assertEqual(choice.judge(d, page)["spots"], 300)
            with self.assertRaises(FileExistsError):
                choice.judge(d, page)
            self.assertIn("parts", json.loads((Path(d) / "lab" / "choice" / "result.json").read_text(encoding="utf-8")))

    def test_newer_games_and_other_patches_stay_out(self):
        late, old, unsure = game(1), game(2), game(3)
        late["ended"], old["stamp"]["period"], unsure["stamp"]["uncertain"] = choice.UNTIL, "19.2", True
        with mock.patch.object(choice.lock, "games", lambda *_: [game(0), late, old, unsure]):
            self.assertEqual([g["id"] for g in choice.games("x")], ["g0000"])
        self.assertEqual(choice.UNTIL, patches.utc(2026, 12, 26))
