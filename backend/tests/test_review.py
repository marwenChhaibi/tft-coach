"""/api/games/{id}/review: the rules next to what was done in a finished game (app/review.py). Made-up games and rules."""
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import after_game, loader, review, state
from app.main import create_app

from .test_two_habits import played

GAME = "/api/games/EUW1_0/review"
TABLE = """# Rules

Patch 19.2b.

# Block 1. Augments

### Economy

| Topic | Rule | What it asks | Check after the game | Needs | Checked in games | Label | Source |
|---|---|---|---|---|---|---|---|
| Sample Loan; Sample Loan+ | gold now | a level earlier | Were you on time at 3-2, 3-7 and 4-2? | tap, level | Cannot | Arithmetic | secret.md |
| Pyramid Scheme | grows | nothing | Which copies did you use? | tap, memory | Cannot | Opinion | secret.md |
| Group Hug | together | stand together | How many neighbours did your main tank have? | tap, cells | Cannot | Opinion | secret.md |
| Bramble Vest | armour | allies near | How many allies stood next to the holder? | tap, cells | Cannot | Opinion | secret.md |
| Gain 21 Gold | 21 gold now | a level earlier | Were you on time at 3-2, 3-7 and 4-2? | tap, level | Cannot | Arithmetic | secret.md |
| Odd One | odd | odd | Did the moon rise? | tap | Cannot | Opinion | secret.md |
| Late Forge | forge | early | In which round did you take it? Did the moon rise? | tap | Cannot | Arithmetic | secret.md |
| Late Stats | stats | early | In which round did you take it? Did you use all of them? | tap, memory | Cannot | Opinion | secret.md |
| Late Level | levels | early | In which round did you take it? Were you on time at 3-2, 3-7 and 4-2? | tap, level | Cannot | Arithmetic | secret.md |
| Two Parts | both | both | Were you on time at 3-2, 3-7 and 4-2? Did the moon rise? | tap, level | Cannot | Arithmetic | secret.md |
| No Choice | gold | No choice to check: it pays at once | Nothing to check after the game | tap | Cannot | Arithmetic | secret.md |

# Block 2. Placement

### Units, traits and items

| Topic | Rule | What it asks | Check after the game | Needs | Checked in games | Label | Source |
|---|---|---|---|---|---|---|---|
| Amumu | alone | empty hexes around | Did Amumu have a neighbour at the start? | cells | No | Arithmetic | secret.md |
| Bramble Vest (item) | allies | allies near | How many allies stood next to the holder? | cells, items | No | Arithmetic | secret.md |
| Lulu | an ally | nothing | Can't say: the chosen ally is not recorded | cells | No | Arithmetic | secret.md |

### When rules meet

| Topic | Rule | What it asks | Check after the game | Needs | Checked in games | Label | Source |
|---|---|---|---|---|---|---|---|
| Amumu, with Group Hug | both | apart | Did only that unit apart stand alone? | tap, cells | No | Opinion | secret.md |
| Splash | wide | a gap | Did your two main carries stand next to each other? | cells | No | Opinion | secret.md |

# Block 3. Encounters

| Topic | Rule | What it asks | Check after the game | Needs | Checked in games | Label | Source |
|---|---|---|---|---|---|---|---|
| Item Forge; Golden Gala | items | build | How many loose components before the 3-2 and 4-2 fights? | tap, items | Cannot | Opinion | secret.md |
"""
UNITS = {"DA_Amumu19": {"cost": 1, "reach": 1, "role": "Tank"}, "DA_A19": {"cost": 1, "reach": 4, "role": "Caster"},
         "DA_D19": {"cost": 4, "reach": 4, "role": "Marksman"}, "DA_Totem19": {"cost": 0, "reach": 1, "role": "Tank"}}
SWORD = "DA_InfinityEdge"


def u(name, loc, *items, stars=1):
    return {"unit": name, "stars": stars, "loc": loc, "items": list(items)}


ALONE = [u("DA_Amumu19", "A1", "DA_BrambleVest"), u("DA_D19", "D7", SWORD, SWORD), u("DA_A19", "D6", SWORD)]
CLOSE = [u("DA_Amumu19", "A1", "DA_BrambleVest"), u("DA_D19", "A_2", SWORD, SWORD), u("DA_A19", "D6", SWORD)]


class TestCells(unittest.TestCase):
    def test_cells_and_steps(self):
        self.assertEqual([review.cell(x) for x in ("A1", "D_7", "E1", "A8", None)], [(0, 0), (3, 6), None, None, None])
        self.assertEqual([review.steps((0, 3), x) for x in ((0, 4), (1, 3), (1, 2), (1, 4), (3, 3))], [1, 1, 1, 2, 3])

    def test_a_board_that_cannot_be_read_is_left_out(self):
        for bad in (u("DA_Nobody19", "B1"), u("DA_A19", None), u("DA_A19", "A1")):
            self.assertIsNone(review.board_of(ALONE + [bad], UNITS))
        self.assertEqual(len(review.board_of(ALONE + [u("DA_Totem19", "A1")], UNITS)[0]), 3)       # a summon is no unit

    def test_two_equal_carries_are_not_clear(self):
        units, _ = review.board_of([u("DA_D19", "D1", SWORD), {**u("DA_D19", "D3", SWORD)}], UNITS)
        self.assertIsNone(review.main_one(units, False))

    def test_the_recorder_gives_the_first_own_board_of_a_round_only(self):
        def stage(name):
            return {"match_info": {"round_type": {"stage": "2-1"}}, "matchup_boards": {
                "player_board": [{"unit": name, "tier": "2", "items": ["X", None], "loc": "A1"}],
                "opponent_board": [{"unit": "DA_Rival", "loc": "A1"}]}}
        out = loader._own_cells({"stage_data": [stage("DA_A19"), stage("DA_D19"), {"match_info": None}]})
        self.assertEqual(out, {"2-1": [{"unit": "DA_A19", "stars": 2, "loc": "A1", "items": ["X"]}]})


class TestTraits(unittest.TestCase):
    def test_a_trait_is_known_by_the_games_own_name_too(self):
        g = review.Game.__new__(review.Game)
        g.names = {"DA_Tide19": "Tide"}.get
        g.model = type("M", (), {"active": lambda self, us: [{"id": "DA_Tide19"}]})()
        with tempfile.TemporaryDirectory() as d:
            g.official = review.trait_names(d)
            self.assertEqual((g.official, g.traits([]) - {""}), ({}, {"tide"}))
            (Path(d) / "assets").mkdir()
            (Path(d) / "assets" / "catalog.json").write_text(
                json.dumps({"dd": {"trait": {"DA_Tide19": {"name": "Sea Tune"}}}}), encoding="utf-8")
            g.official = review.trait_names(d)
        self.assertEqual(g.traits([]), {"tide", "seatune"})


class TestReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data, self.notes = Path(tmp.name) / "data", Path(tmp.name) / "notes"
        (self.data / "lab" / "places").mkdir(parents=True)
        self.notes.mkdir()
        (self.data / "lab" / "places" / "units.json").write_text(json.dumps(UNITS), encoding="utf-8")
        (self.data / review.FILE).write_text(TABLE, encoding="utf-8")

    def get(self, encounter=None, taps=None, boards=None, base="http://127.0.0.1:8780", mid=None, **kw):
        t = played(0, **kw)
        if boards is not None:
            t["cells"] = {r["round"]: boards for r in t["rounds"] if r["kind"] == "PVP"}
        t.update(set_n=19, set_from="recorder")
        if encounter or taps:
            answer = {"encounter": encounter, "augments": {**dict.fromkeys(after_game.ROUNDS), **(taps or {})}}
            (self.notes / after_game.FILE).write_text(json.dumps(
                {"games": {"EUW1_0": {"ended": t["ended_at"], "noted": 1, **answer}}}), encoding="utf-8")
        h = state.Holder(None)
        h.state, h.interval = state.State([t], self.data, store={}), 0
        with TestClient(create_app(h, watch=False, notes=self.notes), base_url=base) as c:
            return c.get(f"/api/games/{mid}/review" if mid else GAME)

    def lines(self, *a, **kw):
        r = self.get(*a, **kw)
        self.assertEqual(r.status_code, 200)
        return {(x["kind"], x["name"]): x for x in r.json()["lines"]}

    def test_three_kinds_of_line_for_one_tapped_game(self):
        out = self.lines("Item Forge", {"2-1": "Sample Loan+"}, boards=ALONE)
        self.assertEqual({k for k, _ in out}, {"augment", "encounter", "placement"})
        loan = out["augment", "Sample Loan+"]
        self.assertEqual((loan["at"], loan["label"], loan["checked"]), ("2-1", "Arithmetic", "Cannot"))
        self.assertEqual(loan["did"], "Level 6 at 3-2 (the plan: 6), level 7 at 3-7 (the plan: 7), level 8 at 4-2 (the plan: 8).")
        self.assertEqual(out["encounter", "Item Forge"]["did"], "Loose components: 3-2 0, 4-2 0.")
        self.assertRegex(out["placement", "Amumu"]["did"], r"^It had a neighbour in 0 of \d+ fights\.$")

    def test_no_source_and_no_file_name_leaves_the_api(self):
        self.assertNotIn(".md", self.get("Item Forge", {"2-1": "Sample Loan"}, boards=ALONE).text)

    def test_without_a_tap_only_placement(self):
        r = self.get(boards=CLOSE).json()
        self.assertFalse(r["tapped"])
        self.assertEqual({x["kind"] for x in r["lines"]}, {"placement"})
        did = next(x["did"] for x in r["lines"] if x["name"] == "Amumu")
        n, of = map(int, re.search(r"in (\d+) of (\d+)", did).groups())
        self.assertTrue(n == of > 0)

    def test_what_is_not_known_is_said(self):
        out = self.lines("Golden Finale", {"2-1": "Never Written", "3-2": "Pyramid Scheme, Level 4", "4-2": "Odd One"})
        self.assertEqual(out["augment", "Never Written"]["did"], "No rule for this yet.")
        self.assertIsNone(out["augment", "Never Written"]["rule"])
        self.assertEqual(out["encounter", "Golden Finale"]["did"], "No rule for this yet.")
        self.assertEqual(out["augment", "Pyramid Scheme, Level 4"]["did"], "Only you know.")
        self.assertEqual(out["augment", "Odd One"]["did"], "Not worked out by the app.")
        self.assertFalse(any(x["seen"] for x in out.values()))

    def test_no_part_of_a_question_is_dropped_without_a_word(self):
        out = self.lines(taps={"2-1": "Late Forge", "3-2": "Late Stats", "4-2": "Late Level"})
        self.assertEqual(out["augment", "Late Forge"]["did"], "Taken at 2-1. The rest not worked out by the app.")
        self.assertEqual(out["augment", "Late Stats"]["did"], "Taken at 3-2. The rest only you know.")
        self.assertRegex(out["augment", "Late Level"]["did"], r"^Taken at 4-2; level 6 at 3-2 [^.]*\.$")
        out = self.lines(taps={"2-1": "Two Parts", "3-2": "No Choice"})
        self.assertRegex(out["augment", "Two Parts"]["did"], r"^Level 6 at 3-2 .*\. The rest not worked out by the app\.$")
        self.assertIsNone(out["augment", "No Choice"]["did"])

    def test_no_cells_or_no_roles_is_not_seen(self):
        self.assertEqual(self.lines(taps={"2-1": "Group Hug"})["augment", "Group Hug"]["did"], "Not seen.")
        (self.data / "lab" / "places" / "units.json").unlink()
        r = self.get(taps={"2-1": "Group Hug"}, boards=ALONE).json()
        self.assertEqual((r["cells"], [x["did"] for x in r["lines"]]), (False, ["Not seen."]))

    def test_an_augment_the_table_calls_by_another_name(self):
        """Riot's list, which the taps use, says Knowledge Download II; the rules table says Gain 21 Gold."""
        got = self.lines(taps={"2-1": "Knowledge Download II"})["augment", "Knowledge Download II"]
        self.assertEqual(got["rule"], "21 gold now")
        self.assertTrue(got["did"].startswith("Level 6 at 3-2"))
        self.assertIsNone(self.lines(taps={"2-1": "Knowledge Download"})["augment", "Knowledge Download"]["rule"])     # another augment

    def test_a_plus_only_in_riots_name(self):
        row = {"rule": "r", "asks": "", "question": "Nothing to check", "needs": [], "checked": "", "label": ""}
        for name in ("Feeling Lucky", "Crit Rune"):
            with self.subTest(name):
                got = review.augment_line(lambda at: SimpleNamespace(boards=[]), name + "+", "2-1", {name: {**row, "name": name}}, {})
                self.assertEqual((got["name"], got["rule"]), (name + "+", "r"))

    def test_an_item_taken_as_augment_is_shown_once_with_its_augment_rule(self):
        out = self.lines(taps={"2-1": "Bramble Vest"}, boards=CLOSE)
        self.assertIn("Allies next to the holder: 1", out["augment", "Bramble Vest"]["did"])
        self.assertNotIn(("placement", "Bramble Vest"), out)
        self.assertIn(("placement", "Bramble Vest"), self.lines(taps={"2-1": "Odd One"}, boards=CLOSE))

    def test_a_pick_is_judged_from_its_round_on(self):
        early = self.lines(taps={"2-1": "Group Hug"}, boards=ALONE)["augment", "Group Hug"]["did"]
        late = self.lines(taps={"4-2": "Group Hug"}, boards=ALONE)["augment", "Group Hug"]["did"]
        self.assertGreater(*(int(re.search(r"of (\d+)", x)[1]) for x in (early, late)))

    def test_nothing_while_a_game_runs(self):
        (self.data / after_game.IN_GAME).write_text("", encoding="utf-8")
        ts = __import__("time").time()
        os.utime(self.data / after_game.IN_GAME, (ts, ts))
        r = self.get("Item Forge", {"2-1": "Sample Loan"}, boards=ALONE).json()
        self.assertEqual((r["in_game"], r["lines"]), (True, []))

    def test_not_there(self):
        self.assertEqual(self.get(mid="EUW1_77").status_code, 404)
        self.assertEqual(self.get(base="http://192.168.1.5:8780").status_code, 404)
        (self.notes / after_game.FILE).write_text("{", encoding="utf-8")
        self.assertEqual(self.get().status_code, 503)
        (self.notes / after_game.FILE).unlink()
        (self.data / review.FILE).unlink()
        self.assertEqual(self.get().status_code, 404)
