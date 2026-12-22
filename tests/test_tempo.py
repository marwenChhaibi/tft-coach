import unittest

from tftcoach import metatft, tempo
from tests.test_metatft import game, stage

COST = {"Big": 4, "Small": 2, "Tank": 4, "P1": 2, "P2": 3}.get


def rnd(lab, level, gold, hp, end, xp=0, rolls=0, carry="Big", stars=1, bench=(), extra=(), kind="PVP"):
    return {"round": lab, "kind": kind, "fight_level": level, "fight_gold": gold, "hp_start": hp, "hp_end": end,
            "outcome": "defeat" if end < hp else "victory", "rolls": rolls, "xp": xp,
            "xp_max": tempo.XP_NEXT[level],
            "board": [{"name": carry, "stars": stars, "items": ["a", "b", "c"]}]
            + [{"name": n, "stars": 1, "items": []} for n in extra],
            "bench": [{"name": n, "stars": 1} for n in bench]}


def play(*rounds, place=6):
    return {"me": "Me", "placement": place, "rounds": list(rounds)}


def keys(t):
    return [c["key"] for c in tempo.review(t, COST)["checks"]]


class GoldFor(unittest.TestCase):
    def test_rounds_up_to_whole_buys_and_adds_levels(self):
        self.assertEqual(tempo.gold_for(rnd("4-2", 7, 0, 90, 90, xp=28), 8), 32)
        self.assertEqual(tempo.gold_for(rnd("4-2", 7, 0, 90, 90, xp=30), 8), 32)      # 30 XP = 8 buys
        self.assertEqual(tempo.gold_for(rnd("4-2", 6, 0, 90, 90, xp=4), 8), 92)
        self.assertEqual(tempo.gold_for(rnd("4-2", 8, 0, 90, 90), 8), 0)

    def test_unknown_without_xp(self):
        r = rnd("4-2", 7, 50, 90, 90)
        del r["xp"]
        self.assertIsNone(tempo.gold_for(r, 8))


class Review(unittest.TestCase):
    def test_level_8_affordable_at_42(self):
        t = play(rnd("3-5", 7, 40, 80, 80), rnd("4-2", 7, 51, 80, 70, xp=28), rnd("4-3", 7, 54, 70, 60, xp=30),
                 rnd("4-5", 8, 20, 60, 60))
        out = tempo.review(t, COST)
        self.assertEqual([s["ok"] for s in out["steps"]], [True, False])
        self.assertEqual(out["steps"][1]["need"], 32)
        [c] = out["checks"]
        self.assertEqual((c["key"], c["hp"], c["rounds"]), ("level8", 20, ["4-2", "4-3"]))
        self.assertIn("leaves 19 gold", c["better"])
        self.assertIn("You got there at 4-5", c["detail"])

    def test_not_late_when_it_would_empty_you_unless_you_just_lost(self):
        a = play(rnd("4-1", 7, 30, 80, 80), rnd("4-2", 7, 36, 80, 70, xp=28))
        self.assertEqual(keys(a), [])
        b = play(rnd("4-1", 7, 9, 90, 80), rnd("4-2", 7, 36, 80, 70, xp=28))
        self.assertEqual(keys(b), ["level8"])

    def test_waiting_that_cost_no_health_is_not_a_mistake(self):
        self.assertEqual(keys(play(rnd("4-2", 7, 70, 80, 80, xp=28), rnd("4-3", 8, 20, 80, 60))), [])

    def test_reroll_comp_has_no_level_rule(self):
        out = tempo.review(play(rnd("3-5", 6, 55, 80, 70, carry="Small"), rnd("4-2", 6, 55, 70, 60, carry="Small")), COST)
        self.assertTrue(out["reroll"])
        self.assertEqual((out["steps"], out["checks"]), ([], []))

    def test_level_6_affordable_at_32(self):
        t = play(rnd("3-1", 5, 40, 92, 85), rnd("3-2", 5, 50, 85, 74), rnd("3-3", 5, 51, 74, 64, xp=10),
                 rnd("3-5", 6, 50, 64, 56))
        c = tempo.review(t, COST)["checks"][0]
        self.assertEqual((c["key"], c["hp"], c["rounds"]), ("level6", 21, ["3-2", "3-3"]))
        self.assertIn("leaves 30 gold", c["better"])

    def test_cheap_item_holder_next_to_a_real_carry_is_not_a_reroll(self):
        t = play(rnd("4-2", 7, 20, 80, 80, carry="Small", stars=2))
        self.assertTrue(tempo.is_reroll(t, COST))
        t["rounds"][0]["board"].append({"name": "Big", "stars": 1, "items": ["a", "b", "c"]})
        self.assertFalse(tempo.is_reroll(t, COST))
        t["rounds"][0]["board"][0]["stars"] = 3
        self.assertTrue(tempo.is_reroll(t, COST))

    def test_hold_with_a_2_star_carry_needs_two_losses(self):
        def at(first):
            return play(first, rnd("4-6", 8, 20, 50, 40, stars=2), rnd("5-1", 8, 50, 40, 25, stars=2))
        self.assertEqual(keys(at(rnd("4-5", 8, 20, 60, 60, stars=2))), [])
        self.assertEqual(keys(at(rnd("4-5", 8, 20, 60, 50, stars=2))), ["hold"])

    def test_saving_through_stage_3_is_normal(self):
        t = play(rnd("2-6", 5, 50, 100, 95), rnd("3-1", 6, 50, 95, 90), rnd("3-2", 6, 50, 90, 80))
        self.assertEqual(keys(t), [])
        for x in t["rounds"]:                              # a reroll comp rolls everything above 50
            x["board"][0]["name"], x["fight_gold"] = "Small", 80
        self.assertEqual(keys(t), ["hold"])

    def test_hold_after_a_loss_with_a_1_star_carry(self):
        t = play(rnd("4-5", 8, 20, 60, 50), rnd("4-6", 8, 20, 50, 40), rnd("5-1", 8, 50, 40, 25), place=5)
        [c] = tempo.review(t, COST)["checks"]
        self.assertEqual((c["key"], c["rounds"], c["hp"]), ("hold", ["5-1"], 15))
        self.assertIn("Big was 1-star", c["detail"])
        self.assertIn("Roll until", c["better"])
        t["rounds"][2]["board"][0]["stars"] = 2
        self.assertIn("tank", tempo.review(t, COST)["checks"][0]["better"])

    def test_pairs_after_a_loss(self):
        def at(gold=45, **kw):
            return play(rnd("3-2", 7, 20, 90, 80), rnd("3-3", 7, gold, 80, 72, xp=30, bench=("P1", "P2"), extra=("P1", "P2"), **kw))
        [c] = tempo.review(at(), COST)["checks"]
        self.assertEqual((c["key"], c["hp"]), ("pairs", 8))
        self.assertEqual(keys(at(rolls=3)), [])
        self.assertEqual(keys(at(gold=38)), [])            # rolling would push level 8 back
        t = at()
        t["rounds"][1]["bench"] = None                     # a source without a bench says nothing
        self.assertEqual(keys(t), [])

    def test_empty_game(self):
        self.assertEqual(tempo.review(play(), COST)["checks"], [])


class Overview(unittest.TestCase):
    def test_shares_split_and_reroll_games_left_out(self):
        mine = [play(rnd("3-5", 7, 40, 90, 90, rolls=2), rnd("4-2", 8, 10, 90, 90), place=2),
                play(rnd("3-5", 6, 40, 90, 90), rnd("4-2", 7, 51, 80, 70, xp=28), place=6),
                play(rnd("4-2", 6, 50, 90, 90, carry="Small"), place=1)]
        theirs = [{"player": "x", "placement": 3, "carry": "Big",
                   "rounds": [{"round": "4-2", "level": 8, "gold": 20, "rolls": 9}]},
                  {"player": "y", "placement": 1, "carry": "Small", "rounds": []}]
        o = tempo.overview(mine, theirs, COST)
        self.assertEqual((o["games"], o["you"], o["challengers"], o["players"]), (3, 2, 1, 1))
        step = {(s["level"], s["round"]): s for s in o["steps"]}
        self.assertEqual((step[8, "4-2"]["you"], step[8, "4-2"]["challengers"]), (0.5, 1.0))
        self.assertIsNone(step[6, "3-2"]["you"])
        self.assertEqual(o["eight_at_42"]["you"], {"yes": {"n": 1, "place": 2}, "no": {"n": 1, "place": 6}})
        self.assertEqual(o["rolls"], {"you": 1, "challengers": 0})
        self.assertEqual(o["checks"][0]["hit"], 1)
        self.assertEqual((o["checks"][0]["place_with"], o["checks"][0]["place_without"]), (6, 1.5))

    def test_nothing_recorded(self):
        o = tempo.overview([], [], COST)
        self.assertEqual((o["games"], o["you"], o["challengers"]), (0, 0, 0))


class Recording(unittest.TestCase):
    def test_timeline_keeps_xp_and_bench(self):
        s = stage("4-2", "PVP", 51, 7, 28, 60, 80, 70, 1, ["DA_Ahri19"], "defeat", "Foe")
        s["bench"] = {"bench_pieces": {"cell_1": {"name": "DA_Sett19", "level": "2"}, "cell_2": None}}
        t = metatft.to_timeline(game(stages=[s, dict(s, bench=None, match_info=dict(
            s["match_info"], round_type={"stage": "4-3", "type": "PVP", "name": "x"}))]))
        a, b = t["rounds"]
        self.assertEqual((a["xp"], a["xp_max"], a["bench"]), (28, 60, [{"name": "DA_Sett19", "stars": 2}]))
        self.assertIsNone(b["bench"])


if __name__ == "__main__":
    unittest.main()
