"""The game loop on made-up games, where every number can be worked out by hand."""
import collections
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tftlab import season, shop

PRICE = {f"DA_U{c}{chr(97 + i)}19": c for c in range(1, 6) for i in range(8)}
LATE = dict.fromkeys(season.ROUNDS, 33)
UNITS = sorted(PRICE)
LABELS = [f"{s}-{k}" for s in (2, 3, 4) for k in range(1, 8)]


def model(units=None, traits=None):
    """A fight model that gives a unit its price in points per star, plus what the test says."""
    w = {("stars", f"{c}-cost {s}*"): c * 3.0 ** (s - 1) / 10 for c in range(1, 6) for s in (1, 2, 3)}
    w.update({("units", u): v for u, v in (units or {}).items()})
    w.update({("traits", k): v for k, v in (traits or {}).items()})
    return SimpleNamespace(index={k: i for i, k in enumerate(w)}, w=list(w.values()), cost=PRICE)


def round_(label, me, hp=100, gold=20, lvl=5, xp=0, won=1, bench=(), rolls=0, lost=0):
    return {"r": label, "kind": "PVE" if label.endswith("-7") else "PVP", "won": won, "hp0": hp, "hp1": hp - lost, "lvl": lvl,
            "gold": gold, "xp": xp, "rolls": rolls, "me": me, "bench": list(bench), "tr": {}}


def game(i, last=len(LABELS), items=()):
    me = [[u, 1, []] for u in random.Random(i).sample(UNITS, 5)]
    me[0][2] = list(items)
    return {"id": f"g{i}", "ended": i, "place": 4, "rounds": [
        round_(k, me, hp=100 - 5 * n, won=n % 2, lost=0 if n % 2 else 5) for n, k in enumerate(LABELS[:last])]}


def world(n=12, table=None, **more):
    return season.World([game(i) for i in range(n)], PRICE, season.Eye(model(**more), table or {}))


def start(me, label="2-5", **more):
    return {"id": "me", "round": round_(label, me, **more), "streak": 0}


def plan(want=None, **more):
    return {"want": want or {}, "level": {}, "rolls": {}, **more}


class Money(unittest.TestCase):
    def test_income(self):
        self.assertEqual(season.paid(20, 5, "3-1"), 20 + shop.income(20, 5))               # after monsters the streak pays too
        self.assertEqual(season.paid(20, 1, "2-2"), 20 + shop.income(20, 1) - 1)           # the base is one lower there

    def test_the_win_is_paid_once_when_the_fight_is_over(self):
        for won in (0, 1):
            s = season.Season(world(), start([[UNITS[0], 1, []]], gold=19 + won, won=won), plan(), 1)
            self.assertEqual(s.gold, 19)                                    # the fight at the start is played again
            s.note()
            s.after(won, 5)
            self.assertEqual((s.gold, s.log[-1]["gold"]), (19 + won, 19 + won))

    def test_experience_and_levels(self):
        self.assertEqual(season.experience(4, 8, 2), (5, 0))
        self.assertEqual(season.experience(5, 0, 4), (5, 4))
        self.assertEqual(season.total_xp(5, 3) - season.total_xp(4, 0), shop.XP_NEXT[4] + 3)

    def test_streak(self):
        self.assertEqual([season.next_streak(*x) for x in ((2, 1), (2, 0), (-2, 0), (-2, 1))], [3, -1, -3, 1])

    def test_a_rival_can_play_the_round_it_went_out_in(self):
        """Recordings do not say the gold of a player's last round."""
        g = game(1, last=6)
        end = g["rounds"][-1]
        end.update(gold=None, lvl=7)
        old, new = season.Donor(g, PRICE), season.Donor(g, PRICE, ends=True)
        self.assertEqual((old.last, new.last), (LABELS[4], LABELS[5]))
        self.assertEqual((new.fights[LABELS[5]], new.level[LABELS[5]]), (end["me"], 7))
        self.assertEqual(new.taken[LABELS[5]], season.copies(end["me"], PRICE))
        self.assertEqual((old.board, old.fights), (new.board, old.board))   # the money of that round stays unknown

    def test_extra_gold_of_a_recorded_game(self):
        me = [[UNITS[0], 1, []]]
        a, b = round_("2-1", me, gold=10, lvl=4, won=1), round_("2-2", me, gold=5, lvl=4, xp=2 + 4, won=1, rolls=3)
        d = season.Donor({"id": "x", "rounds": [a, b]}, PRICE)
        due = season.paid(10, 1, "2-2")
        self.assertEqual(d.extra["2-2"], 5 - 1 - due + 3 * shop.ROLL + shop.XP_BUY)        # 1 of the 5 came with the win at 2-2

    def test_items_do_not_come_twice_after_a_dip(self):
        rows = [round_(k, [[UNITS[0], 1, ["DA_Sword"] * n]]) for k, n in (("2-1", 2), ("2-2", 1), ("2-3", 3))]
        self.assertEqual(list(season.Donor({"id": "x", "rounds": rows}, PRICE).items.values()), [2, 2, 3])


class Board(unittest.TestCase):
    def one(self, own, level, want=None, held=(), **more):
        s = season.Season(world(**more), start([[UNITS[0], 1, []]], lvl=level), plan(want), 1)
        s.own, s.held = collections.Counter(own), list(held)
        return s

    def test_strongest_units_are_fielded(self):
        s = self.one({"DA_U1a19": 1, "DA_U5a19": 1, "DA_U4a19": 1}, 2)
        self.assertEqual(set(s.fielded()), {"DA_U5a19", "DA_U4a19"})

    def test_a_trait_step_can_beat_price(self):
        own = {"DA_U1a19": 1, "DA_U1b19": 1, "DA_U5a19": 1}
        table = {"DA_U1a19": ["Twin"], "DA_U1b19": ["Twin"]}
        s = self.one(own, 2, table=table, traits={"Twin 2": 6.0})
        has = s.has(["DA_U1a19"])
        self.assertGreater(s.adds("DA_U1b19", 1, has), s.adds("DA_U5a19", 1, has))
        self.assertLess(s.adds("DA_U1b19", 1, s.has([])), s.adds("DA_U5a19", 1, s.has([])))

    def test_a_swap_that_helps_is_made(self):
        own = {"DA_U1a19": 1, "DA_U1b19": 1, "DA_U2a19": 1, "DA_U2b19": 1}
        s = self.one(own, 3, table={"DA_U1a19": ["Twin"], "DA_U2b19": ["Twin"]}, traits={"Twin 2": 6.0})
        self.assertLessEqual({"DA_U1a19", "DA_U2b19"}, set(s.fielded()))

    def test_plan_unit_first_among_equals(self):
        s = self.one({"DA_U3a19": 1, "DA_U3b19": 1}, 1, {"DA_U3b19": [2, []]})
        self.assertEqual(s.fielded(), ["DA_U3b19"])

    def test_three_items_at_most_and_the_plan_unit_gets_its_own(self):
        s = self.one({"DA_U4a19": 3, "DA_U3a19": 1}, 2, {"DA_U3a19": [1, ["DA_Bow"]]}, ["DA_Bow"] + ["DA_Sword"] * 4)
        s.w.wears = {"DA_U4a19": {"DA_Sword": 2.0}, "DA_U3a19": {"DA_Sword": 1.0}}
        got = {u[0]: u[2] for u in s.board()}
        self.assertEqual(got, {"DA_U3a19": ["DA_Bow", "DA_Sword"], "DA_U4a19": ["DA_Sword"] * 3})

    def test_summons_stay(self):
        s = season.Season(world(), start([["DA_Dummy", 1, []], [UNITS[0], 1, []]]), plan(), 1)
        self.assertIn(["DA_Dummy", 1, []], s.board())


class Shop(unittest.TestCase):
    def test_gold_is_never_below_what_the_plan_keeps_after_rolling(self):
        for seed in range(20):
            s = season.Season(world(), start([[u, 2, []] for u in UNITS[-5:]], gold=50), plan(
                rolls={"2-6": 99}, keep={"2-6": 30}), seed)
            s.shop_phase("2-6")
            self.assertGreaterEqual(s.gold, 30)
            self.assertLess(s.gold, 30 + shop.ROLL + 60)
            self.assertGreater(s.rolls, 0)

    def test_no_rolls_unless_the_plan_says_so(self):
        s = season.Season(world(), start([[UNITS[0], 1, []]]), plan(), 1)
        s.shop_phase("2-6")
        self.assertEqual(s.rolls, 0)

    def test_a_taken_out_unit_is_not_sold(self):
        s = season.Season(world(), start([[UNITS[0], 1, []]], lvl=9, gold=500), plan(), 1)
        gone = collections.Counter({u: 30 for u in UNITS if u != "DA_U1b19"})
        before = +s.own
        for _ in range(50):
            s.one_shop(0, gone)
        self.assertLessEqual(set(s.own - before), {"DA_U1b19"})

    def test_a_unit_to_unlock_is_only_in_the_shop_of_who_plans_or_holds_it(self):
        u = "DA_U1h19"
        for me, want, there in ((UNITS[0], {}, False), (UNITS[0], {u: [2, []]}, True), (u, {}, True)):
            w = world()
            w.regular[1] = [x for x in w.regular[1] if x != u]
            s = season.Season(w, start([[me, 1, []]], lvl=3, gold=500), plan(want), 1)
            before = s.own[u]
            for _ in range(50):
                s.one_shop(0, collections.Counter({x: 30 for x in UNITS if x != u}))
            self.assertEqual(s.own[u] > before, there)

    def settled(self, own, **more):
        a, b, c, d = "DA_U4a19", "DA_U4b19", "DA_U4c19", "DA_U3a19"
        s = season.Season(world(), start([[a, 1, []]]), plan({a: [2, ["DA_Sword"]], d: [2, []]}, **more), 1)
        s.own = collections.Counter({u: n for u, n in zip((a, b, c, d), own) if n})
        s.settle()
        return s.want

    def test_a_pair_found_takes_the_place_of_a_unit_not_held(self):
        self.assertEqual(self.settled((0, 2, 0, 0), fixed=[]), {"DA_U4b19": [2, ["DA_Sword"]], "DA_U3a19": [2, []]})
        self.assertEqual(self.settled((0, 2, 3, 0), fixed=[]), {"DA_U4c19": [2, ["DA_Sword"]], "DA_U3a19": [2, []]})

    def test_a_plan_unit_stays_when_it_is_core_or_held(self):
        kept = {"DA_U4a19": [2, ["DA_Sword"]], "DA_U3a19": [2, []]}
        for own, more in (((0, 2, 0, 0), {}), ((1, 2, 0, 0), {"fixed": []}),
                          ((1, 5, 3, 0), {"fixed": []}), ((0, 2, 0, 0), {"fixed": ["DA_U4a19"]}), ((2, 2, 0, 0), {"fixed": []}),
                          ((3, 5, 0, 0), {"fixed": []}), ((0, 1, 0, 0), {"fixed": []})):
            self.assertEqual(self.settled(own, **more), kept)

    def test_a_finished_plan_unit_off_the_board_is_sold_unless_it_is_a_main_unit(self):
        weak, strong = "DA_U1a19", "DA_U5a19"
        for copies, stars, fixed, sold in ((3, 2, [], True), (3, 2, [weak], False), (2, 2, [], False), (3, 3, [], False)):
            w = world()
            w.bench["2-6"] = 99                                              # room on the bench: only the rule decides
            s = season.Season(w, start([[strong, 2, []]], lvl=1), plan({weak: [stars, []]}, fixed=fixed), 1)
            s.own[weak], gold = copies, s.gold
            s.sell("2-6")
            self.assertEqual((s.own[weak], weak in s.want, s.gold), (0, False, gold + 3) if sold else (copies, True, gold))

    def test_no_buy_that_would_be_sold_again_for_want_of_room(self):
        strong, planned, extra = "DA_U5a19", "DA_U1a19", "DA_U2a19"
        for bench, unit, stays in ((1, extra, False), (2, extra, True), (0, extra, False), (3, planned, True), (0, "DA_U5b19", True)):
            w = world()
            w.bench["2-6"] = bench
            s = season.Season(w, start([[strong, 1, []]], lvl=2 if unit == "DA_U5b19" else 1), plan({planned: [2, []]}), 1)
            s.coming, before = "2-6", +s.own
            self.assertEqual(s.room(unit), stays, (bench, unit))
            self.assertEqual(+s.own, before)
            s.own[unit] += 1
            s.sell("2-6")                                                    # what the rule expects is what happens
            self.assertEqual(s.own[unit] > 0, stays)

    def test_level_is_bought_when_there_is_gold(self):
        for gold, level in ((200, 7), (0, 5)):
            s = season.Season(world(), start([[UNITS[0], 1, []]], gold=gold), plan(level={"2-6": 7}), 1)
            s.shop_phase("2-6")
            self.assertEqual(s.level, level)


class Games(unittest.TestCase):
    def run_(self, chance, n=40, seed=19):
        w = world()
        return season.play(w, [start([[UNITS[0], 1, []]])] * n, [plan()] * n, lambda asked: [(chance, 20)] * len(asked), seed)

    def test_always_winning_is_first_and_always_losing_is_last(self):
        self.assertEqual({s.place for s in self.run_(1.0)}, {1})
        lost = self.run_(0.0)
        self.assertEqual({s.place for s in lost}, {8})
        self.assertEqual([x["hp0"] for x in lost[0].log if season.fought(x["r"])], [100, 80, 60, 40, 20])

    def test_same_seed_same_game(self):
        self.assertEqual([s.log for s in self.run_(.5)], [s.log for s in self.run_(.5)])
        self.assertNotEqual([s.log for s in self.run_(.5)], [s.log for s in self.run_(.5, seed=2)])

    def test_never_your_own_game_as_a_rival(self):
        w = world(9)
        for seed in range(20):
            s = season.Season(w, {**start([[UNITS[0], 1, []]]), "id": "g3"}, plan(), seed)
            self.assertNotIn("g3", [d.id for d in s.rivals] + [s.luck.id])

    def test_loot_goes_on_when_the_game_it_came_from_is_over(self):
        w = season.World([game(i, last=8 if i < 6 else len(LABELS)) for i in range(12)], PRICE, season.Eye(model(), {}))
        for seed in range(20):
            s = season.Season(w, start([[UNITS[0], 1, []]]), plan(), seed)
            s.luck = next(d for d in w.donors if d.id == "g1")
            s.shop_phase("3-3")
            self.assertIn(s.luck.id, {f"g{i}" for i in range(6, 12)})
            s.shop_phase("9-1")                                       # nobody got that far: no loot, no error

    def test_a_lobby_needs_seven_rivals(self):
        self.assertRaises(ValueError, world, 6)

    def test_a_fight_nobody_can_play_is_an_error(self):
        fights = SimpleNamespace(win=lambda *a: [{"win": None, "notes": ["unknown unit"]}])
        self.assertRaises(ValueError, season.slow(fights), [("3-2", [], [], 5, 5)])


class Check(unittest.TestCase):
    def test_a_gap_is_reported_only_when_judged_and_too_big(self):
        row = {"gold": ([10, 20, 50], None, 11), "lvl": ([5, 5, 5], None, .2), "hp0": ([20, 50, 100], None, -19)}
        self.assertEqual(season.misses({"4-2": row, "6-2": row}), [("4-2", "gold", 11, 10.0)])

    def test_only_the_same_spots_are_compared_and_each_counts_once(self):
        def play(*gold):                                                    # no gold: out before 3-3
            return SimpleNamespace(place=4, log=[{"r": "3-3", "gold": g, "lvl": 6, "hp0": 100, "rolls": 0, "board": 0, "third": 0}
                                                 for g in gold])
        real = [ends(f"g{i}", [], [[UNITS[0], 1, []]], 0, gold=20 + 40 * (i % 2)) for i in range(20)]       # 20 and 60 gold
        over = dict(ends("over", [], [], 0), rounds=[])                     # recorded game over, play goes on with 0 gold
        gone = ends("gone", [], [[UNITS[0], 1, []]], 0, gold=900)           # still in, but none of its plays is
        sims = [play(19), play()] + [play(19 + 40 * (i % 2)) for i in range(1, 20) for _ in "ab"] + [play(0), play(0), play(), play()]
        got = season.compare([*real, over, gone], sims, PRICE, ["3-3"])["3-3"]
        self.assertAlmostEqual(got["gold"][2], -1)
        self.assertEqual((got["spots"], got["left"]), (20, (21 / 22, 41 / 44)))
        self.assertLess(got["all"]["gold"], -40)

    def test_the_limit_is_never_wider_than_with_all_real_games(self):
        row = {"gold": ([10, 20, 50], None, 9), "lvl": ([5, 5, 5], None, 0), "hp0": ([20, 50, 100], None, 0)}
        self.assertEqual(season.misses({"4-2": row}), [])
        self.assertEqual(season.misses({"4-2": {**row, "most": {"gold": 8}}}), [("4-2", "gold", 9, 8)])
        self.assertEqual(season.misses({"4-2": {**row, "most": {"gold": 99}}}), [])

    def test_gold_kept_late_comes_from_who_is_still_in(self):
        on = [[UNITS[0], 1, []]]
        games = [ends(f"g{i}", on, on, 0, gold=i) for i in range(season.ENOUGH + 1)]                    # 50 at 3-2, 0 to 20 at 3-3
        games[0]["rounds"].append(round_("3-5", on, lvl=9, gold=900))                                   # one player is too few
        got = season.kept(games)
        self.assertEqual((got["3-2"], got["3-3"], got["3-5"], got["8-7"]), (49, 9, 9, 9))                # less the 1 of the won fight
        self.assertNotIn("3-1", got)

    def test_same_choices(self):
        got = season.same_choices(game(1, items=["DA_Bow", "DA_Component_Rod"]), PRICE, LATE)
        self.assertEqual(got["level"]["2-1"], 5)
        self.assertEqual((got["keep"]["2-1"], got["keep"]["8-1"]), (20, 33))
        self.assertIn([1, ["DA_Bow"]], got["want"].values())

    def test_traits_are_read_off_boards(self):
        rng, games = random.Random(1), []
        for _ in range(200):
            on = rng.sample(UNITS[:10], 4)
            n = sum(u in UNITS[:3] for u in on)
            games.append({"rounds": [{"me": [[u, 1, []] for u in on], "tr": {"All": 4, **({"T": n} if n else {})}}]})
        table = season.trait_table(games)
        self.assertEqual([u for u in table if "T" in table[u]], UNITS[:3])


def ends(i, held, last, ended, level=6, gold=20):
    """A game that holds `held` at 3-2 and ends on `last` at 3-3."""
    return {"id": i, "ended": ended, "place": 4, "rounds": [
        round_("3-2", held, lvl=5, gold=50), round_("3-3", last, lvl=level, gold=gold)]}


class NoHindsight(unittest.TestCase):
    A, B, C, D = UNITS[:4]
    FAR = 10 * 3600

    def past(self, *games):
        return season.Past(games, PRICE, "3-2", LATE)

    def test_the_plan_comes_from_games_that_held_the_same(self):
        a, b, c, d = self.A, self.B, self.C, self.D
        games = [ends(f"x{i}", [[a, 2, ["DA_Bow"]]], [[c, 2, ["DA_Bow"]]], i * self.FAR, 7, 10) for i in range(10)]
        games += [ends(f"y{i}", [[b, 2, []]], [[d, 3, []]], (20 + i) * self.FAR) for i in range(10)]
        me = season.start_of(ends("me", [[a, 1, []]], [[d, 3, []]], 50 * self.FAR), "3-2")
        plan = self.past(*games).plan(me)
        self.assertEqual(plan["want"], {c: [2, ["DA_Bow"]]})
        self.assertEqual((plan["level"]["3-3"], plan["keep"]["3-3"], plan["keep"]["7-1"]), (7, 9, 33))   # 10, 1 of it from the win
        self.assertEqual(plan["fixed"], [])

    def test_the_own_game_and_its_lobby_are_never_used(self):
        a = self.A
        near = season.stage1.GAP
        games = [ends(i, [[a, 1, []]], [[a, 1, []]], t) for i, t in (("me", 0), ("mate", near), ("before", -near), ("far", near + 1))]
        me = season.start_of(games[0], "3-2")
        self.assertEqual([x["id"] for _, x in self.past(*games).alike(me)], ["far"])

    def test_the_own_later_rounds_change_nothing(self):
        a, b, c, d = self.A, self.B, self.C, self.D
        others = [ends(f"x{i}", [[a, 1, []]], [[b, 1, []]], (i + 1) * self.FAR) for i in range(3)]
        plans = []
        for last, gold in (([[c, 3, []]], 0), ([[d, 1, []]], 90)):
            me = ends("me", [[a, 1, []]], last, 0, gold=gold)
            plans.append(self.past(me, *others).plan(season.start_of(me, "3-2")))
        self.assertEqual(*plans)

    def test_bench_and_finished_items_count(self):
        a, b, c = self.A, self.B, self.C
        games = [ends("bench", [[a, 1, []], [b, 1, []]], [[b, 1, []]], self.FAR),
                 ends("item", [[a, 1, ["DA_Bow"]]], [[c, 1, []]], 2 * self.FAR)]
        me = {"id": "me", "ended": 0, "round": round_("3-2", [[a, 1, []]], bench=[[b, 1]])}
        self.assertEqual(self.past(*games).alike(me)[0][1]["id"], "bench")
        me["round"] = round_("3-2", [[a, 1, ["DA_Bow"]]])
        self.assertEqual(self.past(*games).alike(me)[0][1]["id"], "item")

    def test_blend_takes_the_usual_board(self):
        a, b, c = self.A, self.B, self.C
        rows = [{"want": w, "level": lv, "keep": k} for w, lv, k in (
            ({a: [2, ["DA_Bow", "DA_Bow"]], b: [1, []]}, {"3-3": 7, "3-4": 7}, {"3-3": 0, "3-4": 5}),
            ({a: [3, ["DA_Bow", "DA_Bow"]], b: [2, []]}, {"3-3": 7}, {"3-3": 30}),
            ({a: [2, ["DA_Sword"]], c: [2, []]}, {"3-3": 6, "3-4": 6}, {"3-3": 20, "3-4": 5}))]
        plan = season.blend([(1, x) for x in rows], LATE)
        self.assertEqual(plan["want"], {a: [2, ["DA_Bow", "DA_Bow"]], b: [1, []]})
        self.assertEqual((plan["level"]["3-3"], plan["level"]["3-4"]), (7, 7))              # never down again
        self.assertEqual((plan["keep"]["3-3"], plan["keep"]["3-4"]), (20, 5))


class Report(unittest.TestCase):
    def test_groups_by_the_real_last_board(self):
        a = UNITS[0]
        real = [dict(ends("x", [[a, 1, []]], [[a, 3, []]], 0), place=1), dict(ends("y", [[a, 3, []]], [[a, 2, []]], 0), place=5),
                dict(ends("z", [[a, 3, []]], [["DA_Dummy", 3, []]], 0), place=7)]                # no shop sells that one
        sims = [SimpleNamespace(place=p, log=[]) for p in (2, 4, 6, 6, 8, 8)]
        got = season.parts(real, sims, 2, PRICE, ["3-3"])
        self.assertEqual([x[1:4] for x in got], [(1, 1, 3), (2, 6, 7)])

    def test_no_ranking_of_comps_before_the_trial_round(self):
        for at in ("2-1", "3-2", "3-5", "4-1"):
            may, line = season.ranking(at)
            self.assertFalse(may)
            self.assertIn(f"NO RANKING OF COMPS from {at}", line)
        for at in ("4-2", "5-1"):
            may, line = season.ranking(at)
            self.assertTrue(may)
            self.assertIn("TRIAL ONLY", line)

    def test_the_list_of_games_is_made_once_and_new_games_do_not_enter(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lab").mkdir()
            games = [game(i) for i in range(8)]
            self.assertRaises(SystemExit, season.older, d, games)
            season.make_list(d, games)
            self.assertRaises(FileExistsError, season.make_list, d, games)
            more = [dict(game(9), ended=-1), *games]
            self.assertEqual([[g["id"] for g in x] for x in season.older(d, more)], [["g0", "g1"], ["g2", "g3"]])
            self.assertRaises(SystemExit, season.older, d, games[1:])


if __name__ == "__main__":
    unittest.main()
