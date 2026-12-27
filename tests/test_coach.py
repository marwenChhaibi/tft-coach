import io
import json
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path

from tftcoach import coach, patchdata, report, sync
from tftcoach.boards import board_from_participant, parse_patch, pick_carry, top_trait
from tftcoach.db import DB
from tftcoach.riot import RateLimiter, RiotAuthError, RiotClient

from tests.fixtures import BIS, OFF, elite_lobbies, match, participant


def user_game(**kw):
    p = participant("me", **kw)
    m = match("EUW1_9999", [p] + [participant(f"o{i}", i + 2) for i in range(7)])
    return m, board_from_participant(m, p)


def bench_from(matches, elite):
    db = DB(":memory:")
    for m in matches:
        db.store_match(m)
    db.set_elite("challenger", [(p, 1000) for p in elite])
    return db


class BoardsTest(unittest.TestCase):
    def test_patch_from_release_tag_and_fallback(self):
        self.assertEqual(parse_patch("Linux Version 16.24.7 (x) [PUBLIC] <Releases/16.24>"), "16.24")
        self.assertEqual(parse_patch("Version 16.3.1.2 (x)"), "16.3")
        self.assertEqual(parse_patch(None), "unknown")

    def test_carry_is_unit_with_most_items_then_stars(self):
        units = [{"character_id": "a", "itemNames": ["x"], "tier": 3},
                 {"character_id": "b", "itemNames": ["x", "y"], "tier": 1},
                 {"character_id": "c", "itemNames": ["x", "y"], "tier": 2}]
        self.assertEqual(pick_carry(units)["character_id"], "c")
        self.assertIsNone(pick_carry([]))

    def test_top_trait_skips_unique_traits(self):
        traits = [{"name": "U", "num_units": 1, "style": 3, "tier_current": 1, "tier_total": 1},
                  {"name": "G", "num_units": 4, "style": 2, "tier_current": 2, "tier_total": 3},
                  {"name": "off", "num_units": 9, "style": 0, "tier_current": 0, "tier_total": 3}]
        self.assertEqual(top_trait(traits), "G")


class CoachTest(unittest.TestCase):
    def setUp(self):
        matches, elite = elite_lobbies()
        self.db = bench_from(matches, elite)
        self.bench = self.db.benchmark("16.24", exclude_puuid="me")

    def test_bad_game_gets_ranked_findings(self):
        _, game = user_game(placement=7, level=8, gold=31, carry_tier=1, items=OFF,
                            augments=["TFT16_Augment_Bad"], last_round=33)
        a = coach.analyze(game, self.bench)
        keys = [f["key"] for f in a["findings"]]
        for k in ("stars", "items", "level", "gold", "augments"):
            self.assertIn(k, keys)
        places = [f["places"] for f in a["findings"]]
        self.assertEqual(places, sorted(places, reverse=True))
        self.assertLessEqual(len(a["findings"]), coach.MAX_FINDINGS)
        self.assertEqual(a["summary"]["comp_n"], len(self.bench))

    def test_good_game_is_quiet(self):
        _, game = user_game(placement=1, level=9, gold=40, carry_tier=2, items=BIS)
        a = coach.analyze(game, self.bench)
        self.assertEqual(a["findings"], [])

    def test_small_benchmark_says_so(self):
        _, game = user_game(placement=8)
        a = coach.analyze(game, self.bench[:50])
        self.assertEqual(a["findings"], [])
        self.assertIn("need", a["note"])

    def test_weak_comp_names_stronger_comps(self):
        bench = []
        for i in range(400):
            strong = i % 2 == 0
            bench.append({"placement": 3 if strong else 6, "carry": "A" if strong else "B",
                          "carry_tier": 2, "carry_items": BIS, "top_trait": "t", "level": 8,
                          "gold_left": 0, "augments": []})
        game = dict(bench[1], patch="16.24", carry="B", placement=6)
        f = coach.f_comp(game, "carry", [b for b in bench if b["carry"] == "B"], bench, str)
        self.assertEqual(f["key"], "comp")
        self.assertAlmostEqual(f["places"], 1.5)
        self.assertIn("A carry (3.0)", f["detail"])

    def test_unknown_comp_falls_back_to_trait_then_nothing(self):
        bench = [{"placement": 4, "carry": "Z", "top_trait": "T", "carry_tier": 1,
                  "carry_items": [], "level": 8, "gold_left": 0, "augments": []}] * 40
        self.assertEqual(coach.comp_group({"carry": "Q", "top_trait": "T"}, bench)[0], "trait")
        self.assertEqual(coach.comp_group({"carry": "Q", "top_trait": "R"}, bench), (None, []))


class DbTest(unittest.TestCase):
    def test_benchmark_is_elite_ranked_same_patch_without_user(self):
        db = DB(":memory:")
        ps = [participant(f"p{i}", i + 1) for i in range(8)]
        db.store_match(match("M1", ps))
        db.store_match(match("M2", [participant("p0", 1)], queue_id=1090))  # normal game
        db.store_match(match("M3", [participant("p1", 1)],
                             version="Version 16.23.1 <Releases/16.23>"))
        db.set_elite("challenger", [("p0", 900), ("p1", 800), ("me", 1)])
        got = {(b["match_id"], b["puuid"]) for b in db.benchmark("16.24", exclude_puuid="me")}
        self.assertEqual(got, {("M1", "p0"), ("M1", "p1")})
        self.assertEqual(db.board("M1", "p3")["carry_items"], BIS)

    def test_no_patch_from_riot_uses_set_and_recent_days(self):
        # Riot's new client reports "TFT Unreal Version ?.?.?.?": no patch number at all
        unreal, day, t = "TFT Unreal Version ?.?.?.?", 86_400_000, 1_797_000_000_000
        db = DB(":memory:")
        db.store_match(match("NEW", [participant("p0", 2)], version=unreal, when=t - 3 * day))
        db.store_match(match("OLD", [participant("p0", 3)], version=unreal, when=t - 20 * day))
        db.store_match(match("MINE", [participant("me", 5)], version=unreal, when=t))
        db.set_elite("challenger", [("p0", 900)])
        game = db.board("MINE", "me")
        self.assertEqual(game["patch"], "unknown")
        got = db.benchmark(game["patch"], exclude_puuid="me", set_number=game["set_number"],
                           before_ms=game["game_datetime"], window_days=14)
        self.assertEqual([b["match_id"] for b in got], ["NEW"])
        self.assertEqual(coach.period(game), "Set 16, 14 days before this game")
        self.assertEqual(coach.period(dict(game, patch="16.24")), "patch 16.24")

    def test_set_elite_replaces_that_tier_only(self):
        db = DB(":memory:")
        db.set_elite("challenger", [("a", 1)])
        db.set_elite("grandmaster", [("b", 1)])
        db.set_elite("challenger", [("c", 2)])
        self.assertEqual(sorted(db.elite_puuids()), ["b", "c"])


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Seq(list):
    """Successive responses for one route; the last one repeats."""


class FakeRiot:
    """Routes URLs to canned payloads; records calls."""

    def __init__(self, routes):
        self.routes = routes
        self.urls = []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.urls.append(url)
        for frag, val in self.routes:
            if frag in url:
                if isinstance(val, Seq):  # successive responses
                    val = val.pop(0) if len(val) > 1 else val[0]
                if isinstance(val, Exception):
                    raise val
                return FakeResp(json.dumps(val).encode())
        raise urllib.error.HTTPError(url, 404, "nf", {}, None)


def client(routes, **kw):
    kw.setdefault("limits", ((10**6, 1.0),))  # the real limits would spin a no-op sleep
    return RiotClient("RGAPI-test", opener=FakeRiot(routes), sleep=lambda s: None, **kw)


class RiotTest(unittest.TestCase):
    def test_rate_limiter_waits_for_window(self):
        t = [0.0]
        slept = []

        def sleep(s):
            slept.append(s)
            t[0] += s

        rl = RateLimiter(((2, 1.0), (3, 10.0)), clock=lambda: t[0], sleep=sleep)
        for _ in range(3):
            rl.wait()
        self.assertAlmostEqual(t[0], 1.05)   # third call waited for the 1 s window
        rl.wait()                            # fourth call waits for the 10 s window
        self.assertGreaterEqual(t[0], 10.0)

    def test_retries_429_then_succeeds(self):
        err = urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "1"}, None)
        c = client([("/ids", Seq([err, ["M1", "M2"]]))])
        self.assertEqual(c.match_ids("p"), ["M1", "M2"])
        self.assertEqual(c.calls, 2)

    def test_expired_key_raises_clear_error(self):
        c = client([("/challenger", urllib.error.HTTPError("u", 403, "no", {}, None))])
        with self.assertRaises(RiotAuthError):
            c.league("challenger")

    def test_missing_key_refused(self):
        with self.assertRaises(RiotAuthError):
            RiotClient("")

    def test_routing_hosts(self):
        fake = FakeRiot([("/challenger", {"entries": [{"puuid": "p", "leaguePoints": 5}]}),
                         ("by-riot-id", {"puuid": "me"}), ("/ids", [])])
        c = RiotClient("k", platform="euw1", opener=fake, sleep=lambda s: None)
        self.assertEqual(c.league("challenger"), [("p", 5)])
        c.account_by_riot_id("Some Name", "EUW")
        c.match_ids("me", start_time=5)
        self.assertTrue(fake.urls[0].startswith("https://euw1.api.riotgames.com/tft/league/v1/challenger?queue=RANKED_TFT"))
        self.assertIn("europe.api.riotgames.com/riot/account/v1/accounts/by-riot-id/Some%20Name/EUW", fake.urls[1])
        self.assertIn("europe.api.riotgames.com/tft/match/v1/matches/by-puuid/me/ids?count=20&startTime=5", fake.urls[2])


class MineTest(unittest.TestCase):
    """sync.mine: every one of your games of the newest set that tft.db lacks, page by page."""

    def test_backfills_the_current_set_and_stops_at_the_last_set(self):
        def m(mid, set_n):
            g = match(mid, [participant("me", 3)] + [participant(f"o{i}", i + 2) for i in range(7)])
            g["info"]["tft_set_number"] = set_n
            return g
        sets = {"M1": 19, "M2": 19, "M3": 19, "M4": 19, "M5": 18, "M6": 18}
        routes = [("ids?count=3&start=3", ["M4", "M5", "M6"]), ("ids?count=3&start=6", ["M7"]),
                  ("ids?count=3", ["M1", "M2", "M3"])]
        routes += [(f"/matches/{k}", m(k, s)) for k, s in sets.items()]
        c = client(routes)
        db = DB(":memory:")
        db.store_match(m("M2", 19))
        res = sync.mine(c, db, "me", page=3, log=lambda *a: None)
        self.assertEqual(res, {"set": 19, "new_matches": 4, "match_ids_seen": 5})
        self.assertTrue(all(db.has_match(k) for k in ("M1", "M3", "M4", "M5")))
        self.assertFalse(db.has_match("M6"))                        # past the set change: never fetched
        self.assertFalse(any("start=6" in u or "/M6" in u for u in c._opener.urls))
        calls = c.calls
        self.assertEqual(sync.mine(c, db, "me", page=3, log=lambda *a: None)["new_matches"], 0)
        self.assertEqual(c.calls - calls, 2)                       # two id pages, no match refetched

    def test_remembers_when_your_games_were_checked_only_after_a_complete_run(self):
        db = DB(":memory:")
        broken = client([])
        broken.match_ids = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("key expired"))
        with self.assertRaises(RuntimeError):
            sync.mine(broken, db, "me", log=lambda *a: None, now=lambda: 50)
        self.assertIsNone(db.get_meta("own_games_checked"))
        sync.mine(client([("ids?count=100", [])]), db, "me", log=lambda *a: None, now=lambda: 70)
        self.assertEqual(db.get_meta("own_games_checked"), "70")


class EndToEndTest(unittest.TestCase):
    def test_sync_then_report(self):
        matches, elite = elite_lobbies(n_matches=40)
        by_id = {m["metadata"]["match_id"]: m for m in matches}
        mine, _ = user_game(placement=7, level=8, gold=25, carry_tier=1, items=OFF,
                            augments=["TFT16_Augment_Bad"])
        by_id["EUW1_9999"] = mine
        routes = [("/challenger", {"entries": [{"puuid": p, "leaguePoints": 1000} for p in elite]}),
                  ("by-puuid/me/ids", ["EUW1_9999"])]
        for p in elite:
            ids = [mid for mid, m in by_id.items() if p in m["metadata"]["participants"]]
            routes.append((f"by-puuid/{p}/ids", ids))
        routes += [(f"/matches/{mid}", m) for mid, m in by_id.items()]
        routes.append(("by-riot-id", {"puuid": "me"}))
        c = client(routes)
        db = DB(":memory:")
        res = sync.run(c, db, log=lambda *a: None)
        self.assertEqual(res["new_matches"], 40)
        calls = c.calls
        self.assertEqual(sync.run(c, db, log=lambda *a: None)["new_matches"], 0)  # nothing refetched
        self.assertEqual(c.calls - calls, 1 + len(elite))

        db.store_match(mine)
        game = db.board("EUW1_9999", "me")
        names = patchdata.Names({"TFT16_Jinx": "Jinx"})
        a = coach.analyze(game, db.benchmark("16.24", exclude_puuid="me"), names)
        with tempfile.TemporaryDirectory() as d:
            path = report.write_game(d, game, a, names)
            page = path.read_text(encoding="utf-8")
            self.assertIn("7th with Jinx carry", page)
            self.assertIn("Died with 25 gold", page)
            self.assertIn("Jinx carry", (Path(d) / "index.html").read_text(encoding="utf-8"))

    def test_sync_skipped_while_fresh(self):
        db = DB(":memory:")
        self.assertFalse(sync.fresh(db, 12, now=lambda: 100000))  # never synced
        db.set_meta("last_sync", 100000)
        self.assertTrue(sync.fresh(db, 12, now=lambda: 100000 + 11 * 3600))
        self.assertFalse(sync.fresh(db, 12, now=lambda: 100000 + 13 * 3600))


    def test_sync_log_file_only_written_when_a_download_runs(self):
        import contextlib
        from tftcoach.__main__ import main
        with tempfile.TemporaryDirectory() as d:
            db = DB(Path(d) / "tft.db")
            db.set_meta("last_sync", int(time.time()))
            log = Path(d) / "l1-sync-last.log"
            log.write_text("progress of the running sync\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                main(["--data-dir", d, "sync", "--max-age-hours", "12", "--log", str(log)])
            self.assertIn("kept", out.getvalue())
            self.assertEqual(log.read_text(), "progress of the running sync\n")
    def test_sync_lock_blocks_a_second_run_and_clears_after(self):
        db = DB(":memory:")
        self.assertFalse(sync.running(db, now=lambda: 100000))
        db.set_meta("sync_running", 100000)
        self.assertTrue(sync.running(db, now=lambda: 100000 + 5 * 3600))
        self.assertFalse(sync.running(db, now=lambda: 100000 + 7 * 3600))  # crashed run expires

        class Boom:
            calls = 0

            def league(self, tier):
                raise RuntimeError("network down")

        with self.assertRaises(RuntimeError):
            sync.run(Boom(), db, now=lambda: 200000)
        self.assertFalse(sync.running(db, now=lambda: 200001))  # lock cleared even on failure


class PatchDataTest(unittest.TestCase):
    RAW = {"items": [{"apiName": "TFT_Item_InfinityEdge", "name": "Infinity Edge"}],
           "setData": [{"champions": [{"apiName": "TFT16_Jinx", "characterName": "TFT16_Jinx", "name": "Jinx"}],
                        "traits": [{"apiName": "TFT16_Gunner", "name": "<b>Gunner</b>"}]}],
           "sets": {}}

    def test_names_and_fallback(self):
        n = patchdata.Names(patchdata.build_names(self.RAW))
        self.assertEqual(n("TFT16_Jinx"), "Jinx")
        self.assertEqual(n("TFT16_Gunner"), "Gunner")
        self.assertEqual(n("TFT16_Augment_PumpingUp"), "Pumping Up")

    def test_refresh_only_on_new_version_and_survives_outage(self):
        fetched = []

        def fetch(url, version=["1"]):
            fetched.append(url)
            if url == patchdata.META_URL:
                return json.dumps({"version": version[0]})
            return json.dumps(self.RAW)

        with tempfile.TemporaryDirectory() as d:
            patchdata.load(d, fetch=fetch, log=lambda *a: None)
            patchdata.load(d, fetch=fetch, log=lambda *a: None)
            self.assertEqual(fetched.count(patchdata.DATA_URL), 1)

            def down(url):
                raise OSError("offline")
            n = patchdata.load(d, fetch=down, log=lambda *a: None)
            self.assertEqual(n("TFT16_Jinx"), "Jinx")

    def test_stage_labels(self):
        self.assertEqual([report.stage(r) for r in (1, 4, 5, 11, 12, 19)],
                         ["1-1", "1-4", "2-1", "2-7", "3-1", "4-1"])




class OnePageTest(unittest.TestCase):
    def test_l1_and_rounds_share_one_page_ranked_by_places(self):
        from tests.test_academy import name as rname, rnd, timeline
        from tftcoach import rounds
        matches, elite = elite_lobbies(n_matches=40)
        db = DB(":memory:")
        for m in matches:
            db.store_match(m)
        db.set_elite("challenger", [(p, 1000) for p in elite])
        mine, _ = user_game(placement=7, level=8, gold=25, carry_tier=1, items=OFF)
        db.store_match(mine)
        game = db.board("EUW1_9999", "me")
        names = patchdata.Names({"TFT16_Jinx": "Jinx"})
        a1 = coach.analyze(game, db.benchmark("16.24", exclude_puuid="me"), names)
        self.assertTrue(a1["findings"])
        rs = [rnd(f"2-{i}", hp_start=100 - 6 * (i - 1), hp_end=100 - 6 * i, outcome="defeat") for i in range(1, 6)]
        t = timeline(rs, placement=7)
        t["match_id"] = "EUW1_9999"
        a4 = rounds.analyze(t, {}, rname)
        with tempfile.TemporaryDirectory() as d:
            summ = rounds.across([t], {})
            summ["habits"] = {"habits": [{"key": "streak", "label": "x", "hit": 1, "games": 1, "share": 1.0,
                                          "place_with": 9.0, "place_without": 3.0, "per_game": 6.0}]}
            report.write_across(d, summ)                                     # 6 places: ranks first
            report.write_rounds(d, t, a4, {}, rname)
            page = report.write_game(d, game, a1, names).read_text(encoding="utf-8")
            self.assertIn("7th with", page)                                  # layer 1 title wins
            self.assertIn("Against top players", page)
            self.assertIn("Round by round", page)
            self.assertIn("1. Lost 5 fights in a row", page)
            self.assertIn("≈ 6.0 places: your average place in games with this habit", page)
            self.assertIn(f"2. {a1['findings'][0]['title']}", page)
            self.assertEqual(sorted(p.name for p in Path(d).glob("EUW1_9999*")), ["EUW1_9999.html"])
            entry = json.loads((Path(d) / "games.json").read_text())["EUW1_9999"]
            self.assertTrue(entry["l1"] and entry["rounds"])
            self.assertEqual(entry["top"], "Lost 5 fights in a row (2-1 to 2-5)")


if __name__ == "__main__":
    unittest.main()
