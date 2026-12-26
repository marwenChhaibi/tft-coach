import json
import tempfile
import unittest
import urllib.error

from tftcoach import challengers

NOW = 1798000000.0
LABELS = ["1-1", "1-2", "1-3", "1-4", "2-1", "2-2", "2-3", "2-4", "2-5", "2-6", "2-7", "3-1", "3-2",
          "3-3", "3-5", "4-1", "4-2"]


def stage(label, level, gold, hp, rerolls, rank=0, stars=1, carry="TFT19_A"):
    me = "Pro"
    return {"match_info": {"round_type": {"stage": label, "type": "PVP", "name": "x"}},
            "me": {"gold": str(gold), "health": str(hp), "xp": {"level": level, "current_xp": 0, "xp_max": 10}},
            "board": {"board_pieces": {"c0": {"name": carry, "level": str(stars), "item_1": "IE", "item_2": "GS"},
                                       "c1": {"name": "TFT19_B", "level": "1"}}},
            "roster": {"player_status": {me: {"health": hp, "xp": level, "rank": rank}}},
            "round_start_health": {"player_status": {me: {"health": hp, "xp": level}}},
            "rerolls": rerolls}


def recording(place=2, level=6, rolls_at=None, queue="1100", set_name="TFTSet19", ended=NOW - 3600, labels=LABELS,
              carry="TFT19_A"):
    st = [stage(lab, level, 30, 80, 1 + ((rolls_at or {}).get(lab, 0)), stars=2 if lab >= "3" else 1, carry=carry)
          for lab in labels]
    st[-1]["roster"]["player_status"]["Pro"]["rank"] = place
    return {"summoner_name": "Pro", "queue_id": queue, "set": set_name, "datetime": ended * 1000,
            "match_id": "KR_1", "stage_data": json.dumps(st)}


class FakeSite:
    """Leaderboard -> two players; the first records 3 games (one too old), the second none."""

    def __init__(self, fail_board=False):
        self.calls, self.fail_board = [], fail_board
        old = (NOW - 30 * 86400) * 1000
        self.apps = [{"uuid": "u1", "created_timestamp": (NOW - 7200) * 1000, "match_data_url": "https://m/u1.json"},
                     {"uuid": "u2", "created_timestamp": (NOW - 3600) * 1000, "match_data_url": "https://m/u2.json"},
                     {"uuid": "u3", "created_timestamp": old, "match_data_url": "https://m/u3.json"},
                     {"uuid": "u4", "created_timestamp": (NOW - 100) * 1000, "match_data_url": "https://m/u4.json"}]

    def __call__(self, url):
        self.calls.append(url)
        if "leaderboard" in url:
            if self.fail_board:
                raise OSError("offline")
            return {"data": [{"riot_id": "Pro#KR1", "summoner_region": "kr", "rating": "CHALLENGER I 1500 LP"},
                             {"riot_id": "Quiet#EUW", "summoner_region": "euw1"},
                             {"riot_id": "NoTag", "summoner_region": "kr"}]}
        if "/KR/Pro/KR1" in url:
            return {"app_matches": self.apps}
        if "lookup_by_riotid" in url:
            return {"app_matches": []}
        if url.endswith("u4.json"):
            return recording(queue="1090")          # normal game: skipped, remembered
        return recording(place=1 if "u1" in url else 6)


class SpacingTest(unittest.TestCase):
    """Every request to MetaTFT starts at least 3 seconds after the one before it, retries included."""

    def run_job(self, site):
        """One run of the list job on a made-up time. Returns when each request started, and when the job ended."""
        import io
        from unittest import mock
        passed, asked = [NOW], []

        def sleep(s):
            passed[0] += s

        def urlopen(req, timeout=None):
            asked.append(passed[0])
            passed[0] += 0.1                       # the site answers fast
            out = site(req.full_url)
            return io.BytesIO(json.dumps(out).encode())

        with tempfile.TemporaryDirectory() as d, mock.patch("urllib.request.urlopen", urlopen), \
                mock.patch.object(challengers.time, "sleep", sleep):
            challengers.refresh(d, now=NOW, get=lambda u: challengers._get(u, sleep=sleep), log=lambda m: None)
        return asked, passed[0]

    def check(self, asked, end, n):
        self.assertEqual(len(asked), n)
        self.assertGreaterEqual(asked[0] - NOW, 3)          # another job may have asked a moment ago
        self.assertGreaterEqual(min(b - a for a, b in zip(asked, asked[1:] + [end])), 3)     # and one may follow

    def test_ladder_players_and_games(self):
        asked, end = self.run_job(FakeSite())
        self.check(asked, end, 3 + 6 + 3)       # the made-up ladder gives the same three rows on each page

    def test_after_a_failed_page_or_game(self):
        site = FakeSite()

        def broken(url):
            if "Quiet" in url or url.endswith("u2.json"):
                raise urllib.error.HTTPError(url, 500, "broken", {}, None)
            return site(url)
        asked, end = self.run_job(broken)
        self.assertGreater(len(asked), 10)
        self.check(asked, end, len(asked))

    def test_when_the_ladder_fails(self):
        asked, end = self.run_job(FakeSite(fail_board=True))
        self.check(asked, end, 1)

    def test_when_the_site_asks_for_less_than_3_seconds(self):
        def busy(url):
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {"Retry-After": "0"}, None)
        asked, end = self.run_job(busy)
        self.check(asked, end, 1 + challengers.RETRIES)

    def test_running_is_told_apart(self):
        """scripts/refresh.vbs asks this before its other MetaTFT steps: the list job outlives the task that started it."""
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(challengers.running(d, NOW))
            seen = []

            def site(url):
                seen.append(challengers.running(d, NOW + 1700))
                return FakeSite()(url)
            challengers.refresh(d, now=NOW, get=site, log=lambda m: None, pause=0, top=100)
            self.assertTrue(seen and all(seen))
            self.assertFalse(challengers.running(d, NOW + 1700))
            challengers._save(d, {"_meta": {"running": NOW}, "games": {}})      # a crash: not forever
            self.assertFalse(challengers.running(d, NOW + challengers.RUNNING_H * 3600))


class RefreshTest(unittest.TestCase):
    def test_downloads_new_ranked_games_once(self):
        with tempfile.TemporaryDirectory() as d:
            site, logs = FakeSite(), []
            store = challengers.refresh(d, now=NOW, get=site, log=logs.append, pause=0, top=100)
            self.assertEqual(sorted(store["games"]), ["u1", "u2"])
            self.assertEqual(store["skip"], ["u4"])
            self.assertEqual(store["games"]["u1"]["placement"], 1)
            self.assertEqual(store["games"]["u2"]["placement"], 6)
            self.assertEqual(store["games"]["u1"]["set"], "TFTSet19")
            self.assertEqual(store["games"]["u1"]["rating"], "CHALLENGER I 1500 LP")
            self.assertFalse(any("u3" in c for c in site.calls), "a game older than the window is not fetched")
            self.assertIn("3 downloaded from 1 of 2 top players who record; 2 kept", logs[-1])
            # within MAX_AGE_H: nothing is fetched
            site2 = FakeSite()
            challengers.refresh(d, now=NOW + 3600, get=site2, log=logs.append, pause=0)
            self.assertEqual(site2.calls, [])
            # later: the same games are not downloaded again
            site3 = FakeSite()
            store = challengers.refresh(d, now=NOW + 13 * 3600, get=site3, log=logs.append, pause=0, top=100)
            self.assertFalse(any(c.endswith(".json") for c in site3.calls))
            self.assertEqual(len(store["games"]), 2)

    def test_offline_keeps_the_cache(self):
        with tempfile.TemporaryDirectory() as d:
            challengers.refresh(d, now=NOW, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            logs = []
            store = challengers.refresh(d, now=NOW + 13 * 3600, get=FakeSite(fail_board=True), log=logs.append,
                                        pause=0)
            self.assertEqual(len(store["games"]), 2)
            self.assertIn("keeping 2 cached games", logs[-1])
            self.assertEqual(len(challengers.load(d)["games"]), 2)

    def test_games_age_out_of_the_window(self):
        with tempfile.TemporaryDirectory() as d:
            challengers.refresh(d, now=NOW, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            later = NOW + (challengers.WINDOW_DAYS + 1) * 86400
            store = challengers.refresh(d, now=later, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            self.assertEqual(store["games"], {})

    def test_rate_limit_stops_the_run_and_retries_in_an_hour(self):
        class Limited(FakeSite):
            def __call__(self, url):
                if url.endswith("u2.json"):
                    raise challengers.RateLimited(url)
                return super().__call__(url)
        with tempfile.TemporaryDirectory() as d:
            logs = []
            store = challengers.refresh(d, now=NOW, get=Limited(), log=logs.append, pause=0, top=100)
            self.assertEqual(list(store["games"]), [])        # u4 (normal game) first, then u2 hit the limit
            self.assertIn("stopped by MetaTFT's rate limit", logs[-1])
            site = FakeSite()
            challengers.refresh(d, now=NOW + 1800, get=site, log=logs.append, pause=0, top=100)
            self.assertEqual(site.calls, [])                  # not before the hour
            store = challengers.refresh(d, now=NOW + 3700, get=FakeSite(), log=logs.append, pause=0, top=100)
            self.assertEqual(sorted(store["games"]), ["u1", "u2"])

    def test_get_waits_on_429_then_gives_up(self):
        import io
        import urllib.error
        from unittest import mock
        err = urllib.error.HTTPError("https://m/x.json", 429, "Too Many Requests", {"Retry-After": "7"}, io.BytesIO())
        waits = []
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(challengers.RateLimited):
                challengers._get("https://m/x.json", sleep=waits.append)
        self.assertEqual(waits, [7] * challengers.RETRIES)

    def test_a_long_retry_after_stops_at_once(self):
        import io
        import urllib.error
        from unittest import mock
        err = urllib.error.HTTPError("https://m/x.json", 429, "Too Many Requests", {"Retry-After": "2981"},
                                     io.BytesIO())
        waits = []
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(challengers.RateLimited) as ctx:
                challengers._get("https://m/x.json", sleep=waits.append)
        self.assertEqual(waits, [])
        self.assertEqual(ctx.exception.wait, 2981)

    def test_the_next_try_waits_as_long_as_the_site_asks(self):
        class Limited(FakeSite):
            def __call__(self, url):
                if url.endswith(".json"):
                    raise challengers.RateLimited(url, wait=3 * 3600)
                return super().__call__(url)
        with tempfile.TemporaryDirectory() as d:
            challengers.refresh(d, now=NOW, get=Limited(), log=lambda m: None, pause=0, top=100)
            site = FakeSite()
            challengers.refresh(d, now=NOW + 2 * 3600, get=site, log=lambda m: None, pause=0, top=100)
            self.assertEqual(site.calls, [])
            store = challengers.refresh(d, now=NOW + 3 * 3600 + 60, get=FakeSite(), log=lambda m: None,
                                        pause=0, top=100)
            self.assertEqual(sorted(store["games"]), ["u1", "u2"])

    def test_a_second_run_skips_while_one_runs(self):
        with tempfile.TemporaryDirectory() as d:
            seen = []

            class Nested(FakeSite):
                def __call__(self, url):
                    if not seen:                      # the auto-refresh starts another run meanwhile
                        seen.append(challengers.refresh(d, now=NOW + 300, get=FakeSite(), log=lambda m: None,
                                                        pause=0))
                    return super().__call__(url)
            logs = []
            store = challengers.refresh(d, now=NOW, get=Nested(), log=logs.append, pause=0, top=100)
            self.assertEqual(seen[0].get("games") or {}, {})
            self.assertEqual(len(store["games"]), 2)
            self.assertNotIn("running", challengers.load(d)["_meta"])
            # a run that died long ago does not block forever
            dead = {"_meta": {"running": NOW - 3 * 3600}, "games": {}, "skip": []}
            challengers._save(d, dead)
            store = challengers.refresh(d, now=NOW, get=FakeSite(), log=logs.append, pause=0, top=100)
            self.assertEqual(len(store["games"]), 2)

    def rec(self, d, *what):
        return [e for e in challengers.read_record(d) if e["what"] in what]

    def test_the_record_keeps_every_game_with_its_address(self):
        with tempfile.TemporaryDirectory() as d:
            challengers.refresh(d, now=NOW, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            games = {e["id"]: e for e in self.rec(d, "game")}
            self.assertEqual({k: g["url"] for k, g in games.items()}, {f"u{i}": f"https://m/u{i}.json" for i in (1, 2, 4)})
            self.assertEqual(games["u1"]["created"], NOW - 7200)
            self.assertEqual({e["id"]: e["ended"] for e in self.rec(d, "got")}, {"u1": NOW - 3600, "u2": NOW - 3600})
            self.assertEqual([e["id"] for e in self.rec(d, "unusable")], ["u4"])
            end = self.rec(d, "finish")[0]
            self.assertEqual((end["why"], end["answered"], end["failed_pages"], end["unnamed"]), ("complete", True, 0, 1))
            # weeks later the cache forgets the games, the record does not; nothing is written twice
            challengers.refresh(d, now=NOW + 20 * 86400, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            self.assertEqual(challengers.load(d)["games"], {})
            self.assertEqual({e["id"] for e in self.rec(d, "game")}, {"u1", "u2", "u4"})
            self.assertEqual(len(self.rec(d, "game")), 3)

    def test_the_record_keeps_failed_games_once_a_day(self):
        class Gone(FakeSite):
            def __call__(self, url):
                if url.endswith("u1.json"):
                    raise urllib.error.HTTPError(url, 404, "gone", None, None)
                if url.endswith("u2.json"):
                    raise OSError("broken line")
                return super().__call__(url)

        with tempfile.TemporaryDirectory() as d:
            for hours in (0, 1, 24):
                challengers.refresh(d, now=NOW + hours * 3600, get=Gone(), log=lambda m: None, pause=0, top=100, max_age_h=0)
            fails = [(e["id"], e["code"], int(e["t"] // 86400) - int(NOW // 86400)) for e in self.rec(d, "failed")]
            self.assertEqual(sorted(fails, key=str), sorted([("u1", 404, 0), ("u1", 404, 1), ("u2", None, 0), ("u2", None, 1)], key=str))
            self.assertEqual({e["id"] for e in self.rec(d, "game")}, {"u1", "u2", "u4"})

    def test_an_unreadable_end_is_kept_as_none(self):
        class NoEnd(FakeSite):
            def __call__(self, url):
                g = super().__call__(url)
                return dict(g, datetime=None) if url.endswith("u1.json") else g

        with tempfile.TemporaryDirectory() as d:
            store = challengers.refresh(d, now=NOW, get=NoEnd(), log=lambda m: None, pause=0, top=100)
            self.assertNotIn("u1", store["games"])       # the page still leaves it out
            self.assertEqual({e["id"]: e["ended"] for e in self.rec(d, "got")}, {"u1": None, "u2": NOW - 3600})

    def test_the_record_says_why_a_run_was_not_complete(self):
        class Limited(FakeSite):
            def __call__(self, url):
                if "/KR/Pro" in url:
                    raise challengers.RateLimited(url, 30)
                return super().__call__(url)

        class Offline(FakeSite):
            def __call__(self, url):
                raise OSError("offline")

        class Empty(FakeSite):
            def __call__(self, url):
                return {"data": []} if "offset=100" in url else super().__call__(url)

        def why(site, **kw):
            with tempfile.TemporaryDirectory() as d:
                challengers.refresh(d, now=NOW, get=site, log=lambda m: None, pause=0, **dict({"top": 100}, **kw))
                e = self.rec(d, "finish")[-1]
                return e["why"], e["answered"], {g["id"] for g in self.rec(d, "game")}

        self.assertEqual(why(Limited()), ("rate limit", True, set()))
        self.assertEqual(why(Offline()), ("no ladder", False, set()))
        self.assertEqual(why(Empty(), top=200)[0], "empty ladder page")
        # full: the games it had no room for are still known, and the other players are still looked at
        self.assertEqual(why(FakeSite(), max_new=1), ("complete", True, {"u1", "u2", "u4"}))

    def test_the_last_list_waits_for_its_moment(self):
        z, hour = challengers.LAST_COUNT, 3600
        def runs(last, now):
            with tempfile.TemporaryDirectory() as d:
                challengers._save(d, {"_meta": {"fetched_at": last}, "games": {}, "skip": []})
                site = FakeSite()
                challengers.refresh(d, now=now, get=site, log=lambda m: None, pause=0, top=100)
                return bool(site.calls)
        self.assertFalse(runs(z - 13 * hour, z - 0.5 * hour), "a list now would push the next one to 6 January")
        self.assertFalse(runs(z - 40 * hour, z - 12 * hour))
        self.assertFalse(runs(z - 40 * hour, z))
        self.assertTrue(runs(z - 40 * hour, z + 1))
        self.assertTrue(runs(z - 40 * hour, z - 12 * hour - 1), "12 hours old again right at the moment")
        self.assertTrue(runs(z - 12 * hour - 1, z + 1))
        self.assertFalse(runs(z - 11 * hour, z + 1), "still never two within 12 hours")

    def test_a_full_run_still_looks_at_every_player(self):
        class Two(FakeSite):
            def __call__(self, url):
                if "/EUW1/Quiet/EUW" in url:
                    self.calls.append(url)
                    return {"app_matches": [{"uuid": "v1", "created_timestamp": (NOW - 50) * 1000, "match_data_url": "https://m/v1.json"}]}
                return super().__call__(url)

        def files(site):
            return [c for c in site.calls if c.endswith(".json")]

        with tempfile.TemporaryDirectory() as d:
            site = Two()
            store = challengers.refresh(d, now=NOW, get=site, log=lambda m: None, pause=0, top=100, max_new=1)
            self.assertEqual((files(site), list(store["games"]) + store["skip"]), (["https://m/u4.json"], ["u4"]), "the limit holds")
            self.assertEqual({e["id"]: e["url"] for e in self.rec(d, "game")},
                             {i: f"https://m/{i}.json" for i in ("u1", "u2", "u4", "v1")})
            e = self.rec(d, "finish")[-1]
            self.assertEqual((e["why"], e["pages"], e["new"], e["waiting"]), ("complete", 2, 1, 3))
            site = Two()                                     # the next run brings the rest, each game once
            store = challengers.refresh(d, now=NOW + 13 * 3600, get=site, log=lambda m: None, pause=0, top=100)
            self.assertEqual(sorted(files(site)), [f"https://m/{i}.json" for i in ("u1", "u2", "v1")])
            self.assertEqual((sorted(store["games"]), self.rec(d, "finish")[-1]["waiting"]), (["u1", "u2", "v1"], 0))

    def test_a_full_run_that_broke_off_is_not_complete(self):
        class Bad(FakeSite):
            def __init__(self, exc):
                super().__init__()
                self.exc = exc

            def __call__(self, url):
                if "/EUW1/Quiet/EUW" in url:
                    raise self.exc
                return super().__call__(url)

        for exc, why in ((OSError("broken page"), "player pages failed"), (challengers.RateLimited("u", 30), "rate limit")):
            with self.subTest(why), tempfile.TemporaryDirectory() as d:
                challengers.refresh(d, now=NOW, get=Bad(exc), log=lambda m: None, pause=0, top=100, max_new=1)
                self.assertEqual(self.rec(d, "finish")[-1]["why"], why)

    def test_one_failed_player_page_in_twenty_is_let_through(self):
        class Many(FakeSite):
            def __init__(self, bad):
                super().__init__()
                self.bad = bad

            def __call__(self, url):
                if "leaderboard" in url:
                    return {"data": [{"riot_id": f"P{i}#A", "summoner_region": "kr"} for i in range(40)]}
                if "lookup_by_riotid" in url and any(f"/P{i}/" in url for i in range(self.bad)):
                    raise OSError("broken page")
                return {"app_matches": []}

        for bad, why in ((2, "complete"), (3, "player pages failed")):
            with tempfile.TemporaryDirectory() as d:
                challengers.refresh(d, now=NOW, get=Many(bad), log=lambda m: None, pause=0, top=100)
                e = self.rec(d, "finish")[0]
                self.assertEqual((e["why"], e["failed_pages"], e["pages"]), (why, bad, 40))

    def test_recordings_beyond_the_newest_are_counted_until_taken(self):
        with tempfile.TemporaryDirectory() as d:
            challengers.refresh(d, now=NOW, get=FakeSite(), log=lambda m: None, pause=0, top=100, per_player=2)
            self.assertEqual([e["id"] for e in self.rec(d, "beyond")], ["u1"])
            self.assertEqual({e["id"] for e in self.rec(d, "game")}, {"u2", "u4"})

    def test_games_from_before_the_record_are_added(self):
        with tempfile.TemporaryDirectory() as d:
            challengers.refresh(d, now=NOW, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            challengers.record_path(d).unlink()
            challengers.Record(d, "boards", NOW).game("u1", "https://m/u1.json")   # the boards job came first
            challengers.refresh(d, now=NOW + 13 * 3600, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            self.assertEqual({e["id"] for e in self.rec(d, "got")}, {"u1", "u2"})
            self.assertEqual(challengers.Record(d, "x", NOW, start=False).urls["u2"], "https://m/u2.json")

    def test_a_line_cut_short_by_a_crash_loses_only_itself(self):
        with tempfile.TemporaryDirectory() as d:
            challengers.Record(d, "games", NOW).game("a", "https://m/a.json")
            with open(challengers.record_path(d), "a", encoding="utf-8") as f:
                f.write('{"t":1,"what":"ga')
            challengers.Record(d, "games", NOW).game("b", "https://m/b.json")
            self.assertEqual([e.get("id") for e in challengers.read_record(d)], [None, "a", None, "b"])

    def test_a_record_that_cannot_be_written_does_not_stop_the_download(self):
        with tempfile.TemporaryDirectory() as d:
            challengers.record_path(d).mkdir(parents=True)
            store = challengers.refresh(d, now=NOW, get=FakeSite(), log=lambda m: None, pause=0, top=100)
            self.assertEqual(set(store["games"]), {"u1", "u2"})

    def test_a_run_was_online_as_soon_as_one_request_was_answered(self):
        def answers(what):
            if isinstance(what, Exception):
                raise what
            return what

        for reply, online in (({}, True), (json.JSONDecodeError("not JSON", "<html>", 0), True), (OSError("offline"), False),
                              (urllib.error.HTTPError("u", 503, "busy", None, None), True), (ValueError("bad address"), False)):
            with tempfile.TemporaryDirectory() as d:
                rec = challengers.Record(d, "games", NOW)
                for _ in range(2):
                    try:
                        rec.ask(answers, reply)
                    except Exception:
                        pass
                # no finish line: the run crashed after this, and the answer is still known
                self.assertEqual(challengers.heard(challengers.read_record(d)), {("games", NOW)} if online else set())
                self.assertEqual(len(self.rec(d, "answer")), int(online))

    def test_summoner_info_as_a_string(self):
        g = dict(recording(), summoner_info=json.dumps({"region": "KR", "platform_id": "KR", "tier": "CHALLENGER"}))
        self.assertEqual(challengers._game(g)["placement"], 2)
        self.assertIsNotNone(challengers._game(dict(recording(), summoner_info="{bad")))

    def test_bad_recordings_are_none(self):
        self.assertIsNone(challengers._game(recording(queue="1090")))
        self.assertIsNone(challengers._game(recording(labels=LABELS[:5])))
        self.assertIsNone(challengers._game(recording(place=0)))
        self.assertIsNone(challengers._game({"summoner_name": "Pro", "queue_id": "1100", "stage_data": "{bad"}))


def summary(place, level, rolls_at=None, set_name="TFTSet19", ended=NOW, carry="TFT19_A"):
    return challengers._game(recording(place=place, level=level, rolls_at=rolls_at, set_name=set_name, ended=ended,
                                       carry=carry))


def my_game(level, rolls_at=None, ended=NOW, set_name="TFTSet19", carry="TFT19_A"):
    from tftcoach import metatft
    g = recording(place=5, level=level, rolls_at=rolls_at, ended=ended, set_name=set_name, carry=carry)
    return metatft.to_timeline(dict(g, stage_data=json.loads(g["stage_data"])))


class CompareTest(unittest.TestCase):
    def store(self, n=20):
        games = {f"t{i}": summary(2, 7, {"4-1": 20}) for i in range(n)}            # top 4: level 7, roll at 4-1
        games.update({f"b{i}": summary(7, 4) for i in range(n)})                    # bottom 4: never counted
        games["old"] = summary(1, 9, set_name="TFTSet18", ended=NOW - 86400 * 40)   # older set: left out
        return {"_meta": {"fetched_at": NOW}, "games": games}

    def test_their_column_is_top4_of_the_newest_set(self):
        c = challengers.build(self.store(), [my_game(6, {"3-2": 12}) for _ in range(4)])
        self.assertEqual((c["games"], c["top4"], c["players"], c["set"]), (40, 20, 1, "TFTSet19"))
        self.assertAlmostEqual(c["theirs"]["4-1"]["level"], 7)
        self.assertAlmostEqual(c["yours"]["4-1"]["level"], 6)
        self.assertEqual(c["roll_theirs"]["rows"][0]["round"], "4-1")
        self.assertEqual(c["roll_theirs"]["rows"][0]["share"], 1.0)
        self.assertEqual(c["roll_yours"]["rows"][0]["round"], "3-2")
        text = " ".join(g["text"] for g in c["gaps"])
        self.assertIn("level — you 6.0, challengers 7.0 (1.0 lower for you)", text)
        self.assertIn("At 3-2: rolls so far — you 12, challengers 0 (12 more for you)", text)

    def test_my_games_of_another_set_are_left_out(self):
        c = challengers.build(self.store(), [my_game(6, set_name="TFTSet18"), my_game(6, ended=NOW - 86400 * 90)])
        self.assertEqual(c["mine"], 0)
        self.assertEqual(c["gaps"], [])

    def test_small_samples_make_no_gap(self):
        c = challengers.build(self.store(n=5), [my_game(6) for _ in range(4)])
        self.assertEqual(c["gaps"], [])

    def test_page(self):
        c = challengers.build(self.store(), [my_game(6, {"3-2": 12}) for _ in range(4)])
        page = challengers.render(c)
        self.assertIn("You vs challengers, round by round", page)
        self.assertIn("20 top-4 finishes out of 40 ranked games", page)
        self.assertIn("<td>4-1</td><td>6.0</td><td class='dim'>7.0</td>", page)
        self.assertIn("lower for you", page)
        self.assertIn("href='index.html'", page)

    def test_empty_page(self):
        page = challengers.render(challengers.build({}, []))
        self.assertIn("No challenger recordings downloaded yet", page)

    def test_write(self):
        with tempfile.TemporaryDirectory() as d:
            path, c = challengers.write(d, self.store(), [])
            self.assertTrue(path.exists())
            self.assertEqual(c["mine"], 0)


class SameCompTest(unittest.TestCase):
    """Reroll and fast-8 comps level differently: compare you with challengers on your own carry."""

    def store(self):
        games = {f"f{i}": summary(2, 8, carry="TFT19_Fast") for i in range(12)}    # fast-8 carry: level 8
        games.update({f"r{i}": summary(2, 5, carry="TFT19_Reroll") for i in range(12)})  # reroll carry: level 5
        games.update({f"x{i}": summary(3, 7, carry="TFT19_Rare") for i in range(4)})     # too few to compare
        return {"_meta": {"fetched_at": NOW}, "games": games}

    def test_carry_is_the_unit_holding_the_most_items_at_the_end(self):
        self.assertEqual(summary(2, 7)["carry"], "TFT19_A")
        self.assertEqual(summary(2, 7, carry="TFT19_Reroll")["carry"], "TFT19_Reroll")
        self.assertEqual(challengers.compact(my_game(6, carry="TFT19_Fast"))["carry"], "TFT19_Fast")
        self.assertIsNone(challengers.main_carry({"rounds": [{"round": "1-1", "board": []}]}))

    def test_your_reroll_games_are_compared_with_their_reroll_games(self):
        mine = [my_game(5, carry="TFT19_Reroll") for _ in range(4)] + [my_game(6, carry="TFT19_Rare")] * 3
        c = challengers.build(self.store(), mine)
        # all comps mixed: you look 1.5 levels behind; on your own comp you are level with them
        self.assertIn("lower for you", " ".join(g["text"] for g in c["gaps"]))
        comps = {x["carry"]: x for x in c["comps"]}
        self.assertEqual(list(comps), ["TFT19_Reroll"])           # Rare: 4 challenger games, too few
        r = comps["TFT19_Reroll"]
        self.assertEqual((r["mine"], r["theirs"]), (4, 12))
        self.assertAlmostEqual(r["theirs_rounds"]["4-1"]["level"], 5)
        self.assertFalse(any(g["key"] == "level" for g in r["gaps"]))
        self.assertEqual(c["comps_thin"], [("TFT19_Rare", 3, 4)])

    def test_a_carry_needs_three_of_your_games(self):
        c = challengers.build(self.store(), [my_game(8, carry="TFT19_Fast")] * 2)
        self.assertEqual(c["comps"], [])

    def test_page_names_the_carry(self):
        mine = [my_game(6, {"3-2": 12}, carry="TFT19_Reroll") for _ in range(4)]
        page = challengers.render(challengers.build(self.store(), mine), name=lambda i: i.split("_")[1])
        self.assertIn("On your own comps", page)
        self.assertIn("Reroll carry: your 4 games vs 12 challenger top-4 games", page)
        self.assertIn("level — you 6.0, challengers 5.0 (1.0 higher for you)", page)
        self.assertIn("All comps together", page)


if __name__ == "__main__":
    unittest.main()
