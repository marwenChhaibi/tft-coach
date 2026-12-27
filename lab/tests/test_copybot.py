"""The copy bot on made-up games."""
import collections
import random
import unittest

from tftlab import copybot, season, shop
from tests.test_season import PRICE, UNITS, game, model, round_, start, world

A, B, C, D = (u for u in UNITS if PRICE[u] == 1 and u[5] in "abcd")


def settings(**more):
    return {**copybot.VERSIONS[1], **more}


def one(i, rounds, place=4):
    return {"id": f"g{i}", "ended": i, "place": place, "rounds": rounds}


def teacher(games, skip=(), **more):
    return copybot.Teacher(games, PRICE, settings(**more), skip)


def games(n=season.ENOUGH):
    return [{**game(i), "place": 1 + i % 8} for i in range(n)]


def bot(me, teach=None, **more):
    return copybot.CopyBot(world(), start(me, **more), {"teacher": teach or teacher(games())}, "1")


class Learning(unittest.TestCase):
    def pair(self, **more):
        a = round_("2-5", [[A, 1, []]], gold=20, lvl=4, xp=0)
        return [a, round_("2-6", [[A, 1, []], [B, 1, []]], **{"gold": 11, "lvl": 5, "xp": 0, "rolls": 2, "bench": [[C, 1, []], [A, 1, []]], **more})]

    def test_one_round_is_read_as_a_whole(self):
        t = teacher([one(1, self.pair())])
        did = t.spots["2-6"][2][0]
        buys = (shop.XP_NEXT[4] - shop.FREE_XP) // shop.XP_BUY
        self.assertEqual(did, {"buys": buys, "up": 1, "rolls": 2, "keep": 10, "spare": 1})    # the win gold came after; A is on the board
        now = t.spots["2-6"][1][0] * t.scale
        self.assertAlmostEqual(now[1], 10 + 2 * shop.ROLL + buys * shop.XP_BUY + 3)           # three units bought

    def test_games_with_cheaper_levels_teach_units_but_not_money(self):
        t = teacher([one(1, self.pair()), one(2, self.pair())], skip={"g1"})
        self.assertEqual(t.spots["2-6"][0], ["g2"])
        self.assertEqual(len(t.boards["2-6"][0]), 2)

    def test_never_taught_by_its_own_game(self):
        t = teacher([one(1, self.pair(rolls=9))] + [one(i, self.pair()) for i in range(2, 9)])
        rnd = random.Random(1)
        self.assertEqual({t.money("2-6", (4.2, 20, 1, 100, 1), "g1", rnd)["rolls"] for _ in range(60)}, {2})

    def test_wants_what_similar_boards_became(self):
        def g(i, first, then):
            return one(i, [round_("2-5", [[first, 1, []]]), round_("2-6", [[then, 3, []]])])
        t = teacher([g(i, A, B) for i in range(season.ENOUGH)] + [g(100 + i, C, D) for i in range(season.ENOUGH)], like=5)
        want = t.wants("2-5", collections.Counter({A: 1}), None)
        self.assertEqual(set(want), {B})
        self.assertAlmostEqual(want[B][0], 1)
        self.assertAlmostEqual(want[B][1], 1)


class Playing(unittest.TestCase):
    def test_level_is_bought_whole_or_not_at_all(self):
        b = bot([[A, 1, []]], lvl=5, xp=0, gold=50)
        need = shop.level_price(5, 0, 6)[0] // shop.XP_BUY
        self.assertEqual(b.buys({"buys": need - 1, "up": 1}), need)
        self.assertEqual(b.buys({"buys": need - copybot.VERSIONS[1]["over"] - 1, "up": 1}), 0)
        self.assertEqual(b.buys({"buys": 2, "up": 0}), 2)
        b.gold = shop.XP_BUY * need - 1
        self.assertEqual(b.buys({"buys": need, "up": 1}), 0)
        b.level = 10
        self.assertEqual(b.buys({"buys": 2, "up": 0}), 0)

    def test_least_wanted_is_sold_first(self):
        b = bot([[A, 1, []]])
        b.own, b.likes = collections.Counter({A: 1, B: 1, C: 1, D: 1}), {B: (.5, 0), D: (.1, 0)}
        b.fielded, gold = lambda: [A], b.gold
        b.clear(1)
        self.assertEqual(set(b.own), {A, B})
        self.assertEqual(b.gold, gold + 2)

    def test_sells_a_little_to_reach_the_copied_interest_step(self):
        def end(gold, keep):
            b = bot([[A, 1, []]], lvl=5, xp=0)
            b.gold = gold
            b.own, b.likes, b.fielded = collections.Counter({A: 1, B: 1, C: 1}), {B: (.5, 0)}, lambda: [A]
            b.finish(keep)
            return b.gold, set(b.own), b.level + b.xp
        self.assertEqual(end(19, 23), (20, {A, B}, 5))                 # one unit is enough, the least wanted
        self.assertEqual(end(22, 23), (22, {A, B, C}, 5))              # already there
        self.assertEqual(end(5, 20), (5, {A, B, C}, 5))                # too far away
        self.assertEqual(end(50 + shop.XP_BUY, 30), (50, {A, B, C}, 5 + shop.XP_BUY))
        self.assertEqual(end(50 + shop.XP_BUY, 60)[0], 50 + shop.XP_BUY)    # the copied player kept more

    def test_third_star_only_when_similar_players_had_it(self):
        b = bot([[A, 1, []]])
        b.own = collections.Counter({A: 3})
        b.likes = {A: (1, 0)}
        self.assertFalse(b.wanted(A, [A]))
        b.likes = {A: (1, .5)}
        self.assertTrue(b.wanted(A, [A]))

    def test_rivals_finished_in_different_places(self):
        g = games()
        w = season.World(g, PRICE, season.Eye(model(), {}))
        b = copybot.CopyBot(w, start([[A, 1, []]]), {"teacher": teacher(g)}, "1")
        where = [b.teach.place[d.id] for d in b.rivals]
        self.assertEqual((len(where), len(set(where))), (7, 7))

    def test_a_whole_game(self):
        g = games()
        w = season.World(g, PRICE, season.Eye(model(), {}))
        t = teacher(g)
        run = lambda c: copybot.play(w, [start([[A, 1, []], [B, 1, []]])] * 8, t, lambda f: [(c, None)] * len(f), 3)
        a, b = run(.5), run(.5)
        self.assertEqual([x.log for x in a], [x.log for x in b])
        for x in a:
            self.assertIsInstance(x, copybot.CopyBot)
            for r in x.log:
                self.assertGreaterEqual(r["gold"], 0)
                self.assertGreaterEqual(r["held"], r["off"])
                self.assertLessEqual(r["on"], 10)


class Frozen(unittest.TestCase):
    def test_version_1_does_not_change(self):
        """A change is a new version, so that the old one can still be played."""
        self.assertEqual(copybot.VERSIONS[1], {
            "change": "first copy bot", "near": 12, "scale": (.2, 8, 10, 15, 2.5),
            "more": 2, "late": 4, "save": 10, "cap": 0, "over": 3, "like": 12, "ahead": 3, "buy": .25,
            "new": .01, "third": .3, "pull": 0, "slack": 10, "hold": 2, "known": True, "pairs": False, "lobby": True})
