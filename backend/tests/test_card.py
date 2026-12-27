"""/api/card/plan, last-game and progress (tft-card/docs/API.md)."""
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import card, habit, periods, state
from app.main import create_app

from . import fixtures_api as fx

DEC20 = periods._utc(2026, 12, 20) + 12 * 3600
LAB = Path(__file__).resolve().parents[2] / "lab" / "tftlab" / "patches.py"
ENVELOPE = {"patch", "period", "period_from", "generated_at", "data_through", "model", "trust", "sample", "range",
            "source", "payload"}
BOARD = [("DA_D19", 2, [fx.IE, fx.GS]), ("DA_E19", 1, [])]
PRICES = [fx.piece("DA_D19", price=4), fx.piece("DA_E19", price=1)]


def cost(u):
    return {"DA_D19": 4, "DA_E19": 1, "DA_A19": 1}.get(u)


def timeline(levels, board=BOARD, ended=DEC20, place=3, mid="EUW1_1"):
    """levels: {round: (level, gold left, xp held)} from 3-1 to 4-2; every level costs 20 XP."""
    t = fx.game(mid, place, ended, "TFTSet19", board, PRICES)
    keep = next(r for r in t["rounds"] if r["round"] == "3-2")
    t["rounds"] = [r for r in t["rounds"] if r["round"] < "3-1"]
    for lab in ("3-1", "3-2", "3-3", "3-5", "3-6", "3-7", "4-1", "4-2"):
        level, gold, xp = levels.get(lab, (6, 0, 0))
        t["rounds"].append({**keep, "round": lab, "fight_level": level, "fight_gold": gold, "xp": xp, "xp_max": 20})
    return t


class TestPeriods(unittest.TestCase):
    @unittest.skipUnless(LAB.exists(), "lab/ is not in this image")
    def test_same_as_the_lab_table(self):
        spec = importlib.util.spec_from_file_location("patches", LAB)
        lab = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lab)
        self.assertEqual([r[:5] for r in lab.TABLE], list(periods.TABLE))
        self.assertEqual((lab.SET, lab.NEXT, lab.MAX_GAME), (periods.SET, periods.NEXT, periods.MAX_GAME))
        for ts in range(periods._utc(2026, 11, 29), periods._utc(2027, 1, 9), 1800):
            a, b = lab.stamp(19, ts), periods.at(19, ts)
            self.assertEqual(a["uncertain"], bool(b["why"]), ts)
            if not a["uncertain"]:
                self.assertEqual((a["patch"], a["period"]), (b["patch"], b["period"]), ts)

    def test_other_set_or_later_patch_is_not_named_as_sure(self):
        self.assertTrue(periods.at(20, DEC20)["why"])
        self.assertTrue(periods.at(19, periods._utc(2027, 1, 7))["why"])


RICH = {"3-1": (5, 50, 0), "3-2": (6, 0, 0), "3-6": (6, 50, 0), "3-7": (7, 0, 0), "4-1": (7, 50, 0), "4-2": (8, 0, 0)}


class TestHabit(unittest.TestCase):
    def habit(self, levels, **kw):
        return habit.of_game(timeline(levels, **kw), cost)

    def results(self, levels, **kw):
        return [c["result"] for c in self.habit(levels, **kw)["chances"]]

    def test_every_level_in_the_agreed_shape(self):
        self.assertEqual(self.habit({**RICH, "3-7": (6, 0, 0)}), {
            "id": "level-on-time", "counted": True, "why_not": None, "chances": [
                {"level": 6, "by": "3-2", "result": "taken", "round": "3-2"},
                {"level": 7, "by": "3-7", "result": "missed", "round": "3-7"},
                {"level": 8, "by": "4-2", "result": "taken", "round": "4-2"}]})

    def test_ten_gold_must_stay(self):
        # 20 XP to go, 2 are free: 5 buys, 20 gold. 23 held + 2 interest + 5 income - 20 = 10
        self.assertEqual(self.results({"3-1": (5, 23, 0), "3-2": (5, 0, 0)})[0], "missed")
        self.assertEqual(self.results({"3-1": (5, 22, 0), "3-2": (5, 0, 0)})[0], "no_chance")
        self.assertEqual(self.results({"3-1": (5, 22, 0), "3-2": (6, 0, 0)})[0], "no_chance")     # bought anyway
        self.assertEqual(self.results({"3-1": (5, 19, 2), "3-2": (5, 0, 0)})[0], "no_chance")     # 16 XP: 16 gold, 9 stay
        self.assertEqual(self.results({"3-1": (5, 20, 2), "3-2": (5, 0, 0)})[0], "missed")
        self.assertEqual(habit.gold_left({"fight_gold": 90, "xp": 19, "xp_max": 20}), 100)        # interest stops at 5

    def test_early_or_two_levels_behind_is_no_chance(self):
        self.assertEqual(self.results({"3-1": (6, 50, 0), "3-2": (6, 50, 0)})[0], "no_chance")
        self.assertEqual(self.results({"3-1": (4, 90, 0), "3-2": (4, 90, 0)})[0], "no_chance")
        # the gold was there at 3-5 and gone at 3-6: only the round just before is looked at
        self.assertEqual(self.results({"3-5": (6, 90, 0), "3-6": (6, 0, 0), "3-7": (6, 0, 0)})[1], "no_chance")

    def test_reroll(self):
        def board(copies):
            return [("DA_E19", 2, [])] * (copies // 3) + [("DA_E19", 1, [])] * (copies % 3) + [("DA_D19", 3, [])]
        self.assertEqual(self.habit(RICH, board=board(6)),
                         {"id": "level-on-time", "counted": False, "why_not": "reroll", "chances": []})
        self.assertEqual(self.results(RICH, board=board(5)), ["taken"] * 3)       # nine copies of a 4-cost do not count
        t = timeline(RICH, board=board(5))
        next(r for r in t["rounds"] if r["round"] == "3-6")["bench"] = [{"name": "DA_E19", "stars": 1}]
        self.assertEqual([c["result"] for c in habit.of_game(t, cost)["chances"]], ["taken", "no_chance", "taken"])

    def test_not_recorded_is_never_missed(self):
        t = timeline({})
        for r in t["rounds"]:
            r.pop("xp"), r.pop("xp_max")
        self.assertEqual(habit.of_game(t, cost)["why_not"], "no_data")
        t = timeline({**RICH, "3-2": (5, 50, 0)})
        t["rounds"] = [r for r in t["rounds"] if r["round"] not in ("3-2", "4-2")]
        self.assertEqual([c["result"] for c in habit.of_game(t, cost)["chances"]], ["no_chance", "taken", "no_chance"])
        self.assertEqual(self.results({**RICH, "3-1": (5, None, 0)})[0], "no_chance")

    def test_only_ranked_games(self):
        for queue in ("1090", 1090, None):
            self.assertEqual(habit.of_game({**timeline(RICH), "queue_type": queue}, cost)["why_not"], "not_standard")
        self.assertTrue(habit.of_game({**timeline(RICH), "queue_type": 1100}, cost)["counted"])


class TestRange(unittest.TestCase):
    def wide(self, games):
        r = habit.rate_range(games)
        k, n = sum(k for k, _ in games), sum(n for _, n in games)
        low, high = habit.wilson(k / n, n)
        self.assertLessEqual(r["low"], round(low, 3))
        self.assertGreaterEqual(r["high"], round(high, 3))
        self.assertTrue(0 <= r["low"] <= k / n <= r["high"] <= 1, r)
        return r

    def test_plain_wilson_when_games_do_not_differ_more(self):
        self.assertEqual(self.wide([(1, 1)] * 5 + [(0, 1)] * 5), {"low": 0.237, "high": 0.763})     # a known value
        self.assertEqual(self.wide([(1, 2)] * 5), {"low": 0.237, "high": 0.763})   # more alike than chance: no bonus

    def test_wider_when_chances_go_together(self):
        together, mixed = self.wide([(3, 3), (0, 3)] * 4), self.wide([(1, 1), (0, 1)] * 12)
        self.assertLess(together["low"], mixed["low"])
        self.assertGreater(together["high"], mixed["high"])

    def test_edges(self):
        self.assertEqual(self.wide([(2, 2)] * 5), {"low": 0.722, "high": 1.0})
        self.assertEqual(self.wide([(0, 2)] * 5), {"low": 0.0, "high": 0.278})
        self.assertEqual(self.wide([(3, 3)]), {"low": 0.207, "high": 1.0})         # one game counts as one chance
        self.wide([(1, 3)])
        self.wide([(1, 1), (0, 3)])
        self.assertIsNone(habit.rate_range([]))
        self.assertIsNone(habit.rate_range([(0, 0)] * 3))
        self.assertEqual(habit.rate_range([(3, 3), (0, 0)]), habit.rate_range([(3, 3)]))


class TestCard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def state(self, games):
        for t in games:
            t["set_n"], t["set_from"] = 19, "recorder"
        return state.State(games, self.dir, store={})

    def games(self, n=6, ended=DEC20):
        return [timeline({"3-1": (5, 30, 0), "3-2": (6 if i else 5, 30, 0), "3-7": (7, 20, 0),
                          "4-2": (7, 0, 0)}, ended=ended + i * 3600, mid=f"EUW1_{i}",
                         place=1 + i % 4) for i in range(n)]

    def test_plan_states_facts_and_no_advice(self):
        old = timeline({}, ended=periods._utc(2026, 12, 10), mid="EUW1_old")
        a = card.plan(self.state(self.games() + [old]), DEC20 + 86400)
        self.assertEqual(set(a), ENVELOPE)
        self.assertEqual((a["patch"], a["period"], a["period_from"], a["trust"]), ("19.2", "19.2b", "2026-12-18", "learning"))
        self.assertEqual(a["sample"], {"games": 6, "players": 1})          # the game of 19.1 is not counted
        self.assertEqual(a["data_through"], "2026-12-20")
        line = next(x for x in a["payload"]["table"] if x["when"] == "At 3-2")
        self.assertIn("level 6 in your top-4 games on 19.2b (5 of 6), in the middle 30 gold left", line["fact"])
        for x in a["payload"]["table"] + [a["payload"]["focus_habit"]]:
            self.assertIsNone(x["do"])
        self.assertTrue(all(x["gap_places"] is None and x["trust"] == "learning" for x in a["payload"]["table"]))
        self.assertEqual(a["payload"]["focus_habit"]["id"], "level-on-time")
        self.assertIn("5 of 6 chances on 19.2b", a["payload"]["focus_habit"]["fact"])

    def test_few_games_give_no_line(self):
        a = card.plan(self.state(self.games(4)), DEC20 + 86400)
        self.assertEqual(a["payload"]["table"], [])

    def test_plan_stays_on_and_says_so_when_the_new_patch_has_no_date(self):
        after = periods._utc(*periods.NEXT) + 86400
        known = periods._window(*periods.TABLE[-1][2:])[1] + 86400      # games of the last patch in the table
        games, new = self.games(ended=known), timeline(RICH, ended=after - 3600, mid="EUW1_new")
        sure, a = card.plan(self.state(games), known + 86400), card.plan(self.state(games + [new]), after)
        self.assertEqual(set(a), ENVELOPE)                       # one more field and the card refuses the answer
        self.assertEqual((a["trust"], a["model"]["name"]), ("learning", "own games, patch not confirmed"))
        self.assertEqual(a["payload"], sure["payload"])          # the new game is not counted under the old name
        self.assertNotIn("not confirmed", sure["model"]["name"])

    def test_plan_of_a_set_without_a_table_is_off(self):
        s = self.state(self.games())
        s.newest_set = lambda shown=False: 20
        self.assertEqual((card.plan(s, DEC20)["trust"], card.plan(s, DEC20)["missing"]),
                         ("off", "the patch dates of this set are not entered yet"))
        s.games_of = lambda *a, **k: s.games
        self.assertEqual(card.progress(s, DEC20)["trust"], "off")

    def test_plan_without_a_game_on_this_patch(self):
        a = card.plan(self.state([timeline({}, ended=periods._utc(2026, 12, 10))]), DEC20)
        self.assertEqual((a["trust"], a["missing"]), ("off", "no finished game on 19.2b yet"))
        self.assertRegex(a["data_through"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(card.plan(self.state([]), DEC20)["trust"], "off")

    def test_last_game(self):
        gs = self.games()
        last = gs[-1]["rounds"][-1]
        last.update(win_chance=0.61234, outcome="defeat", hp_end=0, fight_gold=None)
        last["lobby"] = {**last["lobby"], "Me": {"hp": -4, "level": 7, "rank": 5}}
        s = self.state(gs)
        a = card.last_game(s, DEC20 + 86400)
        p = a["payload"]
        self.assertEqual(set(a), ENVELOPE)
        self.assertEqual((p["match_id"], p["place"], p["moments"]), (s.games_of(19)[0]["match_id"], 2, []))
        self.assertEqual(p["habit"], {"id": "level-on-time", "counted": True, "why_not": None, "chances": [
            {"level": 6, "by": "3-2", "result": "taken", "round": "3-2"},
            {"level": 7, "by": "3-7", "result": "no_chance"}, {"level": 8, "by": "4-2", "result": "no_chance"}]})
        self.assertEqual(p["rounds"][-1], {"round": "4-2", "health": 0, "level": 7, "gold": None, "board_cost": 13,
                                           "board_score": None, "lobby_rank": 5, "fight_odds_metatft": 0.612,
                                           "won": False})
        self.assertTrue(all(re.fullmatch(r"\d-\d", r["round"]) for r in p["rounds"]))

    def test_unpriced_board_and_thin_lobby_stay_empty(self):
        r = {"round": "2-1", "hp_end": 90, "fight_level": 4, "board": [{"name": "DA_new", "stars": 1}],
             "lobby": {"Me": {"hp": 90, "rank": 0}, "P2": {"hp": 80, "rank": 0}}}
        a = card._round(r, "Me", cost)
        self.assertEqual((a["board_cost"], a["lobby_rank"], a["fight_odds_metatft"], a["won"]), (None, None, None, None))

    def test_free_pieces_and_forms(self):
        r = {"round": "4-1", "hp_end": 50, "fight_level": 7, "board": [
            {"name": "DA_D19", "stars": 2}, {"name": "DA_3StarPyke_InfernalIdol", "stars": 1},
            {"name": "DA_OceanSong19_Bongos", "stars": 1}]}
        self.assertEqual(card._round(r, "Me", cost)["board_cost"], 12)
        s = self.state(self.games())
        s.costs["DA_Seraphine19_Indie"] = 2
        self.assertEqual(card._cost(s, 19)("DA_SeraphineSuperstar19"), 2)

    def test_last_game_around_a_patch_change_is_off(self):
        a = card.last_game(self.state([timeline({}, ended=periods._utc(2026, 12, 18) + 3600)]), DEC20)
        self.assertEqual((a["trust"], a["payload"]), ("off", None))
        self.assertIn("19.2 to 19.2b", a["missing"])

    def test_progress(self):
        gs = [timeline(RICH if i % 2 else {**RICH, "3-7": (6, 0, 0)}, ended=DEC20 - (22 - i) * 86400, mid=f"EUW1_{i}")
              for i in range(23)]
        gs[3]["queue_type"] = "1090"
        for r in gs[5]["rounds"]:
            r["xp"] = None
        s = self.state(gs)
        a = card.progress(s, DEC20 + 86400)
        self.assertEqual(set(a), ENVELOPE)
        self.assertEqual((a["trust"], a["range"], a["sample"]), ("learning", None, {"games": 21, "players": 1}))
        self.assertIn("not a skill score", a["model"]["name"])
        p = a["payload"]
        self.assertEqual(set(p), {"habit", "blocks", "left_out", "target"})
        self.assertEqual((p["habit"], p["left_out"], p["target"]),
                         ("level-on-time", {"reroll": 0, "not_standard": 1, "no_data": 1}, 0.69))
        first, last = p["blocks"]
        self.assertEqual({k: v for k, v in first.items() if k != "range"},
                         {"games": 20, "from": "2026-11-28", "to": "2026-12-19", "chances": 60, "taken": 49})
        self.assertEqual({k: v for k, v in last.items() if k != "range"},
                         {"games": 1, "from": "2026-12-20", "to": "2026-12-20", "chances": 3, "taken": 2})
        self.assertEqual(set(first["range"]), {"low", "high"})
        # one definition: the last game shows the very chances the last block counts
        shown = card.last_game(s, DEC20 + 86400)["payload"]["habit"]
        self.assertEqual(habit.count(shown), (2, 3))

    def test_progress_games_without_a_chance_count_and_have_no_range(self):
        p = card.progress(self.state([timeline({}, mid=f"EUW1_{i}", ended=DEC20 + i * 3600) for i in range(2)]),
                          DEC20 + 86400)["payload"]
        self.assertEqual(p["blocks"], [{"games": 2, "from": "2026-12-20", "to": "2026-12-20", "chances": 0, "taken": 0,
                                        "range": None}])

    def test_progress_is_off_without_games_and_on_without_a_patch_date(self):
        self.assertEqual(card.progress(self.state([]), DEC20)["missing"], "no finished game yet")
        s = self.state(self.games())
        a = card.progress(s, periods._utc(*periods.NEXT) + 86400)
        self.assertEqual((a["trust"], a["payload"]), ("learning", card.progress(s, DEC20 + 86400)["payload"]))
        self.assertTrue(a["model"]["name"].endswith(", patch not confirmed"))

    def test_routes(self):
        holder = state.Holder(None)
        holder.state = self.state(self.games())
        with TestClient(create_app(holder, watch=False)) as c:
            for path in ("plan", "last-game", "progress"):
                r = c.get(f"/api/card/{path}")
                self.assertEqual(r.status_code, 200)
                self.assertLessEqual(ENVELOPE, set(json.loads(r.text)))


if __name__ == "__main__":
    unittest.main()
