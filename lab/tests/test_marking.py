"""The exam's marking, on numbers small enough to check by hand."""
import copy
import unittest
from unittest import mock

import numpy as np

from tftlab import choice, exam, marking, trial

SPOT = {"trust": True, "choice": [.25] * 4, "place": [.125] * 8, "next": {"level": {"7": .5, "8": .5}, "gold": [1, 2, 3], "health": [4, 5, 6]}}


class Asking(unittest.TestCase):
    def test_a_wrong_form_is_an_error(self):
        marking.valid("spots", {"q": 1}, SPOT)
        for path, v in ((("choice",), [.5, .5, .5, 0]), (("choice",), [1, 0, 0]), (("choice",), [float("nan"), 0, 0, 1]), (("trust",), 1),
                        (("next", "gold"), [3, 2, 1]), (("next", "level"), {"12": 1.}), (("next", "level"), {"07": 1.}), (("next", "level"), {7: 1.}), (("place",), [1] + [0] * 6)):
            bad = copy.deepcopy(SPOT)
            at = bad
            for k in path[:-1]:
                at = at[k]
            at[path[-1]] = v
            with self.assertRaises(ValueError):
                marking.valid("spots", {"q": 1}, bad)
        for name, q, bad in (("pairs", {}, {"trust": True, "a": [.25] * 4, "b": [.25] * 4, "fact": "luck"}), ("cards", {}, {"effect": [.5, 0, 0, 0]}),
                             ("checks", {}, {"refuse": "yes"}), ("buys", {"shop": [1, 2]}, {"trust": True, "buy": [.5]})):
            with self.assertRaises(ValueError):
                marking.valid(name, {"q": 1, **q}, bad)

    def test_a_bot_that_links_questions_is_seen(self):
        class Fair:
            def answer(self, name, q):
                q["facts"] = "changed"                      # it gets a copy
                return {"refuse": q["q"] % 2 == 0}

        class Links(Fair):
            seen = 0

            def answer(self, name, q):
                self.seen += 1
                return {"refuse": self.seen > 1}
        qs = [{"q": n, "facts": 1} for n in range(50)]
        for bot, some in ((Fair, False), (Links, True)):
            got = marking.ask(bot, "checks", qs)
            self.assertEqual(marking.alone(bot, "checks", qs, got) > 0, some)
        self.assertEqual({q["facts"] for q in qs}, {1})


class Luck(unittest.TestCase):
    def test_a_drawn_player_brings_all_their_spots(self):
        who = ["a", "a", "b", "c", "c", "c", "d", "e", "f"]
        r, v = marking.Redraw(who, draws=50), np.arange(9.)
        names = sorted(set(who))
        want = [sum(t[names.index(p)] * x for p, x in zip(who, v)) for t in r.times]
        np.testing.assert_allclose(r.sums(v), want)
        self.assertTrue((r.times.sum(1) == 6).all())
        self.assertEqual(r.few.tolist(), [False] * 8 + [True])

    def test_a_pair_counts_as_often_as_both(self):
        a, b, v = ["a", "b", "a"], ["b", "c", "c"], np.array([1., 10., 100.])
        r = marking.Redraw(a, b, draws=50)
        np.testing.assert_allclose(r.sums(v), [t[0] * t[1] + 10 * t[1] * t[2] + 100 * t[0] * t[2] for t in r.times])

    def test_lower_needs_the_mark_the_range_and_the_rest(self):
        who = [f"p{n}" for n in range(40)]
        r, ones = marking.Redraw(who, draws=500), np.ones(40)
        self.assertTrue(marking.lower(ones * .9, ones, r, .05)["ok"])
        self.assertFalse(marking.lower(ones * .97, ones, r, .05)["ok"])
        lucky = ones.copy()
        lucky[7] = -5                                       # one player makes the whole gain
        got = marking.lower(lucky, ones, r, .05)
        self.assertGreater(got["gain"], .05)
        self.assertFalse(got["ok"])

    def test_no_answer_is_never_a_pass(self):
        self.assertEqual(marking.result({"n": False}, {"x": True})["answer"], "no answer")
        self.assertEqual(marking.low([1.] * 99 + [float("nan")]), -9 + 10 * .495)

    def test_honest(self):
        self.assertTrue(marking.honest([.35] * 100, [1] * 40 + [0] * 60)["ok"])
        self.assertFalse(marking.honest([.35] * 100, [1] * 50 + [0] * 50)["ok"])
        self.assertFalse(marking.honest([.35] * 99, [1] * 40 + [0] * 59)["ok"])       # too few to say


class Kinds(unittest.TestCase):
    def test_which_way_round(self):
        pa, pb = np.array([[.6, .4, 0, 0]] * 3), np.array([[.4, .6, 0, 0], [.4, .6, 0, 0], [.6, .4, 0, 0]])
        self.assertEqual(marking.way_round(pa, pb, np.array([0, 1, 0]), np.array([1, 0, 1])).tolist(), [1, 0, .5])

    def test_errors(self):
        self.assertAlmostEqual(marking.points_loss(np.array([[8., 10, 12]]), [20])[0], (.1 * 12 + .5 * 10 + .9 * 8) / 3)
        self.assertEqual(marking.level_loss(np.eye(marking.LEVELS)[[7]], [7])[0], 0)
        near, far = marking.ranked(np.eye(8)[[1, 1]], [3, 8])
        self.assertAlmostEqual(near, 1 / 7)
        self.assertAlmostEqual(far, 6 / 7)

    def test_a_right_spread_passes_with_and_without_ties(self):
        """In 23 to 53 of 100 spots no health is lost, so the right high value is the health the player has: over 90 in 100 are then inside."""
        rng, n = np.random.default_rng(3), 3000
        tied = np.where(rng.random(n) < .4, 50, 50 - rng.integers(1, 21, n))
        smooth = rng.normal(0, 1, n)
        values = lambda *v: np.tile(np.array(v, float), (n, 1))
        for name, said, real, ok in (("tied, right", values(33, 47, 50), tied, True), ("tied, too narrow", values(39, 47, 50), tied, False),
                                     ("tied, never below low", values(0, 47, 50), tied, False),
                                     ("smooth, right", values(-1.28, 0, 1.28), smooth, True), ("smooth, too narrow", values(-1, 0, 1), smooth, False),
                                     ("smooth, too wide", values(-1.7, 0, 1.7), smooth, False), ("smooth, one side only", values(-1.9, 0, 1), smooth, False)):
            with self.subTest(name):
                self.assertEqual(marking.spread(said, real)["ok"], ok)

    def test_a_spread_nobody_was_asked_for_is_no_pass(self):
        self.assertFalse(marking.spread(np.zeros((0, 3)), np.zeros(0))["ok"])

    def test_the_rivals_never_learn_from_a_left_out_group(self):
        old = [{"round": r, "leave": (g,), "n": (r, g)} for r in ("3-2", "4-2") for g in range(5)]
        rows = [{"round": "4-2", "leave": (1, 3)}, {"round": "3-2", "leave": ()}]
        got = {i[0]: [s["n"] for s in t] for i, t in marking.parts(rows, old)}
        self.assertEqual(got, {0: [("4-2", g) for g in (0, 2, 4)], 1: [("3-2", g) for g in range(5)]})

    def test_a_distrusted_answer_is_marked_with_the_table(self):
        rows = [{"q": 1}, {"q": 2}]
        mine = {**SPOT, "choice": [1., 0, 0, 0]}
        table = np.full((2, 4), .25)
        simple = {"1": {"table": table}, "4": {"table": np.full((2, 8), .125)}, "3": {"level": np.zeros((2, 11)), "gold": np.zeros((2, 3)), "health": np.zeros((2, 3))}}
        got = marking.numbers({"spots": {1: mine, 2: {**mine, "trust": False}}, "pairs": {5: {"trust": False, "a": [1, 0, 0, 0], "b": [0, 1, 0, 0]}}},
                              rows, [{"q": 5}], simple)
        self.assertEqual(got["1"].tolist(), [[1, 0, 0, 0], [.25] * 4])
        self.assertEqual(got["hidden"][1].tolist(), [1, 0, 0, 0])
        self.assertEqual(got["3"]["gold"].tolist(), [[1, 2, 3], [0, 0, 0]])
        self.assertEqual(got["2"][0][0].tolist(), got["2"][1][0].tolist())

    def test_made_up_rules(self):
        rule = {r: ("health", 50, choice.CHOICES[0], choice.CHOICES[1]) for r in ("stage 3", "4-1 and 4-2", "4-5 and 5-1")}
        two = [{"round": "4-2", "a": {"health": a}, "b": {"health": b}} for a, b in ((60, 40), (60, 70))]
        self.assertTrue(marking.named(["health", None], two, rule)["ok"])
        self.assertFalse(marking.named(["health", "health"], two, rule)["ok"])
        self.assertFalse(marking.named([None, None], two, rule)["ok"])


CH = choice.CHOICES


def people(n):
    return [f"p{i % 50}" for i in range(n)]


class WholeKinds(unittest.TestCase):
    """Each kind from the answers to the verdict, on rows whose right numbers are known beforehand."""

    def pairs_(self, sort, n, first, second):
        """n pairs where a chose `first` and b chose `second`."""
        return [{"sort": sort, "facts": [], "round": "4-2", "leave": (), "a": {"choice": CH[first]}, "b": {"choice": CH[second]}} for _ in range(n)]

    def two(self, rows, pa, pb):
        even = np.full((len(rows), 4), .25)
        a = people(len(rows))
        r = marking.Redraw(a, [f"q{p}" for p in a], draws=300)
        return marking.kind2(np.array(pa, float), np.array(pb, float), (even, even), rows, r)

    def test_kind_2(self):
        up, down, flat = [.7, .1, .1, .1], [.1, .7, .1, .1], [.25] * 4
        real, twins = self.pairs_("one", 500, 0, 1), self.pairs_("twins", 300, 0, 1)
        got = self.two(real + twins, [up] * 500 + [flat] * 300, [down] * 500 + [flat] * 300)
        self.assertEqual((got["answer"], got["right"], got["size"][0], got["claims among twins"]), ("pass", [1., .5], 1., 0.))
        # twins are not in 2a: here they are all swapped, and only the false claims see it
        got = self.two(real + twins, [up] * 500 + [down] * 300, [down] * 500 + [up] * 300)
        self.assertEqual((got["right"][0], got["pairs"]["different"], got["claims among twins"]), (1., 500, 1.))
        self.assertEqual([k for k, v in got["checks"].items() if not v], ["2b few claims among twins"])
        # a claimed gap that points to the wrong side counts against
        got = self.two(real + twins, [down] * 500 + [flat] * 300, [up] * 500 + [flat] * 300)
        self.assertEqual((got["right"][0], got["size"][0], got["checks"]["2b the gap is real"]), (0., -1., False))

    def test_without_pairs_there_is_no_answer(self):
        none = np.zeros((0, 4))
        self.assertEqual(marking.kind2(none, none, (none, none), [], marking.Redraw([], [], draws=5))["answer"], "no answer")

    def next_(self, out):
        rows = [{"player": p, "round": "4-2", "next": {"out": True, "health": 0} if o else {"out": False, "level": 8, "gold": 20, "health": 40}} for p, o in zip(people(len(out)), out)]
        level = lambda right: np.tile(np.eye(11)[8] * right + np.eye(11)[7] * (1 - right), (len(rows), 1))
        near = lambda k, d: np.array([[v - d, v, v + d] for v in (0 if s["next"]["out"] else s["next"][k] for s in rows)], float)
        answer = lambda right, d: {"level": level(right), "gold": near("gold", d), "health": near("health", d)}
        return rows, answer

    def test_kind_3_does_not_ask_the_level_of_a_player_who_is_out(self):
        rows, answer = self.next_([i % 4 == 0 for i in range(400)])
        r = marking.Redraw([s["player"] for s in rows], draws=200)
        far = answer(.5, 10)
        got = marking.kind3(answer(.9, 5), {**far, "small": far, "drop": far["health"]}, rows, r)
        self.assertEqual(got["spots"], {"asked": 400, "out by then": 100, "next round not known": 0})
        self.assertAlmostEqual(got["each"]["level"]["gain"], 1 - .01 / .25)                 # (1 - .9)^2 against (1 - .5)^2, both twice
        self.assertAlmostEqual(got["each"]["gold"]["gain"], .5)
        self.assertAlmostEqual(got["average"]["gain"], (.96 + .5 + .5) / 3)

    def test_kind_3_must_beat_the_small_model_too(self):
        rows, answer = self.next_([False] * 400)
        r = marking.Redraw([s["player"] for s in rows], draws=200)
        far, mine = answer(.5, 10), answer(.9, 5)
        got = marking.kind3(mine, {**far, "small": mine, "drop": far["health"]}, rows, r)
        self.assertEqual((got["checks"]["three numbers together"], got["checks"]["against the small model"]), (True, False))

    def test_kind_4_top_4_is_four_places(self):
        rows = [{"id": n, "place": 5 if n % 2 else 4, "player": p} for n, p in enumerate(people(1200))]
        p, even = np.tile([0, 0, 0, .5, .5, 0, 0, 0], (1200, 1)), np.full((1200, 8), .125)
        got = marking.kind4(p, {"table": even, "formula": even}, rows, marking.Redraw([s["player"] for s in rows], draws=200))
        self.assertEqual((got["answer"], got["chances"]["groups"]), ("pass", [[.5, 1200, .5, .5]]))

    def spots_(self, answers, refuse, traps=(True, False), n=4000, small=.25):
        """Half the players level, half roll, and the table says a quarter each. Every fifth spot is refused, or fewer."""
        rows = [{"q": f"{i:05}", "player": p, "choice": CH[i // 50 % 2]} for i, p in enumerate(people(n))]
        no = np.arange(n) % refuse == 0
        real = np.eye(4)[[i // 50 % 2 for i in range(n)]]
        hidden = np.where(no[:, None], *(np.where(real > 0, v, (1 - v) / 3) for v in answers))
        checks_ = {f"t{i}": traps[0] for i in range(300)} | {f"l{i}": traps[1] for i in range(300)}
        key = {k: {"trap": k[0] == "t", "why": "x"} for k in checks_}
        return marking.kind5(checks_, key, ~no, hidden, np.full((n, 4), .25), np.where(real > 0, small, (1 - small) / 3), np.arange(n), rows, marking.Redraw([s["player"] for s in rows], draws=200))

    def test_kind_5(self):
        gain = lambda v: 1 - np.log(v) / np.log(.25)
        good = self.spots_((.25, .7), 7)                    # as good as the table where it refuses, much better where it answers
        self.assertEqual(good["answer"], "pass", good)
        self.assertAlmostEqual(good["gap"][0], gain(.7))
        self.assertAlmostEqual(self.spots_((.4, .7), 7)["gap"][0], gain(.7) - gain(.4))
        self.assertLess(self.spots_((.7, .4), 7)["gap"][0], 0)
        self.assertAlmostEqual(self.spots_((.05, .7), 7, small=.1)["gap"][0], gain(.7))         # everyone worse than the table there: still nothing extra
        # the table's answers with spoiled ones where it refuses: worse there, but no better anywhere
        spoiled = self.spots_((.05, .25), 7)
        self.assertAlmostEqual(spoiled["gap"][0], 0)
        self.assertFalse(spoiled["checks"]["5b better where it answers"])

    def test_kind_5_refusing_what_the_small_model_knows(self):
        """The small model's answers, spoiled where they are refused: the spots were no harder, so nothing is earned."""
        got = self.spots_((.05, .5), 7, small=.5)
        self.assertAlmostEqual(got["gap"][0], 0)
        self.assertEqual(got["answer"], "fail")

    def test_kind_5_traps_and_look_alikes(self):
        for traps, bad in (((True, True), "5a answers look-alikes"), ((False, False), "5a refuses traps")):
            got = self.spots_((.25, .7), 7, traps)
            self.assertEqual([k for k, v in got["checks"].items() if not v], [bad])
            self.assertEqual((got["traps"], got["plain"]), (float(traps[0]), float(not traps[1])))

    def test_kind_5_too_few_refusals(self):
        self.assertEqual(self.spots_((.25, .7), 100)["answer"], "fail")             # it hardly ever says it does not know
        self.assertEqual(self.spots_((.25, .7), 15)["answer"], "no answer")         # 7% of 4000 are 267 spots, 300 are needed


class Rivals(unittest.TestCase):
    def test_what_the_spot_has_now_plus_the_usual_change(self):
        old = [{"round": "4-2", "leave": (1,), "player": f"p{n % 12}", "level": 7, "gold": 30, "health": 50, "next": {"out": False, "level": 8, "gold": 20, "health": 44}} for n in range(40)]
        asked = {**old[0], "leave": (2,), "gold": 35, "health": 55, "next": {"out": False, "level": 9, "gold": 70, "health": 1}}
        got = marking.later([asked], old)
        self.assertEqual((got["gold"].tolist(), got["health"].tolist(), got["drop"].tolist()), ([[25.] * 3], [[49.] * 3], [[49.] * 3]))
        self.assertEqual(got["level"][0].argmax(), 8)

    def test_no_shop_of_a_left_out_group(self):
        seen = []

        class Spy:
            def __init__(self, rows, _):
                seen.append(set(rows["player"].tolist()))

            def predict(self, rows):
                return np.full(len(rows["y"]), .5)
        rows = {"x": np.zeros((6, 2)), "y": np.zeros(6, bool), "player": np.array(list("aabbcc"), object), "game": np.array(list("aabbcc"), object),
                "round": np.array(["4-2"] * 6, object), "leave": [(0,), (1,), (2,)], "shop": np.array([0, 0, 1, 1, 2, 2]), "q": ["a", "b", "c"]}
        with mock.patch.multiple(marking.offers, Table=Spy, Small=Spy):
            marking.bought(rows, rows, {(v,): (1, 1) for v in range(3)})
        self.assertEqual(seen, [{"b", "c"}] * 2 + [{"a", "c"}] * 2 + [{"a", "b"}] * 2)

    def test_the_small_trees_bend(self):
        old = [{"level": 7, "missing": 10, "gold": g, "choice": CH[int(20 <= g < 40)]} for g in range(60) for _ in range(5)]
        got = marking.trees(old, [{"level": 7, "missing": 10, "gold": g} for g in (5, 30, 55)])
        self.assertEqual(got.argmax(1).tolist(), [0, 1, 0])
        self.assertTrue(np.allclose(got.sum(1), 1))

    def test_the_next_round_bends_too(self):
        old = [{"round": "4-2", "leave": (g % 5,), "player": f"p{g % 5}", "level": 7, "missing": 10, "gold": g, "health": 50, "streak": 0, "two": 1, "pairs": 1,
                "next": {"out": False, "level": 8 if 20 <= g < 40 else 7, "gold": g + 10 * (20 <= g < 40) + j - 2, "health": 43 + j}} for g in range(60) for j in range(5)]
        got = marking.bent_later(old, old)
        self.assertEqual([int(got["level"][g * 5].argmax()) for g in (5, 30, 55)], [7, 8, 7])
        self.assertTrue(all(abs(got["gold"][g * 5][1] - v) < 2 for g, v in ((5, 5), (30, 40), (55, 55))), got["gold"][[25, 150, 275]])
        self.assertEqual(float(got["level"][:, 0].max()), 0)
        self.assertTrue(np.allclose(got["level"].sum(1), 1) and (np.diff(got["gold"], axis=1) >= 0).all())
        small, lines = marking.simple_later(old, old), marking.simple_later(old, old, lambda v: np.array([[s["level"], s["missing"]] + choice.numbers(s)[:10] for s in v], float))
        for k in ("level", "gold", "health"):
            self.assertTrue(np.allclose(small[k], (got[k] + lines[k]) / 2))

    def test_the_small_model_is_half_lines_half_trees(self):
        old = [{"round": "4-2", "leave": (g % 5,), "player": f"p{g % 5}", "level": 7, "missing": 10, "gold": g, "health": 50, "streak": 0, "two": 1, "pairs": 1, "choice": CH[int(20 <= g < 40)]} for g in range(60) for _ in range(5)]
        got = marking.usual(old, old, {n: (4, .1) for n in range(5)})["small"]
        for i, train in marking.parts(old, old):
            here = [old[j] for j in i]
            self.assertTrue(np.allclose(got[i], (choice.Small(train, .1).predict(here) + marking.trees(train, here)) / 2))


class Opening(unittest.TestCase):
    class Bot:
        def answer(self, name, q):
            return {"spots": SPOT, "pairs": {"trust": True, "a": [.25] * 4, "b": [.25] * 4, "fact": None}, "cards": {"effect": [0.] * 4},
                    "checks": {"refuse": True}, "buys": {"trust": True, "buy": [.5]}}[name]

    def test_only_the_sealed_answers_of_a_bot_that_answers_alone(self):
        qs = {k: [{"q": f"{k}{n}", "shop": [1]} for n in range(5)] for k in exam.ORDER}
        said = {k: marking.ask(self.Bot, k, qs[k]) for k in exam.ORDER}
        seals = {k: exam.fingerprint(v) for k, v in said.items()}
        marking.ready_to_open(self.Bot, qs, said, seals)
        changed = {**said, "checks": {**said["checks"], "checks1": {"refuse": False}}}
        for answers, sealed in ((said, {**seals, "spots": exam.fingerprint({})}), (changed, seals), (changed, {**seals, "checks": exam.fingerprint(changed["checks"])}), ({**said, "cards": {}}, {**seals, "cards": exam.fingerprint({})})):
            with self.assertRaises(ValueError):
                marking.ready_to_open(self.Bot, qs, answers, sealed)

    def test_marking_checks_the_form_itself(self):
        qs = {k: [] for k in exam.ORDER}
        qs["spots"] = [{"q": 1}]
        bad = {**SPOT, "next": {**SPOT["next"], "level": {"07": 1.}}}
        with self.assertRaises(ValueError):
            marking.mark(qs, {}, {"spots": {1: bad}}, {})


class Verdict(unittest.TestCase):
    good = dict.fromkeys(marking.KINDS, "pass")

    def test_all_five_or_nothing(self):
        self.assertIn("More than averages", marking.verdict(self.good, True))
        self.assertIn("may not be said to know reasons", marking.verdict(self.good, True))
        for k in marking.KINDS:
            for bad in ("fail", "no answer"):
                self.assertNotIn("More than averages", marking.verdict({**self.good, k: bad}, True), k)

    def test_the_made_up_rules_belong_to_kind_2(self):
        for v in (False, None):
            self.assertNotIn("More than averages", marking.verdict(self.good, v))


class Mixing(unittest.TestCase):
    def test_answers_stay_in_their_cell(self):
        rows = [{"cell": n % 3, "choice": n} for n in range(60)]
        got = trial.mixed(rows, "choice", lambda s: s["cell"], np.random.default_rng(1))
        self.assertNotEqual(got, rows)
        self.assertEqual(sorted(s["choice"] for s in got), list(range(60)))
        self.assertTrue(all(s["choice"] % 3 == s["cell"] for s in got))



class MadeUp(unittest.TestCase):
    def test_made_up_health_stands_still_as_often_as_the_real_one(self):
        rng = np.random.default_rng(5)
        rows = [{"player": p, "leave": (p,), "round": "4-2", "level": 8, "gold": int(rng.integers(10, 60)), "missing": 4, "health": 60, "streak": int(rng.integers(-3, 4)),
                 "two": int(rng.integers(0, 5)), "pairs": int(rng.integers(0, 4)), "parts": int(rng.integers(0, 4)), "reroll": 0} for p in people(1200)]
        for s in rows:
            s["next"] = {"out": False, "level": 8, "gold": s["gold"] + int(rng.integers(-9, 10)), "health": 60 - int(rng.integers(1, 20) * (rng.random() > .4))}
        new, said = trial.plant_next(rows, .3, np.random.default_rng(6))
        self.assertAlmostEqual(np.mean([s["next"]["health"] == 60 for s in new]), .4, delta=.07)
        for k in ("gold", "health"):
            self.assertTrue(marking.spread(said[k], np.array([s["next"][k] for s in new]))["ok"], k)

if __name__ == "__main__":
    unittest.main()
