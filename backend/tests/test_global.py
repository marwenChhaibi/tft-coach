"""/api/global and jobs/global_stats.py: everybody's games."""
import json
import tempfile
import unittest
from unittest import mock
import urllib.error
from pathlib import Path

from fastapi.testclient import TestClient

from app import global_stats as gs
from app import state
from app.main import create_app
from jobs import global_stats as job
from tftcoach import gate

from . import fixtures_api as fx

C = "DA_Component_"
RECIPES = {"DA_Blade": [C + "Sword", C + "Sword"], "DA_Edge": [C + "Sword", C + "Vest"],
           "DA_Wall": [C + "Vest", C + "Vest"], "DA_Crest": [C + "Spatula", C + "Vest"],
           "DA_ThiefsGloves": [C + "Gloves", C + "Gloves"]}


def four(*xs):
    return "&".join(f"DA_{x}19" for x in xs)


def answers():
    """The four MetaTFT answers and the recipe file, two comps that share A, B, C and D."""
    build = lambda unit, items, n, avg: {"unit": unit, "buildName": items, "count": n, "avg": avg}  # noqa: E731
    clusters = {
        "1": {"name": [{"name": "DA_Alpha19", "type": "trait"}, {"name": "DA_A19", "type": "unit"},
                       {"name": "DA_B19", "type": "unit"}],
              "units_string": "DA_A19, DA_B19, DA_C19, DA_D19, DA_E19", "traits_string": "DA_Alpha19",
              "overall": {"count": 9000, "avg": 4.0}, "levelling": "lvl 7", "top_augments": ["secret"]},
        "2": {"name": [{"name": "DA_F19", "type": "unit"}],
              "units_string": "DA_A19, DA_B19, DA_C19, DA_D19, DA_F19, DA_TrainingDummy", "traits_string": "",
              "overall": {"count": 4000, "avg": 3.9}, "levelling": "Fast 8"}}
    early = lambda *rows: [{"unit_list": u, "count": n, "avg": a, "win": w} for u, n, a, w in rows]  # noqa: E731
    return {
        "comps_data": {"tft_set": "TFTSet19", "updated": "1797932761951",
                       "results": {"data": {"cluster_id": 77, "cluster_details": clusters}}},
        "comp_options": {"results": {"options": {
            "1": {"8": [{"units_list": four(*"ABCDEGHI"), "count": 600, "avg": 5.0},
                        {"units_list": four(*"ABCDEGHI"), "count": 200, "avg": 3.0},
                        {"units_list": four(*"ABCDEGH"), "count": 900, "avg": 1.0}]},
            "2": {"8": [{"units_list": four(*"ABCDFGHI"), "count": 100, "avg": 2.0}], "9": []}}}},
        "comp_builds": {"results": {"Overall": {}, "1": {"builds": [
            build("DA_A19", ["DA_Blade", "DA_Blade", "DA_Edge"], 3000, 3.8),
            build("DA_A19", ["DA_Wall", "DA_Wall", "DA_Wall"], 1000, 4.8),
            build("DA_A19", ["DA_Crest", "DA_Wall", "DA_Wall"], 9999, 1.0),
            build("DA_A19", ["DA_Blade"], 9999, 1.0)]},
            "2": {"builds": [build("DA_F19", ["DA_Blade", "DA_Edge", "DA_Blade"], 500, 4.0)]}}},
        "1": {"results": {"early_options": {
            "4": early((four(*"ABCD"), 3000, 4.0, 0.7), (four(*"ABCE"), 5000, 4.2, 0.6), (four("A"), 9000, 1, 1)),
            "5": early((four(*"ABCDE"), 2000, 3.9, 0.65), (four(*"ABGHI"), 2000, 3.0, 0.9))},
            "levels": [{"stage": "", "round": "", "count": 1, "level": 4},
                       {"stage": "3", "round": "2", "count": 1, "level": 6}],
            "ranks": [{"rank": r, "count": n, "avg": a} for r, n, a in (
                ("RANKUNKNOWN", 50, 1.0), ("IRON", 500, 3.0), ("BRONZE", 1500, 4.0), ("GOLD", 8000, 4.1),
                ("MASTER", 600, 4.4), ("CHALLENGER", 300, 4.8))],
            "trends": [{"day": "2026-12-20", "count": 5, "avg": 4.4}],
            "proComps": [{"player": "Someone#EUW"}]}},
        "2": {"results": {"early_options": {
            "4": early((four(*"ABCD") + "&DA_3StarPyke_InfernalIdol", 1000, 3.0, 0.9)), "5": []}, "levels": [],
            "ranks": [{"rank": "GOLD", "count": 2000, "avg": 3.9}, {"rank": "MASTER", "count": 2000, "avg": 4.0}]}},
        "cdragon": {"items": [{"apiName": k, "composition": v} for k, v in RECIPES.items()]
                    + [{"apiName": "TFT_Item_Old", "composition": ["a", "b"]}, {"apiName": "DA_A", "composition": []}]}}


class Fetch:
    def __init__(self, fail=()):
        self.data, self.fail, self.urls = answers(), fail, []

    def __call__(self, url):
        self.urls.append(url)
        key = "cdragon" if "communitydragon" in url else url.split("comp=")[1].split("&")[0] if "comp=" in url \
            else url.rsplit("/", 1)[1]
        if key in self.fail:
            raise OSError("down")
        return self.data[key]


def run(d, fetch, **kw):
    return job.run(d, fetch=fetch, sleep=lambda s: None, log=lambda *a: None, **kw)


class Job(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)

    def test_keeps_boards_of_the_right_size_and_no_names_or_augments(self):
        f = Fetch()
        out = run(self.d, f, now=1e6)
        self.assertEqual((out["set"], out["error"], len(f.urls)), (19, None, 6))
        self.assertIn("cluster_id=77", f.urls[-1])
        self.assertEqual([r[0] for r in out["held"]["4"] if r[-1] == "1"],
                         [["DA_A19", "DA_B19", "DA_C19", "DA_D19"], ["DA_A19", "DA_B19", "DA_C19", "DA_E19"]])
        self.assertEqual([r[1:] for r in out["held"]["4"] if r[-1] == "2"], [[1000, 3.0, 0.9, "2"]])   # idol dropped
        self.assertEqual([r[1:] for r in out["final"]["8"]], [[800, 4.5, "1"], [100, 2.0, "2"]])
        self.assertEqual(out["comps"]["1"]["reach"], {"6": "3-2"})
        self.assertEqual(out["comps"]["2"]["ranks"], {"GOLD": [2000, 3.9], "MASTER": [2000, 4.0]})
        self.assertNotIn("RANKUNKNOWN", out["comps"]["1"]["ranks"])
        self.assertNotIn("DA_TrainingDummy", out["comps"]["2"]["units"])
        self.assertEqual(set(out["recipes"]), set(RECIPES))
        self.assertEqual({tuple(b[1]) for b in out["builds"]},          # no emblem, no single item
                         {("DA_Blade", "DA_Blade", "DA_Edge"), ("DA_Wall",) * 3})
        text = job.path(self.d).read_text(encoding="utf-8")
        extra = job.path(self.d).with_name("details.json").read_text(encoding="utf-8")      # for the collector
        self.assertEqual(json.loads(extra)["comps"]["1"]["trends"][0]["count"], 5)
        self.assertNotIn("Someone", text + extra)
        self.assertNotIn("secret", text)

    def test_waits_12_hours_and_keeps_recipes(self):
        run(self.d, Fetch(), now=1e6)
        f = Fetch()
        run(self.d, f, now=1e6 + 3600)
        self.assertEqual(f.urls, [])
        run(self.d, f, now=1e6 + 13 * 3600)
        self.assertFalse(any("communitydragon" in u for u in f.urls))
        self.assertEqual(len(f.urls), 5)

    def test_failure_keeps_the_last_copy_and_retries_after_an_hour(self):
        good = run(self.d, Fetch(), now=1e6)
        bad = run(self.d, Fetch(fail=("comp_options",)), now=2e6)
        self.assertIn("OSError", bad["error"])
        self.assertEqual((bad["comps"], bad["fetched_at"]), (good["comps"], 1e6))
        f = Fetch()
        run(self.d, f, now=2e6 + 600)
        self.assertEqual(f.urls, [])
        self.assertIsNone(run(self.d, f, now=2e6 + 4000)["error"])

    def test_a_refusal_or_rate_limit_ends_the_run_at_once(self):
        def error(code, wait=None):
            return urllib.error.HTTPError("u", code, "no", {"Retry-After": wait} if wait else {}, None)
        for exc, again in ((error(403), 3600), (error(429, "20000"), 20000), (gate.Closed("shut"), 3600)):
            with self.subTest(exc), tempfile.TemporaryDirectory() as d:
                asked, good = [], Fetch()

                def fetch(url):
                    asked.append(url)
                    if "comp_details" in url:
                        raise exc
                    return good(url)
                run(d, fetch, now=1e6)
                self.assertEqual(sum("comp_details" in u for u in asked), 1, "not the other comps too")
                f = Fetch()
                run(d, f, now=1e6 + again - 60)
                self.assertEqual(f.urls, [])
                run(d, f, now=1e6 + again + 60)
                self.assertTrue(f.urls)

    def test_without_a_go_nothing_is_asked_and_the_copy_stays(self):
        run(self.d, Fetch(), now=1e6)
        before = {p: p.read_bytes() for p in Path(self.d).rglob("*") if p.is_file()}
        with mock.patch("urllib.request.urlopen") as ask:
            run(self.d, None, now=1e6 + 13 * 3600)
        ask.assert_not_called()
        self.assertEqual({p: p.read_bytes() for p in Path(self.d).rglob("*") if p.is_file()}, before)

    def test_once_a_day_after_the_list_and_the_recordings(self):
        t, log = 1_798_502_400, Path(self.d) / "challengers" / "record.jsonl"        # 29 December 2026, 00:00 UTC
        log.parent.mkdir()

        def event(at, what_job, what, **more):
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": at, "run": at, "job": what_job, "what": what, **more}) + "\n")

        def asked(at):
            f = Fetch()
            with mock.patch.object(gate, "closed", lambda *a: ""), mock.patch.object(job, "_fetch", lambda url, door: f(url)):
                run(self.d, None, now=at)
            return bool(f.urls)
        self.assertFalse(asked(t + 600), "no list yet")
        event(t + 700, "games", "finish", why="complete", pages=300)
        self.assertFalse(asked(t + 1200), "no recordings yet")
        event(t + 1300, "fights", "start")
        self.assertFalse(asked(t + 1400), "the recordings are at work")
        event(t + 1450, "fights", "finish", why="complete")
        full = gate.log_file(self.d, t)
        full.parent.mkdir()
        full.write_text("".join(json.dumps({"t": t + 1500 + i, "job": "fights"}) + "\n" for i in range(220)), encoding="utf-8")
        self.assertFalse(asked(t + 3600), "the hour has no room for all of them")
        full.unlink()
        with gate.alone(self.d, "global"):
            self.assertFalse(asked(t + 3600), "another copy is at work")
        self.assertTrue(asked(t + 3600))
        self.assertFalse(asked(t + 15 * 3600), "nothing 12 hours later")
        self.assertFalse(asked(t + 86400 - 1))
        self.assertFalse(asked(t + 86400 + 60), "the next day starts with its list")
        event(t + 86400 + 100, "games", "finish", why="complete", pages=300)
        event(t + 86400 + 200, "fights", "start")
        event(t + 86400 + 250, "fights", "finish", why="complete")
        self.assertTrue(asked(t + 86400 + 300))

    def test_one_comp_may_fail_but_not_all(self):
        out = run(self.d, Fetch(fail=("2",)), now=1e6)
        self.assertIsNone(out["error"])
        self.assertEqual(set(out["comps"]), {"1", "2"})
        self.assertIn("too many", run(self.d, Fetch(fail=("1", "2")), now=2e6)["error"])


class View(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            cls.raw = run(Path(d), Fetch(), now=1e6)
        cls.v = gs.view(cls.raw, lambda i: i, lambda u: {"id": u}, lambda i: {"id": i})

    def test_levels_merge_the_same_board_over_comps(self):
        four_, five, eight = self.v["levels"]
        self.assertEqual([(x["level"], x["kind"]) for x in self.v["levels"]], [(4, "held"), (5, "held"), (8, "final")])
        top = four_["boards"][0]
        self.assertEqual((top["games"], top["avg"], top["win"]), (4000, 3.75, 0.75))
        self.assertEqual([e["comp"] for e in top["ends"]], ["1", "2"])
        self.assertEqual([b["win"] for b in five["boards"]], [0.9, 0.65])
        self.assertEqual([b["games"] for b in eight["boards"]], [800])          # 100 games is too few

    def test_next_board_adds_at_most_two_units_and_keeps_the_most(self):
        nxt = self.v["levels"][0]["boards"][0]["next"]
        self.assertEqual([(n["add"], n["drop"]) for n in nxt], [(["DA_E19"], [])])   # not the stronger ABGHI: 3 new

    def test_component_gain_is_against_the_champions_own_average(self):
        a = self.v["champions"][0]
        self.assertEqual((a["unit"], a["games"], a["avg"]), ("DA_A19", 4000, 4.05))
        gain = {c["id"]: c["gain"] for c in a["components"]}
        self.assertEqual(a["components"][0]["id"], C + "Sword")
        self.assertAlmostEqual(gain[C + "Sword"], 0.25 * 3000 / 3500, places=3)
        self.assertAlmostEqual(gain[C + "Vest"], 0, places=3)                   # on every board: says nothing
        self.assertEqual(a["builds"][0]["items"], ["DA_Blade", "DA_Blade", "DA_Edge"])
        self.assertEqual(len(self.v["champions"]), 1)                           # F has too few boards

    def test_component_table(self):
        sword = self.v["components"][0]
        self.assertEqual(sword["id"], C + "Sword")
        self.assertEqual({i["id"]: i["other"] for i in sword["items"]}, {"DA_Blade": C + "Sword", "DA_Edge": C + "Vest"})
        self.assertEqual([h["unit"] for h in sword["champions"]], ["DA_A19"])

    def test_comps_that_work_as_well(self):
        first, second = self.v["comps"]
        self.assertEqual((first["id"], first["carry"], second["carry"]), ("2", "DA_F19", "DA_A19"))
        o = second["others"][0]
        self.assertEqual((o["comp"], len(o["shared"]), o["add"], o["components"]), ("2", 4, ["DA_F19"], 6))
        self.assertEqual([x["level"] for x in second["openers"]], [4, 5])
        self.assertEqual(second["openers"][0]["games"], 5000)                   # the most played one

    def test_results_by_rank(self):
        self.assertEqual([(r["id"], r["games"]) for r in self.v["ranks"]], [("BRONZE", 2000), ("GOLD", 10000), ("MASTER", 2900)])
        second, first = self.v["comps"]
        self.assertEqual(first["ranks"]["BRONZE"], {"games": 2000, "share": 1.0, "avg": 3.75, "less_played": False})
        self.assertEqual(first["ranks"]["GOLD"]["share"], 0.8)
        self.assertEqual((first["ranks"]["MASTER"]["games"], first["ranks"]["MASTER"]["avg"]), (900, None))   # too few
        self.assertNotIn("BRONZE", second["ranks"])
        self.assertTrue(second["ranks"]["GOLD"]["less_played"])

    def test_your_rank_and_files_from_before(self):
        self.assertIsNone(self.v["your_rank"])
        see = lambda raw, t: gs.view(raw, lambda i: i, lambda u: {"id": u}, lambda i: {"id": i}, t)  # noqa: E731
        self.assertEqual([see(self.raw, t)["your_rank"] for t in ("GOLD", "CHALLENGER", "IRON", "SILVER", "UNRANKED")],
                         ["GOLD", "MASTER", "BRONZE", None, None])
        old = {**self.raw, "comps": {k: {f: v for f, v in c.items() if f != "ranks"} for k, c in self.raw["comps"].items()}}
        self.assertEqual((see(old, "GOLD")["ranks"], see(old, "GOLD")["your_rank"]), ([], None))
        self.assertEqual(see(old, "GOLD")["comps"][0]["ranks"], {})
        self.assertIsNone(see(old, "GOLD")["scope"])

    def test_the_ranks_behind_the_totals(self):
        see = lambda raw: gs.view(raw, lambda i: i, lambda u: {"id": u}, lambda i: {"id": i})  # noqa: E731
        self.assertIsNone(self.v["scope"])                      # this fixture's totals fit no group of ranks
        for tiers, want in ((("DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"), {"id": "DIAMOND+", "label": "Diamond and up"}),
                            (("IRON", "GOLD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"), {"id": "ALL", "label": "All ranks"})):
            per = {"IRON": [900, 4.6], "GOLD": [7000, 4.5], "DIAMOND": [800, 4.2], "MASTER": [90, 4.1], "GRANDMASTER": [9, 4], "CHALLENGER": [5, 4]}
            comps = {k: {**c, "ranks": per, "games": sum(per[t][0] for t in tiers)} for k, c in self.raw["comps"].items()}
            self.assertEqual(see({**self.raw, "comps": comps})["scope"], want)

    def test_every_id_used_has_a_name(self):
        self.assertIn("DA_G19", self.v["units"])
        self.assertLessEqual({"DA_Blade", "DA_Edge", C + "Sword", C + "Vest"}, set(self.v["items"]))
        self.assertIsNone(gs.view({}, None, None, None))


class Api(unittest.TestCase):
    def test_empty_then_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = fx.data_dir(tmp, fx.games())

            def get():
                h = state.Holder(state.Paths(None, None, str(d)), interval=0)
                h.state = state.build(h.paths, fx.games())
                with TestClient(create_app(h, watch=False)) as c:
                    return c.get("/api/global").json()

            self.assertEqual((get()["set"], get()["levels"]), (None, []))
            run(d, Fetch(), now=1e6)
            got = get()
            self.assertEqual((got["set"], got["games"], got["error"]), (19, 13000, None))
            self.assertEqual(got["units"]["DA_A19"]["id"], "DA_A19")
            self.assertTrue(got["fetched_at"].startswith("1970-01-12"))
            (d / "profile").mkdir(exist_ok=True)
            (d / "profile" / "rank.json").write_text(json.dumps({"rank": {"tier": "GOLD"}}), encoding="utf-8")
            self.assertEqual(get()["your_rank"], "GOLD")
            json.dumps(got)


if __name__ == "__main__":
    unittest.main()
