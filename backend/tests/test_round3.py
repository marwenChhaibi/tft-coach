"""Round 3: challenger board job, /api/meta (openers, comps, items)."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import meta, state
from app.main import create_app
from jobs import challenger_boards as cb
from tftcoach import challengers

from . import fixtures_api as fx

BF = "DA_Component_BFSword"
BT = "DA_Bloodthirster"
EARLY = [("DA_A19", 2, [BF]), ("DA_B19", 1, []), ("DA_C19", 1, []), ("DA_H19", 1, [])]   # H: no cost known
SLAM = [("DA_A19", 2, [fx.IE]), ("DA_B19", 1, []), ("DA_C19", 1, []), ("DA_H19", 1, [])]
LATE = [("DA_A19", 2, [fx.IE, fx.GS, BT]), ("DA_B19", 2, []), ("DA_C19", 2, []), ("DA_D19", 2, []),
        ("DA_E19", 2, [fx.GS, fx.IE])]
D_LATE = [("DA_D19", 2, [fx.IE, fx.GS, BT]), ("DA_E19", 2, [])]


def board_at(label, late=LATE):
    return EARLY if label < "2-2" else SLAM if label < "3" else late


def raw(match_id, place, wins=False, late=LATE):
    """A MetaTFT game file as the site serves it (stage_data as JSON text)."""
    st = []
    for i, lab in enumerate(fx.LABELS):
        hp = 100 if wins else 100 - 4 * i
        s = fx.stage(lab, 7 if lab >= "3" else 4, hp, 0, board_at(lab, late), rerolls=7 if lab == "4-1" else 1)
        st.append(s)
    st[-1]["roster"]["player_status"]["Me"]["rank"] = place
    return {"summoner_name": "Me", "queue_id": "1100", "set": "TFTSet19", "datetime": (fx.T0 + fx.DAY) * 1000,
            "match_id": match_id, "stage_data": json.dumps(st), "end_game": {"localPlayer": {"ffaStanding": place}}}


def challenger_files():
    """6 games on carry A (places 1-6, the first 3 win every stage-2 fight), 2 on carry D."""
    files = {f"u{k}": raw(f"KR_{k}", k + 1, wins=k < 3) for k in range(6)}
    files.update({f"d{k}": raw(f"KR_D{k}", 7 + k, late=D_LATE) for k in range(2)})
    return files


def write_store(d, files, with_boards=True):
    games = {uid: dict(challengers._game(g), player="Champ") for uid, g in files.items()}
    (Path(d) / "challengers" / "games.json").write_text(
        json.dumps({"_meta": {"fetched_at": fx.T0 + 5 * fx.DAY}, "games": games}), encoding="utf-8")
    if with_boards:
        (Path(d) / "challengers" / "boards.json").write_text(json.dumps(
            {"games": {uid: {"rounds": cb.boards_of(g)} for uid, g in files.items()}}), encoding="utf-8")
    return games


class BoardsOf(unittest.TestCase):
    def test_keeps_units_stars_items_per_round(self):
        b = cb.boards_of(raw("KR_0", 1))
        self.assertEqual(sorted(b, key=challengers.academy.round_key)[0], "1-1")
        a = next(u for u in b["4-2"] if u["name"] == "DA_A19")
        self.assertEqual((a["stars"], sorted(a["items"])), (2, sorted([fx.IE, fx.GS, BT])))
        self.assertEqual(b["2-1"][0]["items"], [BF])
        self.assertIsNone(cb.boards_of({"stage_data": "not json"}))


class BoardJob(unittest.TestCase):
    """The job reads the files the lab downloaded, and asks nobody for anything."""
    NOW = fx.T0 + 6 * fx.DAY

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        (self.d / "challengers").mkdir()
        self.files = challenger_files()
        write_store(self.d, self.files, with_boards=False)
        no = mock.patch("urllib.request.urlopen", side_effect=AssertionError("asked the network"))
        no.start()
        self.addCleanup(no.stop)

    def lab(self, *uids, **other):
        """The lab's download has kept these files."""
        for uid, g in {**{u: self.files[u] for u in uids}, **other}.items():
            p = challengers.raw_path(self.d, uid)
            p.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(p, "wt", encoding="utf-8") as f:
                json.dump(g, f)

    def run_job(self, now=NOW):
        cb.refresh(self.d, now=now, log=lambda *a: None)
        return cb.load(self.d)

    def rec(self, *what):
        return [e for e in challengers.read_record(self.d) if e["what"] in what]

    def test_boards_come_from_the_kept_files(self):
        self.lab("u0", "u1")
        out = self.run_job()
        self.assertEqual({k: g["rounds"] for k, g in out["games"].items()},
                         {u: json.loads(json.dumps(cb.boards_of(self.files[u]))) for u in ("u0", "u1")})
        self.lab(*self.files)
        self.assertEqual(set(self.run_job()["games"]), set(self.files))

    def test_boards_from_before_stay_and_dropped_games_go(self):
        write_store(self.d, self.files)
        l6 = challengers.load(self.d)
        del l6["games"]["u1"]
        challengers._save(self.d, l6)
        self.lab("u0")
        self.assertEqual(set(self.run_job()["games"]), set(self.files) - {"u1"})

    def test_a_listed_game_gets_its_summary_and_boards_when_its_file_comes(self):
        l6 = challengers.load(self.d)
        del l6["games"]["u0"]
        l6["waiting"] = {"u0": [self.NOW - 3600, "CHALLENGER I 1500 LP"]}
        challengers._save(self.d, l6)
        challengers.Record(self.d, "games", self.NOW - 60).game("u0", "https://files/u0.json")
        out = self.run_job()
        self.assertNotIn("u0", out["games"])
        self.assertEqual(out["url"]["u0"], "https://files/u0.json", "the lab downloads what has an address here")
        self.lab("u0")
        self.assertIn("u0", self.run_job()["games"])
        l6 = challengers.load(self.d)
        self.assertEqual((l6["games"]["u0"]["rating"], l6["waiting"]), ("CHALLENGER I 1500 LP", {}))

    def test_a_file_without_boards_is_looked_at_once(self):
        self.lab(u0={"stage_data": "not json"})
        self.assertEqual(self.run_job()["skip"], ["u0"])
        with mock.patch.object(cb, "boards_of", side_effect=AssertionError("again")):
            self.assertEqual(self.run_job()["skip"], ["u0"])

    def test_waits_while_the_list_job_runs(self):
        self.lab("u0")
        l6 = challengers.load(self.d)
        l6["_meta"]["running"] = self.NOW - 60
        challengers._save(self.d, l6)
        self.assertEqual((self.run_job(), self.rec("finish")), ({}, []))

    def test_one_line_after_each_list(self):
        """samespot.last_list waits for a finished boards run after the list."""
        for _ in range(3):
            self.run_job()
        self.assertEqual([e["why"] for e in self.rec("finish")], ["complete"])
        challengers.Record(self.d, "games", self.NOW + 60).finish("complete")
        for i in range(3):
            self.run_job(self.NOW + 120 + i)
        self.assertEqual([(e["job"], e["why"]) for e in self.rec("finish")], [(j, "complete") for j in ("boards", "games", "boards")])

    def test_nothing_new_writes_nothing(self):
        self.lab(*self.files)
        self.run_job()
        before = cb.path(self.d).stat().st_mtime_ns
        self.run_job(self.NOW + 300)
        self.assertEqual(cb.path(self.d).stat().st_mtime_ns, before)


class MetaApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.timelines = fx.games()
        cls.d = fx.data_dir(cls.tmp.name, cls.timelines)
        write_store(cls.d, challenger_files())
        h = state.Holder(state.Paths(None, None, str(cls.d)), interval=0)
        h.state = state.build(h.paths, cls.timelines)
        cls.client = TestClient(create_app(h, watch=False))
        cls.client.__enter__()
        cls.m = cls.client.get("/api/meta?set=19").json()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def test_sources(self):
        src = {s["source"]: s for s in self.m["sources"]}
        ch = src["MetaTFT challenger recordings"]
        self.assertEqual((ch["games"], ch["games_with_boards"]), (8, 8))
        self.assertTrue(ch["fetched_at"].startswith("2026-12"))
        self.assertEqual(src["your games"]["games"], 6)

    def test_opener_strongest_three_and_counts(self):
        self.assertEqual(len(self.m["openers"]), 1)           # carry D's 2 games share it: 8 games, 1 group
        o = self.m["openers"][0]
        # A (an item) first, then C (cost 3) over B (cost 2) over H (cost unknown) at equal stars;
        # the opener is the 2 strongest, B is shown as the most common third unit
        self.assertEqual([u["id"] for u in o["units"]], ["DA_A19", "DA_C19", "DA_B19"])
        self.assertEqual([u["share"] for u in o["units"]], [1.0, 1.0, 1.0])
        self.assertEqual(o["units"][1]["cost"], 3)
        a = o["units"][0]
        self.assertEqual((a["stars"], [i["id"] for i in a["items"]]), (2, [BF]))
        self.assertEqual(a["icon"], "/api/assets/unit/DA_A19.png")
        self.assertEqual((o["games"], o["avg_place"], o["top4_rate"]), (8, 4.5, 0.5))
        self.assertEqual(o["win_streak_rate"], 0.375)          # 3 of 8 won every stage-2 fight
        first = o["common_carousel_or_first_items"][0]
        self.assertEqual((first["item"]["id"], first["games"], first["round"]), (fx.IE, 8, "2-2"))
        self.assertIsNone(o["yours"])                         # my games have B at 2 stars: my opener is A+B
        self.assertEqual(o["key"], "DA_A19+DA_C19")
        s = self.m["starters"]
        self.assertEqual(([x["key"] for x in s], [u["id"] for u in s[0]["units"]]), (["DA_A19"], ["DA_A19", "DA_C19", "DA_B19"]))   # my A-B-C games: places 1, 3, 5

    def test_comp_for_carry_a(self):
        self.assertEqual([c["carry"] for c in self.m["comps"]], ["DA_A19"])   # D has 2 games: under 5
        c = self.m["comps"][0]
        self.assertEqual((c["games"], c["avg_place"], c["play_rate"]), (6, 3.5, 0.75))
        self.assertEqual(c["carry_icon"], "/api/assets/unit/DA_A19.png")
        self.assertEqual({u["id"] for u in c["core_units"]}, {"DA_A19", "DA_B19", "DA_C19", "DA_D19", "DA_E19"})
        self.assertEqual([(x["item"]["id"], x["games"]) for x in c["carry_item_counts"]][:1], [(BT, 6)])
        top = c["carry_items"][0]
        self.assertEqual((sorted(i["id"] for i in top["items"]), top["games"]), (sorted([fx.IE, fx.GS, BT]), 6))
        self.assertEqual([(o["unit"]["id"], o["games"]) for o in c["other_items"]], [("DA_E19", 6)])
        self.assertEqual({(t["id"], t["tier"]) for t in c["traits"]}, {("TFT19_Alpha", 2), ("TFT19_Beta", 2)})
        self.assertEqual(c["level_timing"]["lvl7"], "3-1")
        self.assertIsNone(c["level_timing"]["lvl8"])
        self.assertEqual(c["level_timing"]["reached"]["lvl7"], 1.0)
        self.assertEqual((c["rolldown_round"], c["rolldown_level"]), ("4-1", 7))
        self.assertEqual(c["yours"], {"games": 3, "avg_place": 3.0, "top4_rate": 0.667})
        self.assertEqual((c["key"], c["name"]), ("DA_A19", c["carry_name"]))
        g = " | ".join(c["guide"])
        self.assertIn("Level 7 at 3-1", g)
        self.assertIn("Biggest roll at 4-1 at level 7 for the 2-star", g)
        self.assertIn("avg place 3.50", g)
        self.assertIn("You: 3 games at avg place 3.00", g)

    def test_items(self):
        it = {i["id"]: i for i in self.m["items"]}
        ie = it[fx.IE]
        self.assertEqual((ie["games"], ie["first_slam_rate"]), (8, 1.0))
        self.assertEqual(ie["icon"], "/api/assets/item/" + fx.IE + ".png")
        self.assertEqual([(h["id"], h["games"]) for h in ie["best_holders"]][:2], [("DA_A19", 6), ("DA_E19", 6)])
        self.assertEqual((ie["best_holders"][0]["cost"], ie["best_holders"][0]["top4_rate"]), (4, 0.667))
        self.assertNotIn(BF, it)                              # components are not listed
        self.assertEqual(it[BT]["first_slam_rate"], 0.0)

    def test_other_sets_and_no_boards(self):
        self.assertEqual(self.client.get("/api/meta?set=all").status_code, 200)
        m18 = self.client.get("/api/meta?set=18").json()
        self.assertEqual((m18["openers"], m18["comps"]), ([], []))   # one Set 18 game, no boards


class Pieces(unittest.TestCase):
    def test_tactics_percent_becomes_share(self):
        self.assertEqual((meta.pct_share(50.86), meta.pct_share(None)), (0.5086, None))

    def test_median_round_and_streak(self):
        self.assertEqual(meta._median_round(["4-1", "3-2", "5-1"]), "4-1")
        self.assertEqual(meta._median_round(["4-1", "3-2"]), "3-2")
        g = {"rounds": [{"round": "1-4", "hp": 100, "kind": "PVE"}] +
             [{"round": f"2-{k}", "hp": 100, "kind": "PVP"} for k in (1, 2, 3)]}
        self.assertTrue(meta.won_streak(g))
        g["rounds"][2]["hp"] = 90
        self.assertFalse(meta.won_streak(g))


if __name__ == "__main__":
    unittest.main()
