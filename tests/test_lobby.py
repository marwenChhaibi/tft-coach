import unittest

from tftcoach import lobby

COST = {"X": 4, "Y": 4, "Z": 2, "T": 1}.get


def u(uid, stars=1, items=()):
    return {"id": uid, "stars": stars, "items": list(items)}


def player(name, place, final, stages=None, level=8):
    return {"name": name, "placement": place, "final": final, "level": level, "traits": None,
            "stages": stages or {}}


def game(players, mid="m", me="me"):
    return {"match_id": mid, "set": 19, "me": me, "source": "metatft", "players": players}


def contested_games(n_free=5, n_shared=5):
    """You carry X. In n_free games nobody else holds X at 3-2 (you place 2); in n_shared two others do (6)."""
    gs = []
    for i in range(n_free + n_shared):
        shared = i >= n_free
        mine = player("me", 6 if shared else 2, [u("X", 2, ["a", "b", "c"]), u("T")],
                      {"3-2": {"board": [u("X"), u("T", 2)], "level": 6}})
        others = []
        for k, place in enumerate((1, 3, 4) if not shared else (1, 2, 3)):
            board32 = [u("Y"), u("X")] if shared and k < 2 else [u("Y"), u("Z", 2)]
            others.append(player(f"p{k}", place, [u("Y", 2, ["a", "b"]), u("Z", 2)],
                                 {"3-2": {"board": board32, "level": 7}}))
        gs.append(game([mine, *others], mid=f"m{i}"))
    return gs


class Boards(unittest.TestCase):
    def test_carry_most_items_then_stars_then_cost(self):
        self.assertEqual(lobby.carry([u("Z", 3, ["a"]), u("X", 1, ["a", "b"])], COST), "X")
        self.assertEqual(lobby.carry([u("Z", 1, ["a"]), u("X", 1, ["a"])], COST), "X")   # cost breaks the tie
        self.assertIsNone(lobby.carry([u("X"), u("Y")], COST))

    def test_value_and_two_stars(self):
        b = [u("X", 2), u("T", 1), u("Q", 3)]          # Q has no known cost
        self.assertEqual(lobby.board_value(b, COST), 4 * 3 + 1)
        self.assertEqual(lobby.two_stars(b), 2)

    def test_stage_falls_back_to_the_same_stage(self):
        p = player("a", 1, [], {"4-2": {"board": [u("X")], "level": 8}, "3-7": {"board": [], "level": 7}})
        self.assertEqual(lobby.stage_of(p, "4-5")["level"], 8)
        self.assertEqual(lobby.stage_of(p, "3-2"), None)


def piece(name, stars=1, *items):
    d = {"name": name, "level": stars, "cell": "c"}
    for i, it in enumerate(items, 1):
        d[f"item_{i}"] = it
    return d


class Sources(unittest.TestCase):
    def test_costs_from_rarity(self):
        rarity = {"A": 0, "B": 3, "C": 3, "D": 6, "E": 0}
        self.assertEqual(lobby.costs_from_rarity(rarity, {"A": 1, "B": 4, "X": 2}), {"C": 4, "E": 1})

    def timeline(self):
        return {"me": "me", "match_id": "EUW1_1", "set": 19,
                "boards": {"3-2": {"me": [piece("DA_18_X", 1, "a")], "foe": [piece("DA_Y19", 2)]},
                           "4-1": {"me": [piece("DA_18_X", 2, "a", "b")], "foe": [piece("DA_Y19", 2, "a")]},
                           "5-1": {"me": [piece("DA_18_X", 2, "a", "b", "c")]}},
                "final": {"me": 1, "foe": 2},
                "rounds": [{"round": "3-2", "lobby": {"me": {"level": 6}, "foe": {"level": 7}}},
                           {"round": "4-1", "lobby": {"me": {"level": 7}, "foe": {"level": 8}}},
                           {"round": "5-1", "lobby": {"me": {"level": 8}}}]}

    def test_from_timeline(self):
        g = lobby.from_timeline(self.timeline(), norm=lambda x: x.replace("DA_18_X", "DA_X19"))
        me, foe = g["players"]
        self.assertEqual((me["name"], me["placement"], foe["placement"]), ("me", 1, 2))
        self.assertEqual(me["final"], [u("DA_X19", 2, ["a", "b", "c"])])
        self.assertEqual(me["level"], 8)
        self.assertEqual(foe["final"], [u("DA_Y19", 2, ["a"])])     # gone after 4-1: its last board
        self.assertEqual(foe["level"], 8)
        self.assertEqual(lobby.stage_of(foe, "3-2"), {"board": [u("DA_Y19", 2)], "level": 7})
        self.assertIsNone(lobby.from_timeline({**self.timeline(), "boards": {}}))

    def test_from_timeline_end_boards_win(self):
        t = {**self.timeline(), "end_boards": {"foe": [piece("DA_Y19", 3, "a", "b")]}}
        foe = lobby.from_timeline(t)["players"][1]
        self.assertEqual(foe["final"], [u("DA_Y19", 3, ["a", "b"])])   # the end-of-game board, not 4-1
        self.assertIn("4-1", foe["stages"])

    def test_from_riot_and_merge(self):
        raw = {"metadata": {"match_id": "EUW1_1"}, "info": {"tft_set_number": 19, "participants": [
            {"puuid": "P1", "riotIdGameName": "me", "placement": 1, "level": 9,
             "units": [{"character_id": "DA_X19", "tier": 3, "itemNames": ["a"]}],
             "traits": [{"name": "T1", "num_units": 4, "style": 2, "tier_current": 2},
                        {"name": "T0", "num_units": 1, "style": 0, "tier_current": 0}]},
            {"puuid": "P2", "riotIdGameName": "foe", "placement": 2, "level": 8, "units": [], "traits": []}]}}
        r = lobby.from_riot(raw, "P1")
        self.assertEqual(r["me"], "me")
        self.assertEqual(r["players"][0]["traits"], [{"id": "T1", "units": 4, "style": 2}])
        self.assertIsNone(lobby.from_riot(raw, "nobody"))
        m = lobby.merge(lobby.from_timeline(self.timeline()), r)
        me = m["players"][0]
        self.assertEqual((m["source"], me["level"], me["final"]), ("metatft+riot", 9, [u("DA_X19", 3, ["a"])]))
        self.assertIn("3-2", me["stages"])                          # stage boards kept

    def test_find_me(self):
        rows = [("m1", "A", 1), ("m1", "B", 2), ("m2", "A", 4), ("m2", "B", 3)]
        self.assertEqual(lobby.find_me(rows, {"m1": 1, "m2": 4}), "A")
        self.assertIsNone(lobby.find_me(rows, {}))


class Analyse(unittest.TestCase):
    def test_contest_buckets_and_rule(self):
        b = lobby.contest(contested_games(), COST)
        you = b["3-2"]["you"]
        self.assertEqual((you["0"]["games"], you["0"]["avg_place"]), (5, 2.0))
        self.assertEqual((you["2+"]["games"], you["2+"]["avg_place"]), (5, 6.0))
        self.assertEqual(b["3-2"]["your_games_from_stage_boards"], 10)
        # baseline: Y is held by every other player at 3-2, so their boards sit in 2+
        self.assertEqual(b["3-2"]["everyone"]["2+"]["games"], 30 + 5)
        rule = lobby.contest_rule(b, "Kai'Sa")
        self.assertEqual((rule["stage"], rule["compared"], rule["cost_places"]), ("3-2", ["0", "2+"], 4.0))
        self.assertIn("you average 6.0 against 2.0", rule["text"])
        self.assertIn("pivot at 3-2 to Kai'Sa", rule["text"])

    def test_small_gap_is_no_pivot(self):
        b = lobby.contest(contested_games(), COST)
        b["3-2"]["you"]["2+"]["avg_place"] = 2.3              # 0.3 of a place: under PIVOT_MIN
        rule = lobby.contest_rule(b, "Kai'Sa")
        self.assertEqual(rule["cost_places"], 0.3)
        self.assertNotIn("pivot", rule["text"])
        self.assertIn("barely", rule["text"])
        self.assertIn("Stay on your comp", rule["text"])

    def test_rule_needs_five_games_each(self):
        rule = lobby.contest_rule(lobby.contest(contested_games(5, 4), COST))
        self.assertIsNone(rule["text"])
        self.assertEqual(rule["counts"]["3-2"], {"0": 5, "1": 0, "2+": 4})

    def test_open_and_crowded(self):
        out = lobby.analyse(contested_games(), challenger={"X": {"games": 5, "avg_place": 3.0, "top4_rate": 0.8}},
                            diamond={"Y": {"games": 100, "avg_place": 4.0, "top4_rate": 0.6}}, cost=COST)
        self.assertEqual((out["games"], out["players"], out["stage_games"]), (10, 40, 10))
        x = out["open_comps"][0]
        self.assertEqual((x["carry"], x["strength_from"], x["lobby_play_rate"], x["your_factor"], x["score"]),
                         ("X", "challenger", 0.0, 0.5, 0.4))
        y = out["crowded_comps"][0]
        self.assertEqual((y["carry"], y["lobby_play_rate"], y["score"], y["strength_from"]), ("Y", 1.0, 0.0, "diamond"))
        meta = out["lobby_meta"][0]
        self.assertEqual((meta["carry"], meta["games"], meta["play_rate"]), ("Y", 30, 1.0))
        self.assertIn("pivot at 3-2 to X", out["contest"]["rule"]["text"])

    def test_a_comp_is_open_or_crowded_never_both(self):
        gs = contested_games()
        for g in gs:                                   # p1 finishes on Z, p0 and p2 on Y
            for k, p in enumerate(g["players"][1:]):
                if k % 2:
                    p["final"] = [u("Z", 2, ["a", "b"]), u("T")]
        out = lobby.analyse(gs, challenger={}, cost=COST, top=1,
                            diamond={"Y": {"games": 100, "avg_place": 3.0, "top4_rate": 1.0},
                                     "Z": {"games": 100, "avg_place": 4.0, "top4_rate": 0.3}})
        self.assertEqual([r["carry"] for r in out["crowded_comps"]], ["Y"])     # the most played
        self.assertEqual([r["carry"] for r in out["open_comps"]], ["Z"])        # Y scores higher but is crowded

    def test_beat_you(self):
        out = lobby.beat_you(contested_games(), COST)
        self.assertEqual(out["games"], 10)
        y = out["comps"][0]
        self.assertEqual((y["carry"], y["times_above_you"]), ("Y", 5 * 1 + 5 * 3))
        st = out["stages"]["3-2"]
        self.assertEqual(st["you"]["level"], 6.0)
        self.assertEqual(st["above_you"]["level"], 7.0)
        self.assertEqual(st["difference"]["level"], 1.0)
        self.assertIsNone(st["difference"]["two_stars"] if st["you"]["two_stars"] is None else None)

    def test_game_view(self):
        g = contested_games()[-1]
        v = lobby.game_view(g, COST, unit=lambda x: {"id": x, "name": x.lower()})
        me = next(p for p in v["players"] if p["you"])
        self.assertEqual((v["your_carry"], me["carry_name"], me["board_value"]), ("X", "x", 12 + 1))
        self.assertEqual([p["contested_with_you"] for p in v["players"]], [True, True, False, False])
        self.assertEqual([p["contested_by"] for p in v["players"]], [["carry"], ["carry"], [], []])
        self.assertEqual(v["compared_with"], "p0")
        self.assertEqual(v["timeline"][0]["round"], "3-2")
        self.assertEqual(v["timeline"][0]["them"]["level"], 7)

    def _shared(self, mine, theirs):
        """How a rival with another carry, holding `theirs`, is marked against your end board `mine`."""
        me = player("me", 2, [u(x, 2, ["a", "b"] if x == mine[0] else ()) for x in mine])
        rival = player("r", 1, [u("OTHER", 2, ["a", "b", "c"]), *(u(x) for x in theirs)])
        v = lobby.game_view(game([me, rival]), COST)
        p = v["players"][0]
        return p["contested_with_you"], p["contested_by"], [x["id"] for x in p["shared_units"]], v["your_units"]

    def test_contested_by_shared_units(self):
        self.assertEqual(self._shared("ABCDEFGH", "HBCDEF"), (True, ["units"], list("BCDEFH"), 8))
        self.assertEqual(self._shared("ABCDEFGH", "BCDE")[0], True)          # exactly half
        self.assertEqual(self._shared("ABCDEFGHI", "BCDE")[:2], (False, []))  # 4 of 9 is under half
        self.assertEqual(self._shared("ABCDE", "BCD")[:2], (False, []))       # over half, but only 3 units
        self.assertEqual(self._shared("ABBBCDEFG", "BBBCD")[:3], (False, [], list("BCD")))  # copies count once


if __name__ == "__main__":
    unittest.main()
