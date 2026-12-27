"""The walkthrough of one finished game, on made-up games."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tftlab import choice, join, offers, rolls, shop, walk

from .test_join import UNITS, read, side, world, world_of

OFF = {r: {"level": .2, "gold": 14., "rolls": 3.} for r in join.ROUNDS}


def spots(n, players, did, level=7, gold=45):
    return [{"level": level, "gold": gold, "choice": did, "player": f"{did}{i % players}"} for i in range(n)]


def there(*some):
    return walk.similar([x for v in some for x in v], {"level": 7, "gold": 41})


class Similar(unittest.TestCase):
    def test_only_the_same_level_and_ten_of_gold_count(self):
        out = there(spots(30, 10, "roll"), spots(5, 5, "save"), spots(50, 10, "level", level=8), spots(50, 10, "level", gold=39), spots(50, 10, "level", gold=50))
        self.assertEqual((out["games"], out["players"], out["most"]), (35, 15, "roll"))
        self.assertEqual(out["did"], {"level": 0, "roll": 30, "both": 0, "save": 5})

    def test_nobody_there(self):
        out = there(spots(50, 10, "level", level=8))
        self.assertEqual((out["games"], out["enough"], out["clear"]), (0, False, False))
        self.assertEqual(walk.word(out, "level"), "can't say")


class Word(unittest.TestCase):
    def test_clear_habit(self):
        out = there(spots(70, 12, "roll"), spots(30, 12, "level"))
        self.assertEqual([walk.word(out, c) for c in choice.CHOICES], ["unusual", "usual", "unusual", "unusual"])

    def test_just_below_seventy_never_says_unusual(self):
        out = there(spots(69, 12, "roll"), spots(31, 12, "level"))
        self.assertEqual([walk.word(out, c) for c in choice.CHOICES], ["can't say", "usual", "can't say", "can't say"])

    def test_too_few_games_or_players_says_nothing_even_for_the_commonest(self):
        for some in (spots(29, 12, "roll"), spots(40, 9, "roll")):
            self.assertEqual({walk.word(there(some), c) for c in choice.CHOICES}, {"can't say"})

    def test_two_choices_equally_common_are_both_usual(self):
        out = there(spots(40, 12, "roll"), spots(40, 12, "level"))
        self.assertEqual([walk.word(out, c) for c in choice.CHOICES], ["usual", "usual", "can't say", "can't say"])


class Game(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        games, raws = world(n=80)
        whole = [g for g in games if not any(isinstance(s, str) for s in walk.rebuilt(g, offers.shops(raws[g["id"]]), UNITS).values())]
        cls.mine = dict(whole[0], player="me")
        cls.raws, cls.games = raws, [g for g in games if g is not whole[0]]
        cls.opened = {i: offers.shops(r) for i, r in raws.items()}
        cls.data = read(cls.games, raws)[0]

    def test_newest_whole_game_by_date_alone(self):
        old = dict(self.mine, id="old", ended=1, place=1)
        new = dict(self.mine, id="new", ended=5, place=8)
        cut = dict(self.mine, id="cut", ended=9, rounds=[r for r in self.mine["rounds"] if r["r"] != "4-5"])
        shops = {i: self.opened[self.mine["id"]] for i in ("old", "new", "cut")}
        for some in ([old, new, cut], [cut, new, old]):
            g, here, over = walk.newest(some, shops, UNITS)
            self.assertEqual((g["id"], list(here), sum(over.values())), ("new", list(join.ROUNDS), 1))
        self.assertIn("4-5: round not in the recording", next(iter(over)))
        self.assertEqual(walk.newest([dict(new, place=1), dict(old, place=8)], shops, UNITS)[0]["id"], "new")
        with self.assertRaises(SystemExit):
            walk.newest([cut], shops, UNITS)

    def test_unsure_experience_is_not_a_whole_round(self):
        rounds = [dict(r, xp=r["xp"] + (r["r"] == "3-2")) for r in self.mine["rounds"]]
        self.assertEqual(walk.rebuilt(dict(self.mine, rounds=rounds), self.opened[self.mine["id"]], UNITS)["3-2"], "unsure experience")

    def out(self, does="both", **more):
        here = walk.rebuilt(self.mine, self.opened[self.mine["id"]], UNITS)
        return walk.walk(self.mine, here, self.data, world_of(side(does, n=2), side(), loot=3), OFF)

    def test_plan_shows_only_what_it_may(self):
        rows = {r["round"]: r for r in self.out()}
        self.assertEqual(list(rows), list(join.ROUNDS))
        self.assertEqual({r: tuple(v["plan"]) for r, v in rows.items()}, walk.USE)
        self.assertEqual((rows["3-5"]["plan"], "rolls" in rows["3-2"]["plan"]), ({}, False))
        self.assertNotIn("place", json.dumps(self.out()))

    def test_a_plan_that_saves_keeps_its_gold_and_level(self):
        for v in self.out("save"):
            if v["plan"]:
                self.assertEqual(v["plan"]["gold"], (v["read by the parts"]["gold"] + 3, 14.))
                self.assertEqual(v["plan"]["level"], (v["had"]["level"], .2))

    def test_the_gold_shown_counts_a_win_once_and_pays_a_streak_after_monsters(self):
        def shown(kind, won, streak):
            game = {"rounds": [{"r": "4-1", "kind": kind, "won": won, "gold": 40, "hp1": 50}, {"r": "4-2", "hp0": 48, "gold": 0}]}
            with rolls.at("4-2"):
                return walk.found(game, {"streak": streak, "health": 50})
        self.assertEqual(shown("PVP", True, 1), {"gold": 40 + 5 + 4 + shop.streak_gold(1), "health": 48})
        self.assertEqual(shown("PVP", False, -1)["gold"], 49 + shop.streak_gold(-1))
        self.assertGreater(shop.streak_gold(5), 0)
        self.assertEqual(shown("PVE", True, 5)["gold"], 49 + shop.streak_gold(5))

    def test_what_the_parts_went_by_is_kept_next_to_it(self):
        here = walk.rebuilt(self.mine, self.opened[self.mine["id"]], UNITS)
        before = {b["r"]: a["gold"] for a, b in zip(self.mine["rounds"], self.mine["rounds"][1:])}
        for v in self.out():
            x = here[v["round"]]["x"]
            self.assertEqual(v["read by the parts"], {"gold": x["gold"], "health": x["health"]})
            self.assertEqual(v["had"]["gold"], before[v["round"]] + shop.income(before[v["round"]], x["streak"]))
            self.assertEqual(v["same ten of gold"], v["had"]["gold"] // 10 == x["gold"] // 10)

    def test_what_was_done_comes_from_the_recording(self):
        at = {r["r"]: r for r in self.mine["rounds"]}
        for v in self.out():
            r = at[v["round"]]
            self.assertEqual(v["end"], {"level": r["lvl"], "gold": r["gold"], "rolls": r["rolls"]})
            self.assertEqual(v["did"] in ("roll", "both"), r["rolls"] > 0)
            self.assertEqual(sum(v["challengers"]["did"].values()), v["challengers"]["games"])

    def test_own_games_must_not_be_learned_from(self):
        here = walk.rebuilt(self.mine, self.opened[self.mine["id"]], UNITS)
        for g in (dict(self.mine, player=self.games[0]["player"]), dict(self.mine, id=self.games[0]["id"])):
            with self.assertRaises(SystemExit):
                walk.walk(g, here, self.data, world_of(side(), side()), OFF)

    def test_misses_are_the_plans_not_the_tables(self):
        result = {"rounds": {r: {k: {"average miss": [1, 2]} for k in join.NUMBERS} for r in join.ROUNDS}}
        self.assertEqual(walk.misses(result)["4-1"], {"level": 1, "gold": 1, "rolls": 1})


class Locked(unittest.TestCase):
    def test_a_locked_recording_is_dropped_by_its_date_before_it_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("a", "b"):
                (Path(d) / name).write_bytes(name.encode())
            both = {b"a": {"datetime": 5000, "k": "open"}, b"b": {"datetime": 10000, "k": "locked"}}
            seen = []
            with mock.patch.object(walk.metatft, "decode", both.get), mock.patch.object(walk.names, "Hasher"), \
                    mock.patch.object(walk.lock, "manifest", return_value={"stores": {"mine": {"from": 10}}}), \
                    mock.patch.object(walk.fights, "compact", side_effect=lambda g, *_: seen.append(g["k"]) or {"id": "x", "rounds": []}):
                self.assertEqual(list(walk.recordings(d, d, {"x": {"rounds": []}})), ["x"])
            self.assertEqual(seen, ["open"])


if __name__ == "__main__":
    unittest.main()
