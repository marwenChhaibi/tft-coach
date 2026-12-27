"""Which fact changes the choice, on made-up games where the reason is known."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import choice, choices, lock, matters, matters_proof, pairs, value

from .test_value import PRICE, full, world

ALIKE = {"level": 7, "missing": 20, "gold": 30, "health": 60, "streak": 0, "two": 1, "pairs": 0, "parts": 0, "reroll": 0}


def s(player, **more):
    return {**ALIKE, "id": f"g{player}", "player": player, "choice": "save", **more}


def rows(n=900, players=40, seed=1, by=None, strength=3.0):
    """Choices follow gold, and one fact when `by` names it."""
    rng, out = np.random.default_rng(seed), []
    for i in range(n):
        x = s(f"p{rng.integers(players)}", id=f"g{i}", gold=int(rng.integers(10, 60)), level=int(rng.integers(6, 8)), health=int(rng.integers(5, 100)),
              streak=int(rng.integers(-4, 5)), two=int(rng.integers(0, 6)), pairs=int(rng.integers(0, 4)), parts=int(rng.integers(0, 4)), reroll=int(rng.random() < .3))
        roll = (x["gold"] - 30) / 15 + (strength * (matters_proof.lean([x], by)[0] - {"health": 2.4, "two": 1.2}.get(by, .4)) if by else 0)
        odds = np.exp([0, roll, 0, .5])
        x["choice"] = choice.CHOICES[rng.choice(4, p=odds / odds.sum())]
        out.append(x)
    return out


class Reading(unittest.TestCase):
    def test_the_facts_are_those_of_the_exam(self):
        unit = lambda name, stars: [name, stars, []]
        boards = [{}, {"me": [unit("DA_Ub19", 1)] * 4 + [unit("DA_Uc19", 1)] * 3, "bench": [unit("DA_Ub19", 1)]},
                  {"me": [unit("DA_Ub19", 2)] + [unit("DA_Uc19", 1)] * 6, "bench": [unit("DA_Ub19", 1)] * 2},
                  {"me": [unit("DA_Ub19", 2)] + [unit("DA_Ua19", 1)] * 4 + [unit("DA_Uc19", 1)] * 2, "bench": [unit("DA_Ub19", 1)]},
                  {"spare": [["DA_Component_BFSword", 2], ["DA_Deathblade", 1]], "won": 0, "gold": 39}]
        price = value.costs.prices(PRICE)
        got = []
        for b in boards:
            for r in ("4-2", "3-5"):
                g = full(**{"r4_1": b, "r3_3": b})
                mine, exam = matters.spot(g, r, price), pairs.spot(g, r, price)
                self.assertEqual(mine, {k: exam[k] for k in mine})
                got.append(mine["reroll"])
        self.assertEqual(set(got), {0, 1})                           # both answers were compared

    def test_five_copies_of_a_cheap_unit(self):
        price = value.costs.prices({**PRICE, "DA_Ud19": 4})
        def lean(board, bench=()):
            u = lambda some: [[n, k, []] for n, k in some]
            return matters.spot(full(r4_1={"me": u(board), "bench": u(bench)}), "4-2", price)["reroll"]
        fill = [("DA_Ud19", 1)] * 6
        self.assertEqual(lean(fill + [("DA_Ub19", 1)]), 0)                                     # six copies, but it costs 4
        self.assertEqual(lean(fill + [("DA_Ub19", 2)], [("DA_Ub19", 1)]), 0)                   # four
        self.assertEqual(lean(fill + [("DA_Ub19", 2)], [("DA_Ub19", 1)] * 2), 1)               # five, bench counted
        self.assertEqual(lean(fill + [("DA_Ub19", 3)]), 1)

    def test_the_choice_and_later_rounds_do_not_reach_the_facts(self):
        g, h = full(), full(r4_2={"rolls": 9, "gold": 1, "me": [], "bench": []}, r4_3={"gold": 0})
        self.assertEqual(matters.spot(g, "4-2", PRICE), matters.spot(h, "4-2", PRICE))


class Matching(unittest.TestCase):
    def test_the_lines(self):
        def differ(fact, a, b):
            return bool(matters.sides([s("a", **{fact: a}), s("b", **{fact: b})], fact)[0, 1])
        for fact, a, b, other in (("health", 40, 60, 59), ("streak", -2, 2, 1), ("two", 3, 1, 2), ("pairs", 2, 0, 1), ("parts", 2, 0, 1), ("reroll", 1, 0, 1)):
            self.assertTrue(differ(fact, a, b), fact)
            self.assertFalse(differ(fact, a, other), fact)
            self.assertFalse(differ(fact, b, a), fact)

    def test_only_like_spots_of_other_players(self):
        a = s("a", health=30)
        self.assertEqual(matters.Matched([a, s("b"), s("c", gold=25), s("d", missing=24)], "health").games, [1, 3])
        for no in (s("a"), s("b", level=8), s("b", gold=36), s("b", missing=25)):
            self.assertEqual(matters.Matched([a, no], "health").games, [0, 0])

    def test_a_spot_counts_once(self):
        some = [s("a", health=30, choice="roll"), s("b", health=30, gold=34, choice="save"), s("c", choice="save"), s("d", gold=26, choice="roll")]
        m = matters.Matched(some, "health")                         # a has two matches, b only one
        a, b = m.shares(matters.real(some))
        self.assertEqual((a[1], b[1]), (.5, .25))
        self.assertEqual(m.other(), {0: {"health": 60}, 1: {"health": 60}})

    def test_the_range_is_the_slow_one(self):
        some = rows(120, 8)
        m, y = matters.Matched(some, "health"), matters.real(some)[:, 1]
        with mock.patch.object(choice, "DRAWS", 200):
            got, slow = m.spread(y), []
            for w in matters.draws(len(m.names)):
                each = []
                for i, k in zip(m.a, m.k):
                    v = w[m.who] * k
                    if v.sum():
                        each.append((w[m.who[i]], y[i] - (v @ y) / v.sum()))
                each = np.array(each)
                slow.append(each[:, 0] @ each[:, 1] / each[:, 0].sum())
        np.testing.assert_allclose(got, np.percentile(slow, [2.5, 97.5]))


class Answering(unittest.TestCase):
    def test_the_model_learns_from_other_players_only(self):
        some = rows(300, 12)
        who = choice.groups([x["player"] for x in some], choice.GROUPS)
        p, _ = matters.learned(some)
        mine = [dict(x, choice="level") if who[x["player"]] == 0 else x for x in some]
        q, _ = matters.learned(mine)
        test = [who[x["player"]] == 0 for x in some]
        np.testing.assert_array_equal(p[test], q[test])

    def test_leaving_one_fact_out(self):
        some = rows(300, 12)
        for fact, more in (("parts", {"parts": 3}), ("streak", {"streak": -4}), ("reroll", {"reroll": 1})):
            k = matters.model(fact)(some, .1)
            np.testing.assert_array_equal(k.predict([s("x", **more)]), k.predict([s("x")]))
            k = matters.model()(some, .1)
            self.assertFalse(np.array_equal(k.predict([s("x", **more)]), k.predict([s("x")])))
        np.testing.assert_allclose(matters.model("all")(some, .1).predict(some), choice.Small(some, .1).predict(some))

    def test_the_right_fact_is_named(self):
        for fact in ("health", "parts"):
            got = matters.ask(rows(by=fact))
            for f, x in got.items():
                self.assertEqual(x["answer"] in ("matters", "changes the answer"), f == fact, (fact, f, x["answer"]))
            self.assertEqual(got[fact]["card"]["choice"], "roll")
            self.assertGreater(got[fact]["change, 95%"][1], 0)

    def test_nothing_is_named_when_only_gold_counts(self):
        some = rows()
        got = matters.ask(some)
        self.assertEqual({x["answer"] for x in got.values()}, {"can't show that it matters"})
        self.assertEqual({f: x["answer"] for f, x in matters.ask(some, quick=True).items()}, {f: x["answer"] for f, x in got.items()})

    def test_too_few(self):
        self.assertEqual(matters.ask([dict(x, parts=0) for x in rows(300)], ("parts",))["parts"]["answer"], "can't say yet")

    def test_the_cards_together(self):
        def round_(card, true):
            side = lambda v: {"side A": [v, 0, 0, -v], "side B": [0, 0, 0, 0]}
            return {"health": {"card": side(card), "real": side(true)}, "parts": {"answer": "can't say yet"}}
        got = matters.sizes({"4-2": round_(.3, .3), "4-5": round_(.1, .1)})
        self.assertEqual((got["cards"], got["error"], got["passed"]), (2, 0, True))
        self.assertAlmostEqual(got["the same in every round"], .05)
        self.assertFalse(matters.sizes({"4-2": round_(.2, .2), "4-5": round_(.2, .2)})["passed"] and got["error"])
        self.assertFalse(matters.sizes({"4-2": round_(-.2, .2), "4-5": round_(.1, .2)})["passed"])
        self.assertFalse(matters.sizes({})["passed"])


class Proof(unittest.TestCase):
    def test_the_planted_change_has_the_size_asked_for(self):
        some = rows()
        shares = np.array([.1, .4, .2, .3])
        u = matters_proof.pull(some, "habits", np.random.default_rng(1))
        p, moved = matters_proof.planted(some, u, shares, "health", 20)
        self.assertAlmostEqual(moved, 20, delta=.1)
        np.testing.assert_allclose(p.mean(0), shares, atol=1e-6)

    def test_the_real_choice_is_not_read(self):
        with mock.patch.object(value, "listed", lambda d: (world(30), "x")), mock.patch.object(value, "table", lambda d: PRICE), \
                mock.patch.object(choice, "done", side_effect=AssertionError), mock.patch.dict(matters_proof.SPOTS, dict.fromkeys(matters.ROUNDS, 20)):
            got = matters_proof.facts("nowhere")
        self.assertEqual([len(v) for v in got.values()], [20] * 5)
        self.assertNotIn("choice", got["4-2"][0])

    def test_where_a_fact_is_planted(self):
        some, seen = rows(60, 8), []
        def plant(rows_, u, shares, fact, points):
            seen.append(fact)
            return matters_proof.chances(u, shares), points
        with mock.patch.dict(matters_proof.ROWS, dict.fromkeys(matters.ROUNDS, some)), mock.patch.dict(matters_proof.SHARES, dict.fromkeys(matters.ROUNDS, np.full(4, .25))), \
                mock.patch.object(matters_proof, "planted", plant), mock.patch.object(matters, "ask", lambda rows_, facts, quick: {f: matters.FEW for f in facts}):
            for what, fact, where, count in (("right", "pairs", ["3-2", "3-5", "4-2"], 13), ("other", "pairs", ["4-5", "5-1"], 13), ("other", "streak", list(matters.ROUNDS), 13),
                                             ("right", "two", list(matters.ROUNDS), 13), ("power", "pairs", ["3-2", "3-5", "4-2"], 3)):
                got = matters_proof.one((what, "habits", fact, 30, 0))
                self.assertEqual((list(got["moved"]), sum(map(len, got["rounds"].values()))), (where, count), (what, fact))
        self.assertEqual(len(seen), 18)
        self.assertEqual({j[2] for j in matters_proof.jobs("other", 1, 30)}, {"streak", "pairs", "parts", "reroll"})
        self.assertEqual({j[2] for j in matters_proof.jobs("right", 1, 30)}, {"health", "two", "pairs"})

    def test_the_marks(self):
        no, yes = {"answer": "can't show that it matters", "parts": [False, True]}, {"answer": "matters", "parts": [True, True, True]}
        def one(what, kind, fact, points, n, *names):
            got = {r: {f: yes if (r, f) in names else no for f in matters.asked(r)} for r in matters.ROUNDS}
            return {"what": what, "kind": kind, "fact": fact, "points": points, "set": n, "rounds": got, "moved": dict.fromkeys(matters.ROUNDS, points), "sizes": {"passed": True}}
        three = [(r, "two") for r in matters.ROUNDS[:3]]
        sets = {"null": [one("null", "plain", None, None, 0), one("null", "plain", None, None, 1, ("4-2", "two"), ("4-5", "two"))],
                "right": [one("right", "habits", "two", 30, 0, *three), one("right", "habits", "two", 30, 1, *three[:2]), one("right", "habits", "two", 30, 2, *three, ("5-1", "health"))],
                "other": [one("other", "habits", "streak", 30, n, *([("4-2", "health")] if n < 2 else [])) for n in range(20)] + [one("other", "habits", "parts", 30, n, *([("4-2", "health")] if n < 1 else [])) for n in range(20)],
                "power": [one("power", "habits", "two", p, n, *([("4-2", "two")] if p >= 20 or n == 0 else [])) for p in (10, 20, 30) for n in range(5)]}
        with tempfile.TemporaryDirectory() as d:
            for name, some in sets.items():
                (Path(d) / f"{name}.jsonl").write_text("\n".join(map(json.dumps, some)))
            got = matters_proof.score(d)
        self.assertEqual((got["null"]["plain"]["sets"], got["null"]["plain"]["with a fact named"]), (2, 1))
        self.assertEqual([got["right"]["two"][k] for k in ("sets", "right", "named in most rounds")], [3, 1, 2])
        self.assertEqual([got["other"][f]["passed"] for f in ("streak", "parts")], [False, True])
        self.assertEqual((got["null"]["plain"]["passed"], got["right"]["two"]["passed"], got["passed"]), (False, False, False))
        self.assertEqual((got["power"]["4-2 two"]["smallest found"], got["power"]["4-5 two"]["smallest found"]), (20, None))


class Once(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.data, self.games = Path(self.dir.name), world(60)
        (self.data / "lab").mkdir()
        (self.data / "lab" / "costs.json").write_text(json.dumps(PRICE))
        self.answers = dict.fromkeys(matters.FACTS, {"answer": "matters"})
        for where, name, f in ((value, "listed", lambda d: (self.games, "abc")), (matters, "ask", lambda rows, facts: {f: self.answers[f] for f in facts}),
                               (choices, "same_code", lambda d: None), (choices, "short", lambda rows: [])):
            p = mock.patch.object(where, name, f)
            p.start()
            self.addCleanup(p.stop)
        self.page = self.data / "page.md"
        sha = matters.contents(self.games, value.table(self.data))
        self.page.write_text("abc\n" + "\n".join(f"| {r} | `{x}` |" for r, x in sha.items()))

    def freeze(self):
        return matters.freeze(self.data, self.page, "someone", "c0")

    def test_one_run(self):
        with self.assertRaises(lock.Locked):
            matters.judge(self.data, self.page, "ok")               # nothing frozen
        self.freeze()
        with self.assertRaises(FileExistsError):
            self.freeze()
        with self.assertRaises(lock.Locked):
            matters.judge(self.data, self.page, " ")                # nobody said yes
        got = matters.judge(self.data, self.page, "someone, today")
        self.assertEqual((list(got["rounds"]), got["C3 stops"]), (list(matters.ROUNDS), True))
        said = {(r, f) for r, x in got["rounds"].items() for f, a in x.items() if a != matters.FEW}
        self.assertEqual(said, {(r, f) for f, rounds in matters.ASKED.items() for r in rounds})
        self.assertEqual(len(said), 13)
        self.assertEqual({len(x) for x in got["rounds"].values()}, {6})            # the others are there, with "too few players to tell"
        with self.assertRaises(FileExistsError):
            matters.judge(self.data, self.page, "someone, today")

    def test_one_changed_answer_goes_on(self):
        self.answers = {**self.answers, "health": {"answer": "changes the answer"}}
        self.freeze()
        self.assertFalse(matters.judge(self.data, self.page, "ok")["C3 stops"])

    def test_a_run_that_breaks_is_used_up(self):
        self.freeze()
        with mock.patch.object(matters, "ask", side_effect=ArithmeticError), self.assertRaises(ArithmeticError):
            matters.judge(self.data, self.page, "ok")
        with self.assertRaises(FileExistsError):
            matters.judge(self.data, self.page, "ok")

    def test_a_changed_page_or_choice_stops_it(self):
        self.freeze()
        text = self.page.read_text()
        self.page.write_text(text + "\n")
        with self.assertRaises(lock.Locked):
            matters.judge(self.data, self.page, "ok")
        self.page.write_text(text)
        next(r for r in self.games[0]["rounds"] if r["r"] == "4-2")["rolls"] += 5
        with self.assertRaises(lock.Locked):
            matters.judge(self.data, self.page, "ok")


if __name__ == "__main__":
    unittest.main()
