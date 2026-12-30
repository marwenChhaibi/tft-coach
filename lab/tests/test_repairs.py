"""Repairs of the full game: each behind a switch, and off means the old game to the last digit."""
import collections
import random
import unittest
from types import SimpleNamespace
from unittest import mock

from tests.test_copybot import teacher
from tests.test_season import PRICE, game, model, start
from tftlab import copybot, repairs, season, shop


def world(late, tables=("4", "5")):
    w = repairs.World([game(i) for i in range(12)], PRICE, season.Eye(model(), {}), late=late)
    w.blows = {s: ([k / 60 for k in range(60)], [{"4": 8, "5": 11, "6": 13}[s] + k % 9 for k in range(60)]) for s in tables}
    return w


def draws(w, label):
    rnd = random.Random(7)
    return [w.blow(label, k / 40, rnd) for k in range(40)]


class Late(unittest.TestCase):
    def test_off_is_the_old_game(self):
        old = season.World([game(i) for i in range(12)], PRICE, season.Eye(model(), {}))
        old.blows = world(False).blows
        for label in ("4-2", "5-5", "6-1", "7-2"):
            self.assertEqual(draws(world(False), label), draws(old, label))

    def test_a_missing_stage_6_costs_two_more_than_stage_5(self):
        for label in ("6-1", "6-6", "7-2"):
            self.assertEqual(draws(world(True), label), [x + 2 for x in draws(world(False), label)])

    def test_two_missing_stages_add_up(self):
        self.assertEqual(draws(world(True, ("4",)), "6-1"), [x + 5 for x in draws(world(False, ("4",)), "6-1")])

    def test_a_stage_with_its_own_table_is_left_alone(self):
        for tables, label in ((("4", "5"), "5-1"), (("4", "5"), "4-2"), (("4", "5", "6"), "6-1"), (("4", "5", "6"), "7-1")):
            self.assertEqual(draws(world(True, tables), label), draws(world(False, tables), label))

    def test_without_any_table_nothing_is_added(self):
        self.assertEqual(draws(world(True, ()), "6-1"), draws(world(False, ()), "6-1"))


GLOVES, A, B, C = "DA_ThiefsGloves", "DA_Deathblade", "DA_RedBuff", "DA_BlueBuff"


class Gloves(unittest.TestCase):
    def test_what_a_unit_really_built(self):
        self.assertEqual(repairs.built([GLOVES, A, B]), [GLOVES])
        self.assertEqual(repairs.built([A, "DA_Component_BFSword", B]), [A, B])
        self.assertEqual(repairs.built([A, "DA_Bard19_UniqueItem", "DA_19_HeavenlyPrayer"]), [A])

    def make(self, on, held):
        games = [game(i, items=[GLOVES, A, B]) for i in range(12)]
        w = repairs.World(games, PRICE, season.Eye(model(), {}), gloves=on)
        me = [[u, 1, []] for u in sorted(PRICE)[:3]]
        me[0][2] = held
        s = repairs.Season(w, start(me), {"want": {}, "level": {}, "rolls": {}}, 1)
        return w, s

    def test_the_copies_are_not_loot(self):
        self.assertEqual(max(self.make(False, [])[0].donors[0].items.values()), 3)
        w, s = self.make(True, [GLOVES, A, B])
        self.assertEqual(max(w.donors[0].items.values()), 1)
        self.assertEqual(s.held, [GLOVES])
        self.assertEqual({i for x in w.wears.values() for i in x}, {GLOVES})

    def test_a_donor_hands_out_the_gloves_only(self):
        w, s = self.make(True, [])
        s.luck.items = {"2-5": 0, "2-6": 2}
        s.items("2-6")
        self.assertEqual(s.held, [GLOVES, GLOVES])

    def test_own_gloves_stand_alone_and_show_a_recorded_pair(self):
        w, s = self.make(True, [])
        s.held = [GLOVES, C, C, C]
        for _ in range(5):
            on = {u[0]: u[2] for u in s.board()}
            (mine,) = [i for i in on.values() if GLOVES in i]
            self.assertEqual(mine, [GLOVES, A, B])
            self.assertEqual(sum(i.count(C) for i in on.values()), 3)

    def test_gloves_without_an_empty_unit_stay_in_the_bag(self):
        w, s = self.make(True, [])
        s.held = [GLOVES] * 5
        self.assertEqual(sum(GLOVES in u[2] for u in s.board()), 3)

    def test_asking_twice_shows_the_same_and_draws_nothing_else(self):
        w, s = self.make(True, [])
        s.held = [GLOVES]
        before = s.rnd.getstate()
        self.assertEqual(s.board(), s.board())
        self.assertEqual(s.rnd.getstate(), before)

    def test_off_is_the_old_game(self):
        old = season.Season(season.World([game(i, items=[GLOVES, A, B]) for i in range(12)], PRICE, season.Eye(model(), {})),
                            start([[u, 1, []] for u in sorted(PRICE)[:3]]), {"want": {}, "level": {}, "rolls": {}}, 1)
        new = self.make(False, [])[1]
        old.held, new.held = [GLOVES, A], [GLOVES, A]
        self.assertEqual(old.board(), new.board())
        self.assertEqual({d.id: d.items for d in old.w.donors}, {d.id: d.items for d in new.w.donors})


UP, UQ = "DA_U1a19", "DA_U1b19"          # the two units behind a condition in these tests


class Toy:
    """A made-up condition: UP opens after a round fought with UQ or at level 9, UQ after two rolls."""
    units = {UP, UQ}

    def begin(self, start):
        return {"rolls": 0, "seen": []}

    def fought(self, state, r, rnd):
        state["seen"].append(r)
        return [UP] if r["lvl"] >= 9 or any(u[0] == UQ for u in r["me"]) else []

    def rolled(self, state, label, rnd):
        state["rolls"] += 1
        return [UQ] if state["rolls"] == 2 else []


class Keys(unittest.TestCase):
    def make(self, me=((sorted(PRICE)[3], 1, []),), seed=1, room=True, faded=.2, on=True, **more):
        games = [game(i) for i in range(12)]
        switches = {"keys": Toy(), "room": room, "faded": faded} if on else {}
        w = repairs.World(games, PRICE, season.Eye(model(), {}), **switches)
        return repairs.Bot(w, start([list(u) for u in me], **more), {"teacher": teacher(games)}, seed)

    def shops(self, b, n=300, gone=None):
        """n shops in which nothing is bought"""
        b.wanted, out = lambda u, on: False, []
        for _ in range(n):
            b.one_shop(0, gone or collections.Counter())
            out.append(b.shop)
        return out

    def test_a_locked_unit_is_never_always_in_the_shop(self):
        b = self.make()
        self.assertFalse(Toy.units & {u for c in b.w.regular.values() for u in c})
        self.assertFalse(Toy.units & {u for s in self.shops(b) for u in s})

    def test_an_ordinary_unit_takes_the_place_it_left(self):
        with mock.patch.object(shop, "REGULAR", (3, 3, 3, 3, 3)):
            old = season.World([game(i, items=()) for i in range(12)], PRICE, season.Eye(model(), {})).regular
            keys = Toy()
            keys.units = {old[1][0], old[4][1]}
            new = repairs.World([game(i) for i in range(12)], PRICE, season.Eye(model(), {}), keys=keys).regular
        self.assertEqual((new[1][:2], new[4][:2]), (old[1][1:], [old[4][0], old[4][2]]))
        self.assertEqual((len(new[1]), len(new[4])), (3, 3))
        self.assertFalse({new[1][2], new[4][2]} & {*old[1], *old[4]})
        self.assertEqual([new[c] for c in (2, 3, 5)], [old[c] for c in (2, 3, 5)])

    def test_wanting_it_does_not_open_it(self):
        b = self.make()
        b.teach = SimpleNamespace(set=b.teach.set, climbs=None, wants=lambda *a: {UP: (1, 0), UQ: (1, 0)})
        b.coming = "2-6"
        b.look()
        self.assertEqual(b.unlocked[1], [])

    def test_held_at_the_start_is_open(self):
        self.assertEqual(self.make([(UP, 1, [])]).unlocked[1], [UP])

    def test_the_first_copy_comes_far_right_in_the_next_shop_and_once(self):
        for seed in range(20):
            b = self.make(seed=seed)
            b.open([UP])
            self.assertEqual(self.shops(b, 1)[0][-1], UP)
            self.assertEqual(b.fresh, [])

    def test_two_fill_the_two_far_right_places(self):
        b = self.make()
        b.open([UP, UQ])
        self.assertEqual(set(self.shops(b, 1)[0][-2:]), {UP, UQ})

    def test_opening_twice_is_opening_once(self):
        b = self.make()
        b.open([UP])
        self.shops(b, 1)
        b.open([UP])
        self.assertEqual((b.fresh, b.unlocked[1]), ([], [UP]))

    def test_a_first_copy_waits_until_one_is_left(self):
        b = self.make()
        b.open([UP])
        self.assertNotIn(UP, self.shops(b, 1, collections.Counter({UP: 30}))[0])
        self.assertEqual(self.shops(b, 1)[0][-1], UP)

    def rate(self, **more):
        b = self.make(lvl=3, **more)
        b.open([UP])
        b.fresh = []
        s = self.shops(b, 6000)
        return sum(x.count(UP) for x in s) / sum(PRICE[u] == 1 for x in s for u in x), b, s

    def test_not_owned_it_fades_and_a_copy_brings_it_back(self):
        faded, full = self.rate()[0], self.rate(faded=1)[0]
        self.assertAlmostEqual(faded, 6 / (6 * 30 + 6 - 1), delta=.006)     # one ordinary copy is held
        self.assertAlmostEqual(full, 30 / (7 * 30 - 1), delta=.012)
        b = self.make(lvl=3)
        b.open([UP])
        b.fresh, b.own[UP] = [], 1
        s = self.shops(b, 6000)
        self.assertAlmostEqual(sum(x.count(UP) for x in s) / sum(PRICE[u] == 1 for x in s for u in x), 29 / (6 * 30 + 29), delta=.012)

    def test_on_top_it_takes_from_all_costs_alike(self):
        _, b, s = self.rate(faded=1, room=False)
        n, odds = 5 * len(s), shop.ODDS[3]
        p = odds[0] * 30 / (6 * 30 - 1) if max(odds) <= 1 else odds[0] / sum(odds) * 30 / (6 * 30 - 1)
        self.assertAlmostEqual(sum(x.count(UP) for x in s) / n, p, delta=.012)
        two = sum(PRICE[u] == 2 for x in s for u in x) / n
        self.assertAlmostEqual(two, odds[1] / sum(odds) * (1 - p), delta=.012)

    def test_it_is_checked_on_the_board_that_fought(self):
        b = self.make()
        b.board_ = [[UQ, 1, []]]
        b.note()
        b.log[-1]["won"] = 1
        b.shop_phase("2-6")
        r = b.state["seen"][-1]
        self.assertEqual((r["r"], r["won"], r["me"]), ("2-5", 1, [[UQ, 1, []]]))
        self.assertIn(UP, b.unlocked[1])
        self.assertEqual([x[:2] for x in b.firsts], [(UP, "2-6")])

    def test_only_paid_rolls_count_and_the_roll_that_does_it_shows_it(self):
        b = self.make(gold=50)
        b.again = lambda do: b.rolls < 2
        b.note()
        b.shop_phase("2-6")
        self.assertEqual((b.state["rolls"], b.firsts), (2, [(UQ, "2-6", True)]))

    def test_off_is_the_old_game(self):
        games = [game(i) for i in range(12)]
        old = copybot.CopyBot(season.World(games, PRICE, season.Eye(model(), {})), start([[UP, 1, []]]), {"teacher": teacher(games)}, 1)
        new = self.make([(UP, 1, [])], on=False)
        for b in (old, new):
            b.note()
            b.shop_phase("2-6")
        self.assertEqual((old.own, old.gold, old.board_, old.rnd.getstate()), (new.own, new.gold, new.board_, new.rnd.getstate()))

    def test_a_player_with_a_plan_does_not_know_it(self):
        with self.assertRaises(ValueError):
            repairs.Season(self.make().w, start([[UP, 1, []]]), {"want": {}, "level": {}, "rolls": {}}, 1)
