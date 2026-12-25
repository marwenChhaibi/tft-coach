"""The rule tester against made-up games whose answer is known. The limits here come from the task, not from the results.

Longer runs of the same measurements: python -m tftlab.madeup effect|nothing|trap|bins|cause|smallest|blind|players|regulars
"""
import copy
import json
import random
import time
import unittest
from unittest import mock
from dataclasses import replace

import numpy as np

from tftlab import madeup, rules
from tftlab.madeup import CAUSE, RULE, TRAP, UNMATCHED, Settings, clear, caught, covers, ok, repeat, share


class PassMarks(unittest.TestCase):
    def say(self, text):
        print(f"\n    {text}", flush=True)

    def test_1_the_generator_plants_the_gap_it_claims(self):
        for gap in (-1.0, 1.0):
            swapped = madeup.true_gap(Settings(gap=gap), seed=2, games=50_000)
            # A second way that does not use the swap: choice is random here, so the plain mean gap is the effect.
            plain = rules.check(RULE, madeup.make(Settings(games=10_000, gap=gap), 3))["gap"]
            self.say(f"planted {gap:+.1f}: by swapping {swapped:+.3f}, by plain means {plain:+.3f}")
            self.assertAlmostEqual(swapped, gap, delta=0.03)
            self.assertAlmostEqual(plain, gap, delta=0.1)
        self.assertEqual(madeup.true_gap(Settings(), seed=2, games=2000), 0)

    def test_1_a_planted_place_is_found_and_the_range_covers_it(self):
        for games, runs in ((100, 200), (1000, 100)):
            for gap in (-1.0, 1.0):
                got = repeat(Settings(games=games, gap=gap), runs, 10_000)
                found, covered = share(got, ok), share(got, covers(gap))
                self.say(f"effect {gap:+.1f}, {games} games, {runs} runs: ok {found:.1%}, range covers it {covered:.1%}")
                self.assertGreaterEqual(covered, 0.90)
                self.assertGreaterEqual(found, 0.80)
                self.assertEqual({r["better"] for r in got if ok(r)}, {"A" if gap < 0 else "B"})

    def test_2_no_effect_is_rarely_ok(self):
        for games in (100, 1000):
            got = share(repeat(Settings(games=games), 200, 20_000), ok)
            self.say(f"no effect, {games} games, 200 runs: ok {got:.1%}")
            self.assertLessEqual(got, 0.05)

    def test_2_the_same_players_again_and_again(self):
        for pool, games, runs in ((20, 1000, 200), (200, 100, 200), (200, 1000, 200)):
            with self.subTest(pool=pool, games=games):
                got = repeat(Settings(games=games, pool=pool), runs, 3_000_000 + pool)     # seeds nobody chose a width on
                fooled = lambda r: clear(r) and rules.clear(r["by_player"])
                self.say(f"no effect, the same {pool} players, {games} games, {runs} runs: looks real over games "
                         f"{share(got, clear):.1%}, over players too {share(got, fooled):.1%}, ok {share(got, ok):.1%}")
                self.assertLessEqual(share(got, ok), 0.05)
                if pool == 20:          # too few people to ever be ok, so 0% there says nothing: the ranges must hold alone
                    self.assertLessEqual(share(got, fooled), 0.05)

    def test_2_a_choice_made_by_a_few_regulars(self):
        got = repeat(Settings(games=1000, always_a=6, follow=0.001, pool_skill=0.8), 200, 4_000_000)
        self.say(f"no effect, 6 people make choice A: looks real over games {share(got, clear):.1%}, ok {share(got, ok):.1%}")
        self.assertGreater(share(got, clear), 0.30)                 # a real trap
        self.assertEqual(share(got, ok), 0)
        self.assertGreater(min(r["by_player"]["players"] for r in got), rules.MIN_PLAYERS)

    def test_3_the_health_trap(self):
        for games in (100, 1000):
            s = replace(TRAP, games=games)
            without, matched = repeat(s, 100, 30_000, UNMATCHED), repeat(s, 200, 30_000)
            self.say(f"trap, {games} games: looks real without matching {share(without, clear):.1%}, "
                     f"with matching {share(matched, clear):.1%}, ok with matching {share(matched, ok):.1%}")
            self.assertLessEqual(share(matched, ok), 0.05)
        self.assertGreaterEqual(share(without, clear), 0.95)        # at 1,000 games the trap is a real trap

    def test_4_too_few_games(self):
        for games in (5, 29):
            r = rules.check(RULE, madeup.make(Settings(games=games, gap=-3.0), 1))
            self.assertEqual(r["state"], "learning")
            self.assertIn("cannot say", r["reason"])
        lonely = [r for r in madeup.make(Settings(games=300), 1) if r["habit"] == "yes" or r["game"] < "g11"]
        r = rules.check(RULE, lonely)                               # A in 300 games, but B in a few
        self.assertGreater(r["seen_a"], 200)
        self.assertLess(r["games"], 30)
        self.assertIn("cannot say", r["reason"])

    def test_5_an_earlier_cause_is_caught(self):
        for games in (100, 1000):
            got = repeat(replace(CAUSE, games=games), 100, 40_000)
            self.say(f"earlier cause, {games} games, 100 runs: gap looks real {share(got, clear):.1%}, "
                     f"caught {share(got, caught):.1%}, ok {share(got, ok):.1%}")
        self.assertGreaterEqual(share(got, clear), 0.95)            # without the check it would pass
        self.assertGreaterEqual(share(got, caught), 0.80)


def lobby(k, a=3, b=5, before_a=50, before_b=50, ended=None):
    """One game with one A and one B in the same spot."""
    row = {"game": f"g{k}", "ended": k if ended is None else ended, "round": "4-1", "health": 50}
    return [dict(row, player=f"a{k}", place=a, habit="yes", health_before=before_a),
            dict(row, player=f"b{k}", place=b, habit="no", health_before=before_b)]


def lobbies(n, **kw):
    return [r for k in range(n) for r in lobby(k, **kw)]


class Decisions(unittest.TestCase):
    def test_the_sign(self):
        r = rules.check(RULE, lobbies(30))
        self.assertEqual((r["state"], r["gap"], r["better"], r["games"]), ("ok", -2, "A", 30))
        self.assertTrue(r["reason"].startswith("A finishes better than B by 2.00"), r["reason"])
        r = rules.check(RULE, lobbies(30, a=5, b=3))
        self.assertTrue(r["reason"].startswith("B finishes better than A by 2.00"), r["reason"])
        self.assertEqual((r["state"], r["gap"], r["better"]), ("ok", 2, "B"))

    def test_thirty_is_the_border(self):
        self.assertEqual(rules.check(RULE, lobbies(29))["state"], "learning")

    def test_the_weights_by_hand(self):
        rows = lobbies(30)
        rows += [dict(rows[0], player="p3", place=7), dict(rows[0], player="p4", place=8, health=10)]
        r = rules.check(RULE, rows)     # g0: A 3 and 7, B 5, weight 2/3, gap 0; the player at 10 health has no match
        self.assertAlmostEqual(r["gap"], 29 * 0.5 * -2 / (29 * 0.5 + 2 / 3))
        self.assertEqual((r["rows_a"], r["rows_b"], r["by_player"]["players"]), (31, 30, 61))

    def test_different_spots_and_different_games_are_not_compared(self):
        rows = lobbies(40)
        for r in rows:
            r["health"] = 50 if r["habit"] == "yes" else 90
        self.assertEqual(rules.check(RULE, rows)["games"], 0)
        rows = lobbies(80)
        self.assertEqual(rules.check(RULE, [r for i, r in enumerate(rows) if i % 4 in (0, 3)])["games"], 0)

    def test_earlier_health(self):
        r = rules.check(RULE, lobbies(40, before_a=70))
        self.assertEqual(r["state"], "off")
        self.assertIn("20.0 more health", r["reason"])
        r = rules.check(RULE, lobbies(40, before_a=None))
        self.assertEqual(r["state"], "learning")
        self.assertIn("earlier-health", r["reason"])

    def test_the_later_half(self):
        early = [r for k in range(100) for r in lobby(k, 1, 8)]
        flip = early + [r for k in range(100, 200) for r in lobby(k, 5, 4)]
        self.assertEqual(rules.check(RULE, flip)["state"], "off")
        weak = early + [r for k in range(100, 200) for r in (lobby(k, 4, 5) if k % 2 or k == 100 else lobby(k, 5, 4))]
        r = rules.check(RULE, weak)
        self.assertEqual((r["state"], r["later"]["gap"] < 0), ("learning", True))
        self.assertIn("later half", r["reason"])

    def test_a_gap_made_by_a_few_players_is_not_ok(self):
        rows = lobbies(200)
        for r in rows:                      # 200 clear games, but always the same two people
            r["player"] = r["player"][0]
        r = rules.check(RULE, rows)
        self.assertEqual((r["state"], r["by_player"]["players"]), ("learning", 2))
        self.assertIn("different players", r["reason"])
        for people, state in ((rules.MIN_PLAYERS - 1, "learning"), (rules.MIN_PLAYERS, "ok")):
            for i, r in enumerate(rows):
                r["player"] = f"p{(i + i // people) % people}" if people % 2 == 0 else f"p{i % people}"
            self.assertEqual(rules.check(RULE, rows)["state"], state)

    def test_the_player_range_is_the_wider_one(self):
        r = rules.check(RULE, madeup.make(Settings(games=1000), 4))       # new players: only 98% against 95% differs
        width = lambda m: m["high"] - m["low"]
        self.assertGreater(width(r["by_player"]) / width(r), 1.1)
        # The earlier-health check stops a rule when it finds something, so a wider range there would stop less.
        self.assertLess(width(r["before"]["by_player"]) / width(r["before"]), 1.1)

    def test_one_lucky_player_in_many_games(self):
        even = [r for k in range(100) for r in (lobby(k) if k % 2 else lobby(k, 5, 3))]
        star = [r for k in range(100, 200) for r in lobby(k, 1, 4 + k % 2)]
        for r in star[::2]:
            r["player"] = "star"            # makes choice A in 100 games and wins them all
        for r in star[1::2]:
            r["place"] = 4 + (r["ended"] % 2)
        r = rules.check(RULE, [dict(r, ended=int(r["game"][1:]) * 37 % 200) for r in even + star])
        self.assertTrue(rules.clear(r))
        self.assertFalse(rules.clear(r["by_player"]))
        self.assertEqual(r["state"], "learning")
        self.assertIn("few players", r["reason"])

    def test_no_gap_is_learning(self):
        rows = [r for k in range(60) for r in (lobby(k) if k % 2 else lobby(k, 5, 3))]
        r = rules.check(RULE, rows)
        self.assertEqual((r["state"], r["better"]), ("learning", None))

    def test_the_order_of_the_rows_does_not_matter_and_nothing_is_changed(self):
        rows = madeup.make(Settings(games=100, gap=-1.0), 5)
        first, kept = rules.check(RULE, rows), copy.deepcopy(rows)
        mixed = list(rows)
        random.Random(1).shuffle(mixed)
        self.assertEqual(rules.check(RULE, mixed), first)
        self.assertEqual(rows, kept)
        json.dumps(first)
        self.assertEqual(rules.check(json.loads(json.dumps(RULE)), rows), first)

    def test_speed(self):
        rows = madeup.make(Settings(games=1000), 1)
        began = time.perf_counter()
        rules.check(RULE, rows)
        self.assertLess(time.perf_counter() - began, 1)

    def test_no_rows(self):
        self.assertEqual(rules.check(RULE, [])["state"], "learning")

    def test_a_row_with_a_hole_is_left_out(self):
        rows = lobbies(31)
        rows[0]["health"], rows[2]["place"] = None, float("nan")
        r = rules.check(RULE, rows)
        self.assertEqual((r["left_out"], r["games"]), (2, 29))

    def test_conditions_and_exact_spots(self):
        rows = lobbies(30)
        for r in rows:
            r.update(level=7 if r["habit"] == "yes" else 6, streak="win")
        rule = {"name": "n", "when": [["round", "in", ["4-1", "4-2"]], ["health", ">=", 50]], "a": [["level", ">=", 7]],
                "b": [["level", "<", 7]], "spot": {"streak": "same", "health": [50]}}
        self.assertEqual(rules.check(rule, rows)["games"], 30)
        rows[0]["streak"] = "loss"
        self.assertEqual(rules.check(rule, rows)["games"], 29)


def measured(gap=-1.0, low=-1.5, high=-0.5, agree=1.0, games=100, who=(), **kw):
    side = {"players": 200, "alike_a": 100.0, "alike_b": 100.0, "low": low, "high": high, "agree": agree}
    return {"gap": gap, "low": low, "high": high, "agree": agree, "games": games, "by_player": {**side, **dict(who)}, **kw}


class EachGuard(unittest.TestCase):
    """One guard at a time, on numbers written by hand: everything else is fine, so only that guard can speak."""
    LIKE = dict(gap=0.1, low=-1, high=1, agree=0.5)

    def judge(self, main=(), later=(), before=()):
        return rules._judge(measured(**dict(main)), measured(**dict(later)), measured(**{**self.LIKE, **dict(before)}), 100, 90)

    def says(self, state, words, **kw):
        got = self.judge(**kw)
        self.assertEqual(got[0], state, got)
        self.assertIn(words, got[1])

    def test_nothing_wrong(self):
        self.says("ok", "A finishes better than B by 1.00")
        self.says("ok", "B finishes better than A", main=dict(gap=1, low=0.5, high=1.5), later=dict(gap=1))

    def test_games(self):
        self.says("learning", "only 29 games", main=dict(games=29), before=dict(games=29))
        self.says("learning", "A was seen in 100 games, B in 90", main=dict(games=29), before=dict(games=29))
        self.says("ok", "A", main=dict(games=30), before=dict(games=30))

    def test_earlier_health_needs_enough_games(self):
        self.says("learning", "has only 29 games", main=dict(games=30), before=dict(games=29))
        self.says("learning", "in only 89 of the 100", before=dict(games=89))
        self.says("ok", "A", before=dict(games=90))

    def test_either_range_of_the_earlier_health_stops_it(self):
        self.says("off", "3.0 more health", before=dict(gap=3, low=1, high=5, who=dict(low=-1, high=6)))
        self.says("off", "3.0 less health", before=dict(gap=-3, low=-7, high=1, who=dict(low=-5, high=-1)))

    def test_the_range_and_the_agreement(self):
        self.says("learning", "too close", main=dict(high=0.1, who=dict(high=-0.5)))
        self.says("learning", "too close", main=dict(agree=0.82, who=dict(agree=1)))
        self.says("ok", "A", main=dict(agree=0.83, who=dict(agree=0.83)), later=dict(agree=0.83))

    def test_players(self):
        self.says("learning", "only 29 different", main=dict(who=dict(players=29)))
        self.says("ok", "A", main=dict(who=dict(players=30)))
        self.says("learning", "choice A rests on a few", main=dict(who=dict(alike_a=19.9)))
        self.says("learning", "choice B rests on a few", main=dict(who=dict(alike_b=19.9)))
        self.says("ok", "A", main=dict(who=dict(alike_a=20.0, alike_b=20.0)))
        self.says("learning", "may be a few", main=dict(who=dict(high=0.1)))
        self.says("learning", "may be a few", main=dict(who=dict(agree=0.82)))

    def test_the_later_half(self):
        self.says("off", "did not hold", later=dict(gap=0.1))
        self.says("off", "did not hold", later=dict(gap=0.0, agree=0.0))
        self.says("learning", "later half", later=dict(agree=0.82))


class Details(unittest.TestCase):
    def test_the_warning_is_printed_under_every_verdict(self):
        for state, rows in (("ok", lobbies(40)), ("off", lobbies(40, before_a=70)), ("learning", lobbies(5)), ("learning", [])):
            lines = rules.say(rules.check(RULE, rows))
            self.assertTrue(lines[0].startswith(f"made-up habit: {state}. "), lines[0])
            self.assertIn("better players may simply choose A more often", lines[1])
            self.assertIn('"ok" means "players who do this finish better", not "doing this makes you finish better"', lines[1])

    def test_rounding_is_not_a_difference(self):
        for health in (lambda k: 100 - k % 3, lambda k: 60 if k % 3 else 77, lambda k: 70.1, lambda k: (100, 98, 93)[k % 3]):
            rows = []
            for k in range(60):
                rows += lobby(k, before_a=health(k), before_b=health(k))
                rows.append(dict(rows[-1], player=f"c{k}", place=6))
            r = rules.check(RULE, rows)
            self.assertEqual((r["state"], r["before"]["gap"], r["before"]["agree"]), ("ok", 0, 0))

    def test_earlier_health_known_in_too_few_games(self):
        rows = lobbies(100)
        for r in rows[:2 * 11]:
            r["health_before"] = None
        self.assertIn("in only 89 of the 100", rules.check(RULE, rows)["reason"])
        rows[20]["health_before"] = rows[21]["health_before"] = 50
        self.assertEqual(rules.check(RULE, rows)["state"], "ok")

    def test_how_many_equal_players_a_side_is_worth(self):
        rows = lobbies(40)
        for i, r in enumerate(rows):
            if r["habit"] == "yes":
                r["player"] = "one" if i < 60 else r["player"]        # one person in 30 games, ten others once
        got = rules.check(RULE, rows)
        self.assertEqual((got["by_player"]["alike_a"], got["by_player"]["alike_b"]), (round(1600 / 910, 1), 40))
        self.assertIn("choice A rests on a few players", got["reason"])

    def test_an_edge_belongs_to_the_bin_above(self):
        for low, high, games in ((20, 39, 30), (19, 20, 0), (40, 59, 30), (39, 40, 0), (20, 21, 30)):
            rows = lobbies(30)
            for r in rows:
                r["health"] = low if r["habit"] == "yes" else high
            self.assertEqual(rules.check(RULE, rows)["games"], games, (low, high))

    def test_two_spot_fields_stay_apart(self):
        rows = lobbies(30)
        for r in rows:                      # bins 0 and 1 against 1 and 0: the same sum, another spot
            r["health"], r["gold"] = (10, 30) if r["habit"] == "yes" else (30, 10)
        self.assertEqual(rules.check(dict(RULE, spot={"health": [20], "gold": [20]}), rows)["games"], 0)

    def test_when_holds_for_both_sides(self):
        rows = lobbies(30)
        for r in rows[1::2]:
            r["round"] = "4-2"
        got = rules.check(RULE, rows)
        self.assertEqual((got["games"], got["seen_a"], got["seen_b"]), (0, 30, 0))

    def test_every_operator(self):
        rows = lobbies(3)
        for r, level in zip(rows, (5, 6, 7, 5, 6, 7)):
            r["level"] = level
        for op, value, held in (("==", 6, 2), ("!=", 6, 4), ("<", 6, 2), ("<=", 6, 4), (">", 6, 2), (">=", 6, 4), ("in", [5, 7], 4)):
            cols = {"level": rules._column(rows, "level")}
            self.assertEqual(rules._holds(cols, [["level", op, value]], 6).sum(), held, op)

    def test_games_that_ended_together_go_by_name(self):
        rows = lobbies(40, ended=5)
        names = lambda rs: dict(zip([r["game"] for r in rs], rules._read(rs).tolist()))
        self.assertEqual(names(rows), names(rows[::-1]))

    def test_the_cut_at_each_end(self):
        self.assertAlmostEqual(rules.tail(30), 0.0188, delta=0.0002)
        self.assertAlmostEqual(rules.tail(10 ** 6), 0.025, delta=0.0001)
        self.assertAlmostEqual(rules.tail(10 ** 6, 0.98), 0.01, delta=0.0001)
        self.assertEqual((rules.RANGE, rules.PLAYER_RANGE, rules.RESAMPLES), (0.95, 0.98, 2000))

    def test_a_draw_at_exactly_zero_agrees_with_nobody(self):
        got = rules._measure(np.array([-1.0, 0, 0]), np.ones(3), 1)      # (2/3)^3 of the draws miss the only game that counts
        self.assertAlmostEqual(got["agree"], 1 - 8 / 27, delta=0.04)

    def test_every_seed_draws_anew(self):
        total, weight = np.arange(50.0), np.ones(50)
        self.assertFalse(np.array_equal(rules._resample(total, weight, 1), rules._resample(total, weight, 2)))

    def test_the_range_over_players_is_stretched_as_written(self):
        rng = np.random.default_rng(5)
        games, spot = np.repeat(np.arange(200), 2), np.zeros(400, int)
        is_a, who = np.tile([True, False], 200), np.arange(400)
        same = np.repeat(rng.normal(0, 3, 200), 2) * np.tile([1, -1], 200)      # both rows push the gap the same way

        def width(value, rank):
            out = rules._compare(value, games, spot, is_a, who, 1, rank)[0]["by_player"]
            return out["high"] - out["low"]
        # Everybody has one row, so the spread over players adds nothing to the spread over rows, whatever the rank.
        self.assertAlmostEqual(width(same, 1), width(same, 3), places=9)
        who = rng.integers(0, 20, 400)
        who[1::2] = (who[::2] + 1 + rng.integers(0, 19, 200)) % 20
        value = same + rng.normal(0, 3, 20)[who] * np.tile([1, -1], 200)
        one, two, three = (width(value, rank) ** 2 for rank in (1, 2, 3))
        self.assertGreater(two, one * 1.05)
        self.assertAlmostEqual((three - one) / (two - one), 8 / 3, places=6)     # it grows with the square of the rank
        # Two rows that cancel out: the games say "no spread at all". The range must not shrink below the players' own.
        who, cancel = np.arange(400), np.repeat(rng.normal(0, 3, 200), 2)
        ids = rules._compare(cancel, games, spot, is_a, who, 1)[0]["by_player"]
        x = np.tile([0.5, -0.5], 200)
        plain = rules._measure(x * (cancel - cancel.mean()), x * x, 11)
        self.assertAlmostEqual(ids["high"] - ids["low"], plain["high"] - plain["low"], places=9)

    def test_only_places_are_a_ranking(self):
        seen, real = [], rules._compare
        with mock.patch.object(rules, "_compare", side_effect=lambda *a, **k: seen.append((a, k)) or real(*a, **k)):
            rules.check(RULE, lobbies(40))
        ranks = [k.get("rank", a[6] if len(a) > 6 else 1.0) for a, k in seen]
        self.assertEqual(ranks, [8 / 7, 1.0])          # the places, then the earlier health

    def test_player_ids_of_two_kinds(self):
        rows = lobbies(40)
        for i, r in enumerate(rows):
            r["player"] = i // 2 if i % 2 else str(i // 2)
        self.assertEqual(rules.check(RULE, rows), rules.check(RULE, rows[::-1]))


class Refused(unittest.TestCase):
    def refuse(self, rule, rows, word):
        with self.assertRaisesRegex(ValueError, word):
            rules.check(rule, rows)

    def test_bad_rows(self):
        good = lobbies(3)
        for change, word in (({"place": 9}, "place 9"), ({"place": 2.5}, "place 2.5"), ({"place": 5}, "on place 5"),
                             ({"player": "b0"}, "twice"), ({"player": None}, "without a player"),
                             ({"health_before": float("inf")}, "health_before inf"), ({"health_before": 0}, "health_before 0"),
                             ({"health_before": "50"}, "health_before '50'"),
                             ({"ended": 77}, "two end times"), ({"ended": None}, "no end")):
            self.refuse(RULE, [dict(good[0], **change), *good[1:]], word)

    def test_bad_rules(self):
        rows = lobbies(3)
        for change, word in (({"a": []}, "condition"), ({"a": [["place", "<=", 4]]}, "final place"),
                             ({"spot": {"health_before": [50]}}, "blind"),
                             ({"when": [["health_before", "==", 50]]}, "blind"),
                             ({"a": [["health_before", ">", 50]]}, "blind"), ({"when": None}, "list of conditions"),
                             ({"when": [5]}, "condition is"), ({"when": [["health", "in", ["50"]]]}, "is a number"), ({"spot": {"health": [50, 20]}}, "rising"),
                             ({"spot": {"round": [3]}}, "not a number"), ({"when": [["roud", "==", "4-1"]]}, "roud"),
                             ({"when": [["round", ">", 4]]}, "not a number"), ({"a": [["habit", "~", 1]]}, "condition is"),
                             ({"when": [["health", "==", "50"]]}, "is a number"),
                             ({"b": [["round", "==", "4-1"]]}, "both"), ({"extra": 1}, "exactly")):
            self.refuse(dict(RULE, **change), rows, word)


if __name__ == "__main__":
    unittest.main()
