"""/api/two-habits: the two habits over the first 20 recorded ranked games (app/two_habits.py). Made-up games."""
import tempfile
import unittest

from fastapi.testclient import TestClient

from app import periods, state, two_habits
from app.main import create_app

from . import fixtures_api as fx
from .test_card import RICH, timeline

T = two_habits.START + 7200
SWORD, BOW = "DA_Component_BFSword", "DA_Component_RecurveBow"
CHEAP = [("DA_A19", 2, []), ("DA_A19", 2, [])]          # six copies of a 1-cost
PRICES = [fx.piece("DA_A19", price=1), fx.piece("DA_D19", price=4), fx.piece("DA_E19", price=1)]


def played(k=0, levels=RICH, bench=(), mid=None, queue="1100", **kw):
    """The k-th game after the start; `bench` is the item bench in every round."""
    t = timeline(levels, ended=T + k * 7200, mid=mid or f"EUW1_{k}", **kw)
    t.update(queue_type=queue, started_at=t["ended_at"] - 1800, final_board=PRICES_BOARD)
    for r in t["rounds"]:
        r["bench_items"], r["rolls"] = list(bench), 0
    return t


PRICES_BOARD = [{"id": p["championId"], "stars": 1, "items": [], "cost": p["price"]} for p in PRICES]


def at(t, label):
    return next(r for r in t["rounds"] if r["round"] == label)


def riot(k, place=8, last="3-3", level=5):
    """A game only Riot has, as app/recent.py makes it."""
    return {"match_id": f"EUW1_9{k}", "ended_at": T + k * 7200, "placement": place, "queue_type": "1100", "set_n": 19,
            "set_from": "riot", "source": "riot", "recorded": False, "rounds": [], "level": level, "last_round": last,
            "augments": [], "final_board": []}


class Base(unittest.TestCase):
    def view(self, games, only_riot=(), checked=None, **kw):
        with tempfile.TemporaryDirectory() as d:
            for t in games:
                t.update(set_n=19, set_from="recorder")
            s = state.State(games, d, store={})
            s.own_checked = checked
            s.by_id.update((t["match_id"], t) for t in only_riot)
            s.shown = s.shown + [s._game(t, {}) for t in only_riot]
            return two_habits.view(s, **kw)

    def rates(self, out):
        return {h["id"]: (h["good"], h["of"]) for h in out["habits"]}


class TestCount(Base):
    def test_nothing_played_yet_is_no_zero_rate(self):
        out = self.view([])
        self.assertEqual((out["games"], out["goal_games"], out["last_game"]), (0, 20, None))
        self.assertEqual(self.rates(out), {"level-on-time": (0, 0), "items-built": (0, 0)})
        self.assertEqual([h["target"] for h in out["habits"]], [0.69, 0.69])

    def test_both_habits_of_one_good_game(self):
        out = self.view([played(bench=[(SWORD, 1), ("DA_Component_Spatula", 2)])])
        self.assertEqual(out["games"], 1)
        self.assertEqual(self.rates(out), {"level-on-time": (3, 3), "items-built": (2, 2)})
        self.assertEqual((out["last_game"]["missed"], out["last_game"]["not_counted"]), ([], []))

    def test_a_game_on_a_patch_without_a_date_counts_and_is_named(self):
        late = periods._utc(*periods.NEXT) + 12 * 3600
        out = self.view([played(0), played((late - T) // 7200)])
        self.assertEqual(self.rates(out), {"level-on-time": (6, 6), "items-built": (4, 4)})
        self.assertEqual((out["games"], out["patch_not_confirmed"]), (2, 1))
        self.assertEqual(self.view([played(0)])["patch_not_confirmed"], 0)

    def test_missed_moments_of_the_last_game_are_named(self):
        t = played(1, {**RICH, "3-7": (6, 0, 0)})
        at(t, "4-2")["bench_items"] = [(SWORD, 1)]
        at(t, "4-2")["board"] = [{"name": "DA_D19", "stars": 1, "items": [BOW]}]     # loose on a unit counts too
        out = self.view([played(0, {**RICH, "3-2": (5, 0, 0)}), t])
        self.assertEqual(out["last_game"]["missed"], [
            {"habit": "level-on-time", "round": "3-7", "level": 7, "reason": None},
            {"habit": "items-built", "round": "4-2", "loose": 2, "reason": None}])
        self.assertEqual(self.rates(out), {"level-on-time": (4, 6), "items-built": (3, 4)})

    def test_rolled_at_7_for_a_reason_still_lowers_the_number_but_says_so(self):
        t = played(levels={**RICH, "4-2": (7, 0, 0)}, board=[("DA_D19", 2, [fx.IE])])
        at(t, "4-2")["rolls"] = 6                      # 50 gold + 5 interest + 5 income = 60 to spend on a 4-cost
        out = self.view([t])
        self.assertEqual(self.rates(out)["level-on-time"], (2, 3))
        self.assertIn("6 rolls", out["last_game"]["missed"][0]["reason"])
        self.assertEqual(out["habits"][0]["rolled_for_a_reason"], 1)

    def test_a_reroll_game_uses_one_of_the_20_and_its_items_count(self):
        out = self.view([played(board=CHEAP)])
        self.assertEqual((out["games"], self.rates(out)), (1, {"level-on-time": (0, 0), "items-built": (2, 2)}))
        self.assertEqual(out["last_game"]["not_counted"], [{"habit": "level-on-time", "round": None, "why": "reroll game"}])


class TestWhichGames(Base):
    def test_only_ranked_games_that_began_after_the_start(self):
        early = played(1, mid="EUW1_early")
        early["started_at"] = two_habits.START - 1     # ended after the start, began before it
        out = self.view([early, played(2, queue="1090"), played(3)])
        self.assertEqual((out["games"], out["last_game"]["match_id"]), (1, "EUW1_3"))

    def test_the_first_20_then_it_stands_still(self):
        bad = {**RICH, "3-2": (5, 0, 0)}
        out = self.view([played(k) for k in range(20)] + [played(20, bad)], [riot(21)])
        self.assertEqual((out["games"], self.rates(out)["level-on-time"]), (20, (60, 60)))
        self.assertEqual((out["last_game"]["match_id"], out["not_recorded"]), ("EUW1_19", []))

    def test_a_game_without_a_recording_is_named_and_is_no_miss(self):
        out = self.view([played(0)], [riot(1)])
        self.assertEqual((out["games"], self.rates(out)["items-built"]), (1, (2, 2)))
        self.assertEqual([(g["placement"], g["last_round"]) for g in out["not_recorded"]], [(8, "3-3")])
        last = out["last_game"]
        self.assertEqual((last["recorded"], last["missed"]), (False, []))
        self.assertEqual([x["why"] for x in last["not_counted"]], ["no recording"] * 2)

    def test_riots_copy_of_a_recorded_game_is_not_a_second_game(self):
        t = played(0)
        copy = riot(0, place=4, last="4-2", level=None)
        with tempfile.TemporaryDirectory() as d:
            t.update(set_n=19, set_from="recorder")
            copy["level"] = state.State([t], d, store={}).shown[0]["level_end"]
        copy["ended_at"] += 300
        self.assertEqual(self.view([t], [copy])["not_recorded"], [])



class TestList(Base):
    """Every ranked game since the start, recorded or not, and how far Riot was asked for games without a recording."""

    def test_every_game_is_listed_newest_first(self):
        out = self.view([played(0), played(2)], [riot(1)])
        self.assertEqual([(g["match_id"], g["recorded"]) for g in out["ranked_games"]],
                         [("EUW1_2", True), ("EUW1_91", False), ("EUW1_0", True)])

    def test_games_after_the_20th_are_listed_too(self):
        out = self.view([played(k) for k in range(21)], [riot(22)])
        self.assertEqual((out["games"], len(out["ranked_games"])), (20, 22))

    def test_not_checked_when_riot_was_never_asked_or_only_before_the_start(self):
        self.assertIsNone(self.view([played(0)])["checked_until"])
        self.assertIsNone(self.view([played(0)], checked=two_habits.START - 1)["checked_until"])

    def test_checked_up_to_the_last_complete_look_at_riot(self):
        self.assertEqual(self.view([played(0)], checked=T)["checked_until"][:10], "2026-12-26")


class TestVerdict(Base):
    def test_no_verdict_before_the_20th_game(self):
        self.assertEqual([h["reached"] for h in self.view([played(k) for k in range(19)])["habits"]], [None, None])

    def test_the_percentage_decides_after_20(self):
        full = [played(k, bench=[(SWORD, 2)] if k < 9 else []) for k in range(20)]          # 22 of 40 fights
        self.assertEqual([h["reached"] for h in self.view(full)["habits"]], [True, False])

    def test_short_only_because_of_rolls_with_a_reason(self):
        def rolled(k):
            t = played(k, {**RICH, "4-2": (7, 0, 0)}, board=[("DA_D19", 2, [fx.IE])])
            at(t, "4-2")["rolls"] = 6
            return t
        levels = self.view([rolled(k) if k < 19 else played(k) for k in range(20)])["habits"][0]     # 41 of 60
        self.assertEqual((levels["reached"], levels["short_only_by_rolls"]), (False, True))


class TestMissingParts(Base):
    def test_a_missing_round_leaves_out_only_that_part(self):
        t = played()
        t["rounds"] = [r for r in t["rounds"] if r["round"] != "3-2"]
        out = self.view([t])
        self.assertEqual(self.rates(out), {"level-on-time": (2, 2), "items-built": (1, 1)})
        self.assertEqual(out["last_game"]["not_counted"], [
            {"habit": "level-on-time", "round": "3-2", "why": "round not in the recording"},
            {"habit": "items-built", "round": "3-2", "why": "round not in the recording"}])

    def test_item_bench_not_recorded(self):
        t = played()
        at(t, "3-2")["bench_items"] = None
        out = self.view([t])
        self.assertEqual(self.rates(out)["items-built"], (1, 1))
        self.assertEqual(out["last_game"]["not_counted"][0]["why"], "item bench not recorded")

    def test_out_before_4_2_is_not_a_broken_recording(self):
        t = played()
        t["rounds"] = [r for r in t["rounds"] if r["round"] <= "3-7"]
        out = self.view([t])
        self.assertEqual(self.rates(out), {"level-on-time": (2, 2), "items-built": (1, 1)})
        self.assertEqual({x["why"] for x in out["last_game"]["not_counted"]}, {"the game ended before"})
        self.assertEqual(out["parts_missing"], 0)


class TestRoute(Base):
    def test_route(self):
        with tempfile.TemporaryDirectory() as d:
            t = played()
            t.update(set_n=19, set_from="recorder")
            h = state.Holder(None)
            h.state, h.interval = state.State([t], d, store={}), 0
            with TestClient(create_app(h, watch=False)) as c:
                self.assertEqual(c.get("/api/two-habits").json()["games"], 1)


if __name__ == "__main__":
    unittest.main()
