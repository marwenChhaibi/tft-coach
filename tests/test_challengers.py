import json
import tempfile
import unittest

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
