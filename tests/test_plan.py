import json
import tempfile
import unittest
from pathlib import Path

from tftcoach import plan, report
from tftcoach.db import DB

from tests.fixtures import BIS, OFF, match, participant

NOW = 1_766_000_000_000
DAY = 86_400_000


def lobby(mid, when, set_number=16):
    """Jinx boards take places 1-4, Zed boards 5-8; non-elite 'x' players are mixed in."""
    ps = []
    for place in range(1, 9):
        strong = place <= 4
        ps.append(participant(f"e{place}" if place != 8 else "x1", place,
                              level=9 if strong else 8,
                              carry="TFT16_Jinx" if strong else "TFT16_Zed",
                              carry_tier=2 if place <= 2 else 1,
                              items=BIS if strong else OFF))
    m = match(mid, ps, when=when)
    m["info"]["tft_set_number"] = set_number
    return m


def make_db(n=40):
    db = DB(":memory:")
    for i in range(n):
        db.store_match(lobby(f"EUW1_{i}", NOW - (i % 10) * DAY))
    db.store_match(lobby("EUW1_old", NOW - 30 * DAY))              # outside the window
    db.store_match(lobby("EUW1_set15", NOW - 30 * DAY, set_number=15))
    db.set_elite("challenger", [(f"e{p}", 1000) for p in range(1, 8)])
    return db


ACROSS = {
    "games": 20,
    "levels": [["3-2", 5.4, 5.8, 80], ["4-1", 6.7, 7.0, 80]],
    "habits": {"habits": [
        {"key": "held", "label": "Item components left idle 7+ rounds", "games": 20, "hit": 6,
         "share": 0.3, "place_with": 4.5, "place_without": 4.0, "per_game": 0.15},
        {"key": "streak", "label": "Long runs of lost fights (4+)", "games": 20, "hit": 10,
         "share": 0.5, "place_with": 5.0, "place_without": 3.0, "per_game": 1.0},
        {"key": "levels", "label": "Behind the lobby's top 4 on levels", "games": 20, "hit": 8,
         "share": 0.4, "place_with": 5.0, "place_without": 4.0, "per_game": 0.4},
        {"key": "bank", "label": "Lost fights holding 60+ gold", "games": 20, "hit": 2,
         "share": 0.1, "place_with": 4.0, "place_without": 4.0, "per_game": 0.0},
    ]},
}


class PlanTest(unittest.TestCase):
    def test_comps_ranked_from_window_and_elite_only(self):
        db = make_db()
        p = plan.build(db, ACROSS, {}, lambda x: x.split("_")[-1])
        self.assertEqual(p["set"], 16)
        self.assertEqual(p["matches"], 40)                # the old and the set-15 lobbies are left out
        labels = [c["label"] for c in p["comps"]]
        self.assertEqual(labels, ["Jinx carry", "Zed carry"])
        jinx, zed = p["comps"]
        self.assertAlmostEqual(jinx["place"], 2.5)
        self.assertEqual(jinx["top4"], 1.0)
        self.assertEqual(zed["boards"], 3 * 40)           # x1 (not elite) is not counted
        self.assertEqual(jinx["level"], 9)
        self.assertAlmostEqual(jinx["two_star"], 0.5)
        self.assertEqual(jinx["items"][0][1], 1.0)        # every Jinx board holds the BIS items
        self.assertIn("Tank", jinx["units"])
        self.assertNotIn("Jinx", jinx["units"])

    def test_small_comps_are_left_out(self):
        p = plan.build(make_db(n=5), ACROSS, {}, str)    # 20 boards each, under MIN_COMP
        self.assertEqual(p["comps"], [])

    def test_habits_top3_by_places_a_game_with_rules(self):
        p = plan.build(make_db(), ACROSS, {}, str)
        self.assertEqual([h["key"] for h in p["habits"]], ["streak", "levels", "held"])
        html = plan.render(p)
        self.assertIn("1. Long runs of lost fights (4+)", html)
        self.assertIn("level pace: 6 at 3-2, 7 at 4-1.", html)
        self.assertNotIn("Lost fights holding 60+ gold", html)   # costs nothing: not on the plan

    def test_your_comps_with_verdicts_against_top_players(self):
        entries = {f"m{i}": {"when": NOW - DAY, "placement": pl, "comp": "Jinx carry"}
                   for i, pl in enumerate((2, 3, 4))}
        entries.update({f"z{i}": {"when": NOW - DAY, "placement": 7, "comp": "Zed carry"} for i in range(3)})
        entries["old"] = {"when": NOW - 40 * DAY, "placement": 8, "comp": "Jinx carry"}
        p = plan.build(make_db(), ACROSS, entries, lambda x: x.split("_")[-1])
        rows = {r["comp"]: r for r in p["yours"]}
        self.assertEqual(rows["Jinx carry"]["games"], 3)
        self.assertEqual(rows["Jinx carry"]["verdict"], "keep")
        self.assertAlmostEqual(rows["Jinx carry"]["top"], 2.5)
        self.assertEqual(rows["Zed carry"]["verdict"], "drop")

    def test_write_page_and_index_link(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "across.json").write_text(json.dumps(ACROSS), encoding="utf-8")
            path, p = plan.write(d, make_db(), lambda x: x.split("_")[-1])
            html = path.read_text(encoding="utf-8")
            self.assertEqual(path.name, "plan.html")
            self.assertIn("Before your next game", html)
            self.assertIn("Comps that win right now", html)
            self.assertIn("Jinx carry", html)
            self.assertIn("Level pace", html)
            (Path(d) / "across.json").unlink()       # the index's own summary block is tested elsewhere
            report.write_index(d, {})
            self.assertIn("href='plan.html'", (Path(d) / "index.html").read_text(encoding="utf-8"))

    def test_empty_data_still_renders(self):
        p = plan.build(DB(":memory:"), None, {}, str)
        html = plan.render(p)
        self.assertIn("run the sync", html)
        self.assertIn("Not enough recorded games", html)

    def test_few_lucky_boards_do_not_top_the_list(self):
        self.assertGreater(plan._ranked_place(1.5, 30), plan._ranked_place(2.0, 300))
        self.assertLess(plan._ranked_place(2.0, 300), plan._ranked_place(2.5, 300))

    def test_your_comp_compared_even_outside_the_top_list(self):
        boards = [{"carry": "TFT16_Zed", "placement": 6}] * 12 + [{"carry": "TFT16_Vi", "placement": 1}] * 3
        ref = plan.reference(boards, lambda x: x.split("_")[-1])
        self.assertEqual(ref, {"Zed carry": (6.0, 12)})          # Vi: under MIN_REF boards
        rows = plan.your_comps({"a": {"when": 5, "placement": 4, "comp": "Zed carry"},
                                "b": {"when": 5, "placement": 2, "comp": "Vi carry"}}, 0, ref)
        self.assertEqual({r["comp"]: r["top"] for r in rows}, {"Zed carry": 6.0, "Vi carry": None})
        html = plan.render({"set": 16, "end": 1, "boards": 0, "matches": 0, "habits": [], "levels": [],
                            "pace": {}, "comps": [], "yours": rows, "games": 2})
        self.assertIn("Played once: 2 more comps, 2 of them top 4.", html)


if __name__ == "__main__":
    unittest.main()
