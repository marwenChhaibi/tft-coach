"""The store of the rank comparison: its own files, its own list, and nothing of it seen by the frozen tests."""
import contextlib
import io
import json
import os
import random
import re
import tempfile
import unittest
from pathlib import Path

from tests.test_fights import recording, refused
from tftcoach import challengers, gate
from tftlab import fights, lock, ranks
from tftlab.patches import utc

DAY = 86400
C, G, M, D = ranks.TIERS
SMALL = ((C, G, 6, 3), (G, M, 6, 3), (M, D, 6, 3))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        for x in ("lab", "challengers"):
            (self.d / x).mkdir()
        self.t = utc(2026, 12, 28, 12)
        (self.d / "lab" / "daily-go.json").write_text(json.dumps({"at": self.t - DAY, "who": "a", "terms": "b"}), encoding="utf-8")
        self.day_done(self.t - 3600)
        self.asked, self.names_tier, self.bad = [], {}, {}
        self.per_cell, self.recordings = 8, 8
        self.old = ranks.PAIRS
        ranks.PAIRS = SMALL
        self.addCleanup(setattr, ranks, "PAIRS", self.old)

    def event(self, t, job, what, run=None, **more):
        with open(challengers.record_path(self.d), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": t, "run": run or t, "job": job, "what": what, **more}) + "\n")

    def day_done(self, t):
        self.event(t, "games", "finish", why="complete", pages=300)
        self.event(t + 60, "fights", "finish", run=t + 1, why="complete")

    # ---------- a small site: 4 servers, the same number of players per rank and server ----------
    def ladder(self, server):
        out = []
        for k, tier in enumerate(ranks.TIERS):
            for i in range(self.per_cell):
                out.append({"player_id": f"{server}-{tier}-{i}", "summoner_region": server, "riot_id": f"{server}{tier[:2]}{i}#x",
                            "rating": f"{tier} I {500 - i} LP", "rating_numeric": 4000 - 500 * k - i, "rank": k * self.per_cell + i + 1})
        return out

    def get(self, url, sleep=None):
        self.asked.append(url)
        if url in self.bad:
            raise self.bad[url]
        if m := re.search(r"/v2/(\w+)\?offset=(\d+)", url):
            server, at = m[1], int(m[2])
            if server == "global":
                return {"data": [{"player_id": "kr-CHALLENGER-0", "rank": 1}] if at == 0 else []}
            return {"data": self.ladder(server)[at:at + 100] if server in ("kr", "euw1", "na1", "jp1") else []}
        if "lookup_by_riotid" in url:
            who = url.split("/")[-2]
            return {"app_matches": [{"uuid": f"{who}-{i}", "created_timestamp": (self.t - 3600 * (i + 3)) * 1000,
                                     "match_data_url": f"http://f/{who}/{i}"} for i in range(self.recordings)]}
        _, _, _, who, i = url.split("/")
        r = recording(who)
        n = sum(map(ord, who)) * 97 + int(i)
        r["stage_data"] = r["stage_data"].replace("TFT19_A", f"TFT19_{who}{i}")       # no two games share a fight
        return dict(r, datetime=(self.t - 3600 * (int(i) + 3) + n % 600) * 1000, match_id=f"KR_{n}",
                    summoner_tier=self.names_tier.get(who, self.tier(who)))

    @staticmethod
    def tier(who):
        return next(t for t in ranks.TIERS if t[:2] == re.sub(r"^(kr|euw1|na1|jp1)", "", who)[:2])

    def run_(self, **kw):
        self.log = []
        return ranks.run(self.d, get=self.get, now=lambda: self.t, sleep=lambda s: None, log=self.log.append, **kw)

    def files(self):
        return [u for u in self.asked if u.startswith("http://f/")]


class Listing(Base):
    def test_who_is_on_the_list(self):
        fights.write(self.d, "challengers", [{"id": "a", "player": ranks.Quiet(self.d)("krGR1")}])
        got = ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)
        ids = {p["id"] for p in got["players"]}
        self.assertNotIn("kr-CHALLENGER-0", ids, "the first 300 of the world belong to the frozen tests")
        self.assertNotIn("kr-GRANDMASTER-1", ids, "a player of the Challenger store is not taken")
        self.assertEqual(len(ids), 4 * 4 * 8 - 2)
        one = next(p for p in got["players"] if p["id"] == "kr-MASTER-2")
        self.assertEqual((one["server"], one["tier"], one["division"], one["points"], one["place"]), ("kr", M, "I", 498, 19))
        self.assertTrue(one["read"] and "tft-leaderboard/v2/kr" in one["source"])
        self.assertTrue(got["seed"])

    def test_the_seed_is_written_before_the_first_request(self):
        def get(url, sleep=None):
            self.assertTrue(json.loads((self.d / "ranks" / "seed.json").read_text())["seed"])
            raise refused(500)
        with self.assertRaises(Exception):
            ranks.make_list(self.d, get, now=lambda: self.t, sleep=lambda s: None)

    def test_the_order_is_random_and_always_the_same(self):
        a = ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)
        one = [p["id"] for p in a["players"] if (p["server"], p["tier"]) == ("kr", M)]
        self.assertNotEqual(one, sorted(one))
        self.assertEqual(ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)["players"], a["players"])


class May(Base):
    def test_the_challenger_list_and_games_come_first(self):
        self.assertEqual(ranks.closed(self.d, self.t), "")
        t = self.t + DAY
        self.assertIn("list", ranks.closed(self.d, t))
        self.event(t - 900, "games", "finish", why="complete", pages=300)
        self.assertIn("games", ranks.closed(self.d, t))
        self.event(t - 600, "fights", "finish", run=t - 800, why="stopped for a game")
        self.assertIn("games", ranks.closed(self.d, t))
        self.event(t - 300, "fights", "finish", run=t - 500, why="complete")
        self.assertEqual(ranks.closed(self.d, t), "")

    def test_on_5_january_only_after_the_last_list_and_its_games(self):
        (self.d / "lab" / "daily-go.json").write_text(json.dumps({"at": utc(2027, 1, 2), "who": "a", "terms": "b"}), encoding="utf-8")
        self.day_done(utc(2027, 1, 5, 2))
        self.assertIn("list", ranks.closed(self.d, utc(2027, 1, 5, 9)))
        self.day_done(utc(2027, 1, 5, 14))
        self.assertEqual(ranks.closed(self.d, utc(2027, 1, 5, 15)), "")

    def test_not_beside_a_daily_download(self):
        p = self.d / "lab" / "daily-alive"
        p.write_text("0")
        os.utime(p, (self.t, self.t))
        self.assertIn("daily", ranks.closed(self.d, self.t + 5))
        self.assertEqual(ranks.closed(self.d, self.t + 100), "", "an old sign is a crash, not a download")

    def test_closed_means_no_request(self):
        self.t += DAY
        self.assertIsNone(self.run_())
        self.assertEqual(self.asked, [])

    def test_only_a_fresh_no_means_no_game(self):
        p = self.d / "game-look"
        self.assertTrue(ranks.playing(self.d, self.t, lambda s: None))
        for word, free in (("no", True), ("yes", False), ("", False)):
            p.write_text(word)
            os.utime(p, (self.t, self.t))
            self.assertEqual(ranks.playing(self.d, self.t + 5, lambda s: None) == "", free, word)
        p.write_text("no")
        os.utime(p, (self.t, self.t))
        self.assertTrue(ranks.playing(self.d, self.t + 60, lambda s: None))


class Slow(Base):
    """On 28 December the site asked for an hour of silence after 1,423 requests in an hour, at 60 a minute."""

    def sent(self, *when):
        for t in when:
            f = gate.log_file(self.d, t)
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as out:
                out.write(json.dumps({"t": t, "job": "fights", "kind": "game", "id": None, "code": 200}) + "\n")

    def test_an_hour_holds_so_many_requests_of_all_jobs_together(self):
        now = utc(2026, 12, 28) + 1800
        self.sent(now - 3000, now - 2000, now - 10, now - 3700)          # over midnight, in two files
        self.assertEqual(ranks.pause(self.d, now, most=4), 0)
        self.assertEqual(ranks.pause(self.d, now, most=3), 600)          # until the oldest of the three is an hour old
        self.assertEqual(ranks.pause(self.d, now, most=2), 1600)

    def test_the_run_waits_and_then_goes_on(self):
        self.sent(*[self.t - 1800] * ranks.HOURLY)
        slept = []

        def sleep(s):
            slept.append(s)
            self.t += s
        ranks.run(self.d, get=self.get, now=lambda: self.t, sleep=sleep, log=lambda x: None, first=1)
        self.assertGreaterEqual(sum(slept), 1800)
        self.assertLessEqual(max(slept), 60)                             # it looks for a game in between
        self.assertTrue(self.asked)

    def test_a_game_ends_the_wait(self):
        self.sent(*[self.t - 1800] * ranks.HOURLY)
        slept = []
        self.log = []
        ranks.run(self.d, get=self.get, now=lambda: self.t, sleep=slept.append, log=self.log.append,
                  stop=lambda: "game open" if slept else "")
        self.assertEqual((len(slept), self.asked), (1, []))
        self.assertIn("game open", self.log[-1])

    def test_the_hour_before_the_challenger_list_stays_free(self):
        t = utc(2026, 12, 28, 23)
        self.assertEqual(ranks.closed(self.d, t - 1), "")
        self.assertIn("Challenger", ranks.closed(self.d, t))


class Quotas(unittest.TestCase):
    def quota(self, avail, pairs=ranks.PAIRS, share=None):
        cells = {(s, t): avail[s][k] for s in avail for k, t in enumerate(ranks.TIERS)}
        return ranks.quotas(cells, share or {c: .2 for c in cells}, {}, pairs)

    def test_same_number_on_both_sides_and_no_server_above_half(self):
        n = self.quota({"kr": (900, 900, 900, 900), "jp1": (60, 100, 200, 300), "na1": (60, 100, 200, 300), "ru": (1, 2, 3, 4)})
        for p, (a, b, want, _) in enumerate(ranks.PAIRS):
            own = {s: k for (q, s), k in n.items() if q == p}
            self.assertEqual(sum(own.values()), want)
            self.assertLessEqual(max(own.values()), want / 2)
            self.assertGreaterEqual(sum(k > 0 for k in own.values()), 3)

    def test_a_short_pair_still_keeps_every_server_at_half(self):
        n = self.quota({"kr": (900, 900, 0, 0), "jp1": (10, 60, 0, 0), "na1": (5, 60, 0, 0)})
        own = {s: k for (p, s), k in n.items() if p == 0}
        self.assertEqual(own, {"kr": 15, "jp1": 10, "na1": 5})

    def test_middle_ranks_serve_twice_where_they_can(self):
        n = self.quota({s: (100, 400, 400, 400) for s in ("a", "b", "c", "d")})
        need = ranks.need(n)
        self.assertEqual(sum(k for (s, t), k in need.items() if t == G), 280, "all 175 of the first pair are used again")
        self.assertEqual(sum(k for (s, t), k in need.items() if t == M), 340)


class Run(Base):
    def test_it_stops_when_the_numbers_are_reached(self):
        self.run_()
        c = ranks.count(self.d)
        self.assertEqual([p["players"] for p in c["pairs"]], [6, 6, 6])
        for p in c["pairs"]:
            self.assertGreaterEqual(len(p["servers"]), 3)
            self.assertLessEqual(max(p["servers"].values()), 3)
        n = len(self.asked)
        self.assertLess(sum("lookup" in u for u in self.asked), 60, "not everybody on the list")
        self.run_()
        self.assertEqual(len(self.asked), n, "nothing more is asked for")

    def test_no_recording_is_fetched_twice(self):
        self.run_(first=2)
        self.run_()
        self.assertEqual(len(self.files()), len(set(self.files())))
        pages = [u for u in self.asked if "lookup" in u]
        self.assertEqual(len(pages), len(set(pages)))

    def test_the_first_players_are_only_a_download_test(self):
        self.run_(first=2)
        self.assertEqual({t: v["asked"] for t, v in ranks.count(self.d)["ranks"].items()}, dict.fromkeys(ranks.TIERS, 2))

    def test_a_player_without_five_recordings_costs_one_request(self):
        self.recordings = 4
        self.run_(first=2)
        self.assertEqual(self.files(), [])
        r = ranks.count(self.d)["ranks"][M]
        self.assertEqual((r["asked"], r["recorded"], r["players"]), (2, 2, 0))

    def test_a_few_more_games_than_five_are_taken_and_five_are_used(self):
        self.recordings = 30
        self.run_(first=1)
        self.assertEqual(len(self.files()), 4 * ranks.TAKE)
        self.assertEqual({len(v) for v in ranks.usable(self.d)[0].values()}, {5})

    def test_another_rank_in_the_file_is_left_out_unknown_stays(self):
        self.run_(first=1)
        who = {p["riot_id"].partition("#")[0] for p in ranks.read_list(self.d)["players"]} & {u.split("/")[3] for u in self.files()}
        rows = fights.read_all(self.d, "ranks")
        a, b = sorted(who)[:2]
        q = ranks.Quiet(self.d)
        for r in rows:
            r["named"] = {q(a): "PLATINUM", q(b): "Unknown"}.get(r["player"], r["named"])
        fights.write(self.d, "ranks", rows)
        c = ranks.count(self.d)
        self.assertEqual(c["left_out"], {"file names another rank": 7})
        self.assertEqual(c["unknown"], 5)
        self.assertEqual(sum(v["players"] for v in c["ranks"].values()), 3)

    def test_one_recording_per_lobby(self):
        self.run_(first=1)
        rows = fights.read_all(self.d, "ranks")
        a, b = sorted(rows, key=lambda r: r["id"])[0], None
        b = next(r for r in rows if r["player"] != a["player"])
        b["lobby"] = a["lobby"] = [f"p_{i:012x}" for i in range(8)]
        b["ended"] = a["ended"] + 60
        fights.write(self.d, "ranks", rows)
        self.assertEqual(ranks.count(self.d)["left_out"], {"same lobby as another one": 1})
        kept = {g["id"] for v in ranks.usable(self.d, want=99)[0].values() for g in v}
        self.assertIn(min(a["id"], b["id"]), kept)
        self.assertNotIn(max(a["id"], b["id"]), kept)

    def test_a_player_who_entered_the_challenger_store_later_is_left_out(self):
        self.run_(first=1)
        r = fights.read_all(self.d, "ranks")[0]
        fights.write(self.d, "challengers", [{"id": "z", "player": r["player"]}])
        self.assertEqual(ranks.count(self.d)["left_out"], {"player is in the Challenger store": 7})

    def test_a_refusal_ends_it_for_every_job(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)
        real = self.get

        def get(url, sleep=None):
            if "lookup" in url:
                self.asked.append(url)
                raise refused(403)
            return real(url)
        self.get, self.asked = get, []
        self.run_()
        self.assertEqual(len(self.asked), 1)
        self.assertTrue(gate.closed(self.d, self.t))

    def test_a_game_starting_ends_it(self):
        self.run_(stop=lambda: "game open" if len(self.asked) > 160 else "")
        n = len(self.asked)
        self.assertLessEqual(n, 162)
        self.assertIn("game open", " ".join(self.log))
        self.run_()
        self.assertEqual(len(self.files()), len(set(self.files())), "it goes on from the files it has")
        self.assertEqual([p["players"] for p in ranks.count(self.d)["pairs"]], [6, 6, 6])

    def test_failures_in_a_row_end_it(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)
        self.asked = []

        def get(url, sleep=None):
            self.asked.append(url)
            raise OSError("no line")
        self.get = get
        self.run_()
        self.assertEqual(len(self.asked), fights.MAX_FAILS)


class Apart(Base):
    def test_the_frozen_files_stay_as_they_are(self):
        before = {p: p.read_bytes() for p in self.d.rglob("*") if p.is_file()}
        self.run_(first=3)
        after = {p for p in self.d.rglob("*") if p.is_file()}
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        new = {p.relative_to(self.d).as_posix() for p in after - set(before)}
        for p in new:
            self.assertRegex(p, r"^(ranks/|raw/ranks/|lab/ranks\.jsonl\.gz$|lab/salt$)")

    def test_the_frozen_counts_see_none_of_it(self):
        from tests.test_samespot import Files                # a data folder its own count can read
        from tftlab import leads, samespot
        t = Files("setUp")
        t.setUp()
        self.addCleanup(t.doCleanups)

        def counts():
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                samespot.count(t.d)
            return out.getvalue(), leads.fresh(t.d)
        before = counts()
        rows = [dict(g, id=f"r{i}", src="ranks") for i, g in enumerate(fights.read_all(t.d, "challengers"))]
        self.assertTrue(rows)
        fights.write(t.d, "ranks", rows)
        self.assertEqual(counts(), before)

    def test_no_name_in_the_lab_file_and_none_in_the_name_list(self):
        self.run_(first=2)
        for g in fights.read_all(self.d, "ranks"):
            self.assertTrue(all(re.fullmatch(r"p_[0-9a-f]{12}", x) for x in [g["player"], *g["lobby"]]))
        text = (self.d / "ranks" / "record.jsonl").read_text(encoding="utf-8")
        for p in ranks.read_list(self.d)["players"]:
            self.assertNotIn(p["riot_id"], text)
        self.assertFalse((self.d / "lab" / "names.json").exists())

    def test_the_games_are_not_handed_out(self):
        self.run_(first=1)
        for f in (lock.games, lock.matches):
            with self.assertRaises((ValueError, lock.Locked, OSError)):
                f(self.d, "ranks")

    def test_the_count_says_nothing_about_how_they_play(self):
        self.run_(first=2)
        text = json.dumps(ranks.count(self.d)) + " ".join(ranks.say(ranks.count(self.d)))
        for word in ("place", "gold", "level", "average"):
            self.assertNotIn(word, text)

    def test_the_plan_counts_requests_before_anything_is_fetched(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)
        n = len(self.asked)
        p = ranks.plan(self.d)
        self.assertEqual(len(self.asked), n)
        self.assertGreater(p["requests"], 0)
        self.assertEqual([x["players"] for x in p["pairs"]], [6, 6, 6])


if __name__ == "__main__":
    unittest.main()
