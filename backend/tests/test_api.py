import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import loader, state
from app.main import create_app
from app.traits import TraitModel

from . import fixtures_api as fx


class LoaderTest(unittest.TestCase):
    def test_unit_set(self):
        self.assertEqual(loader.unit_set("DA_18_Ezreal"), 18)
        self.assertEqual(loader.unit_set("DA_Lucian19"), 19)
        self.assertEqual(loader.unit_set("DA_Elderwood18_Lifeblossom"), 18)
        self.assertEqual(loader.unit_set("TFT19_Jinx"), 19)
        self.assertIsNone(loader.unit_set("Mystery"))

    def test_sets_from_label_units_and_date(self):
        gs = {t["match_id"]: t for t in fx.games()}
        self.assertEqual((gs["EUW1_100"]["set_n"], gs["EUW1_100"]["set_from"]), (19, "recorder"))
        self.assertEqual((gs["academy-0"]["set_n"], gs["academy-0"]["set_from"]), (18, "units"))
        self.assertEqual((gs["academy-x"]["set_n"], gs["academy-x"]["set_from"]), (18, "date"))

    def test_normalize_unit(self):
        self.assertEqual(loader.normalize_unit("DA_18_Kennen", 19, {"DA_Kennen19"}), "DA_Kennen19")
        self.assertEqual(loader.normalize_unit("DA_18_Kennen", 19, set()), "DA_18_Kennen")
        self.assertEqual(loader.normalize_unit("DA_18_Kennen", 18, {"DA_Kennen18"}), "DA_18_Kennen")


class TraitTest(unittest.TestCase):
    def test_learns_members_and_breakpoints(self):
        with tempfile.TemporaryDirectory() as d:
            fx.write_tft_db(Path(d) / "tft.db")
            db, tmp = state.open_db(Path(d) / "tft.db")
            boards = [{"units": json.loads(r["units"]), "traits": json.loads(r["traits"])}
                      for r in db.conn.execute("SELECT units, traits FROM boards")]
            db.conn.close()
            tmp.cleanup()
        m = TraitModel.learn(boards)
        for t, (members, bps) in fx.S19_TRAITS.items():
            self.assertEqual(m.members[t], members, t)
            self.assertEqual(m.fit[t], 1.0)
        self.assertEqual(m.breakpoints["TFT19_Alpha"], [(2, 1), (3, 3), (4, 4)])
        act = {a["id"]: a for a in m.active([{"id": "DA_A19", "items": ["TFT19_Alpha_EmblemItem"]},
                                             {"id": "DA_B19", "items": []}, {"id": "DA_C19", "items": []},
                                             {"id": "DA_F19", "items": []}])}
        self.assertEqual((act["TFT19_Alpha"]["units"], act["TFT19_Alpha"]["tier"]), (4, 3))
        self.assertNotIn("TFT19_Beta", act)              # one unit of 2
        self.assertTrue(act["TFT19_Solo"]["unique"])

    def test_emblem_case_does_not_matter(self):
        # Riot names the emblem DA_IllBeats19_Emblem but the trait DA_Illbeats19
        m = TraitModel({"DA_Illbeats19": {"DA_X19", "DA_Y19"}}, {"DA_Illbeats19": [(2, 1)]})
        act = m.active([{"id": "DA_X19", "items": ["DA_IllBeats19_Emblem"]}])
        self.assertEqual([(a["id"], a["units"]) for a in act], [("DA_Illbeats19", 2)])


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.timelines = fx.games()
        cls.data = fx.data_dir(cls.tmp.name, cls.timelines)
        h = state.Holder(state.Paths(None, None, str(cls.data)), interval=0)
        h.state = state.build(h.paths, cls.timelines)
        cls.client = TestClient(create_app(h, watch=False))
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def get(self, url, code=200):
        r = self.client.get(url)
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def test_health_and_sets(self):
        h = self.get("/api/health")
        self.assertEqual((h["ok"], h["games"], h["newest_set"]), (True, 9, 19))
        sets = self.get("/api/sets")
        self.assertEqual([(s["set"], s["label"], s["games"]) for s in sets], [(19, "Set 19", 6), (18, "Set 18", 3)])
        self.assertEqual(sets[1]["derived"], 3)
        self.assertLess(sets[0]["first"], sets[0]["last"])

    def test_summary_defaults_to_newest_set(self):
        s = self.get("/api/summary")
        self.assertEqual((s["set"], s["games"]), (19, 6))
        self.assertAlmostEqual(s["avg_place"], (1 + 3 + 5 + 2 + 6 + 8) / 6, places=2)
        self.assertEqual(s["placements"], {"1": 1, "2": 1, "3": 1, "4": 0, "5": 1, "6": 1, "7": 0, "8": 1})
        self.assertAlmostEqual(s["top4_rate"], 0.5)
        self.assertAlmostEqual(s["win_rate"], round(1 / 6, 3))
        self.assertEqual([d["games"] for d in s["by_day"]], [2, 2, 2])
        self.assertEqual(self.get("/api/summary?set=18")["games"], 3)
        self.assertEqual(self.get("/api/summary?set=TFTSet18")["games"], 3)
        self.assertEqual(self.get("/api/summary?set=all")["games"], 9)
        self.get("/api/summary?set=abc", 400)
        self.assertEqual(self.get("/api/summary?set=unknown")["games"], 0)   # every game has a set
        self.assertEqual(self.get("/api/games?set=unknown"), [])

    def test_games_list_and_detail(self):
        gs = self.get("/api/games")
        self.assertEqual(len(gs), 6)
        self.assertEqual(gs[0]["match_id"], "EUW1_202")            # newest first
        self.assertEqual(len(self.get("/api/games?limit=2")), 2)
        g = next(x for x in gs if x["match_id"] == "EUW1_100")
        for k in ("match_id", "ended_at", "placement", "carry", "carry_name", "level_end", "traits", "augments",
                  "top_finding"):
            self.assertIn(k, g)
        self.assertEqual((g["carry"], g["carry_name"], g["level_end"]), ("DA_A19", "A", 7))
        self.assertEqual(g["traits_from"], "inferred")
        self.assertEqual([t["name"] for t in g["traits"]][:1], ["Solo"])
        self.assertIn({"id": "TFT19_Alpha", "units": 3, "tier": 2}, [
            {k: t[k] for k in ("id", "units", "tier")} for t in g["traits"]])
        self.assertEqual(g["augment_ids"], ["TFT19_Augment_Speed"])
        d = self.get("/api/games/EUW1_100")
        self.assertEqual(len(d["rounds"]), len(fx.LABELS))
        r = d["rounds"][-1]
        self.assertEqual(set(r) >= {"round", "level", "gold", "hp", "rolls", "board"}, True)
        self.assertEqual(r["board"][0]["unit"], "DA_A19")
        self.assertIn("findings", d)
        self.assertEqual(d["debrief"], "Good game.")
        self.assertEqual(d["debrief_meta"], {"model": "m"})
        self.get("/api/games/NOPE", 404)

    def test_old_ids_are_renamed_and_riot_traits_win(self):
        g = self.get("/api/games/EUW1_200")
        self.assertEqual(g["carry"], "DA_D19")                     # round boards said DA_18_D
        self.assertEqual(g["rounds"][-1]["board"][0]["unit"], "DA_D19")
        self.assertEqual(g["traits_from"], "riot")
        self.assertEqual(g["augment_ids"], ["TFT19_Augment_Riot"])

    def test_units(self):
        us = {u["unit"]: u for u in self.get("/api/units")}
        self.assertEqual((us["DA_A19"]["games"], us["DA_A19"]["as_carry"], us["DA_A19"]["cost"]), (3, 3, 4))
        self.assertEqual(us["DA_C19"]["games"], 6)
        self.assertEqual(us["DA_A19"]["wins"], 1)
        self.assertEqual({u["unit"] for u in self.get("/api/units?set=18")} >= {"DA_18_Ezreal"}, True)

    def test_comps(self):
        cs = self.get("/api/comps")
        self.assertEqual(sum(c["games"] for c in cs), 6)
        ab = next(c for c in cs if c["carry"] == "DA_A19")
        self.assertEqual((ab["games"], ab["avg_place"], ab["wins"]), (3, 3.0, 1))
        self.assertEqual(ab["traits"], ["Alpha"])                   # Solo is a one-unit trait
        de = next(c for c in cs if c["carry"] == "DA_D19")
        self.assertEqual(de["traits"], ["Beta"])                    # one Alpha unit is not active
        self.assertTrue(de["comp"].startswith("D · "))

    def test_traits_and_augments(self):
        ts = {t["id"]: t for t in self.get("/api/traits")}
        self.assertEqual(ts["TFT19_Beta"]["games"], 3)
        self.assertIn("name", ts["TFT19_Beta"])
        augs = {a["id"]: a for a in self.get("/api/augments")}
        self.assertEqual(augs["TFT19_Augment_Speed"]["games"], 3)
        self.assertEqual(augs["TFT19_Augment_Riot"]["games"], 1)

    def test_challengers_habits_quiz_plan(self):
        c = self.get("/api/challengers")
        self.assertEqual((c["set"], c["games"], c["mine"]), ("TFTSet19", 4, 6))
        self.assertEqual(self.get("/api/challengers?set=18")["games"], 1)
        for x in c["comps_thin"]:
            self.assertEqual(len(x), 5)                             # carry, mine, theirs, carry name, icon
        self.assertEqual(sorted(c["comps_thin"]), [["DA_A19", 3, 4, "A", "/api/assets/unit/DA_A19.png"], ["DA_D19", 3, 0, "D", "/api/assets/unit/DA_D19.png"]])
        for x in c.get("comps") or []:
            self.assertIn("carry_name", x)
        h = self.get("/api/habits")
        self.assertIn("habits", h)
        w = self.get("/api/tempo")
        self.assertEqual({c["key"] for c in w["checks"]}, {"level6", "level7", "level8", "hold", "pairs"})
        self.assertGreater(w["games"], 0)
        rows = self.get("/api/games")
        self.assertNotIn("tempo", rows[0])
        self.assertIn("checks", self.get(f"/api/games/{rows[0]['match_id']}")["tempo"])
        q = self.get("/api/quiz")
        self.assertEqual(q[0]["title"], "Roll now?")
        p = self.get("/api/plan")
        self.assertEqual(p["set"], 19)
        for hb in p["habits"]:
            self.assertTrue(hb["rule"], hb["key"])


class ReloadTest(unittest.TestCase):
    def test_rebuilds_when_a_source_changes(self):
        with tempfile.TemporaryDirectory() as d:
            data = fx.data_dir(d, [])
            calls = []
            orig = state.build
            state.build = lambda paths, timelines=None: calls.append(1) or orig(paths, fx.games())
            try:
                h = state.Holder(state.Paths(None, None, str(data)), interval=0)
                h.load()
                self.assertFalse(h.tick())
                p = data / "reports" / "moments.json"
                p.write_text("[]", encoding="utf-8")
                os.utime(p, (time.time() + 5, time.time() + 5))
                self.assertTrue(h.tick())
                self.assertEqual(len(calls), 2)
                self.assertEqual(h.state.quiz()[:1], [] if not h.state.plan else h.state.quiz()[:1])
            finally:
                state.build = orig


if __name__ == "__main__":
    unittest.main()
