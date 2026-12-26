"""Who wears a new item, on made-up boards."""
import copy
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import choice, costs, holders, lock, offers

from .test_choices import LABELS, game

UNITS = {f"DA_U{c}19": 1 + i % 5 for i, c in enumerate("abcdefghij")}
A, B, C, D, E = ("DA_Ua19", "DA_Ub19", "DA_Uc19", "DA_Ud19", "DA_Ue19")          # cost 1 to 5
IE, WARMOG, DEATHBLADE, GLOVES = "DA_InfinityEdge", "DA_WarmogsArmor", "DA_Deathblade", "DA_ThiefsGloves"
SWORD, BELT = "DA_Component_BFSword", "DA_Component_GiantsBelt"
COL = holders.AT


def play(rounds, i=0, player="p0", bench=(), labels=("3-1", "3-2", "3-3")):
    """A game whose boards are those given, one per label."""
    g = game(i, player)
    at = {r["r"]: r for r in g["rounds"]}
    g["rounds"] = [dict(at.get(k, g["rounds"][0]), r=k, me=copy.deepcopy(me), bench=[list(b) for b in bench]) for k, me in zip(labels, rounds)]
    return g


def read(*games):
    return holders.spots(games, UNITS)


def world(n=150, players=40, seed=7, sees=True):
    """The new item goes to the unit with the most stars; the table cannot see stars."""
    rng, games = random.Random(seed), []
    for i in range(n):
        items, boards = rng.sample(holders.ITEMS, 12), [[[u, 1, []] for u in sorted(UNITS)[:5]]]
        for item in items:
            units = [[u, 1, []] for u in rng.sample(sorted(UNITS), 5)]
            strong, other = rng.sample(units, 2)
            strong[1] = 3
            (rng.choice(units) if not sees else strong if rng.random() < .9 else other)[2].append("DA_" + item)
            boards.append(units)
        games.append(play(boards, i, f"p{rng.randrange(players)}", labels=LABELS[:13]))
    return games


class Reading(unittest.TestCase):
    def test_every_item_is_made_of_two_known_components(self):
        self.assertEqual(len(holders.ITEMS), 36)
        self.assertEqual(sorted("".join(sorted(v)) for v in holders.MADE.values()),
                         sorted({"".join(sorted(a + b)) for a in holders.PARTS for b in holders.PARTS}))

    def test_a_new_item_is_one_spot_with_a_line_per_unit(self):
        rows, left = read(play([[[A, 1, []], [B, 2, []]], [[A, 1, []], [B, 2, [IE]], [C, 1, []]]]))
        self.assertEqual((left, rows["y"].tolist()), ({"used": 1}, [False, True, False]))
        self.assertEqual({holders.ITEMS[i] for i in rows["item"]}, {"InfinityEdge"})
        self.assertEqual(rows["x"][:, COL["units on the board"]].tolist(), [3, 3, 3])
        self.assertEqual(rows["x"][:, COL["on the board before"]].tolist(), [1, 1, 0])

    def test_an_item_that_comes_back_or_moves_is_not_new(self):
        with_, without = [[A, 1, [IE]], [B, 1, []]], [[A, 1, []], [B, 1, []]]
        moved = [[A, 1, []], [B, 1, [IE]]]
        self.assertEqual(read(play([without, with_, moved]))[1], {"used": 1})
        self.assertEqual(read(play([without, with_, without, with_], labels=("3-1", "3-2", "3-3", "3-5")))[1], {"used": 1})

    def test_what_is_left_out_is_counted(self):
        one = [[A, 1, []], [B, 1, []]]

        def why(*boards, **k):
            return read(play(boards, **k))[1]
        self.assertEqual(why(one, [[A, 1, [IE]], [B, 1, [IE]]]), {"two copies at once": 2})
        self.assertEqual(why(one, [[A, 1, [IE]], [B, 1, []]], [[A, 1, [IE]], [B, 1, [IE]]]), {"used": 1, "a second copy of an item already seen": 1})
        self.assertEqual(why(one, [[A, 1, ["DA_Mosher19_Emblem"]], [B, 1, []]]), {"not one of the 36 made of two components": 1})
        self.assertEqual(why(one, [[A, 1, [IE]], ["DA_New", 1, []]]), {"a unit of unknown price": 1})
        self.assertEqual(why(one, [[A, 1, [IE]]]), {"only one unit on the board": 1})
        self.assertEqual(why(one, [[A, 1, []], [B, 1, []], [costs.FREE[0], 1, [IE]]]), {"worn by something nobody buys": 1})
        self.assertEqual(why(one, [[A, 1, [IE]], [B, 1, []]], labels=("3-1", "3-3")), {"round before missing": 1})
        self.assertEqual(why([], [[A, 1, [IE]], [B, 1, []]]), {"round before missing": 1})
        self.assertEqual(why(one, [[A, 1, [IE]], [B, 1, []]], labels=("1-3", "1-4")), {})                 # stage 1 is not asked

    def test_the_round_before(self):
        good = [("1-4", "2-1"), ("2-1", "2-2"), ("2-3", "2-5"), ("2-7", "3-1"), ("4-6", "4-7")]
        self.assertTrue(all(holders.follows(*k) for k in good))
        self.assertFalse(any(holders.follows(*k) for k in [("2-1", "2-3"), ("2-5", "3-1"), ("3-1", "2-7"), ("2-7", "4-1"), ("unknown", "2-1"), ("2-1", "unknown")]))

    def test_thiefs_gloves_hide_the_two_random_items(self):
        rows, left = read(play([[[A, 1, []], [B, 1, []]], [[A, 1, [GLOVES, IE, WARMOG]], [B, 1, []]]]))
        self.assertEqual((left, {holders.ITEMS[i] for i in rows["item"]}), ({"used": 1}, {"ThiefsGloves"}))

    def test_the_numbers_of_a_unit(self):
        """A stands twice with a Deathblade and a sword; the bench holds C; the item asked is Infinity Edge (sword and gloves)."""
        before = [[A, 2, [DEATHBLADE, SWORD]], [A, 1, [BELT]], [B, 1, [WARMOG, WARMOG]]]
        x = read(play([before, [[A, 2, [DEATHBLADE]], [A, 1, []], [B, 1, [WARMOG]], [C, 3, [IE]]]], bench=[[C, 2]]))[0]["x"]
        want = {"stars": [2, 1, 3], "cost": [1, 2, 3], "copies of it on the board": [2, 1, 1], "on the board before": [1, 1, 0], "on the bench before": [0, 0, 1],
                "finished items on it before": [1, 2, 0], "components on it before": [2, 0, 0], "components of this item on it before": [1, 0, 0],
                "items of related parts on it before": [1, 0, 0], "most finished items on another unit before": [2, 1, 2], "finished items on the board before": [3, 3, 3],
                "highest cost beside it": [3, 3, 2], "most stars beside it": [3, 3, 2], "stage": [3, 3, 3], "round": [2, 2, 2], "units on the board": [3, 3, 3]}
        self.assertEqual({c: x[:, i].tolist() for c, i in COL.items()}, want)


class NothingGivesTheAnswer(unittest.TestCase):
    BEFORE = [[A, 2, [DEATHBLADE, SWORD]], [B, 1, [WARMOG]], [C, 1, []], [D, 1, []]]

    def lines(self, now, later=None, **more):
        g = play([self.BEFORE, now, later or now], bench=[[C, 1]])
        g.update(more)
        rows = read(g)[0]
        mine = rows["item"] == holders.ITEMS.index("InfinityEdge")
        return {k: rows[k][mine & (rows["round"] == "3-2")].tolist() for k in ("x", "unit", "y")}

    def test_any_unit_can_be_the_holder_and_the_inputs_stay_the_same(self):
        seen = [self.lines([[u, s, [IE] if u == holder else []] for u, s, _ in self.BEFORE]) for holder in (A, B, C, D)]
        self.assertEqual([s["y"].index(True) for s in seen], [0, 1, 2, 3])
        for s in seen[1:]:
            self.assertEqual((s["x"], s["unit"]), (seen[0]["x"], seen[0]["unit"]))

    def test_no_other_item_of_this_round_is_an_input(self):
        clean = self.lines([[A, 2, []], [B, 1, [IE]], [C, 1, []], [D, 1, []]])
        for other in ([SWORD], [WARMOG, DEATHBLADE], ["DA_RedBuff"], ["DA_Mosher19_Emblem", BELT]):
            now = [[A, 2, other], [B, 1, [IE]], [C, 1, other], [D, 1, []]]
            self.assertEqual(self.lines(now), clean, other)

    def test_nothing_later_nor_the_player_nor_the_place_is_an_input(self):
        now = [[A, 2, []], [B, 1, [IE]], [C, 1, []], [D, 1, []]]
        clean = self.lines(now)
        self.assertEqual(self.lines(now, later=[[E, 3, [IE, IE, WARMOG]]] * 9), clean)
        self.assertEqual(self.lines(now, player="another", place=8, id="x"), clean)

    def test_the_other_numbers_of_the_round_are_not_inputs(self):
        g = play([self.BEFORE, [[A, 2, []], [B, 1, [IE]]]])
        clean = read(g)[0]["x"].tolist()
        for f in g["rounds"][1]:
            if f not in ("r", "me"):
                g["rounds"][1][f] = [["DA_Ue19", 3]] if f == "bench" else 5
        self.assertEqual(read(g)[0]["x"].tolist(), clean)

    def test_a_predictor_never_reads_the_answer(self):
        rows = read(*world(40))[0]
        hidden = dict(rows, y=np.zeros(len(rows["y"]), bool))
        for p in (holders.Table(rows, ("part", 5)), holders.Table(rows, ("number", 5)), holders.Model(rows, 5), holders.Small(rows, 5)):
            self.assertEqual(p.predict(rows).tolist(), p.predict(hidden).tolist())

    def test_a_training_line_takes_its_rates_from_other_players(self):
        rows, asked = read(*world(40))[0], []
        real = holders.rates

        def spy(counts, some):
            asked.append((float(counts.seen.sum()), len(some["y"])))
            return real(counts, some)
        with mock.patch.object(holders, "rates", spy):
            holders.Model(rows, 2)
        self.assertEqual(len(asked), choice.INNER)
        self.assertTrue(all(seen == len(rows["y"]) - lines for seen, lines in asked))


def simple(answers, item=0, player="p", start=0):
    """Spots with units 0 and 1 on the board; the answers say which one holds the item."""
    n = len(answers)
    return {"x": np.zeros((2 * n, len(holders.COLUMNS))), "y": np.array([k == a for a in answers for k in (0, 1)]), "spot": np.repeat(np.arange(n) + start, 2),
            "item": np.full(2 * n, item), "unit": np.tile([0, 1], n), "player": np.repeat([f"{player}{i % 9}" for i in range(n)], 2),
            "game": np.array(["g"] * 2 * n), "round": np.array(["3-2"] * 2 * n)}


def join(*some):
    return {k: np.concatenate([s[k] for s in some]) for k in some[0]}


class TheRoundBeforeAlone(unittest.TestCase):
    BEFORE = [[A, 2, [DEATHBLADE, SWORD]], [B, 1, []], [B, 1, []]]

    def lines(self, now, label="3-2"):
        return holders.spots([play([self.BEFORE, now], bench=[[C, 1], [A, 1], ["DA_AnvilComponent", 1]], labels=("3-1", label))], UNITS, early=True)

    def test_the_units_to_choose_from_are_those_owned_before(self):
        rows, left = self.lines([[A, 2, []], [C, 1, [IE]], [D, 1, []]])
        self.assertEqual((left, rows["y"].tolist()), ({"round before missing": 1, "used": 1}, [False, False, True]))       # the first one is worn since the first round
        want = {"stars": [2, 1, 1], "copies of it on the board": [2, 2, 1], "units on the board": [3, 3, 3], "on the board before": [1, 1, 0], "on the bench before": [1, 0, 1]}
        self.assertEqual({c: rows["x"][:, COL[c]].tolist() for c in want}, want)

    def test_nothing_of_this_round_moves_an_input(self):
        clean = self.lines([[A, 2, [IE]], [B, 1, []]])[0]
        for now in ([[A, 3, [IE]], [B, 1, []]], [[A, 2, [IE]], [D, 3, [WARMOG]], [E, 2, []]], [[C, 2, [IE]], [E, 1, []]], [[B, 2, [IE, SWORD]], [A, 1, []]]):
            rows = self.lines(now)[0]
            mine = rows["item"] == holders.ITEMS.index("InfinityEdge")
            self.assertEqual((rows["x"][mine].tolist(), rows["unit"][mine].tolist()), (clean["x"].tolist(), clean["unit"].tolist()))

    def test_a_holder_not_owned_before_is_counted_and_the_numbers_of_the_spots_stay(self):
        g = play([self.BEFORE, [[D, 1, [IE]], [A, 2, []]], [[D, 1, [IE]], [A, 2, [WARMOG]]]])
        rows, left = holders.spots([g], UNITS, early=True)
        self.assertEqual((left, set(rows["spot"].tolist())), ({"round before missing": 1, "holder not owned the round before": 1, "used": 1}, {1}))
        full = holders.spots([g], UNITS)[0]
        self.assertEqual(set(full["game"][full["spot"] == 1].tolist() + full["round"][full["spot"] == 1].tolist()), set(rows["game"].tolist() + rows["round"].tolist()))

    def test_new_units_and_new_stars_are_counted_for_holders_and_others(self):
        g = play([[[A, 1, []], [B, 1, []]], [[A, 2, [IE]], [B, 1, []], [D, 1, []]]])
        out = holders.hints(holders.spots([g], UNITS)[0], holders.spots([g], UNITS, early=True)[0])
        self.assertEqual(out["not owned the round before"], {"holders": [0, 1], "other units": [1, 2]})
        self.assertEqual(out["more stars than the round before"], {"holders": [1, 1], "other units": [0, 1]})


class Predictors(unittest.TestCase):
    def test_the_table_is_the_unit_that_most_often_holds_the_item(self):
        rows = join(simple([0] * 80 + [1] * 20), simple([1] * 90 + [0] * 10, item=1, start=100))
        for how in ("part", "number"):
            p = holders.Table(rows, (how, 1e-9)).predict(rows)
            self.assertTrue(np.allclose(p[[0, 1, 200, 201]], [.8, .2, .1, .9]), how)

    def test_part_and_number_differ_for_a_unit_seen_less(self):
        rows = join(simple([0] * 60 + [1] * 40), {k: v[1::2] for k, v in simple([1] * 40, start=100).items()})     # unit 1 also alone
        part, number = (holders.Table(rows, (how, 1e-9)).predict(rows)[0] for how in ("part", "number"))
        self.assertAlmostEqual(number, 60 / 140)
        self.assertAlmostEqual(part, .6 / (.6 + 80 / 140))

    def test_chances_of_a_board_add_up_to_one_also_with_a_unit_never_seen(self):
        rows = read(*world(40))[0]
        asked = dict(rows, unit=rows["unit"] + 5)
        for p in (holders.Table(rows, ("part", 5)), holders.Table(rows, ("number", 1)), holders.Model(rows, 5)):
            total = np.bincount(np.unique(asked["spot"], return_inverse=True)[1], p.predict(asked))
            self.assertTrue(np.allclose(total, 1))

    def test_an_item_the_training_players_had_under_thirty_times_gets_no_answer(self):
        many, few = simple([0, 1] * 45), simple([0] * 30, item=1, start=90)
        kept = holders.answered(join(many, few))
        self.assertEqual((set(kept["item"].tolist()), int(kept["y"].sum())), ({0}, 90))
        self.assertEqual(int(holders.answered(join(many, simple([0] * 90, item=1, start=90)))["y"].sum()), 180)

    def test_no_player_is_predicted_from_their_own_games(self):
        some = simple([0, 1] * 90)

        class Spy:
            def __init__(self, training, _):
                self.known = set(training["player"])

            def predict(self, asked):
                assert not self.known & set(asked["player"])
                return np.full(len(asked["y"]), .5)
        self.assertEqual(set(holders.chances(Spy, (1, 2), some)), {.5})

    def test_the_setting_is_picked_without_the_players_asked(self):
        some, seen = simple([0, 1] * 90), []

        def spy(kind, settings, training):
            seen.append(set(training["player"]))
            return settings[0]
        with mock.patch.object(holders, "pick", spy):
            holders.chances(holders.Table, holders.PULLS, some)
        self.assertEqual(len(seen), choice.GROUPS)
        self.assertTrue(all(len(s) < 9 for s in seen))


class Answers(unittest.TestCase):
    def test_right_and_loss_are_per_spot(self):
        rows = simple([0, 1, 0])
        p = np.array([.9, .1, .9, .1, .5, .5])
        self.assertEqual(holders.right(p, rows).tolist(), [1, 0, .5])
        self.assertTrue(np.allclose(np.exp(-holders.loss(p, rows)), [.9, .1, .5]))

    def test_the_groups_cover_every_spot(self):
        rows = read(*world(30))[0]
        g, n = holders.groups(rows), int(rows["y"].sum())
        self.assertEqual(sum(v.sum() for k, v in g.items() if k.startswith("stage")), n)
        self.assertEqual(sum(v.sum() for k, v in g.items() if k in holders.MADE), n)
        self.assertEqual(sum(v.sum() for k, v in g.items() if "component" in k), n)

    def test_stars_are_found_where_they_matter_and_not_elsewhere(self):
        with mock.patch.object(choice, "DRAWS", 200), mock.patch.object(holders, "STEPS", (20, 60)):
            out = {}
            for sees in (True, False):
                games = world(sees=sees)
                out[sees] = holders.score(read(*games)[0], holders.spots(games, UNITS, early=True)[0])
        self.assertEqual(out[True]["answer"], "trial pass", out[True]["parts"])
        self.assertGreater(out[True]["right"][0], .8)
        self.assertEqual(out[False]["answer"], "fail")
        self.assertLess(out[False]["gain"], choice.GAIN)
        json.dumps(out[True])
        early = out[True]["shown, not judged"]["nothing of this round known"]           # the stars of this round are what decides here
        self.assertLess(early["right on these spots"]["model"], early["right on these spots"]["model with this round's board"] - .3)
        self.assertLess(early["right on all spots, a holder not owned before counts as wrong"]["model"], early["right on these spots"]["model"])

    def test_counts_and_examples_give_no_score(self):
        rows, left = read(*world(30))
        out = holders.count(rows, left)
        self.assertEqual((out["spots"], out["games"]), (int(rows["y"].sum()), 30))
        self.assertFalse({"gain", "loss", "right"} & set(out))
        for e in holders.examples(rows, UNITS, 5):
            self.assertIn(e["holder"], [b[0] for b in e["board"]])


class Once(unittest.TestCase):
    def test_freeze_and_judge_refuse_what_changed_and_a_second_run(self):
        rows, other = read(*world(20))[0], read(*world(20, seed=8))[0]
        now = {"rows": (rows, rows), "games": "abc"}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(holders, "load", lambda _: (now["rows"], {}, UNITS, [])), \
                mock.patch.object(holders, "score", lambda r, early: {"answer": len(r["y"])}), mock.patch.object(holders.rolls, "same_code") as same, \
                mock.patch.object(choice, "listed", lambda _: ([], now["games"])):
            page, good = Path(d) / "page.md", "the rules abc " + holders.contents(rows, rows)

            def refused(why, what, *a):
                with self.assertRaisesRegex(lock.Locked, why):
                    what(d, page, *a)
            page.write_text(good, encoding="utf-8")
            refused("nothing is frozen", holders.judge)
            refused("needs who", holders.freeze, "", "c0")
            refused("needs who", holders.freeze, "someone", " ")
            page.write_text("the rules abc", encoding="utf-8")
            refused("spots are not", holders.freeze, "someone", "c0")
            page.write_text(good.replace("abc", "", 1), encoding="utf-8")
            refused("list of games", holders.freeze, "someone", "c0")
            page.write_text(good, encoding="utf-8")
            holders.freeze(d, page, "someone", "c0")
            with self.assertRaises(FileExistsError):
                holders.freeze(d, page, "someone", "c0")
            page.write_text(good + " changed", encoding="utf-8")
            refused("page or the code", holders.judge)
            page.write_text(good, encoding="utf-8")
            now["games"] = "other"
            refused("list of games", holders.judge)
            for changed in ((other, rows), (rows, other)):
                now.update(games="abc", rows=changed)
                refused("spots are not", holders.judge)
            now["rows"] = rows, rows
            self.assertFalse((holders.folder(d) / "result.json").exists())
            self.assertEqual(holders.judge(d, page)["answer"], len(rows["y"]))
            self.assertGreater(same.call_count, 1)
            with self.assertRaises(FileExistsError):
                holders.judge(d, page)

    def test_a_run_that_breaks_is_used_up(self):
        rows = read(*world(20))[0]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(holders, "load", lambda _: ((rows, rows), {}, UNITS, [])), \
                mock.patch.object(holders.rolls, "same_code"), mock.patch.object(choice, "listed", lambda _: ([], "abc")):
            page = Path(d) / "page.md"
            page.write_text("abc " + holders.contents(rows, rows), encoding="utf-8")
            holders.freeze(d, page, "someone", "c0")
            with mock.patch.object(holders, "score", side_effect=MemoryError), self.assertRaises(MemoryError):
                holders.judge(d, page)
            with self.assertRaises(FileExistsError):
                holders.judge(d, page)

    def test_the_fingerprint_moves_with_every_part(self):
        rows = read(*world(20))[0]
        first = holders.contents(rows)
        for k in rows:
            v = rows[k].copy()
            v[0] = v[-1] if v.dtype.kind == "U" and v[0] != v[-1] else "z" if v.dtype.kind == "U" else ~v[0] if v.dtype == bool else v[0] + 1
            self.assertNotEqual(holders.contents({**rows, k: v}), first, k)


if __name__ == "__main__":
    unittest.main()
