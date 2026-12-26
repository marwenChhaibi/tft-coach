"""The parts joined into one plan, on made-up games."""
import collections
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import choice, holders, join, lock, offers, rolls, season, shop

from .test_choices import LABELS, game
from .test_offers import A, B, C, D, E, TRAITS, UNITS, raw, shop_

ALL = sorted(UNITS)


def world(n=60, players=12, seed=11):
    """Healthy players level, the others roll; one shop per roll and one more."""
    rng, games, raws = random.Random(seed), [], {}
    for i in range(n):
        g, xp, last, items = game(i, f"p{rng.randrange(players)}"), 0, None, rng.sample(holders.ITEMS, 25)
        for r in g["rounds"]:
            r.update(hp1=rng.randint(20, 100), gold=rng.randint(20, 60), lvl=7)
            healthy = last is not None and last > 60
            r["rolls"] = rng.randint(1, 4) if last is not None and not healthy else 0
            xp = xp + 2 + 4 * (healthy and xp < 40)
            r["xp"], last = xp, r["hp1"]
            r["me"] = [[u, rng.randint(1, 2), []] for u in rng.sample(ALL, 6)]
            r["me"][0][2].append("DA_" + items.pop())
            r["me"] += [["DA_Mystery19", 1, []]] * (i % 30 == 29)
            r["bench"] = [[u, 1] for u in rng.sample(ALL, 3)]
        games.append(g)
        raws[g["id"]] = raw({r["r"]: [shop_(rng.sample(ALL, 5), [k for k in range(5) if rng.random() < .3]) for _ in range(r["rolls"] + 1)] for r in g["rounds"]})
    return games, raws


def read(games, raws):
    return join.load(None, games, raws.get, UNITS)


def one(**more):
    g = game(**more)
    return join.spot(g, offers.shops(raw({"3-2": [shop_([A, B, C, D, E], [1]), shop_([E, E, E, E, E])]})), "3-2", UNITS)


class Fixed:
    """A part that always says the same."""

    def __init__(self, value):
        self.value = value

    def predict(self, rows):
        n = len(rows["x" if "x" in rows else "unit"]) if isinstance(rows, dict) else len(rows)
        return np.tile(np.array(self.value, float), (n, 1)) if np.ndim(self.value) else np.full(n, float(self.value))


def side(does="save", n=1, buy=0.):
    return {"choice": {r: Fixed([float(c == does) for c in choice.CHOICES]) for r in join.ROUNDS}, "rolls": {r: Fixed(n) for r in join.ROUNDS}, "buy": Fixed(buy)}


def rule(part=1., loot=0, spare=99):
    r = join.Rules.__new__(join.Rules)
    r.whole, r.cell, r.loot, r.spare = part, {}, loot, spare
    return r


def world_of(brain, tables, **rules):
    return {"rules": {r: rule(**rules) for r in join.ROUNDS}, "pool": {c: [u for u in ALL if UNITS[u] == c] for c in range(1, 6)},
            "brain": brain, "tables": tables, "items": Fixed(0)}


DATA = {"price": UNITS, "traits": TRAITS}


def start(held, board, gold=50, level=7, missing=50, first=(A, B, C, D, E), bench=0, other=0, round_="4-2", n=0):
    x = {"level": level, "missing": missing, "gold": gold, "health": 80, "streak": 2, "two": 0, "pairs": 1, "reroll": 0}
    return {"id": "g", "player": "p", "round": round_, "n": n, "x": x, "first": list(first), "held": held, "board": list(board), "bench": bench,
            "carried": {}, "other": other, "real": [level, gold, 0], "real board": list(board), "sure": True}


def played(s, times=1, spare=99, part=1., **parts):
    all_ = world_of(side(**parts), None, spare=spare, part=part)
    runs = join.play([s], all_["brain"], all_, DATA, times)
    for run in runs:
        assert join.broken(run, set(ALL)) is None, join.broken(run, set(ALL))
    return runs


class Reading(unittest.TestCase):
    def test_the_spot_is_the_end_of_the_round_before_and_the_first_shop(self):
        s, learns = one(r3_1={"me": [[A, 2, ["i"]], [B, 1, []]], "bench": [[B, 1], ["DA_Anvil", 1]], "gold": 30}, r3_2={"gold": 12, "rolls": 1, "lvl": 7})
        self.assertEqual((s["first"], s["held"], s["board"], s["bench"], s["other"], s["carried"][A]), ([A, B, C, D, E], {A: 3, B: 2}, [A, B], 2, 1, 1))
        self.assertEqual((s["real"], s["sure"]), ([7, 12, 1], True))
        self.assertIsNotNone(learns)

    def test_a_unit_of_unknown_price_takes_a_place_and_a_free_one_does_not(self):
        with mock.patch.dict(UNITS, {"DA_Dummy": 0}):
            s, _ = one(r3_1={"me": [[A, 2, []], ["DA_Mystery19", 1, []], ["DA_Dummy", 1, []]], "bench": [["DA_Anvil", 1]]})
            self.assertEqual((s["other"], s["held"]), (2, {A: 3}))
            s = dict(s, n=0, held={A: 3, B: 1, C: 1}, x=dict(s["x"], level=3))
            run = join.Run(join.ready(s, {"price": UNITS, "traits": TRAITS}, set(ALL)), 0, 0, 0)
            self.assertEqual(join.lineup(run), {A, "DA_Mystery19", "DA_Dummy", C})

    def test_nothing_later_reaches_the_inputs(self):
        clean, _ = one()
        g = game()
        for r in g["rounds"][LABELS.index("3-2"):]:
            r.update(gold=1, rolls=9, me=[[E, 3, []]], bench=[], hp1=1)
        other, _ = join.spot(g, offers.shops(raw({"3-2": [shop_([A, B, C, D, E]), shop_([D] * 5), shop_([C] * 5)]})), "3-2", UNITS)
        keys = [k for k in clean if k not in ("real", "real board")]
        self.assertEqual({k: clean[k] for k in keys}, {k: other[k] for k in keys})

    def test_what_is_left_out_has_a_reason(self):
        opened = offers.shops(raw({"3-2": [shop_([A, B, C, D, E])]}))
        why = lambda g, o=opened: join.spot(g, o, "3-2", UNITS)
        self.assertEqual(why(game(), None), "no original recording")
        self.assertEqual(why(game(), {}), "no shop recorded, or the round twice")
        self.assertEqual(why(game(), {"3-2": None}), "no shop recorded, or the round twice")
        self.assertEqual(why(game(), offers.shops(raw({"3-2": [shop_([A, B])]}))), "first shop without five known units")
        self.assertEqual(why(game(r3_1={"gold": None})), "start not fully recorded")
        self.assertEqual(why(game(r3_2={"rolls": None})), "end not fully recorded")
        g = game()
        g["rounds"] = [r for r in g["rounds"] if r["r"] != "3-2"]
        self.assertEqual(why(g), "round not in the recording")

    def test_what_the_fixed_rules_learn(self):
        g = game(r3_1={"xp": 0, "gold": 30, "me": [[A, 1, []]], "bench": []}, r3_2={"xp": 10, "gold": 20, "rolls": 2, "me": [[A, 1, []], [C, 1, []]], "bench": []})
        s, learns = join.spot(g, offers.shops(raw({"3-2": [shop_([A, B, C, D, E])]})), "3-2", UNITS)
        need = join.packs(s["x"]["missing"])
        self.assertEqual(learns["part"], min(1, 2 / need))
        self.assertEqual(learns["loot"], 20 - s["x"]["gold"] + 4 + 8 + 3)
        self.assertEqual(learns["spare"], 2 - 7)


class Steps(unittest.TestCase):
    def test_places_taken(self):
        self.assertEqual([join.pieces(n) for n in (0, 1, 2, 3, 4, 8, 9)], [0, 1, 2, 1, 2, 4, 1])
        self.assertEqual([join.packs(n) for n in (0, 1, 4, 5)], [0, 1, 1, 2])

    def test_the_plan_follows_the_likeliest_choice(self):
        s = start({}, [], missing=20)
        wants = {d: join.order(s, side(d, n=2.5), rule(part=.5)) for d in choice.CHOICES}
        self.assertEqual(wants, {"level": (3, 0), "roll": (0, 3), "both": (3, 3), "save": (0, 0)})
        self.assertEqual(join.order(start({}, [], missing=0), side("level"), rule()), (0, 0))
        self.assertEqual(join.order(s, side("roll", n=.2), rule()), (0, 1))

    def test_the_rules_are_middle_numbers_per_level_when_there_are_enough(self):
        rows = [{"player": f"p{i % 23}", "level": 6 + (i % 2), "part": (.5, 1.)[i % 2], "loot": i % 5, "spare": 3} for i in range(80)]
        rows += [{"player": "p1", "level": 8, "part": .1, "loot": 2, "spare": 3}] + [{"player": "p1", "level": 9, "part": .1, "loot": 2, "spare": 3}] * 40
        rows += [{"player": "p1", "level": 6, "part": None, "loot": 2, "spare": 3}] * 9
        r = join.Rules({"ends": {"4-2": rows}}, "4-2")
        self.assertEqual((r.part(6), r.part(7), r.part(8), r.part(9), r.loot, r.spare), (.5, 1., .5, .5, 2, 3))
        self.assertEqual(join.Rules({"ends": {"4-2": []}}, "4-2").part(6), 1.)

    def test_gold_in_hand_cuts_the_plan(self):
        run, = played(start({}, [], gold=9, missing=20), does="both", n=5)
        self.assertEqual((run.level, run.purse, run.rolled), (7, 1, 0))
        run, = played(start({}, [], gold=9, missing=8), does="both", n=5)
        self.assertEqual((run.level, run.purse, run.rolled), (8, 1, 0))
        run, = played(start({}, [], gold=5), does="roll", n=5)
        self.assertEqual((run.purse, run.rolled), (1, 2))

    def test_buying_stops_with_the_gold_not_with_the_paper(self):
        run, = played(start({}, [], gold=11, missing=4), does="level", buy=1.)
        self.assertEqual([u for w, u in run.log if w == "buy"], [A, B, C])       # 7 left after experience: 1, 2 and 3; not 4, which the paper still shows
        self.assertEqual((run.purse, run.paper), (1, 5))

    def test_no_room_means_sell_a_spare_or_pass(self):
        full = {u: 1 for u in ALL[5:]} | {A: 4}                                  # board: the ones of cost 1 to 5 below
        s = start(full, [], level=1, first=(E,) * 5, other=3)
        run, = played(s, buy=1.)
        self.assertGreater(sum(w == "sell" for w, *_ in run.log), 0)
        s = start({u: 1 for u in ALL}, ALL, level=1, first=(E, E, E, E, E))
        run, = played(s, buy=1.)
        self.assertEqual(run.log, [])

    def test_what_is_sold_first(self):
        s = join.ready(start({A: 1, B: 2, C: 1, D: 3, E: 1}, [A], other=0), DATA, set(ALL))
        run = join.Run(s, 0, 0, 0)
        order = []
        while (u := run.spare()) is not None:
            run.sell(u)
            order.append(u)
        self.assertEqual(order, [C, E, B, B])                                     # A is on the board, D is upgraded
        self.assertEqual(run.purse, 50 + 3 + 5 + 2 + 2)

    def test_spare_units_go_until_the_usual_number_is_left(self):
        run, = played(start({A: 1, B: 1, C: 1, D: 1, E: 1}, [], level=1), spare=2)
        self.assertEqual(join.room(run.held), 3)

    def test_the_line_of_an_offer_is_the_one_the_part_was_trained_on(self):
        rng = random.Random(5)
        for _ in range(60):
            me = [[u, rng.randint(1, 3), ["i"] * rng.randint(0, 3)] for u in rng.sample(ALL, 5)]
            last = {"me": me, "bench": [[u, 1] for u in rng.sample(ALL, 3)]}
            opened = [[(u, TRAITS[u], rng.random() < .3) for u in rng.choices(ALL, k=5)] for _ in range(3)]
            s = start(dict(join.held(last, UNITS)), sorted({u[0] for u in me}), bench=3)
            s["carried"] = {u: len(i) for u, _, i in me}
            run = join.Run(join.ready(s, DATA, set(ALL)), 0, 0, 0)
            mine = []
            for k, o in enumerate(opened):
                run.paper -= 2 if k else 0
                units = [u for u, *_ in o]
                mine += [join.line(run, u, k, units, TRAITS) for u in units]
                for u, _, bought in o:
                    run.held[u] += bought
                    run.paper -= UNITS[u] * bought
            self.assertEqual(mine, offers.lines("4-2", s["x"], last, opened, UNITS, TRAITS)[0])


class Shops(unittest.TestCase):
    def test_later_shops_follow_the_odds_of_the_level_held(self):
        pool = world_of(None, None)["pool"]
        rng = np.random.default_rng(1)
        for level in (4, 7, 9):
            run = join.Run(join.ready(start({}, [], level=level), DATA, set(ALL)), 0, 0, 0)
            got = collections.Counter(UNITS[u] for _ in range(4000) for u in join.draw(run, rng.random((5, 2)).tolist(), pool))
            for c, odds in enumerate(shop.ODDS[level], 1):
                self.assertAlmostEqual(got[c] / 20000, odds, delta=.012)
                self.assertTrue(odds or not got[c])

    def test_a_unit_held_nine_times_is_gone_and_held_copies_count(self):
        pool = world_of(None, None)["pool"]
        a, a2 = pool[1]
        rng = np.random.default_rng(2)
        run = join.Run(join.ready(start({a: 9}, []), DATA, set(ALL)), 0, 0, 0)
        self.assertNotIn(a, [u for _ in range(500) for u in join.draw(run, rng.random((5, 2)).tolist(), pool)])
        run = join.Run(join.ready(start({a: 6}, []), DATA, set(ALL)), 0, 0, 0)
        got = collections.Counter(u for _ in range(8000) for u in join.draw(run, rng.random((5, 2)).tolist(), pool))
        self.assertAlmostEqual(got[a] / (got[a] + got[a2]), 24 / 54, delta=.02)

    def test_an_unlocked_unit_is_offered_to_its_holder_only(self):
        pool = {c: [u for u in v if u != ALL[5]] for c, v in world_of(None, None)["pool"].items()}
        regular = {u for v in pool.values() for u in v}
        rng = np.random.default_rng(3)
        for mine in ({}, {ALL[5]: 1}):
            run = join.Run(join.ready(start(mine, []), DATA, regular), 0, 0, 0)
            got = {u for _ in range(500) for u in join.draw(run, rng.random((5, 2)).tolist(), pool)}
            self.assertEqual(ALL[5] in got, bool(mine))

    def test_the_very_ends_of_the_random_numbers(self):
        pool = world_of(None, None)["pool"]
        for level in shop.ODDS:
            run = join.Run(join.ready(start({}, [], level=level), DATA, set(ALL)), 0, 0, 0)
            for v in (0., 1 - 2 ** -53):
                self.assertTrue(all(shop.ODDS[level][UNITS[u] - 1] for u in join.draw(run, [[v, v]] * 5, pool)))


class Allowed(unittest.TestCase):
    def test_every_broken_rule_is_seen(self):
        s = join.ready(start({A: 1, D: 3}, [A], gold=20, missing=8, level=7), DATA, set(ALL))

        def why(log, **more):
            run = join.Run(s, 0, 0, 0)
            run.log = log
            return join.broken(run, set(ALL) - {E})
        roll = ("roll", A, A, B, B, C)
        for log, said in (([("experience", 6)], "beyond"), ([roll, ("experience", 1)], "out of order"), ([("roll", A)], "without five"),
                          ([("roll", A, A, A, A, E)], "cannot be offered|never sees"), ([("buy", A), ("buy", A)], "not offered"),
                          ([("sell", A)], "may not be sold"), ([("sell", D)], "may not be sold"), ([("sell", C)], "may not be sold"),
                          ([roll] * 11, "below zero"), ([("buy", A)], "same end")):
            self.assertRegex(why(log), said, log)
        self.assertIsNone(why([]))

    def test_no_room_is_seen(self):
        s = join.ready(start({u: 1 for u in ALL}, ALL, level=1), DATA, set(ALL))
        run = join.Run(s, 0, 0, 0)
        run.log = [("buy", A)]
        self.assertEqual(join.broken(run, set(ALL)), "no room")

    def test_random_plans_are_all_allowed(self):
        rng = random.Random(9)
        many = {f"DA_V{i:02}": 1 + i % 5 for i in range(50)}
        all_units = sorted(many)
        for i in range(150):
            mine = {u: rng.randint(1, 9) for u in rng.sample(all_units, rng.randint(0, 12))}
            s = start(mine, rng.sample(sorted(mine), len(mine) // 2), gold=rng.randint(0, 80), level=rng.randint(4, 9), missing=rng.randint(0, 40),
                      first=rng.choices(all_units, k=5), other=rng.randint(0, 3))
            all_ = world_of(side(rng.choice(choice.CHOICES), rng.randint(1, 30), rng.random()), None, spare=rng.randint(0, 4), part=rng.random())
            all_["pool"] = {c: [u for u in all_units if many[u] == c] for c in range(1, 6)}
            for run in join.play([s], all_["brain"], all_, {"price": many, "traits": {}}, 3):
                self.assertIsNone(join.broken(run, set(all_units)))


class Whole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games, cls.raws = world()
        cls.data, cls.out = read(cls.games, cls.raws)

    def test_the_same_parts_give_the_same_answers(self):
        same = side("both", n=4, buy=.4)
        out = join.judged(self.data, lambda _: world_of(same, same), 3)
        self.assertEqual([out["all"][n]["gain"] for n in (*join.NUMBERS, "joined")], [0] * 4)
        self.assertEqual(out["plans"], {"plans": 6 * sum(map(len, self.data["judged"].values())), "not allowed": {}})

    def test_gold_from_nowhere_is_added_at_the_end_and_never_spent(self):
        said = [join.answers(self.data, lambda _: world_of(side("both", 9, .5), side("both", 9, .5), loot=loot), 1)[1]["brain"]["said"] for loot in (0, 10)]
        np.testing.assert_array_equal(said[1] - said[0], np.tile([0, 10, 0], (len(said[0]), 1)))

    def test_every_part_is_learned_without_the_judged_players(self):
        seen = []

        def every(data):
            names = [{s["player"] for r in join.ROUNDS for s in data[k][r]} for k in ("judged", "ends", "choice", "rolls")]
            seen.append(set().union(*names, data["seen"], data["offers"]["player"].tolist(), data["items"]["player"].tolist()))
            return world_of(side(), side())
        played_ = []
        with mock.patch.object(join, "play", side_effect=join.play) as play:
            join.answers(self.data, every, 1)
            played_ = [{s["player"] for s in c.args[0]} for c in play.call_args_list]
        self.assertEqual(len(seen), choice.GROUPS)
        for k, learned in enumerate(seen):
            self.assertFalse(learned & played_[2 * k])
            self.assertEqual(played_[2 * k], played_[2 * k + 1])
        self.assertEqual(set().union(*played_), {g["player"] for g in self.games})

    def test_only_the_parts_that_passed_are_models(self):
        with mock.patch.object(choice, "pick", lambda kind, *_: 1), mock.patch.object(rolls, "pick", lambda *_: 1), \
                mock.patch.object(offers, "pick", lambda kind, *_: 5), mock.patch.object(holders, "pick", lambda *_: holders.PULLS[0]):
            out = join.learned(self.data)
        for r in join.ROUNDS:
            self.assertIsInstance(out["brain"]["choice"][r], choice.Table if r == "4-1" else choice.Model)
            self.assertIsInstance(out["brain"]["rolls"][r], rolls.Table if r in ("3-2", "3-5") else rolls.Model)
            self.assertIsInstance(out["tables"]["choice"][r], choice.Table)
            self.assertIsInstance(out["tables"]["rolls"][r], rolls.Table)
        self.assertIsInstance(out["brain"]["buy"], offers.Model)
        self.assertIsInstance(out["tables"]["buy"], offers.Table)
        self.assertIsInstance(out["items"], holders.Table)
        self.assertFalse(join.judged(self.data, lambda _: out, 2)["plans"]["not allowed"])
        self.assertFalse(any(r.startswith("6") for r in join.ROUNDS))

    def test_counts_and_shuffled_answers(self):
        c = join.count(self.data, self.out)
        self.assertEqual(sum(v["judged"] + sum(v["left out"].values()) for v in c.values()), 6 * len(self.games))
        json.dumps(c)
        mixed = join.shuffled(self.data)
        for r in join.ROUNDS:
            self.assertEqual([s["x"] for s in mixed["judged"][r]], [s["x"] for s in self.data["judged"][r]])
            self.assertEqual(sorted(s["real"] for s in mixed["judged"][r]), sorted(s["real"] for s in self.data["judged"][r]))
        self.assertNotEqual(join.contents(mixed), join.contents(self.data))

    def test_the_mark_passes_the_better_side_only(self):
        """The real numbers are made to be what a player who does nothing ends with."""
        data = {**self.data, "judged": {r: [dict(s, real=[s["x"]["level"], s["x"]["gold"], 0]) for s in v] for r, v in self.data["judged"].items()}}
        good, bad = side("save"), side("both", n=3)
        rules = {"part": 1.}
        for r in join.ROUNDS:
            for s in data["judged"][r]:
                s["x"] = dict(s["x"], missing=4)                                 # one purchase away: "both" always levels
        won = join.score(data, lambda _: world_of(good, bad, **rules), 1)
        lost = join.score(data, lambda _: world_of(bad, good, **rules), 1)
        self.assertEqual(won["answer"], "trial pass", won["parts"])
        self.assertEqual(lost["answer"], "fail")
        json.dumps(won)


class Mark(unittest.TestCase):
    def out(self, level=(.1, .3), gold=(.1, .3), rolled=(.1, .3), joined=(.1, .3), **more):
        of = lambda v: {"gain": sum(v) / 2, "range": list(v)}
        a = {"level": of(level), "gold": of(gold), "rolls": of(rolled), "joined": of(joined)}
        return {"plans": {"not allowed": {}}, "all": a, "rounds": {"3-2": a}, "few": {"plans": {"not allowed": {}}, "all": a}, **more}

    def test_equal_thirds(self):
        g = join.gains(np.array([1., 5, 10]), np.array([2., 10, 10]))
        np.testing.assert_allclose(g, [.5, .5, 0, 1 / 3])
        np.testing.assert_allclose(join.gains(np.array([0., 1, 1]), np.array([0., 0, 1])), [0, -1, 0, -1 / 3])

    def test_one_good_number_cannot_hide_a_bad_one(self):
        self.assertTrue(all(join.parts(self.out()).values()))
        for bad in ({"level": (-.1, .3)}, {"gold": (-.01, .5)}, {"rolled": (0, .3)}, {"rolled": (.01, .029)}, {"joined": (-.1, .3)}):
            self.assertFalse(all(join.parts(self.out(joined=(.5, .7), **{k: v for k, v in bad.items() if k != "joined"}) if "joined" not in bad else self.out(**bad)).values()), bad)

    def test_the_other_ways_to_fail(self):
        worse = self.out(joined=(-.3, -.1))["all"]
        self.assertFalse(join.parts(self.out(rounds={"3-2": worse}))["no round clearly worse"])
        self.assertFalse(join.parts(self.out(plans={"not allowed": {"no room": 1}}))["every plan allowed"])
        self.assertFalse(join.parts(self.out(few={"plans": {"not allowed": {"no room": 1}}, "all": worse}))["every plan allowed"])
        self.assertFalse(join.parts(self.out(few={"plans": {"not allowed": {}}, "all": worse}))["without the five busiest"])
        self.assertFalse(join.parts(self.out(joined=(.01, .05)))["joined at least 5% closer"])

    def test_ranges_redraw_whole_players(self):
        rng = np.random.default_rng(0)
        few, many = [join.ranges({"brain": np.repeat(rng.random((n, 3)), 200 // n, 0), "tables": np.ones((200, 3))}, np.repeat(np.arange(n), 200 // n)) for n in (5, 200)]
        self.assertGreater(np.ptp(few[3]), np.ptp(many[3]))


class Once(unittest.TestCase):
    def test_freeze_and_judge_refuse_what_changed_and_a_second_run(self):
        games, raws = world(12, 4)
        listed = {"sha": "abc"}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(choice, "listed", lambda _: ([], listed["sha"])), \
                mock.patch.object(join, "same_code") as same, mock.patch.object(join, "score", lambda data, *_: {"answer": len(data["offers"]["y"])}):
            page, now = Path(d) / "page.md", lambda _: read(games, raws)
            good = "abc\n" + "\n".join(f"| {k} | {v} |" for k, v in join.contents(now(0)[0]).items())
            page.write_text(good, encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "nothing is frozen"):
                join.judge(d, page, read=now)
            with self.assertRaisesRegex(lock.Locked, "needs who"):
                join.freeze(d, page, "", "c0", read=now)
            page.write_text(good.replace("abc", "", 1), encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "list of games"):
                join.freeze(d, page, "someone", "c0", read=now)
            page.write_text(good.replace("| 4-2 |", "| x |"), encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "names: 4-2$"):
                join.freeze(d, page, "someone", "c0", read=now)
            page.write_text(good, encoding="utf-8")
            join.freeze(d, page, "someone", "c0", read=now)
            with self.assertRaises(FileExistsError):
                join.freeze(d, page, "someone", "c0", read=now)
            page.write_text(good + " ", encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "page or the code"):
                join.judge(d, page, read=now)
            page.write_text(good, encoding="utf-8")
            games[0]["rounds"][LABELS.index("3-2")]["gold"] += 1
            with self.assertRaisesRegex(lock.Locked, "not the ones"):
                join.judge(d, page, read=now)
            games[0]["rounds"][LABELS.index("3-2")]["gold"] -= 1
            self.assertFalse((join.folder(d) / "result.json").exists())
            self.assertGreater(join.judge(d, page, read=now)["answer"], 0)
            with self.assertRaises(FileExistsError):
                join.judge(d, page, read=now)
            self.assertGreaterEqual(same.call_count, 3)

    def test_the_parts_must_be_the_tested_files(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rolls, "same_code"):
            now = join.marks(__file__)
            for name in ("rolls", "offers", "holders"):
                (Path(d) / "lab" / name).mkdir(parents=True)
                (Path(d) / "lab" / name / "frozen.json").write_text(json.dumps({"marks": {**now, "page": "other"}}), encoding="utf-8")
            join.same_code(d)
            (Path(d) / "lab" / "offers" / "frozen.json").write_text(json.dumps({"marks": {**now, "offers.py": "old"}}), encoding="utf-8")
            with self.assertRaisesRegex(lock.Locked, "test of offers"):
                join.same_code(d)


if __name__ == "__main__":
    unittest.main()
