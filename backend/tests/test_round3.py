"""Round 3: challenger board job, /api/meta (openers, comps, items)."""
import json
import tempfile
import unittest
import urllib.error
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


class FakeSite:
    """Leaderboard -> one player 'Champ' -> profile listing the game files."""

    def __init__(self, files, limit_after=None):
        self.files, self.calls, self.limit_after = files, [], limit_after

    def __call__(self, url):
        self.calls.append(url)
        if self.limit_after is not None and len(self.calls) > self.limit_after:
            raise challengers.RateLimited(url, 30)
        if "leaderboard" in url:
            return {"data": [{"riot_id": "Champ#KR1", "summoner_region": "kr"}, {"riot_id": "Other#X", "summoner_region": "kr"}]
                    if "offset=0" in url else []}
        if "lookup_by_riotid" in url:
            return {"app_matches": [{"uuid": u, "match_data_url": f"https://files/{u}.json"} for u in self.files]}
        uid = url.rsplit("/", 1)[1][:-5]
        return self.files[uid]


class BoardJob(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "challengers").mkdir()
        self.files = challenger_files()
        write_store(self.d, self.files, with_boards=False)

    def tearDown(self):
        self.tmp.cleanup()

    def run_job(self, site, **kw):
        cb.refresh(self.d, now=fx.T0 + 6 * fx.DAY, get=site, log=lambda *a: None, sleep=lambda s: None, **kw)
        return cb.load(self.d)

    def test_fetches_only_missing_games_and_only_their_players(self):
        site = FakeSite(self.files)
        out = self.run_job(site)
        self.assertEqual(set(out["games"]), set(self.files))
        profiles = [u for u in site.calls if "lookup_by_riotid" in u]
        self.assertEqual(len(profiles), 1)                   # only Champ, who played the games
        self.assertIn("Champ", profiles[0])
        site2 = FakeSite(self.files)
        self.run_job(site2)
        self.assertEqual(site2.calls, [])                    # nothing missing: no request at all

    def test_known_file_needs_no_profile_and_dropped_games_go(self):
        self.run_job(FakeSite(self.files))
        store = cb.load(self.d)
        del store["games"]["u0"]                              # lost its boards, url still known
        cb._save(self.d, store)
        l6 = challengers.load(self.d)
        del l6["games"]["u1"]                                 # L6 dropped it (out of its window)
        challengers._save(self.d, l6)
        site = FakeSite(self.files)
        out = self.run_job(site)
        self.assertEqual(site.calls, ["https://files/u0.json"])
        self.assertNotIn("u1", out["games"])
        self.assertIn("u0", out["games"])

    def test_rate_limit_stops_and_waits(self):
        out = self.run_job(FakeSite(self.files, limit_after=5))
        self.assertGreater(out["_meta"]["limited_until"], fx.T0 + 6 * fx.DAY)
        kept = len(out["games"])
        self.assertLess(kept, len(self.files))
        site = FakeSite(self.files)
        self.run_job(site)                                    # still inside the wait: no request
        self.assertEqual(site.calls, [])

    def test_waits_while_l6_runs(self):
        l6 = challengers.load(self.d)
        l6["_meta"]["running"] = fx.T0 + 6 * fx.DAY - 60
        challengers._save(self.d, l6)
        site = FakeSite(self.files)
        self.run_job(site)
        self.assertEqual(site.calls, [])

    def test_max_counts_game_files_only(self):
        out = self.run_job(FakeSite(self.files), max_new=2)
        self.assertEqual(len(out["games"]), 2)

    def rec(self, *what):
        return [e for e in challengers.read_record(self.d) if e["what"] in what]

    def test_an_address_is_kept_before_its_file_is_fetched(self):
        class Broken(FakeSite):
            def __call__(self, url):
                if url.endswith("u0.json"):
                    self.calls.append(url)
                    raise OSError("broken line")
                return super().__call__(url)

        site = Broken(self.files)
        out = self.run_job(site)
        self.assertNotIn("u0", out["games"])
        self.assertEqual(out["url"]["u0"], "https://files/u0.json")
        self.assertEqual({e["id"]: e["url"] for e in self.rec("game")}["u0"], "https://files/u0.json")
        self.assertEqual([(e["id"], e["code"]) for e in self.rec("failed")], [("u0", None)])
        self.assertEqual(site.calls.count("https://files/u0.json"), 1)
        self.run_job(site)                                    # same day: tried again, written down once
        self.assertEqual(site.calls.count("https://files/u0.json"), 2)
        self.assertEqual(len(self.rec("failed")), 1)

    def test_an_address_the_other_download_saw_needs_no_profile(self):
        rec = challengers.Record(self.d, "games", 1)
        for u in self.files:
            rec.game(u, f"https://files/{u}.json")
        site = FakeSite(self.files)
        self.assertEqual(set(self.run_job(site)["games"]), set(self.files))
        self.assertEqual([u for u in site.calls if "files/" not in u], [])

    def test_a_player_gone_from_the_ladder_or_a_page_without_the_game_is_a_failed_try(self):
        l6 = challengers.load(self.d)
        l6["games"]["u0"]["player"] = "Left"
        challengers._save(self.d, l6)
        class Full(FakeSite):
            def __call__(self, url):
                out = super().__call__(url)
                return out if "leaderboard" not in url or out["data"] else {"data": [{"riot_id": "Z#Z", "summoner_region": "kr"}]}

        site = Full({k: v for k, v in self.files.items() if k not in ("u0", "u1")})
        self.run_job(site)
        self.assertEqual({(e["id"], e["code"]) for e in self.rec("failed")}, {("u0", None), ("u1", None)})
        self.assertEqual(self.rec("finish")[-1]["why"], "complete")

    def test_a_failed_player_page_is_no_answer_about_the_games(self):
        class NoPage(FakeSite):
            def __call__(self, url):
                if "lookup_by_riotid" in url:
                    raise urllib.error.HTTPError(url, 404, "no page", None, None)
                return super().__call__(url)

        self.run_job(NoPage(self.files))
        self.assertEqual({(e["id"], e["code"]) for e in self.rec("failed")}, {(k, None) for k in self.files})

    def test_the_record_says_why_a_run_stopped(self):
        def offline(url):
            raise OSError("offline")

        self.run_job(offline)
        self.assertEqual([(e["why"], e["answered"]) for e in self.rec("finish")], [("offline", False)])
        self.run_job(FakeSite(self.files), max_new=2)
        self.assertEqual(self.rec("finish")[-1]["why"], "game cap")
        self.assertEqual(self.rec("failed"), [])              # not tried is not failed
        self.run_job(FakeSite(self.files, limit_after=2))
        self.assertEqual(self.rec("finish")[-1]["why"], "rate limit")
        self.assertEqual(self.rec("failed"), [])

    def test_nothing_to_do_is_written_down_once(self):
        self.run_job(FakeSite(self.files))
        for _ in range(3):
            self.run_job(FakeSite(self.files))
        ends = self.rec("finish")
        self.assertEqual(ends[-1]["why"], "complete")
        self.assertLessEqual(len(ends), 2)
        challengers.Record(self.d, "games", fx.T0 + 7 * fx.DAY).finish("complete")
        self.run_job(FakeSite(self.files))
        self.assertEqual(len(self.rec("finish")), len(ends) + 2)   # the other download's, and ours after it


class Control(unittest.TestCase):
    """A run of nothing but timeouts asks for one game file whose boards are here, to learn if it was offline."""
    setUp, tearDown, run_job, rec = BoardJob.setUp, BoardJob.tearDown, BoardJob.run_job, BoardJob.rec
    KNOWN, LATE = "https://files/u1.json", "https://files/u0.json"

    def ready(self):
        """Every game has its boards but u0, whose address is known. Returns the boards kept."""
        cb.refresh(self.d, now=fx.T0 + 5 * fx.DAY, get=FakeSite(self.files), log=lambda *a: None, sleep=lambda s: None)
        store = cb.load(self.d)
        del store["games"]["u0"]
        store["games"] = dict(sorted(store["games"].items(), key=lambda x: x[0] == "u1"))   # u1 came last
        cb._save(self.d, store)
        return store["games"]

    def site(self, control):
        """Everything times out, but asking for u1 again gives `control`."""
        self.asked = []

        def get(url):
            self.asked.append(url)
            if url != self.KNOWN:
                raise OSError("timed out")
            if isinstance(control, Exception):
                raise control
            return control
        return get

    def counted(self):
        """The games whose failures count: those of runs the site answered."""
        events = challengers.read_record(self.d)
        ran = challengers.heard(events)
        return {e["id"] for e in events if e["what"] == "failed" and (e["job"], e["run"]) in ran}

    def test_an_answer_makes_the_day_count(self):
        kept = self.ready()
        out = self.run_job(self.site(raw("KR_1", 8)))
        self.assertEqual((self.asked[0], self.asked[-1], self.asked.count(self.KNOWN)), (self.LATE, self.KNOWN, 1))
        self.assertEqual([e["id"] for e in self.rec("control")], ["u1"])
        self.assertEqual((self.counted(), self.rec("finish")[-1]["answered"]), ({"u0"}, True))
        self.assertEqual((out["games"], self.rec("finish")[-1]["new"]), (kept, 1), "nothing saved from it, nothing counted")

    def test_silence_does_not(self):
        self.ready()
        self.run_job(self.site(OSError("timed out")))
        self.assertEqual((self.asked.count(self.KNOWN), self.rec("finish")[-1]["why"], self.counted()), (1, "offline", set()))
        self.assertEqual([e["id"] for e in self.rec("failed")], ["u0"], "the control is no failed game")

    def test_a_refusal_is_an_answer_and_the_last_request(self):
        self.ready()
        self.run_job(self.site(urllib.error.HTTPError(self.KNOWN, 403, "no", None, None)))
        self.assertEqual((self.asked[-1], self.asked.count(self.KNOWN), self.rec("finish")[-1]["why"]), (self.KNOWN, 1, "refused"))

    def test_a_rate_limit_still_stops_the_next_runs(self):
        self.ready()
        out = self.run_job(self.site(challengers.RateLimited(self.KNOWN, 9000)))
        self.assertEqual((out["_meta"]["limited_until"], self.rec("finish")[-1]["why"]), (fx.T0 + 6 * fx.DAY + 9000, "rate limit"))
        self.run_job(self.site(None))
        self.assertEqual(self.asked, [])

    def test_none_after_an_answer_a_refusal_or_a_rate_limit(self):
        self.ready()
        for exc in (urllib.error.HTTPError(self.LATE, 403, "no", None, None), challengers.RateLimited(self.LATE, 30)):
            asked = []

            def get(url):
                asked.append(url)
                raise exc
            self.run_job(get)
            self.assertEqual((asked[0], self.KNOWN in asked, self.rec("control")), (self.LATE, False, []))

    def test_none_when_no_game_failed(self):
        self.ready()
        store = cb.load(self.d)
        del store["url"]["u0"]                                # its address must be looked up, and the ladder is silent
        cb._save(self.d, store)
        (self.d / "challengers" / "record.jsonl").unlink()
        self.run_job(self.site(raw("KR_1", 8)))
        self.assertEqual((self.KNOWN in self.asked, self.rec("control"), self.rec("failed")), (False, [], []))

    def test_none_while_the_other_download_runs(self):
        self.ready()
        with mock.patch.object(cb, "_l6_running", side_effect=lambda d, now: bool(self.asked)):
            self.run_job(self.site(raw("KR_1", 8)))
        self.assertEqual((self.KNOWN in self.asked, self.rec("control")), (False, []))

    def test_no_boards_here_nothing_to_compare_with(self):
        rec = challengers.Record(self.d, "games", 1)
        for u in self.files:
            rec.game(u, f"https://files/{u}.json")
        self.run_job(self.site(OSError("timed out")))
        self.assertEqual((self.asked.count(self.KNOWN), self.rec("control"), self.rec("finish")[-1]["why"]), (1, [], "offline"))

    def test_it_keeps_the_pause(self):
        self.ready()
        steps, get = [], self.site(raw("KR_1", 8))
        cb.refresh(self.d, now=fx.T0 + 6 * fx.DAY, get=lambda u: steps.append("ask") or get(u), log=lambda *a: None, pause=7,
                   sleep=lambda s: steps.append(s))
        self.assertEqual(steps, ["ask", 7] * len(self.asked))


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
