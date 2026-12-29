"""The store of the rank comparison: its own files, its own list, and nothing of it seen by the frozen tests."""
import collections
import contextlib
import gzip
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

from tests.test_fights import recording, refused
from tftcoach import challengers, gate
from tftlab import daily, exam, fights, lock, names, ranks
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
        gate.write_go(self.d, "ranks", "a", "b", self.t - DAY)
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


class Fresh(Base):
    """A new list right before the big download: one list for everybody, also for the players asked before."""

    def setUp(self):
        super().setUp()
        self.run_(first=2)
        self.before = ranks.read_list(self.d)
        self.first = [e for e in ranks.record(self.d) if e["what"] == "asked"]
        self.assertTrue(self.first and fights.read_all(self.d, "ranks"))
        self.move = {}
        ladder = self.ladder
        self.ladder = lambda server: [dict(r, rating=self.move.get(r["player_id"], r["rating"])) for r in ladder(server)
                                      if self.move.get(r["player_id"]) != "gone"]

    def renew(self):
        self.t += 7200
        return ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)

    def test_the_old_list_is_kept_and_the_seed_stays(self):
        got = self.renew()
        kept = [json.loads(p.read_text(encoding="utf-8")) for p in (self.d / "ranks").glob("list-*.json")]
        self.assertEqual(kept, [self.before])
        self.assertEqual(got["seed"], self.before["seed"])
        self.assertEqual([p["id"] for p in got["players"]], [p["id"] for p in self.before["players"]], "nobody moved: the same order")
        self.assertTrue(all(p["read"] == self.t for p in got["players"]))

    def test_players_asked_before_get_the_new_rank_everywhere(self):
        e = next(e for e in self.first if e["tier"] == M)
        self.move[e["id"]] = f"{G} I 700 LP"
        n = ranks.count(self.d)["ranks"]
        self.renew()
        c = ranks.count(self.d)
        self.assertEqual((c["ranks"][G]["asked"], c["ranks"][M]["asked"]), (n[G]["asked"] + 1, n[M]["asked"] - 1))
        self.assertEqual({g["tier"] for g in ranks._State(self.d).rows if g["who"] == e["id"]}, {G})
        self.assertEqual(c["left_out"]["file names another rank"], len([g for g in fights.read_all(self.d, "ranks") if g["who"] == e["id"]]))
        ranks.files(self.d)
        seen = json.loads((self.d / "ranks" / "players.json").read_text(encoding="utf-8")).values()
        self.assertEqual({p["read"] for p in seen}, {self.t})

    def test_a_player_who_left_the_list_no_longer_counts(self):
        e = self.first[0]
        self.move[e["id"]] = "gone"
        self.renew()
        c = ranks.count(self.d)
        self.assertGreater(c["left_out"]["player is no longer on the list"], 0)
        self.assertEqual(c["lost"][e["tier"]][e["server"]], {"no longer on the list": 1})
        self.run_()
        self.assertEqual({g["who"] for g in fights.read_all(self.d, "ranks") if g["tier"] is None}, {e["id"]})

    def test_nothing_is_asked_twice_after_it(self):
        self.renew()
        self.run_()
        pages = [u for u in self.asked if "lookup_by_riotid" in u]
        self.assertEqual(len(pages), len(set(pages)))
        self.assertEqual(len(self.files()), len(set(self.files())))

    def test_not_once_the_big_download_has_begun(self):
        with mock.patch.object(ranks, "EARLY", len(self.first)), self.assertRaisesRegex(ValueError, "already"):
            self.renew()
        self.assertEqual(ranks.read_list(self.d), self.before)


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
        gate.write_go(self.d, "ranks", "a", "b", utc(2027, 1, 2))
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

    def refusals(self, *codes, day=0, job="fights"):
        f = gate.log_file(self.d, self.t - day * DAY)
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a", encoding="utf-8") as out:
            for code in codes:
                out.write(json.dumps({"t": self.t - day * DAY, "job": job, "kind": "game", "id": None, "code": code}) + "\n")

    def test_the_third_too_many_requests_of_any_job_ends_the_ranks_for_good(self):
        self.refusals(200, 429, day=5, job="ranks")
        self.refusals(429, None, 500)
        self.assertEqual(ranks.closed(self.d, self.t), "", "two were there before")
        self.refusals(429, job="stats")
        self.assertIn("not enough players", ranks.closed(self.d, self.t))
        self.t += 60
        gate.write_go(self.d, "ranks", "a", "b", self.t)
        self.assertEqual(gate.closed(self.d, self.t, "challengers"), gate.closed(self.d, self.t - 60, "challengers"), "only the ranks")
        self.assertIsNone(self.run_())
        self.assertEqual(self.asked, [], "a newer go does not open it")

    def test_one_no_ends_the_ranks_for_good(self):
        for code in gate.REFUSED:
            with self.subTest(code):
                self.refusals(code, day=2)
                self.assertIn("not enough players", ranks.closed(self.d, self.t))
                gate.log_file(self.d, self.t - 2 * DAY).unlink()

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

    def sent(self, *when, job="fights"):
        for t in when:
            f = gate.log_file(self.d, t)
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as out:
                out.write(json.dumps({"t": t, "job": job, "kind": "game", "id": None, "code": 200}) + "\n")

    def test_an_hour_holds_so_many_requests_of_all_jobs_together(self):
        now = utc(2026, 12, 28) + 1800
        self.sent(now - 3000, now - 2000, now - 10, now - 3700)          # over midnight, in two files
        self.assertEqual(gate.hour_wait(self.d, now, 4), 0)
        self.assertEqual(gate.hour_wait(self.d, now, 3), 600)            # until the oldest of the three is an hour old
        self.assertEqual(gate.hour_wait(self.d, now, 2), 1600)

    def test_it_leaves_room_until_the_statistics_of_the_day_are_here(self):
        self.assertEqual(ranks.most_an_hour(self.d, self.t), gate.an_hour(1) // 2)
        self.sent(self.t - 1200, job="global")
        self.assertEqual(ranks.most_an_hour(self.d, self.t), gate.an_hour(1) // 2)
        self.sent(self.t - 500, job="collect")
        self.assertEqual(ranks.most_an_hour(self.d, self.t), gate.an_hour(1) // 2, "it may still be at work")
        self.assertEqual(ranks.most_an_hour(self.d, self.t + 300), gate.HOURLY)
        self.assertEqual(ranks.most_an_hour(self.d, self.t + DAY), gate.an_hour(1) // 2, "each day again")

    def test_the_run_waits_and_then_goes_on(self):
        self.sent(*[self.t - 1800] * gate.HOURLY)
        slept = []

        def sleep(s):
            slept.append(s)
            self.t += s
        ranks.run(self.d, get=self.get, now=lambda: self.t, sleep=sleep, log=lambda x: None, first=1)
        self.assertGreaterEqual(sum(slept), 1800)
        self.assertLessEqual(max(slept), 60)                             # it looks for a game in between
        self.assertTrue(self.asked)

    def test_a_game_ends_the_wait(self):
        self.sent(*[self.t - 1800] * gate.HOURLY)
        slept = []
        self.log = []
        ranks.run(self.d, get=self.get, now=lambda: self.t, sleep=slept.append, log=self.log.append,
                  stop=lambda: "game open" if slept else "")
        self.assertEqual((len(slept), self.asked), (1, []))
        self.assertIn("game open", self.log[-1])

    def test_the_challenger_go_does_not_start_it(self):
        gate.go_file(self.d, "ranks").unlink()
        gate.write_go(self.d, "games", "a", "b", self.t - DAY)
        self.assertIn("nobody has written", ranks.closed(self.d, self.t))
        self.run_()
        self.assertEqual(self.asked, [])

    AHEAD = 750                    # of the 900 of tomorrow's Challenger day, those asked before this time tomorrow, one a minute

    def test_it_gets_what_the_day_leaves(self):
        """Without any request so far: all but the statistics of today, and what the next list and its games need."""
        left = gate.DAILY - self.AHEAD - ranks.STATISTICS
        self.assertEqual(ranks.room(self.d, self.t), left)
        self.sent(*[self.t - 7200] * 500)
        left = gate.DAILY - (self.AHEAD - 150) - ranks.STATISTICS - 500  # those of two hours ago leave the 24 hours sooner
        self.assertEqual(ranks.room(self.d, self.t), left)
        self.sent(*[self.t - 13 * 3600] * 1100)                          # late yesterday: gone when the next list starts,
        left = gate.DAILY - 1600 - ranks.STATISTICS                      # but they still fill the last 24 hours
        self.assertEqual(ranks.room(self.d, self.t), left)
        self.sent(self.t - 700, job="global")
        self.sent(self.t - 700, job="collect")
        self.assertEqual(ranks.room(self.d, self.t), left + ranks.STATISTICS - 2)

    def test_the_next_day_finds_its_room(self):
        """However the ranks spend their room, list and recordings of the next day never wait for the 24 hours."""
        t, sent = utc(2026, 12, 29), []
        for d in range(3):
            for k in range(ranks.CHALLENGER):                            # one a minute, as the gate lets them through
                sent.append(t + d * DAY + k * gate.GAP)
            for m in range(ranks.CHALLENGER, 23 * 60, 10):
                now = t + d * DAY + m * 60
                with mock.patch.object(gate, "counts", lambda *a, now=now: ([x for x in sent if now - DAY < x <= now], [])), \
                        mock.patch.object(ranks, "_statistics", lambda *a: 0):
                    sent += [now] * max(0, min(10, ranks.room(self.d, now)))
        sent.sort()
        self.assertLessEqual(max(sum(x - DAY < y <= x for y in sent) for x in sent[::7]), gate.DAILY)
        self.assertEqual(len(sent), 3 * 23 * gate.an_hour(1), "the ranks get every minute until 23:00 UTC")

    def test_a_day_without_room_starts_nothing_and_ends_the_run_without_a_failure(self):
        full = gate.DAILY - (self.AHEAD - 150) - ranks.STATISTICS
        self.sent(*[self.t - 7200] * (full - ranks.START + 1))
        self.run_()
        self.assertEqual(self.asked, [])
        self.assertIn("no room", self.log[-1])
        with mock.patch.object(ranks, "room", lambda *a: 60 - len(self.asked)):
            self.run_()
        self.assertEqual(len(self.asked), 60)
        self.assertIn("no room", ranks.record(self.d)[-1]["why"])
        self.assertEqual(ranks.over(self.d, self.t), "")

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

    def test_five_games_are_fetched_and_five_are_used(self):
        self.recordings = 30
        self.run_(first=1)
        self.assertEqual(len(self.files()), 4 * 5)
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
        self.assertEqual(c["left_out"], {"file names another rank": 5})
        self.assertEqual(c["unknown"], 5)
        self.assertEqual(sum(v["players"] for v in c["ranks"].values()), 3)

    def test_a_file_from_before_the_list_naming_another_rank_ends_that_player(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t)
        self.names_tier = {p["riot_id"].partition("#")[0]: G for p in ranks.read_list(self.d)["players"] if p["server"] == "kr" and p["tier"] == M}
        self.run_()
        per = collections.Counter(u.split("/")[3] for u in self.files())
        moved = [k for k in per if k in self.names_tier]
        self.assertTrue(moved)
        self.assertEqual({per[k] for k in moved}, {1}, "the older games were played in the old rank too")
        n, lost = len(self.files()), ranks.count(self.d)["lost"]
        self.assertEqual(lost[M]["kr"]["another rank"], len(moved))
        self.assertIn(f"kr {len(moved)}", " ".join(x for x in ranks.say(ranks.count(self.d)) if x.startswith("Master, lost")))
        self.run_()
        self.assertEqual(len(self.files()), n, "not asked again")

    def test_a_player_who_moved_after_the_list_goes_on(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t)
        p = self.d / "ranks" / "list.json"
        x = json.loads(p.read_text(encoding="utf-8"))
        for v in x["players"]:
            v["read"] = self.t - 4.5 * 3600                       # the two newest games came after it
        p.write_text(json.dumps(x), encoding="utf-8")
        real = self.get

        def get(url, sleep=None):
            r = real(url, sleep)
            if url.startswith("http://f/") and int(url.split("/")[4]) < 1:
                r = dict(r, summoner_tier="PLATINUM I")
            return r
        self.get = get
        self.run_(first=1)
        self.assertEqual(sum(v["players"] for v in ranks.count(self.d)["ranks"].values()), 4)

    def test_every_asked_player_is_counted_once(self):
        self.recordings = 5
        ranks.make_list(self.d, self.get, now=lambda: self.t)
        self.run_(first=3)
        c = ranks.count(self.d)
        for t, r in c["ranks"].items():
            self.assertEqual(r["players"] + sum(sum(v.values()) for v in c["lost"][t].values()), r["asked"])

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
        lost, n = max((a, b), key=lambda g: g["id"]), len(self.files())
        self.assertEqual(sum(r["players"] for r in ranks.count(self.d)["ranks"].values()), 3)
        self.run_(first=1)                                       # the sixth game of the player who fell to four, and no other
        self.assertEqual([u.split("/")[3:] for u in self.files()[n:]], [[lost["id"].rpartition("-")[0], "5"]])
        self.assertEqual(sum(r["players"] for r in ranks.count(self.d)["ranks"].values()), 4)
        self.run_(first=1)
        self.assertEqual(len(self.files()), n + 1)

    def test_one_who_falls_out_during_a_run_gets_the_next_game_in_it(self):
        real = exam.lobby
        same = lambda raw: frozenset("abcdefgh") if raw["summoner_name"][-1] in "012345" and raw["datetime"] == raw["near"] else real(raw)
        get = self.get

        def near(url, sleep=None):
            r = get(url, sleep)
            if url.startswith("http://f/"):                      # the newest game of every player was one and the same lobby
                r["near"] = (self.t - 3600 * 3) * 1000 if url.endswith("/0") else 0
                r["datetime"] = r["near"] or r["datetime"]
            return r
        self.get = near
        with mock.patch.object(exam, "lobby", same):
            self.run_(first=2)
        per = collections.Counter(u.split("/")[3] for u in self.files())
        met = [w for w in per if w[-1] in "012345"]
        self.assertGreater(len(met), 1)
        self.assertEqual(sorted(per[w] for w in met), [5] + [6] * (len(met) - 1), "one keeps the game, the others need a sixth")
        self.assertEqual({len(v) for v in ranks.usable(self.d)[0].values()}, {5})

    def test_a_pair_whose_list_is_used_up_does_not_block_the_others(self):
        ranks.PAIRS = ((C, G, 99, 90), (G, M, 12, 3), (M, D, 12, 3))
        self.run_()
        self.assertEqual([p["players"] for p in ranks.count(self.d)["pairs"]][1:], [12, 12])

    def test_all_three_floors_come_before_any_goal(self):
        ranks.PAIRS = ((C, G, 12, 2), (G, M, 12, 2), (M, D, 12, 2))
        seen, count = [], ranks._State.recount

        def recount(s):
            count(s)
            seen.append((dict(s.found), dict(s.missing)))
        self.per_cell = 12
        with mock.patch.object(ranks, "AGAIN", 1), mock.patch.object(ranks._State, "recount", recount):
            self.run_()
        full = {c: 0 for c in ranks.TIERS}
        for found, missing in seen:
            by = {t: sum(k for (_, x), k in found.items() if x == t) for t in ranks.TIERS}
            if min(by.values()) < 5:
                want = {t: sum(k for (_, x), k in missing.items() if x == t) for t in ranks.TIERS}
                self.assertTrue(all(by[t] + want[t] <= 8 for t in ranks.TIERS), (by, want))     # five a pair, a little more where two pairs meet
        self.assertEqual([p["players"] for p in ranks.count(self.d)["pairs"]], [12, 12, 12], "then the goals")

    def test_a_player_who_entered_the_challenger_store_later_is_left_out(self):
        self.run_(first=1)
        r = fights.read_all(self.d, "ranks")[0]
        fights.write(self.d, "challengers", [{"id": "z", "player": r["player"]}])
        self.assertEqual(ranks.count(self.d)["left_out"], {"player is in the Challenger store": 5})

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
        self.assertTrue(gate.closed(self.d, self.t, "ranks"))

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


class Again(Base):
    """The second asking (page of 28 December, section 9): once, on 5 January, everybody with some recordings but too few games."""
    LATER = utc(2027, 1, 5, 15)

    def setUp(self):
        super().setUp()
        ranks.PAIRS = tuple((a, b, 20, 3) for a, b, _, _ in SMALL)          # more than the list can give
        self.start = self.t
        (self.d / "ranks").mkdir(exist_ok=True)                             # a fixed draw: by chance a rank can have nobody who counts yet, or its floor already
        (self.d / "ranks" / "seed.json").write_text(json.dumps({"seed": 1, "at": self.t}))
        self.has = {k: (8, 3, 0, 4)[k % 4] for k in range(8)}               # recordings of the players of each cell on 28 December

    def get(self, url, sleep=None):
        if "lookup_by_riotid" in url:
            self.asked.append(url)
            who = url.split("/")[-2]
            return {"app_matches": [{"uuid": f"{who}-{i}", "created_timestamp": self.ended(i) * 1000, "match_data_url": f"http://f/{who}/{i}"}
                                    for i in range(self.has.get(who, self.has[int(who[-1])]))]}
        r = super().get(url, sleep)
        if url.startswith("http://f/"):
            who, i = url.split("/")[3:]
            r = dict(r, datetime=(self.ended(int(i)) + sum(map(ord, who)) % 600) * 1000,
                     summoner_tier=self.names_tier.get((who, int(i)), self.tier(who)))
        return r

    def ended(self, i):
        """The first eight were over on 28 December, the others came later."""
        return self.start - 3600 * (12 - i) if i < 8 else utc(2027, 1, 3) + 3600 * i

    def later(self, t=None):
        self.t = t or self.LATER
        gate.write_go(self.d, "ranks", "a", "b", self.t - DAY)
        self.day_done(self.t - 1800)
        self.asked = []

    def again(self, **kw):
        return self.run_(**kw)

    def due(self):
        """{rank: who of the first asking has 3 or 4 recordings}; a rank with fewer players on the other side is not asked to its end."""
        out = {t: set() for t in ranks.TIERS}
        for e in ranks.record(self.d):
            if e["what"] == "asked" and int(e["id"][-1]) % 2:
                out[e["tier"]].add(e["id"].replace("-" + e["tier"] + "-", e["tier"][:2]))
        return out

    def pages(self):
        return [u.split("/")[-2] for u in self.asked if "lookup" in u]

    def test_only_begun_on_5_january_or_the_reserve_day(self):
        self.run_()
        self.later(utc(2026, 12, 30, 12))
        self.again()
        self.assertEqual(self.asked, [], "before it nobody is asked a second time")
        self.nothing(utc(2027, 1, 7, 2), utc(2027, 1, 5, 9))

    def nothing(self, t, go, word="5 January"):
        """At t, with this go, the second asking does not begin, and it is over."""
        self.later(t)
        gate.write_go(self.d, "ranks", "a", "b", go)
        self.assertEqual(ranks.closed(self.d, self.t), "", "the door itself is open")
        self.assertIsNone(self.again())
        self.assertIn(word, self.log[-1])
        self.assertIn(word, ranks.over(self.d, self.t))
        self.assertEqual(self.asked, [])
        self.assertFalse((self.d / "ranks" / "again.json").exists())

    def looks(self, *whys, t=utc(2027, 1, 5, 13), every=300):
        """5 January as this program saw it: from 13:00 to 23:00 UTC, one look every five minutes."""
        ranks._file(self.d, "reserve.jsonl").unlink(missing_ok=True)
        n = int((ranks.AGAIN_BY - t) // every)
        self.ticks([(t + k * every, "free") for k in range(n)])
        for k in range(n):
            ranks.look(self.d, t + k * every + 60, whys[k * len(whys) // n])

    def ticks(self, lines):
        """What refresh.vbs writes on 5 January: the PC's own time (here three hours before UTC's) and the offset in minutes."""
        ranks._file(self.d, ranks.TICKS).write_text("".join(
            time.strftime("%Y%m%d%H%M%S", time.gmtime(t + 3 * 3600)) + f".000000+180 {word}\r\n" for t, word in lines), encoding="utf-8")

    def test_on_6_january_when_the_5th_was_missed(self):
        self.run_(first=12)
        self.later(utc(2027, 1, 6, 12))
        gate.write_go(self.d, "ranks", "a", "b", utc(2027, 1, 5, 9))
        self.assertEqual(ranks.over(self.d, self.t), "")
        self.again()
        self.assertEqual(sorted(self.pages()), sorted(set().union(*self.due().values())))
        self.assertEqual(ranks.record(self.d)[-1]["why"], "the second asking is done")
        self.assertTrue(all(r["ended"] < ranks.UNTIL for r in ranks._rows(self.d)), "the last game time stays")
        self.later(utc(2027, 1, 7, 12))
        self.run_()
        self.assertEqual(sum(e["what"] == "check" for e in ranks.record(self.d)), 1, "checked once")

    def test_on_6_january_the_list_and_its_games_come_first(self):
        self.run_(first=12)
        self.t = utc(2027, 1, 6, 12)
        gate.write_go(self.d, "ranks", "a", "b", utc(2027, 1, 5, 9))
        self.asked = []
        self.assertIsNone(self.again())
        self.assertIn("comes first", self.log[-1])
        self.event(self.t - 60, "games", "finish", why="complete", pages=300)
        self.assertIsNone(self.again())
        self.assertIn("come first", self.log[-1])
        self.assertEqual(self.asked, [])

    def test_not_on_7_january(self):
        self.run_(first=12)
        self.nothing(utc(2027, 1, 7, 12), utc(2027, 1, 5, 9))

    def test_not_on_6_january_without_a_go_on_the_5th(self):
        self.run_(first=12)
        self.nothing(utc(2027, 1, 6, 12), utc(2027, 1, 6, 1), "no valid go")
        self.nothing(utc(2027, 1, 6, 12), utc(2027, 1, 6, 1), "no valid go")

    def test_a_new_go_on_6_january_does_not_hide_the_old_one(self):
        self.run_(first=12)
        t, old, new = utc(2027, 1, 6, 12), utc(2027, 1, 2, 9), utc(2027, 1, 6, 1)
        self.later(t)
        gate.write_go(self.d, "ranks", "a", "b", old)
        daily.give_go(self.d, "ranks", "a", "b", new)
        self.assertEqual(gate._read(gate.go_file(self.d, "ranks"))["at"], new)
        self.assertEqual(ranks.over(self.d, t), "")
        gate.stop_file(self.d).write_text(json.dumps({"at": utc(2027, 1, 3), "what": "x"}), encoding="utf-8")
        self.assertIn("no valid go", ranks.over(self.d, t), "a stop had ended the old go")

    def test_a_go_from_before_the_terms_were_reread_is_none(self):
        self.run_(first=12)
        self.later(utc(2027, 1, 6, 12))
        gate.write_go(self.d, "ranks", "a", "b", utc(2026, 12, 30))
        daily.give_go(self.d, "ranks", "a", "b", utc(2027, 1, 6, 1))
        self.assertIn("no valid go", ranks.over(self.d, self.t))

    def test_on_6_january_only_when_the_5th_was_lost_to_the_machine(self):
        self.run_(first=12)
        t = utc(2027, 1, 5, 15)
        self.day_done(t - 3600)
        self.looks("game open")
        for why in ranks.SITE:
            with self.subTest(why):
                self.event(t, "fights", "finish", run=t, why=why)
                self.nothing(utc(2027, 1, 6, 12), utc(2027, 1, 5, 9))
        self.event(t, "fights", "finish", run=t, why="stopped for a game")
        self.assertEqual(ranks.over(self.d, self.t), "")

    def test_what_this_program_saw_on_5_january_decides(self):
        self.run_(first=12)
        self.later(utc(2027, 1, 6, 12))
        gate.write_go(self.d, "ranks", "a", "b", utc(2027, 1, 5, 9))
        first = "today's Challenger list comes first"
        for whys, yes in (((first, "game open"), True), ((first, ranks.FULL), True), ((first,), False),
                          ((first, "the last 24 hours are full until 06 Jan 01:00 UTC"), True),
                          (("game open", ranks.OPEN), False), (("game open", "today's request log can't be read (OSError)"), False)):
            with self.subTest(whys):
                self.looks(*whys)
                self.assertEqual(ranks.over(self.d, self.t) == "", yes)
        self.looks(first)
        lines = ranks._lines(ranks._file(self.d, "reserve.jsonl"))
        ranks._file(self.d, "reserve.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines[:12]), encoding="utf-8")
        self.ticks([(x["t"] - 60, "free") for x in lines[:13]])
        self.assertEqual(ranks.over(self.d, self.t), "", "off from 14:00 on, in the middle of a tick")
        ranks._file(self.d, ranks.TICKS).unlink()
        self.assertIn("does not show", ranks.over(self.d, self.t), "tries, but no line of refresh.vbs: its silence says nothing")

    def missed(self):
        self.run_(first=12)
        self.later(utc(2027, 1, 6, 12))
        gate.write_go(self.d, "ranks", "a", "b", utc(2027, 1, 5, 9))

    def test_an_evening_of_games_counts_as_a_game_open(self):
        """refresh.vbs quits in a game, so no try of this program sees one: 40 minutes each, 10 minutes between them."""
        self.missed()
        t = utc(2027, 1, 5, 13)
        self.ticks([(t + m * 60, "free" if m % 50 < 10 else "game") for m in range(0, 600, 5)])
        for m in range(0, 600, 50):
            ranks.look(self.d, t + m * 60 + 60, "today's Challenger list comes first")
            ranks.look(self.d, t + m * 60 + 360, "today's Challenger list comes first")
        self.assertEqual(ranks.over(self.d, self.t), "")
        ranks._file(self.d, "reserve.jsonl").unlink()
        self.ticks([(t + m * 60, "game") for m in range(0, 600, 5)])
        self.assertEqual(ranks.over(self.d, self.t), "", "one long game")

    def test_silent_with_the_pc_on_is_our_fault(self):
        """The program dies at 14:00, Challenger is done at 16:00, the PC stays on."""
        self.missed()
        t = utc(2027, 1, 5, 13)
        self.day_done(t + 3 * 3600)
        for m in range(0, 60, 5):
            ranks.look(self.d, t + m * 60 + 60, "today's Challenger list comes first")
        self.ticks([(t + m * 60, "free") for m in range(0, 600, 5)])
        self.assertIn("silent", ranks.over(self.d, self.t))
        self.ticks([(t + m * 60, "game" if m < 10 else "free") for m in range(0, 600, 5)])
        self.assertIn("silent", ranks.over(self.d, self.t), "a short game is no excuse for the rest of the day")
        ranks._file(self.d, "reserve.jsonl").unlink()
        self.ticks([(t, "free")])
        self.assertIn("silent", ranks.over(self.d, self.t), "no try at all")

    def test_the_time_of_a_line(self):
        self.ticks([(utc(2027, 1, 5, 22), "game")])
        with open(ranks._file(self.d, ranks.TICKS), "a", encoding="utf-8") as f:
            f.write("20270105")
        self.assertEqual(ranks._ticks(self.d), [(utc(2027, 1, 5, 22), "game")], "a line cut short is left out")

    def test_refresh_writes_its_line_before_it_quits_for_a_game(self):
        text = (Path(__file__).parents[2] / "scripts" / "refresh.vbs").read_text(encoding="utf-8")
        self.assertIn(ranks.TICKS, text)
        self.assertLess(text.index(ranks.TICKS), text.index("If procs.Count > 0 Then WScript.Quit 0"))

    def test_silent_while_another_job_worked_is_not_off(self):
        self.run_(first=12)
        self.day_done(utc(2027, 1, 5, 15))
        self.nothing(utc(2027, 1, 6, 12), utc(2027, 1, 5, 9), "does not show")

    def test_a_written_yes_opens_only_an_unknown_day(self):
        self.run_(first=12)
        self.day_done(utc(2027, 1, 5, 15))
        self.later(utc(2027, 1, 6, 12))
        gate.write_go(self.d, "ranks", "a", "b", utc(2027, 1, 5, 9))
        self.assertIn("does not show", ranks.over(self.d, self.t))
        ranks.reserve_yes(self.d, "a", "the lab image was missing", self.t)
        self.assertEqual(ranks.over(self.d, self.t), "")
        gate.write_go(self.d, "ranks", "a", "b", utc(2027, 1, 6, 1))
        self.assertIn("no valid go", ranks.over(self.d, self.t))

    def test_each_try_of_5_january_is_written_down(self):
        self.run_(first=12)
        f = ranks._file(self.d, "reserve.jsonl")
        self.assertFalse(f.exists(), "not before the day")
        self.t = utc(2027, 1, 5, 14)
        gate.write_go(self.d, "ranks", "a", "b", self.t - DAY)
        self.assertIsNone(self.run_())
        self.assertEqual([json.loads(x)["why"] for x in f.read_text(encoding="utf-8").splitlines()], ["today's Challenger list comes first"])
        self.later(utc(2027, 1, 5, 15))
        with mock.patch.object(ranks, "_run", side_effect=OSError):
            with self.assertRaises(OSError):
                self.run_()
        self.assertEqual(json.loads(f.read_text(encoding="utf-8").splitlines()[-1])["why"], ranks.OPEN, "a crash leaves a trace")

    def test_not_on_6_january_after_a_refusal(self):
        self.run_(first=12)
        for t in (utc(2027, 1, 5, 14), utc(2027, 1, 6, 3)):
            with self.subTest(t):
                f = gate.log_file(self.d, t)
                before = f.read_text(encoding="utf-8") if f.exists() else ""
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(before + json.dumps({"t": t, "job": "fights", "kind": "game", "id": None, "code": 429}) + "\n", encoding="utf-8")
                self.nothing(utc(2027, 1, 6, 12), utc(2027, 1, 5, 20))
                f.write_text(before, encoding="utf-8")

    def test_it_does_not_wait_for_the_end_of_the_first_asking(self):
        self.run_(first=12)
        old = {e["id"] for e in ranks.record(self.d) if e["what"] == "asked"}
        self.later()
        self.assertEqual(ranks.over(self.d, self.t), "")
        self.again()
        self.assertEqual(ranks.record(self.d)[-1]["why"], "the second asking is done")
        self.assertEqual({e["id"] for e in ranks.record(self.d) if e["what"] == "asked"}, old, "nobody new before it is done")
        self.assertEqual(sorted(self.pages()), sorted(set().union(*self.due().values())))

    def test_not_when_every_pair_has_its_players(self):
        ranks.PAIRS = SMALL
        self.run_()
        self.later()
        self.again()
        self.assertEqual(self.asked, [])
        self.assertEqual(ranks.record(self.d)[-1]["why"], "complete")
        self.assertFalse((self.d / "ranks" / "again.json").exists())

    def test_after_it_new_players_are_asked_once(self):
        self.run_(first=12)
        self.later()
        self.again()
        self.assertEqual(ranks.over(self.d, self.t), "")
        self.later(utc(2027, 1, 6, 12))
        before = {e["id"] for e in ranks.record(self.d) if e["what"] == "asked"}
        self.run_()
        new = [e for e in ranks.record(self.d) if e["what"] == "asked" and e["id"] not in before]
        self.assertTrue(new)
        self.assertEqual(len(self.pages()), len(new))
        self.assertFalse(any(e["what"] == "again" and e["t"] == self.t for e in ranks.record(self.d)))
        order = [p["id"] for p in ranks.read_list(self.d)["players"]]
        for cell in {(e["server"], e["tier"]) for e in new}:
            mine = [e["id"] for e in new if (e["server"], e["tier"]) == cell]
            self.assertEqual(mine, [i for i in order if i in mine], "the seeded order goes on")
        self.assertIn("nobody left", ranks.record(self.d)[-1]["why"])
        self.assertIn("over", ranks.over(self.d, self.t))

    def test_the_first_asking_used_up_its_list_and_the_second_still_begins(self):
        self.run_()
        self.assertIn("over", ranks.over(self.d, self.t))
        self.later()
        self.assertEqual(ranks.over(self.d, self.t), "")

    def checked(self, **patches):
        self.run_(first=12)
        self.later()
        self.again()
        self.later(utc(2027, 1, 6, 12))
        with contextlib.ExitStack() as x:
            for k, v in patches.items():
                x.enter_context(mock.patch.object(ranks, k, v))
            self.run_()
        return [e for e in ranks.record(self.d) if e["what"] == "check"]

    def test_the_check_after_it_ends_the_download_when_the_requests_are_too_few(self):
        x, = self.checked(left=lambda *a: 3)
        self.assertFalse(x["enough"])
        self.assertGreater(x["requests"], x["left"])
        self.assertEqual(self.asked, [])
        self.assertIn("out of reach", ranks.record(self.d)[-1]["why"])
        self.assertIn("over", ranks.over(self.d, self.t + DAY))

    def test_a_no_of_the_check_holds_when_the_run_died_right_after_it(self):
        self.checked(left=lambda *a: 3)
        p = self.d / "ranks" / "record.jsonl"
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        self.assertEqual([json.loads(x)["what"] for x in lines[-2:]], ["check", "finish"])
        p.write_text("".join(lines[:-1]), encoding="utf-8")
        self.assertEqual(ranks.over(self.d, self.t), "the download is over")
        self.assertIsNone(self.run_())
        self.assertEqual(self.asked, [])
        self.assertEqual(ranks.record(self.d)[-1]["what"], "check")

    def test_the_check_ends_it_too_when_the_list_is_too_short(self):
        x, = self.checked(PAIRS=((C, G, 99, 90), (G, M, 99, 3), (M, D, 99, 3)))
        self.assertFalse(x["enough"])
        self.assertLess(x["players"][0], 90)
        self.assertEqual(self.asked, [])

    def test_the_check_is_made_once_and_lets_it_go_on(self):
        x, = self.checked()
        self.assertTrue(x["enough"])
        self.assertTrue(self.asked)
        self.run_()
        self.assertEqual(sum(e["what"] == "check" for e in ranks.record(self.d)), 1)

    def test_the_check_uses_the_counted_shares(self):
        self.run_()
        s = ranks._State(self.d)
        s.guess = lambda *a: 1 / 0
        got = s.counted()
        asked = collections.Counter((e["server"], e["tier"]) for e in s.asked.values())
        own = sum(k for (_, t), k in s.found.items() if t == D) / sum(k for (_, t), k in asked.items() if t == D)
        c = ("kr", D)
        self.assertAlmostEqual(got[c], (s.found[c] + ranks.PRIOR * own) / (asked[c] + ranks.PRIOR))

    def test_a_page_that_keeps_failing_does_not_hold_it_up(self):
        self.run_(first=12)
        self.later()
        real, bad = self.get, sorted(set().union(*self.due().values()))[0]

        def get(url, sleep=None):
            if "lookup" in url and f"/{bad}/" in url:
                self.asked.append(url)
                raise refused(500)
            return real(url, sleep)
        self.get = get
        for k in range(3):
            self.assertEqual(ranks.over(self.d, self.t), "")
            self.again()
            if k < 2:
                self.assertIn("hour", ranks.over(self.d, self.t + 60))
                self.t += 3700
        self.assertEqual(ranks.record(self.d)[-1]["why"], "the second asking is done")
        self.assertEqual(self.pages().count(bad), 3)
        c = ranks.count(self.d)
        self.assertEqual({t: x["second asking"]["given up"] for t, x in c["ranks"].items()}, {t: int(bad in who) for t, who in self.due().items()})
        self.assertIn("1 given up after 3 failed pages", " | ".join(ranks.say(c)))

    def test_everybody_with_some_recordings_but_too_few_games_once(self):
        self.run_()
        self.later()
        self.has[3] = self.has[7] = 8
        self.again()
        got = self.pages()
        self.assertEqual({int(w[-1]) for w in got}, {1, 3, 5, 7})
        self.assertEqual(sorted(got), sorted(set().union(*self.due().values())))
        self.assertEqual({w[-3:-1] for w in got[:20]}, {t[:2] for t in ranks.TIERS}, "one draw over all ranks")
        self.again()
        self.assertEqual(len(self.pages()), len(set(self.pages())), "nobody a third time")

    def test_the_draw_is_written_before_the_first_request_and_runs_to_its_end(self):
        self.run_()
        ranks.PAIRS = tuple((a, b, 9, 3) for a, b, _, _ in SMALL)           # reached before that
        self.later()
        self.has[1] = self.has[3] = self.has[5] = self.has[7] = 8
        real, order = self.get, []

        def get(url, sleep=None):
            order[:] = json.loads((self.d / "ranks" / "again.json").read_text(encoding="utf-8"))["order"]
            return real(url, sleep)
        self.get = get
        self.again()
        name = {p["id"]: p["riot_id"].partition("#")[0] for p in ranks.read_list(self.d)["players"]}
        self.assertEqual(self.pages(), [name[i] for i in order])
        self.assertNotEqual(order, sorted(order))
        self.assertEqual([p["players"] for p in ranks.count(self.d)["pairs"]], [9, 9, 9])

    def test_no_recording_twice_and_the_games_of_before_still_count(self):
        self.has[1] = 6                                                     # the two oldest of them name another rank
        self.names_tier = {(f"{s}{t[:2]}1", i): "PLATINUM I" for s in ("kr", "euw1", "na1", "jp1") for t in ranks.TIERS for i in (0, 1)}
        self.run_()
        before = set(self.files())
        self.assertTrue(any(u.split("/")[3][-1] == "1" for u in before))
        self.later()
        self.has[1] = 9                                                     # one new game after 28 December
        self.again()
        self.assertTrue(self.files())
        self.assertFalse(before & set(self.files()))
        self.assertEqual(ranks.count(self.d)["ranks"][M]["second asking"]["players"], sum(w[-1] == "1" for w in self.due()[M]), "four games of before and new ones")

    def test_an_old_game_of_another_rank_does_not_stop_the_new_ones(self):
        self.has[1] = 8
        self.names_tier = {(f"{s}MA1", i): "DIAMOND I" for s in ("kr", "euw1", "na1", "jp1") for i in range(8)}
        self.run_()
        who = sorted({u.split("/")[3] for u in self.files() if "MA1/" in u})
        self.assertEqual(sum("MA1/" in u for u in self.files()), len(who), "one file told it")
        self.later()
        self.has[1] = 14
        self.again()
        self.assertTrue(who)
        for w in who:
            self.assertEqual(sorted(int(u.split("/")[4]) for u in self.files() if f"/{w}/" in u), list(range(9, 14)), "the five newest")
            self.assertIn(w.replace("MA", "-MASTER-"), ranks.usable(self.d)[0])

    def test_a_break_goes_on_where_it_was_also_on_the_next_day(self):
        self.run_()
        self.later()
        self.has[3] = self.has[7] = 8
        self.again(stop=lambda: "game open" if len(self.asked) > 20 else "")
        first = list(self.asked)
        self.assertLess(len(first), 23)
        self.later(utc(2027, 1, 6, 12))
        self.again()
        self.assertFalse(set(first) & set(self.asked))
        for t, r in ranks.count(self.d)["ranks"].items():
            who = self.due()[t]
            self.assertEqual(r["second asking"], {"asked": len(who), "players": sum(w[-1] in "37" for w in who), "given up": 0}, "nobody left in the middle")

    def test_the_count_says_who_came_in_by_it_and_counts_nobody_twice(self):
        self.run_()
        a = ranks.count(self.d)
        self.assertNotIn("second", " ".join(ranks.say(a)))
        self.later()
        self.has[3] = self.has[7] = 8
        self.again()
        c = ranks.count(self.d)
        for t in ranks.TIERS:
            x, y = a["ranks"][t], c["ranks"][t]
            self.assertEqual(x["asked"], y["asked"])
            self.assertEqual(y["second asking"]["players"], y["players"] - x["players"])
            self.assertEqual(y["players"] + sum(sum(v.values()) for v in c["lost"][t].values()), y["asked"])
            self.assertEqual(y["enough recordings"], x["enough recordings"] + y["second asking"]["players"])
        r = c["ranks"][D]
        self.assertGreater(r["second asking"]["players"], 0)
        self.assertIn(f"Diamond: {r['second asking']['players']} of the {r['players']} players that count came in through the second asking "
                      f"({r['second asking']['asked']} asked again, 0 given up after 3 failed pages)", ranks.say(c))

    def test_nobody_new_while_it_runs(self):
        self.run_(first=12)
        old = sum(e["what"] == "asked" for e in ranks.record(self.d))
        self.later()
        for _ in range(2):
            self.again(most=3)
            self.assertEqual(sum(e["what"] == "asked" for e in ranks.record(self.d)), old)
        self.assertFalse(any(e["what"] == "check" for e in ranks.record(self.d)))

    def test_the_plan_says_how_much_it_would_ask(self):
        self.run_()
        n = len(self.asked)
        p = ranks.plan(self.d)["second asking"]
        n_due = {t: len(w) for t, w in self.due().items()}
        self.assertEqual(p, {"players": n_due, "requests": sum(n_due.values()) * (1 + ranks.USED)})
        self.assertEqual(len(self.asked), n)

    def test_the_plan_tells_floors_and_goals_apart(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)
        p = ranks.plan(self.d)
        self.assertGreater(p["requests"], p["floors"])
        self.assertGreater(p["floors"], 0)

    def test_pages_that_do_not_go_back_to_20_december_are_counted_per_rank(self):
        real = self.get

        def get(url, sleep=None):
            r = real(url, sleep)
            if "lookup" in url and ("DI" in url or "GR" in url) and r["app_matches"]:
                r["app_matches"].append({"uuid": "old", "created_timestamp": (ranks.FROM - 60) * 1000, "match_data_url": None})
            return r
        self.get = get
        self.run_(first=4)
        r = ranks.count(self.d)["ranks"]
        for t in ranks.TIERS:
            x = r[t]["pages"]
            self.assertEqual(x["noted"], r[t]["recorded"])
            self.assertEqual(x["not back to 20 December"], 0 if t in (D, G) else x["noted"], t)
            most = max(e["games"] for e in ranks.record(self.d) if e["what"] == "asked" and e["tier"] == t)
            self.assertEqual(x["longest"], most + (t in (D, G)))
            self.assertEqual(x["that long"], sum(e["shown"] == x["longest"] for e in ranks.record(self.d) if e["what"] == "asked" and e["tier"] == t))
        self.assertIn(f"Master: {r[M]['recorded']} of {r[M]['recorded']} pages do not go back to 20 December (longest list {r[M]['pages']['longest']}, that long {r[M]['pages']['that long']})", " | ".join(ranks.say(ranks.count(self.d))))
        p = self.d / "ranks" / "record.jsonl"                    # those asked before this was written down are not guessed
        lines = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
        p.write_text("".join(json.dumps({k: v for k, v in e.items() if k not in ("shown", "back")}) + "\n" for e in lines), encoding="utf-8")
        c = ranks.count(self.d)
        self.assertEqual(c["ranks"][M]["pages"]["noted"], 0)
        self.assertIn("not noted for", " | ".join(ranks.say(c)))

    def test_requests_left_until_9_january(self):
        with mock.patch.object(ranks, "room", lambda *a: 300):
            self.assertEqual(ranks.left(self.d, utc(2027, 1, 7, 12)), 300 + 2 * (23 * 60 - ranks.CHALLENGER))
            self.assertEqual(ranks.left(self.d, utc(2027, 1, 9, 22)), 0, "the statistics still need that hour")
            with mock.patch.object(ranks, "_statistics", lambda *a: 0):
                self.assertEqual(ranks.left(self.d, utc(2027, 1, 9, 22)), gate.an_hour(1))
        late = lambda d, t: 900 if t > utc(2027, 1, 7, 22) else 0    # full now, but yesterday's requests leave the 24 hours until the evening
        with mock.patch.object(ranks, "room", late):
            self.assertEqual(ranks.left(self.d, utc(2027, 1, 7, 12)), 660 - 130 + 2 * (23 * 60 - ranks.CHALLENGER))

    def test_a_player_of_the_challenger_store_is_not_asked(self):
        self.run_()
        fights.write(self.d, "challengers", [{"id": "z", "player": ranks.Quiet(self.d)("krMA1")}])
        self.later()
        self.again()
        self.assertEqual(set(self.pages()), set().union(*self.due().values()) - {"krMA1"})


class Alone(Base):
    """One rank download at a time, whoever starts it, and none after the first asking is over."""

    def other(self):
        """Another process that has the lock, as another container would."""
        p = subprocess.Popen([sys.executable, "-c", "import sys, time\nfrom tftlab import ranks\nwith ranks.alone(sys.argv[1]) as free:\n"
                              "    print(free, flush=True)\n    time.sleep(60)", str(self.d)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline().strip(), "True")
        return p

    def test_a_second_start_sees_the_first_and_leaves(self):
        self.other()
        self.assertIsNone(self.run_())
        self.assertEqual(self.asked, [])
        self.assertIn("another rank download is running", " ".join(self.log))
        self.assertEqual(ranks.record(self.d), [], "it writes nothing either")

    def test_a_dead_one_leaves_no_lock_behind(self):
        p = self.other()
        p.kill()
        p.wait()
        self.assertTrue((self.d / "ranks" / "run.lock").exists())
        self.assertGreater(self.run_(), 0)

    def test_the_lock_is_free_after_every_end(self):
        self.run_(stop=lambda: "game open" if len(self.asked) > 60 else "")
        self.assertGreater(self.run_(), 0)

    def test_over_when_the_first_asking_has_ended(self):
        self.assertEqual(ranks.over(self.d, self.t), "")
        self.run_(stop=lambda: "game open" if len(self.asked) > 60 else "")
        self.assertEqual(ranks.over(self.d, self.t), "", "a game is only a break")
        self.run_()
        self.assertIn("over", ranks.over(self.d, self.t))
        self.assertIn("over", ranks.over(self.d, self.t + 5 * DAY))

    def test_over_when_nobody_is_left(self):
        self.recordings = 4
        self.run_()
        self.assertIn("nobody left", ranks.record(self.d)[-1]["why"])
        self.assertIn("over", ranks.over(self.d, self.t))

    def test_a_download_test_with_the_first_players_is_not_the_end(self):
        self.run_(first=2)
        self.assertEqual(ranks.over(self.d, self.t), "")

    def test_an_hour_of_rest_after_failures(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t, sleep=lambda s: None)
        for exc in OSError("no line"), KeyError("x"):
            def get(url, sleep=None):
                raise exc
            self.get = get
            with contextlib.suppress(KeyError):
                self.run_()
            self.assertIn("hour", ranks.over(self.d, self.t + 3000))
            self.assertEqual(ranks.over(self.d, self.t + 3700), "")

    def test_the_command_asks_first_whether_it_is_over(self):
        for argv, why, runs in (["run"], "it is over", 0), (["run"], "", 1):
            with mock.patch.object(ranks, "over", return_value=why), mock.patch.object(ranks, "run") as run, \
                    mock.patch("sys.argv", ["ranks", *argv, "--data", str(self.d)]), contextlib.redirect_stdout(io.StringIO()):
                ranks.main()
            self.assertEqual(run.call_count, runs, (argv, why))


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


class Files(Base):
    """What the judging script of the page reads: players.json, games.jsonl.gz and raw/, all without names."""

    def made(self, first=3):
        ranks.make_list(self.d, self.get, now=lambda: self.t)
        self.run_(first=first)
        said = ranks.files(self.d)
        at = self.d / "ranks"
        with gzip.open(at / "games.jsonl.gz", "rt", encoding="utf-8") as f:
            rows = [json.loads(x) for x in f]
        return said, json.loads((at / "players.json").read_text(encoding="utf-8")), rows

    def raw(self, i):
        with gzip.open(self.d / "ranks" / "raw" / f"{i}.json.gz", "rt", encoding="utf-8") as f:
            return json.load(f)

    def frozen_player(self, name="Old One"):
        who = names.Hasher(self.d)
        fights.write(self.d, "challengers", [{"id": "c1", "player": who(name), "ended": 1, "set": "x", "rounds": []},
                                             {"id": "c2", "player": who("Raw Gone"), "ended": 0, "set": "x", "rounds": []}])
        p = fights.raw_path(self.d, "c1")
        p.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(p, "wt", encoding="utf-8") as f:
            json.dump({"summoner_name": name, "summoner_tier": "CHALLENGER", "server": "KR"}, f)
        return who(name)

    def test_every_listed_player_is_there_with_what_the_page_asks(self):
        _, players, rows = self.made()
        self.assertEqual(len(players), len(ranks.read_list(self.d)["players"]))
        self.assertTrue(all(names.is_hashed(p) for p in players))
        for v in players.values():
            self.assertLessEqual({"tier", "division", "points", "place", "server", "frozen", "read", "source", "seed"}, set(v))
            self.assertIn(v["tier"], ranks.TIERS)
            self.assertFalse(v["frozen"])
        self.assertTrue(rows)
        self.assertLessEqual({g["player"] for g in rows}, set(players))

    def test_the_place_of_a_challenger_is_on_the_world_list(self):
        _, players, _ = self.made()
        top = [v for v in players.values() if v["tier"] == C]
        places = [v["place"] for v in top]
        self.assertEqual(sorted(places), list(range(301, 301 + len(top))))
        for a in top:
            for b in top:
                if a["points"] > b["points"]:
                    self.assertLess(a["place"], b["place"])
        self.assertTrue(all(v["place"] is None for v in players.values() if v["tier"] != C))

    def test_players_of_the_challenger_store_are_marked_and_found_by_their_name(self):
        h = self.frozen_player()
        said, players, _ = self.made()
        self.assertTrue(players[h]["frozen"])
        self.assertEqual((players[h]["tier"], players[h]["server"], players[h]["place"]), (C, "kr", None))
        self.assertEqual(sum(v["frozen"] for v in players.values()), 1)
        self.assertEqual(said["frozen"], [1, 2])

    def test_a_listed_player_who_came_into_the_challenger_store_later_is_marked_too(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t)
        name = ranks.read_list(self.d)["players"][0]["riot_id"].partition("#")[0]
        h = self.frozen_player(name)
        ranks.files(self.d)
        players = json.loads((self.d / "ranks" / "players.json").read_text(encoding="utf-8"))
        self.assertTrue(players[h]["frozen"])

    def test_two_players_with_the_same_name_stay_two(self):
        ranks.make_list(self.d, self.get, now=lambda: self.t)
        p = self.d / "ranks" / "list.json"
        x = json.loads(p.read_text(encoding="utf-8"))
        x["players"][0]["riot_id"], x["players"][1]["riot_id"] = "Twin#a", "Twin#b"
        p.write_text(json.dumps(x), encoding="utf-8")
        ranks.files(self.d)
        self.assertEqual(len(json.loads((self.d / "ranks" / "players.json").read_text(encoding="utf-8"))), len(x["players"]))

    def test_the_rows_are_those_of_compact(self):
        _, _, rows = self.made()
        self.assertEqual(set(rows[0]), {"id", "src", "player", "place", "ended", "set", "own", "rounds"})
        self.assertEqual({g["id"] for g in rows}, {g["id"] for g in fights.read_all(self.d, "ranks")})

    def test_no_name_is_left_and_the_lobby_is_the_same(self):
        _, _, rows = self.made()
        kept = {g["id"]: g for g in fights.read_all(self.d, "ranks")}
        for g in rows:
            with gzip.open(ranks.raw_path(self.d, g["id"]), "rt", encoding="utf-8") as f:
                served = json.load(f)
            hidden = self.raw(g["id"])
            self.assertEqual(sorted(exam.lobby(hidden)), kept[g["id"]]["lobby"])
            text = json.dumps(hidden, ensure_ascii=False)
            for n in exam.lobby(served):
                self.assertNotIn(json.dumps(n, ensure_ascii=False), text)
            self.assertEqual(hidden["summoner_tier"], served["summoner_tier"])

    def test_hide_knows_the_places_of_names_and_drops_other_ids(self):
        who = ranks.Quiet(self.d)
        me, foe = "Me", "gold"                                   # a player may be called like a field
        raw = {"summoner_name": me, "tagline": "EUW", "summoner_id": "s", "comp_cluster": {"comp_name": "X"}, "summoner_tier": "MASTER I",
               "summoner_info": json.dumps({"display_name": me, "account_id": 1, "player_info": {"puuid": "z", "gameName": me}}),
               "board_players": [{"board": [{"summoner": foe, "gold": 3}]}],
               "stage_data": json.dumps([{"me": {"summoner_name": me, "gold": 5}, "gold": 7, "match_info": {
                   "opponent": {"name": foe, "tag_line": "q"}, "board_spectate": foe, "round_type": {"stage": "2-1", "name": "PVP"},
                   "round_outcome": {me: {"outcome": "victory"}, foe: {"outcome": "defeat", "tag_line": "q"}}},
                   "outcomes": {"2-1": {foe: 1}}, "scouting_duration": {foe: 2}, "matchup_boards": {"player_board": [{"unit": "TFT_A", "loc": "A1"}]},
                   "roster": {"player_status": {me: {"health": 1}, foe: {"health": 2}}}}])}
        out = ranks.hide(raw, {me, foe}, who)
        s, a, b = out["stage_data"][0], who(me), who(foe)
        self.assertEqual((out["summoner_name"], out["board_players"][0]["board"][0]), (a, {"summoner": b, "gold": 3}))
        self.assertEqual((s["gold"], s["me"]["gold"], s["me"]["summoner_name"]), (7, 5, a))
        self.assertEqual((s["match_info"]["opponent"], s["match_info"]["board_spectate"]), ({"name": b}, b))
        self.assertEqual(set(s["match_info"]["round_outcome"]), {a, b})
        self.assertEqual((s["outcomes"], s["scouting_duration"]), ({"2-1": {b: 1}}, {b: 2}))
        self.assertEqual(set(s["roster"]["player_status"]), {a, b})
        self.assertEqual((s["match_info"]["round_type"]["name"], out["comp_cluster"], out["summoner_tier"]), ("PVP", {"comp_name": "X"}, "MASTER I"))
        self.assertEqual(s["matchup_boards"], {"player_board": [{"unit": "TFT_A", "loc": "A1"}]})
        text = json.dumps(out)
        for gone in ("puuid", "tagline", "tag_line", "account_id", "summoner_id", '"Me"'):
            self.assertNotIn(gone, text)

    def test_a_second_time_changes_nothing_and_no_other_file_is_written(self):
        self.made()
        def state():
            return {p.relative_to(self.d).as_posix(): (p.stat().st_mtime_ns if "/raw/" in p.as_posix() else p.read_bytes())
                    for p in self.d.rglob("*") if p.is_file() and p.suffix != ".gz" or "/raw/" in p.as_posix() and p.is_file()}
        before = state()
        ranks.files(self.d)
        self.assertEqual(state(), before)


if __name__ == "__main__":
    unittest.main()
