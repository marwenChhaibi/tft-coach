"""The comp check on made-up games where the truth is known."""
import random
import unittest

from tftlab import comp

UNITS = [f"DA_U{chr(97 + i)}19" for i in range(16)]


def game(i, rng, effect, players=40, rival=0.0):
    """Eight copies of units drawn at random; `effect` {short name: places} is what holding two really does."""
    names = rng.sample(UNITS, 6)
    hp = rng.randint(50, 100)
    seen = rng.random() < 0.5
    place = 4.5 - (hp - 75) / 15 + rng.gauss(0, 2)
    for n in names[:4]:
        place += effect.get(comp.short(n), 0)
    if comp.short(names[0]) == "ua" and seen:
        place += rival
    me = [[n, 1, []] for n in names[:4]] + [[n, 1, []] for n in names[:4]] + [[n, 1, []] for n in names[4:]]
    rounds = [
        {"r": "2-1", "hp1": 100, "gold": 10, "lvl": 4, "xp": 0, "me": me, "bench": [], "op": [[UNITS[0], 1, []]] if seen else []},
        {"r": "3-1", "hp1": hp, "gold": rng.randint(10, 60), "lvl": 5, "xp": 2, "me": me, "bench": [], "op": []},
        {"r": "3-2", "hp1": hp, "gold": 0, "lvl": 6, "xp": 0, "me": me, "bench": [], "op": []}]
    return {"id": str(i), "ended": 1000.0 + i, "player": f"p{rng.randrange(players)}", "rounds": rounds,
            "place": min(8, max(1, round(place))), "stamp": {"period": "19.2b", "uncertain": False}}


def games(n, effect, seed=1, **more):
    rng = random.Random(seed)
    return [game(i, rng, effect, **more) for i in range(n)]


MIXED = {comp.short(u): e for u, e in zip(UNITS, [-1, 1, -.7, .7, -.5, .5, -.3, .3, 0, 0, .8, -.8, .4, -.4, .6, -.6])}


class Reading(unittest.TestCase):
    def test_names_and_copies(self):
        self.assertEqual([comp.short(u) for u in ("DA_Jax19", "TFT19_Elise", "DA_19_Ahri", "DA_Seraphine19_Indie")],
                         ["jax", "elise", "ahri", "seraphineindie"])
        self.assertEqual(comp.held({"me": [["DA_Jax19", 2, []]], "bench": [["DA_Jax19", 1, []]]}), {"jax": 4})

    def test_state_is_from_the_round_before(self):
        g = games(1, {})
        s = comp.spots(g, "3-2", "19.2b")[0]
        self.assertEqual(s["state"][1:], [g[0]["rounds"][1]["gold"], 5, 2])

    def test_other_patch_and_unsure_games_are_left_out(self):
        g = games(3, {})
        g[0]["stamp"]["period"], g[1]["stamp"]["uncertain"] = "19.1", True
        self.assertEqual([s["id"] for s in comp.spots(g, "3-2", "19.2b")], ["2"])

    def test_a_rival_shown_only_in_the_same_round_does_not_count(self):
        g = games(1, {})
        g[0]["rounds"][0]["op"], g[0]["rounds"][2]["op"] = [], [["DA_Ua19", 1, []]]
        self.assertEqual(comp.spots(g, "3-2", "19.2b")[0]["rivals"], set())

    def test_between(self):
        self.assertEqual(comp.between("50-"), (50, float("inf")))
        self.assertEqual(comp.between("20-50"), (20, 50))


class Names(unittest.TestCase):
    def test_a_form_is_found_by_the_short_name_and_a_wrong_name_is_refused(self):
        rows = comp.spots(games(40, {}), "3-2", "19.2b")
        for s in rows:
            s["held"] = {("vi" if u == "ub" else "viktor" if u == "uc" else "seraphineindie" if u == "ua" else u): n
                         for u, n in s["held"].items()}
        self.assertEqual(comp.named(rows, "Seraphine"), {"seraphineindie"})
        self.assertEqual(comp.named(rows, "Vi"), {"vi"})
        self.assertTrue(any("seraphine" in s["held"] for s in comp.rename(rows, ["Seraphine"])))
        with self.assertRaises(SystemExit):
            comp.named(rows, "Jaxx")


class Answers(unittest.TestCase):
    def test_finds_a_good_and_a_bad_unit(self):
        g = games(2500, MIXED)
        self.assertEqual(comp.ask(g, ["ua"], "3-2", "19.2b", copies=2)["answer"], "works better than average")
        self.assertEqual(comp.ask(g, ["ub"], "3-2", "19.2b", copies=2)["answer"], "works worse than average")

    def test_health_is_not_credited_to_the_unit(self):
        rng = random.Random(3)
        g = [x for x in games(6000, {}, seed=3) if "ua" not in comp.held(x["rounds"][2])
             or x["rounds"][1]["hp1"] > 75 or rng.random() < .2]
        rows = comp.spots(g, "3-2", "19.2b")
        mark = [comp.holds(s, ("ua",), 2) for s in rows]
        plain = sum(s["place"] for s, m in zip(rows, mark) if m) / sum(mark) \
            - sum(s["place"] for s, m in zip(rows, mark) if not m) / (len(mark) - sum(mark))
        self.assertLess(plain, -.4)
        self.assertLess(abs(comp.gap(rows, mark)[0]), .2)

    def test_no_effects_gives_no_strong_claims(self):
        wrong = 0
        for seed in range(12):
            g = games(600, {}, seed=seed)
            wrong += sum(comp.ask(g, [u], "3-2", "19.2b", copies=2)["answer"].startswith("works") for u in ("ua", "ub", "uc"))
        self.assertLessEqual(wrong, 3)

    def test_no_works_at_a_round_that_foretells_nothing(self):
        g, was = games(2500, MIXED), comp.skill
        try:
            comp.skill = lambda *a, **k: -.1
            self.assertIn("only a lead", comp.ask(g, ["ua"], "3-2", "19.2b", copies=2)["answer"])
        finally:
            comp.skill = was

    def test_skill_is_high_with_real_effects_and_about_none_without(self):
        self.assertGreater(comp.skill(games(2500, MIXED), "3-2", "19.2b"), .5)
        self.assertLess(comp.skill(games(2500, {}), "3-2", "19.2b"), .1)

    def test_too_few_games_says_so(self):
        a = comp.ask(games(40, MIXED), ["ua"], "3-2", "19.2b", copies=2)
        self.assertEqual(a["answer"], "can't say yet")
        self.assertNotIn("gap", a)
        comp.say(a)

    def test_conditions_pick_the_situation(self):
        g = games(5000, MIXED, rival=3.0)
        none = comp.ask(g, ["ua"], "3-2", "19.2b", copies=2, rival="none")
        seen = comp.ask(g, ["ua"], "3-2", "19.2b", copies=2, rival="seen")
        self.assertGreater(seen["raw"] - none["raw"], .3)
        rich = comp.ask(g, ["ua"], "3-2", "19.2b", copies=2, gold=(50, 99))
        self.assertLess(rich["games"], none["games"])


class Simulator(unittest.TestCase):
    def setUp(self):
        self.gaps = comp.every_unit(comp.spots(games(1200, MIXED), "3-2", "19.2b"))

    def test_a_good_simulator_earns_weight_and_a_useless_one_does_not(self):
        rng = random.Random(5)
        self.assertGreater(comp.average(comp.normal(self.gaps, MIXED), 1), .5)
        weights = []
        for _ in range(20):
            values = list(MIXED.values())
            rng.shuffle(values)
            weights.append(comp.average(comp.normal(self.gaps, dict(zip(MIXED, values))), 1))
        self.assertLess(sorted(weights)[10], .35)

    def test_a_forecast_never_comes_without_what_may_be_said_from_that_round(self):
        few = games(40, MIXED)
        for at, line in (("3-2", "NO RANKING OF COMPS from 3-2"), ("4-2", "TRIAL ONLY from 4-2")):
            for more in ({"sim": MIXED}, {"sim_gap": -1.0}):
                self.assertIn(line, comp.say(comp.ask(few, ["ua"], at, "19.2b", **more)))
        full = games(1200, MIXED)
        self.assertIn("NO RANKING OF COMPS", comp.say(comp.ask(full, ["ua"], "3-2", "19.2b", copies=2, sim=MIXED)))
        self.assertNotIn("simulator: ", comp.say(comp.ask(full, ["ua"], "3-2", "19.2b", copies=2)))

    def test_pull(self):
        mean, error = comp.middle(comp.pull(-1, .5, [(1, 0, .5)]))
        self.assertAlmostEqual(mean, -.5)
        self.assertLess(error, .5)
        self.assertAlmostEqual(comp.middle(comp.pull(-1, .5, [(1, 1, .5)], forecast=1))[0], 0)

    def test_an_unsure_spread_widens_the_range(self):
        one = comp.limits(comp.pull(-.5, .3, [(1, 0, .3)]))
        two = comp.limits(comp.pull(-.5, .3, [(.5, 0, .05), (.5, 0, .55)]))
        self.assertGreater(two[1] - two[0], one[1] - one[0])

    def test_no_difference_needs_games_not_only_the_starting_point(self):
        answer = comp.pull(0, 1.0, [(1, 0, .05)])
        self.assertEqual(comp.verdict(answer, 1.0)[0], "can't say yet")
        self.assertEqual(comp.verdict(answer, .1)[0], "no real difference")


class Grading(unittest.TestCase):
    def test_ranges_hold_on_later_games(self):
        inside = [comp.grade(games(1500, MIXED, seed=s), "3-2", "19.2b") for s in range(8)]
        part = sum(r["in_80_range"] for r in inside) / 8
        self.assertTrue(.75 <= part <= .97, part)
        self.assertTrue(all(r["miss"] < r["miss_if_all_equal"] for r in inside))


if __name__ == "__main__":
    unittest.main()
