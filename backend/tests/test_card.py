"""/api/card/plan and /api/card/last-game (tft-card/docs/API.md)."""
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import card, periods, state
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
    """levels: {round: (level, gold left, xp held)} from 3-2 to 3-7."""
    t = fx.game(mid, place, ended, "TFTSet19", board, PRICES)
    keep = next(r for r in t["rounds"] if r["round"] == "3-2")
    t["rounds"] = [r for r in t["rounds"] if r["round"] < "3-2"]
    for lab in ("3-2", "3-3", "3-5", "3-6", "3-7"):
        level, gold, xp = levels.get(lab, (6, 0, 0))
        t["rounds"].append({**keep, "round": lab, "fight_level": level, "fight_gold": gold, "xp": xp, "xp_max": None})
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


class TestHabit(unittest.TestCase):
    def result(self, levels, **kw):
        return card.habit_result(timeline(levels, **kw), cost)

    def test_followed(self):
        self.assertEqual(self.result({"3-2": (6, 0, 0), "3-7": (7, 0, 0)}), "followed")

    def test_late_with_the_gold_for_it(self):
        self.assertEqual(self.result({"3-2": (5, 50, 0), "3-7": (7, 0, 0)}), "not_followed")
        # level 7 could be bought at 3-5, and the gold was gone by 3-7
        self.assertEqual(self.result({"3-2": (6, 0, 0), "3-5": (6, 60, 0), "3-7": (6, 0, 0)}), "not_followed")

    def test_never_the_gold(self):
        self.assertEqual(self.result({"3-2": (5, 3, 0), "3-7": (7, 0, 0)}), "not_possible")

    def test_low_level_roll_plan(self):
        cheap = [("DA_A19", 3, [fx.IE, fx.GS]), ("DA_E19", 1, [])]
        self.assertEqual(self.result({"3-2": (5, 50, 0)}, board=cheap), "not_possible")
        self.assertEqual(self.result({"3-2": (6, 0, 0), "3-7": (7, 0, 0)}, board=cheap), "followed")

    def test_not_recorded_is_not_guessed(self):
        self.assertIsNone(self.result({"3-2": (5, None, 0), "3-7": (7, 0, 0)}))
        t = timeline({})
        t["rounds"] = [r for r in t["rounds"] if r["round"] != "3-7"]
        self.assertIsNone(card.habit_result(t, cost))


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
        return [timeline({"3-2": (6 if i else 5, 30, 0), "3-7": (7, 20, 0)}, ended=ended + i * 3600, mid=f"EUW1_{i}",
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
        self.assertIn("5 of the 6 games", a["payload"]["focus_habit"]["fact"])

    def test_few_games_give_no_line(self):
        a = card.plan(self.state(self.games(4)), DEC20 + 86400)
        self.assertEqual(a["payload"]["table"], [])

    def test_plan_is_off_when_the_patch_is_unknown(self):
        a = card.plan(self.state(self.games()), periods._utc(2027, 1, 7))
        self.assertEqual((a["trust"], a["payload"]), ("off", None))
        self.assertIn("new patch", a["missing"])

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
        self.assertEqual(p["habit"], {"id": card.FOCUS, "result": "followed"})
        self.assertEqual(p["rounds"][-1], {"round": "3-7", "health": 0, "level": 7, "gold": None, "board_cost": 13,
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

    def test_routes(self):
        holder = state.Holder(None)
        holder.state = self.state(self.games())
        with TestClient(create_app(holder, watch=False)) as c:
            for path in ("plan", "last-game"):
                r = c.get(f"/api/card/{path}")
                self.assertEqual(r.status_code, 200)
                self.assertLessEqual(ENVELOPE, set(json.loads(r.text)))


if __name__ == "__main__":
    unittest.main()
