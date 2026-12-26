"""Buy or pass, on made-up shops."""
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import choice, lock, offers, season

from .test_choices import LABELS, game

UNITS = {f"DA_U{c}19": 1 + i % 5 for i, c in enumerate("abcdefghij")}
TRAITS = {u: [f"T{i % 3}", f"S{i % 4}"] for i, u in enumerate(UNITS)}
A, B, C, D, E = ("DA_Ua19", "DA_Ub19", "DA_Uc19", "DA_Ud19", "DA_Ue19")          # cost 1 to 5
COL = offers.AT


def shop_(units, bought=()):
    return {"shop_pieces": {f"slot_{i}": {"name": u, "traits": TRAITS[u], **({"bought": True} if i in bought else {})} for i, u in enumerate(units)}}


def raw(rounds):
    """{"3-1": [shop, ...]} as a recording writes it: a list as text, with one part of it text again."""
    return {"stage_data": json.dumps([{"match_info": json.dumps({"round_type": {"stage": k}}), "shops": v} for k, v in rounds.items()])}


def one(shops_, label="3-2", **more):
    """The offers of one round of one game."""
    return offers.offers([game(**more)], lambda _: raw({label: shops_}), UNITS)


def world(n=160, players=40, seed=7, sees=True):
    """Healthy players buy what they hold no copy of; the table cannot see health."""
    rng, games, raws = random.Random(seed), [], {}
    for i in range(n):
        g = game(i, f"p{rng.randrange(players)}")
        rounds, last = {}, None
        for r in g["rounds"]:
            r.update(hp1=rng.randint(20, 100), gold=40)
            if last:
                chance = .9 if last > 60 else .1
                units = rng.sample(sorted(UNITS), 5)
                rounds[r["r"]] = [shop_(units, [k for k in range(5) if rng.random() < (chance if sees else .5)])]
            last = r["hp1"]
        games.append(g)
        raws[g["id"]] = raw(rounds)
    return games, raws


class Reading(unittest.TestCase):
    def test_a_recording_gives_its_shops_in_order(self):
        s = offers.shops(raw({"3-1": [shop_([A, B, C, D, E], [1]), shop_([E, D, C, B, A])], "3-2": [{"shop_pieces": None}], "3-3": None}))
        self.assertEqual([[u for u, *_ in o] for o in s["3-1"]], [[A, B, C, D, E], [E, D, C, B, A]])
        self.assertEqual([b for *_, b in s["3-1"][0]], [False, True, False, False, False])
        self.assertEqual((s["3-2"], s["3-3"]), ([[]], []))

    def test_a_round_recorded_twice_is_left_out(self):
        r = raw({"3-2": [shop_([A, B, C, D, E])]})
        twice = {"stage_data": json.loads(r["stage_data"]) * 2}
        rows, out = offers.offers([game()], lambda _: twice, UNITS)
        self.assertEqual((len(rows["y"]), out), (0, {"round recorded twice": 1, "no shop recorded": len(LABELS) - 1}))

    def test_what_is_left_out_is_counted(self):
        full = [shop_([A, B, C, D, E])]
        self.assertEqual(one(full)[1]["rounds used"], 1)
        self.assertEqual(one([shop_([A, B, C, D])])[1]["a shop without five known units"], 1)
        self.assertEqual(one(full + [{"shop_pieces": None}])[1]["a shop without five known units"], 1)
        self.assertEqual(one(full, r3_2={"hp0": 0})[1]["already out"], 1)
        self.assertEqual(one(full, r3_1={"gold": None})[1]["round before not fully recorded"], 1)
        g = game()
        g["rounds"] = [r for r in g["rounds"] if r["r"] != "3-1"]
        self.assertEqual(offers.offers([g], lambda _: raw({"3-2": full}), UNITS)[1]["round before missing"], 1)
        self.assertEqual(offers.offers([g], lambda _: None, UNITS)[1], {"games without the original recording": 1})
        with mock.patch.dict(TRAITS, {"DA_New19": []}):
            self.assertEqual(one([shop_([A, B, C, D, "DA_New19"])])[1]["a shop without five known units"], 1)

    def test_the_numbers_of_an_offer(self):
        """The board holds a two-star A and a B, the bench a B."""
        x = one([shop_([A, B, B, C, E])], r3_1={"me": [[A, 2, ["i", "j"]], [B, 1, []]], "bench": [[B, 1]]})[0]["x"]
        self.assertEqual(x[:, COL["copies"]].tolist(), [3, 2, 2, 0, 0])
        self.assertEqual(x[:, COL["cost"]].tolist(), [1, 2, 2, 3, 5])
        self.assertEqual(x[:, COL["same unit in this shop"]].tolist(), [1, 2, 2, 1, 1])
        self.assertEqual(x[:, COL["on the board"]].tolist(), [1, 1, 1, 0, 0])
        self.assertEqual(x[:, COL["items on it"]].tolist(), [2, 0, 0, 0, 0])
        self.assertEqual(set(x[:, COL["units on the bench"]]), {1})
        # A: T0 S0, B: T1 S1, C: T2 S2, E: T1 S0
        self.assertEqual(x[:, COL["board units with a shared trait"]].tolist(), [0, 0, 0, 0, 2])
        self.assertEqual(x[:, COL["largest shared trait"]].tolist(), [0, 0, 0, 0, 1])
        self.assertEqual(set(x[:, COL["round"]]), {2})

    def test_gold_and_copies_move_from_shop_to_shop_only(self):
        s = [shop_([A, B, C, D, E], [1, 3]), shop_([B, B, D, A, E], [0]), shop_([B, C, D, A, E])]
        x = one(s, r3_1={"me": [[A, 1, []]], "bench": []})[0]["x"]
        gold, start = x[:, COL["gold now"]], x[0, COL["gold at start"]]
        self.assertEqual((start - gold).tolist(), [0] * 5 + [2 + 4 + 2] * 5 + [2 + 4 + 2 + 2 + 2] * 5)
        self.assertEqual(x[:, COL["copies"]].tolist(), [1, 0, 0, 0, 0, 1, 1, 1, 1, 0, 2, 0, 1, 1, 0])
        self.assertEqual(x[:, COL["shop number"]].tolist(), [1] * 5 + [2] * 5 + [3] * 5)
        self.assertEqual(x[:, COL["can pay"]].tolist(), (gold >= x[:, COL["cost"]]).tolist())


class NothingLater(unittest.TestCase):
    def test_the_answers_of_a_shop_do_not_move_its_own_numbers(self):
        for bought in ([], [0], [2, 4], range(5)):
            x = one([shop_([A, B, B, D, E], bought), shop_([A, B, C, D, E])])[0]["x"]
            self.assertEqual(x[:5].tolist(), one([shop_([A, B, B, D, E])])[0]["x"].tolist(), bought)

    def test_a_later_shop_does_not_move_an_earlier_one(self):
        first = one([shop_([A, B, C, D, E], [1])])[0]["x"]
        both = one([shop_([A, B, C, D, E], [1]), shop_([E, E, E, E, E], range(5))])[0]["x"]
        self.assertEqual(both[:5].tolist(), first.tolist())

    def test_nothing_of_the_round_or_later_reaches_the_numbers(self):
        for label in ("2-1", "2-2", "3-1", "4-2", "5-1"):
            shops_ = {label: [shop_([A, B, C, D, E], [0]), shop_([E, D, C, B, A])]}
            g = game()
            g["rounds"].insert(0, dict(g["rounds"][0], r="1-4"))
            clean = offers.offers([g], lambda _: raw(shops_), UNITS)[0]["x"]
            self.assertEqual(len(clean), 10, label)
            at = [r["r"] for r in g["rounds"]].index(label)
            for r in g["rounds"][at:]:
                for f in r:
                    if f != "r":
                        r[f] = {"me": [["DA_Uz19", 3, []]] * 9, "bench": [["DA_Uz19", 2]] * 5, "kind": "PVP"}.get(f, 5)
            g["place"] = 8
            self.assertEqual(offers.offers([g], lambda _: raw(shops_), UNITS)[0]["x"].tolist(), clean.tolist(), label)

    def test_who_plays_is_not_a_number(self):
        a = one([shop_([A, B, C, D, E])])[0]["x"]
        g = dict(game(5, "another"), place=8)
        self.assertEqual(offers.offers([g], lambda _: raw({"3-2": [shop_([A, B, C, D, E])]}), UNITS)[0]["x"].tolist(), a.tolist())
        self.assertEqual(a.shape[1], len(offers.COLUMNS))


def rows(stage, cost, copies, y, player="p"):
    x = np.zeros((len(y), len(offers.COLUMNS)))
    x[:, :3] = stage, cost, copies
    return {"x": x, "y": np.array(y, bool), "player": np.array([f"{player}{i % 9}" for i in range(len(y))]), "game": np.array(["g"] * len(y))}


def join(*some):
    return {k: np.concatenate([s[k] for s in some]) for k in some[0]}


class Predictors(unittest.TestCase):
    def test_the_table_is_the_part_bought_in_its_cell(self):
        some = join(rows(2, 1, 0, [1] * 300 + [0] * 700), rows(3, 1, 0, [1] * 900 + [0] * 100), rows(2, 5, 1, [0] * 1000))
        t = offers.Table(some, 1e-9)
        self.assertTrue(np.allclose(t.predict(some)[[0, 1500, 2500]], [.3, .9, 0]))
        new = rows(6, 1, 0, [0])                                # never seen at this stage: the same cost and copies anywhere
        self.assertAlmostEqual(t.predict(new)[0], .6, 6)
        self.assertAlmostEqual(t.predict(rows(6, 4, 9, [0]))[0], .4, 6)      # never seen at all: all offers
        self.assertTrue(.3 < offers.Table(some, 1000).predict(some)[0] < .6)

    def test_no_player_is_predicted_from_their_own_games(self):
        some = rows(2, 1, 0, [0, 1] * 90)

        class Spy:
            def __init__(self, training):
                self.known = set(training["player"])

            def predict(self, asked):
                assert not self.known & set(asked["player"])
                return np.full(len(asked["y"]), .25)
        self.assertEqual(set(offers.unseen(Spy, some, 5)), {.25})

    def test_the_setting_is_picked_without_the_players_asked(self):
        some, seen = rows(2, 1, 0, [0, 1] * 90), []

        def spy(kind, settings, training):
            seen.append(set(training["player"]))
            return settings[0]
        with mock.patch.object(offers, "pick", spy):
            offers.chances(offers.Table, (4,), some)
        self.assertEqual(len(seen), choice.GROUPS)
        self.assertTrue(all(len(s) < 9 for s in seen))

    def test_the_small_model_sees_five_numbers_only(self):
        self.assertEqual(offers.COLUMNS[:offers.SMALL], ("stage", "cost", "copies", "level", "gold now"))
        games, raws = world(60)
        some = offers.offers(games, raws.get, UNITS)[0]
        other = dict(some, x=some["x"].copy())
        other["x"][:, offers.SMALL:] = 0
        m = offers.Small(some, 5)
        self.assertEqual(m.predict(some).tolist(), m.predict(other).tolist())


class Answers(unittest.TestCase):
    def test_each_part_can_fail_alone(self):
        good = {"gain": .05, "range": [.01, .1], "right": [.8, .8], "few": {"gain": .01}, "bands": [[0, 100, .05, .149], [.7, 99, .75, .1]]}
        self.assertTrue(all(offers.parts(good).values()))
        for part, change in {"error at least 5% lower": {"gain": .049}, "range above zero": {"range": [0, .1]}, "right as often": {"right": [.79, .8]},
                             "without the five busiest": {"few": {"gain": 0}}, "chances hold": {"bands": [[0, 100, .05, .2]]}}.items():
            self.assertEqual([k for k, v in offers.parts({**good, **change}).items() if not v], [part])
        self.assertFalse(offers.parts({**good, "bands": []})["chances hold"])

    def test_the_range_redraws_whole_players(self):
        """One player with most offers and all of the gain: offers redrawn one by one would call this sure."""
        players = ["big"] * 5000 + [f"p{i % 9}" for i in range(500)]
        table = np.full(5500, .5)
        model = np.where(np.array(players) == "big", .3, .55)
        with mock.patch.object(choice, "DRAWS", 500):
            self.assertLess(choice.spread(model, table, players)[0], 0)

    def test_the_groups_cover_every_offer(self):
        games, raws = world(30)
        some = offers.offers(games, raws.get, UNITS)[0]
        g = offers.groups(some)
        for word in ("stage", "cost"):
            self.assertEqual(sum(v.sum() for k, v in g.items() if k.startswith(word)), len(some["y"]))
        self.assertEqual(sum(g[k].sum() for k in ("no copy held", "one copy held", "two copies held", "three copies or more")), len(some["y"]))

    def test_health_is_found_where_it_matters_and_not_elsewhere(self):
        with mock.patch.object(choice, "DRAWS", 200), mock.patch.object(offers, "STEPS", (20, 60)):
            answers = {}
            for sees in (True, False):
                games, raws = world(sees=sees)
                answers[sees] = offers.score(offers.offers(games, raws.get, UNITS)[0])
        self.assertEqual(answers[True]["answer"], "trial pass", answers[True]["parts"])
        self.assertLess(answers[True]["shown, not judged"]["small model"]["gain of the small one over the table"], .05)
        self.assertEqual(answers[False]["answer"], "fail")
        self.assertLess(answers[False]["gain"], .05)
        json.dumps(answers[True])


class Once(unittest.TestCase):
    def test_freeze_and_judge_refuse_what_changed_and_a_second_run(self):
        games, raws = world(20)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(offers, "load", lambda _: offers.offers(games, raws.get, UNITS)), \
                mock.patch.object(offers, "score", lambda rows_: {"answer": len(rows_["y"])}), mock.patch.object(offers.rolls, "same_code") as same:
            page = Path(d) / "page.md"
            listed = {"games": "abc"}
            with mock.patch.object(choice, "listed", lambda _: ([], listed["games"])):
                good = "the rules abc " + offers.contents(offers.load(d)[0])
                with self.assertRaisesRegex(lock.Locked, "nothing is frozen"):
                    offers.judge(d, page)
                page.write_text("the rules abc", encoding="utf-8")
                with self.assertRaisesRegex(lock.Locked, "offers are not"):
                    offers.freeze(d, page, "someone", "c0")
                page.write_text(good.replace("abc", "", 1), encoding="utf-8")
                with self.assertRaisesRegex(lock.Locked, "list of games"):
                    offers.freeze(d, page, "someone", "c0")
                page.write_text(good, encoding="utf-8")
                with self.assertRaisesRegex(lock.Locked, "needs who"):
                    offers.freeze(d, page, "", "c0")
                offers.freeze(d, page, "someone", "c0")
                with self.assertRaises(FileExistsError):
                    offers.freeze(d, page, "someone", "c0")
                page.write_text(good + " changed", encoding="utf-8")
                with self.assertRaisesRegex(lock.Locked, "page or the code"):
                    offers.judge(d, page)
                page.write_text(good, encoding="utf-8")
                listed["games"] = "other"
                with self.assertRaisesRegex(lock.Locked, "list of games"):
                    offers.judge(d, page)
                listed["games"] = "abc"
                was = games[0]["rounds"][3]["gold"]
                games[0]["rounds"][3]["gold"] = was + 1          # same ids, one recording read differently
                with self.assertRaisesRegex(lock.Locked, "offers are not"):
                    offers.judge(d, page)
                games[0]["rounds"][3]["gold"] = was
                self.assertFalse((offers.folder(d) / "result.json").exists())
                self.assertGreater(offers.judge(d, page)["answer"], 0)
                with self.assertRaises(FileExistsError):
                    offers.judge(d, page)
                self.assertGreaterEqual(same.call_count, 3)

    def test_a_run_that_breaks_is_used_up(self):
        games, raws = world(20)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(offers, "load", lambda _: offers.offers(games, raws.get, UNITS)), \
                mock.patch.object(offers.rolls, "same_code"), mock.patch.object(choice, "listed", lambda _: ([], "abc")), \
                mock.patch.object(offers, "score", side_effect=MemoryError):
            page = Path(d) / "page.md"
            page.write_text("abc " + offers.contents(offers.load(d)[0]), encoding="utf-8")
            offers.freeze(d, page, "someone", "c0")
            with self.assertRaises(MemoryError):
                offers.judge(d, page)
            with self.assertRaises(FileExistsError):
                offers.judge(d, page)


class Rounds(unittest.TestCase):
    def test_the_order_of_rounds(self):
        self.assertEqual(offers.ROUNDS[:8], ["1-4", "2-1", "2-2", "2-3", "2-5", "2-6", "2-7", "3-1"])
        self.assertEqual([r for r in offers.ROUNDS if r in LABELS], LABELS)
        self.assertEqual(season.form(A), A)


if __name__ == "__main__":
    unittest.main()
