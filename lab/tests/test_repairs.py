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


