"""The one door to MetaTFT: when it is shut, what a refusal does, and what the request log says."""
import email.utils
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from tftcoach import challengers, collect, gate, riot, tactics_comps

NOW = 1798500000.0        # 28 December 2026
UID = "-".join(("a" * 8, "b" * 4, "c" * 4, "d" * 4, "e" * 12))      # built from pieces: no real ID in the project
FILE = f"https://matches3.metatft.com/{UID}.json"


def go(d, at=NOW - 100, jobs=("games", "ranks")):
    """Both goes, unless only one of the jobs is named."""
    for job in jobs:
        gate.write_go(d, job, "x", "y", at)


def shut(d, now, job="games"):
    return gate.closed(d, now, job)


def error(code, headers=None):
    return urllib.error.HTTPError("u", code, "no", headers or {}, io.BytesIO())


class GateTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d, self.now = Path(t.name), NOW
        free = mock.patch.object(gate, "_free", return_value=1e12)
        free.start()
        self.addCleanup(free.stop)

    def sleep(self, s):
        self.now += s

    def lines(self):
        return [json.loads(x) for p in sorted((self.d / "requests").glob("*.jsonl")) for x in p.read_text().splitlines()]

    def ask(self, url, answer=None, job="games"):
        door = gate.Gate(self.d, job, lambda: self.now, self.sleep)
        with mock.patch("urllib.request.urlopen", side_effect=answer or (lambda *a, **k: io.BytesIO(b"{}"))) as sent:
            try:
                return challengers._get(url, sleep=lambda s: None, urlopen=door.open)
            finally:
                self.sent = sent.call_count

    def test_the_days_are_right(self):
        self.assertEqual(time.gmtime(gate.NEW_YEAR)[:4], (2027, 1, 1, 0))
        self.assertEqual(time.gmtime(gate.REREAD)[:4], (2026, 12, 31, 0))
        self.assertEqual(time.gmtime(gate.END)[:4], (2027, 1, 10, 0))

    def test_when_it_is_shut(self):
        self.assertIn("nobody has written", shut(self.d, NOW))
        go(self.d, NOW + 5)
        self.assertIn("nobody has written", shut(self.d, NOW))
        go(self.d)
        self.assertEqual(shut(self.d, NOW), "")
        self.assertIn("read again", shut(self.d, gate.NEW_YEAR))
        go(self.d, gate.REREAD + 1)
        self.assertEqual(shut(self.d, gate.NEW_YEAR), "")
        self.assertIn("ended", shut(self.d, gate.END))

    def test_a_shut_door_sends_nothing(self):
        with self.assertRaises(gate.Closed):
            self.ask(FILE)
        self.assertEqual((self.sent, self.lines()), (0, []))

    def test_every_request_is_written_down_without_names(self):
        go(self.d)
        for url in (FILE, challengers.LEADERBOARD.format(offset=0),
                    challengers.PROFILE.format(region="KR", name="Somebody", tag="KR1"), "https://api-hc.metatft.com/tft-comps-api/comps_data"):
            self.ask(url)
        self.assertEqual([(x["job"], x["kind"], x["id"], x["code"]) for x in self.lines()],
                         [("games", "game", UID, 200), ("games", "ladder", None, 200), ("games", "player", None, 200), ("games", "stats", None, 200)])
        text = "".join(p.read_text() for p in (self.d / "requests").iterdir())
        self.assertNotIn("Somebody", text)
        self.assertEqual([p.name for p in (self.d / "requests").glob("*.jsonl")], [time.strftime("%Y-%m-%d.jsonl", time.gmtime(NOW))])

    def test_each_try_counts(self):
        go(self.d)
        with self.assertRaises(OSError):
            self.ask(FILE, OSError("offline"))
        with self.assertRaises(gate.Closed):
            self.ask(FILE, error(429))
        self.assertEqual([x["code"] for x in self.lines()], [None, 429], "no second try after too many requests")

    def test_too_many_requests_shuts_the_door_for_every_job(self):
        """Also on a new day: we don't look for the site's limit by trying again."""
        go(self.d)
        self.starts(1, answer=error(429, {"Retry-After": "0"}))
        for later in (60, 86400, 2 * 86400):
            self.assertIn("waiting for a new go", shut(self.d, self.now + later))
        with self.assertRaises(gate.Closed):
            self.starts(1, job="another")
        self.again()
        self.starts(1, job="another")
        self.assertEqual(len(self.lines()), 2)

    def test_a_refusal_shuts_the_door_for_every_job(self):
        for code in gate.REFUSED:
            go(self.d, self.now - 1)
            self.assertEqual(shut(self.d, self.now), "")
            with self.assertRaises(urllib.error.HTTPError):
                self.ask(FILE, error(code))
            with self.assertRaises(gate.Closed):
                self.ask(FILE, job="another")
            self.assertEqual(self.sent, 0)
            self.now += 10

    def test_other_sites_pass(self):
        self.ask("https://tactics.tools/x")
        self.ask("https://notmetatft.com/x")
        self.assertEqual((self.sent, self.lines()), (1, []))

    def pace(self):
        return json.loads(gate.pace_file(self.d).read_text())

    def again(self):
        """Somebody writes a new go, and decides that one request a minute stays (tests/test_speed.py has the other cases)."""
        self.now += .001
        go(self.d, self.now)
        self.decide()

    def decide(self):
        if gate.speed(self.d)["halted"] is not None:
            gate.set_speed(self.d, 1, "x", "y", None, self.now)

    def starts(self, n, job="games", took=0.0, answer=None):
        """n requests in a row by one job; when each of them was sent."""
        sent = []

        def site(*a, **k):
            sent.append(self.now)
            self.now += took
            if answer:
                raise answer
            return io.BytesIO(b"{}")
        door = gate.Gate(self.d, job, lambda: self.now, self.sleep)
        with mock.patch("urllib.request.urlopen", side_effect=site):
            for _ in range(n):
                try:
                    door.open(FILE)
                except urllib.error.HTTPError:
                    pass
        return sent

    def most(self, sent):
        """The most requests in any 60 seconds."""
        return max(sum(t <= x < t + 60 for x in sent) for t in sent)

    def test_never_more_than_100_in_any_minute_also_around_midnight(self):
        go(self.d)
        self.now = (NOW // 86400 + 1) * 86400 - 30          # half a minute before midnight UTC
        with mock.patch.object(gate, "GAP", 1e-9):
            sent = self.starts(250, took=0.01)
        self.assertEqual((len(sent), len(self.lines())), (250, 250), "a full minute waits, it does not end the run")
        self.assertEqual(self.most(sent), 100)
        self.assertEqual(len(list((self.d / "requests").glob("*.jsonl"))), 2)

    def hour(self, sent):
        """The most requests in any 60 minutes."""
        return max(sum(t <= x < t + 3600 for x in sent) for t in sent)

    def logged(self, times, job="fights"):
        """Requests that another program sent: only the log knows them."""
        for t in times:
            f = gate.log_file(self.d, t)
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as out:
                out.write(json.dumps({"t": t, "job": job, "kind": "game", "id": None, "code": 200}) + "\n")

    def test_the_limits_of_29_december(self):
        self.assertEqual((gate.DAILY, gate.DAY, gate.HOURLY, gate.HOUR, gate.GAP), (2000, 86400, 250, 3600, 60))
        self.assertEqual((gate.an_hour(1), int(gate.DAY / gate.gap(1))), (60, 1440), "what one request a minute really comes to")

    def test_one_request_a_minute_for_all_jobs_together(self):
        go(self.d)
        for k in range(1500):
            self.ask(FILE, job=("games", "fights", "collect", "global", "ranks")[k % 5])
        t = self.pace()["starts"]
        self.assertGreaterEqual(min(b - a for a, b in zip(t, t[1:])), 60)
        self.assertLessEqual(max(sum(x - 3600 < y <= x for y in t) for x in t[::50]), 60)
        self.assertLessEqual(max(sum(x - 86400 < y <= x for y in t) for x in t[::50]), 1440)

    def test_a_refusal_never_makes_it_faster(self):
        """Also when the pace file still holds a gap from before one request a minute."""
        for before in (0.0, 4.0, 32.0, 60.0, 120.0, gate.MAX_GAP):
            with self.subTest(before=before):
                go(self.d, self.now)
                self.ask(FILE)
                gate._keep(self.d, dict(gate._pace(self.d, self.now), gap=before, slowed=self.now), self.now)
                with self.assertRaises(Exception):
                    self.ask(FILE, error(429))
                self.assertGreater(self.pace()["gap"], 60)
                self.assertGreaterEqual(self.pace()["gap"], before)
                self.now += 1
                go(self.d, self.now)
                self.decide()
                self.ask(FILE)
                a, b = self.pace()["starts"][-2:]
                self.assertGreater(b - a, 60)
                gate.pace_file(self.d).unlink()
                self.now += 90000

    def look(self, word, age=0):
        p = self.d / "game-look"
        p.write_text(word)
        os.utime(p, (self.now - age,) * 2)

    def test_a_job_that_waits_out_games_asks_nothing_while_one_is_open(self):
        go(self.d)
        self.look("no")
        beats, words = [], ["yes"] * 30 + ["unknown", ""]

        def sleep(s):
            self.now += s
            self.look(words.pop(0) if words else "no")
        door = gate.Gate(self.d, "games", lambda: self.now, sleep, quiet=True, beat=lambda why: beats.append(why))
        with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: io.BytesIO(b"{}")):
            door.open(FILE)
            first = self.now
            door.open(FILE)                      # the game starts while it waits for its minute
        self.assertGreater(self.now - first, 300)
        self.assertEqual(words, [])
        self.assertGreaterEqual(len(beats), 30)
        self.assertEqual(self.pace()["starts"][-1], self.now, "it looks right before it asks")

    def test_only_a_fresh_no_means_no_game(self):
        self.assertTrue(gate.game_open(self.d, self.now))
        for word, age, free in (("no", 0, 1), ("no", 29, 1), ("no", 40, 0), ("yes", 0, 0), ("yes", 40, 0), ("unknown", 0, 0), ("", 0, 0)):
            self.look(word, age)
            self.assertEqual(gate.game_open(self.d, self.now) == "", bool(free), (word, age))

    def test_a_pause_without_end_closes_the_door(self):
        go(self.d)
        door = gate.Gate(self.d, "games", lambda: self.now, self.sleep, quiet=True)
        with mock.patch("urllib.request.urlopen") as sent, self.assertRaises(gate.Closed):
            door.open(FILE)
        self.assertEqual(sent.call_count, 0)
        self.assertGreaterEqual(self.now - NOW, gate.PAUSED)

    def test_one_copy_of_a_job_at_a_time(self):
        with gate.alone(self.d, "global") as first, gate.alone(self.d, "global") as second, gate.alone(self.d, "collect") as other:
            self.assertEqual((first, second, other), (True, False, True))
        with gate.alone(self.d, "global") as again:
            self.assertTrue(again)

    def test_never_more_than_250_in_any_hour_also_around_midnight(self):
        go(self.d)
        self.now = (NOW // 86400 + 1) * 86400 - 300
        with mock.patch.object(gate, "GAP", 4.0):                         # at the usual gap the hour never fills up
            sent = self.starts(600, took=0.1)
        self.assertEqual((len(sent), len(self.lines())), (600, 600), "a full hour waits, it does not end the run")
        self.assertEqual(self.hour(sent), 250)

    def test_never_more_than_2000_in_any_24_hours(self):
        """The log alone knows most of them, and they lie in two files. The run ends: it does not wait for hours."""
        go(self.d)
        self.now = midnight = (NOW // 86400 + 1) * 86400
        self.logged([midnight - 40000 + 10 * i for i in range(1990)])
        sent = []
        with self.assertRaisesRegex(gate.Closed, "last 24 hours are full until 29 Dec 12:53"):
            for _ in range(20):
                sent += self.starts(1)
        self.assertEqual(len(sent), 10)
        for job in ("games", "ranks", "collect"):
            self.assertIn("24 hours are full", shut(self.d, self.now, job))
        first = midnight - 40000 + 86400
        self.assertIn("full", shut(self.d, first - gate.MAX_WAIT - 1))
        self.assertEqual(shut(self.d, first), "")
        self.now = first - 50                    # a short wait is waited
        self.assertGreaterEqual(self.starts(1)[0], first)

    def test_the_day_counts_places_taken_when_the_log_is_gone(self):
        go(self.d)
        with mock.patch.multiple(gate, DAILY=300, GAP=1e-9, HOURLY=10 ** 6):
            self.starts(300, job="ranks")
            for f in (self.d / "requests").glob("*.jsonl"):
                f.unlink()
            self.assertIn("24 hours are full", shut(self.d, self.now))
        self.assertGreaterEqual(len(self.pace()["starts"]), 300)

    def test_the_pace_file_keeps_a_whole_day(self):
        go(self.d)
        self.starts(1)
        gate.pace_file(self.d).write_text(json.dumps({**self.pace(), "starts": [self.now - 90000 + i for i in range(3000)]}))
        self.now += 100
        self.starts(1)
        self.assertGreaterEqual(len(self.pace()["starts"]), gate.DAILY)

    def test_each_go_opens_only_its_own_door(self):
        jobs = ("games", "fights", "collect", "global", "ranks")
        for name, own in (("games", jobs[:4]), ("ranks", jobs[4:])):
            with self.subTest(name):
                for f in (self.d / "lab").glob("*"):
                    f.unlink()
                go(self.d, jobs=(name,))
                self.assertEqual([j for j in jobs if not shut(self.d, NOW, j)], list(own))
                other = "games" if name == "ranks" else "ranks"
                with self.assertRaises(gate.Closed):
                    self.starts(1, job=other)
        self.assertEqual(self.lines(), [])

    def test_the_old_single_go_counts_for_neither(self):
        """Also when somebody renames it."""
        old = json.dumps({"at": NOW - 5, "who": "x", "terms": "y"})
        (self.d / "lab").mkdir()
        for name in ("daily-go.json", gate.go_file(self.d, "games").name, gate.go_file(self.d, "ranks").name):
            (self.d / "lab" / name).write_text(old)
            for job in ("games", "fights", "ranks"):
                self.assertIn("nobody has written", shut(self.d, NOW, job))
        go(self.d, jobs=("games",))
        os.replace(gate.go_file(self.d, "games"), gate.go_file(self.d, "ranks"))
        self.assertIn("nobody has written", shut(self.d, NOW, "ranks"))

    def test_too_many_requests_closes_both_goes_and_a_new_one_opens_only_its_own(self):
        go(self.d)
        self.starts(1, answer=error(429, {"Retry-After": "0"}))
        for job in ("games", "ranks"):
            self.assertIn("waiting for a new go", shut(self.d, self.now + 60, job))
        self.now += 60
        go(self.d, self.now, ("games",))
        self.decide()
        self.assertEqual(shut(self.d, self.now, "fights"), "")
        self.assertIn("waiting for a new go", shut(self.d, self.now, "ranks"))

    def test_the_time_the_site_named_is_written_down(self):
        go(self.d)
        for headers, told in (({"Retry-After": "3600"}, 3600), (None, None)):
            self.starts(1, answer=error(429, headers))
            self.assertEqual(self.lines()[-1]["told"], told)
            self.now += 4000
            self.again()
        self.starts(1)
        self.assertNotIn("told", self.lines()[-1])
        gate.stop(self.d, "too many requests", self.now)          # the job writes the stop once more, in its own words
        self.assertEqual(gate.last_told(self.d, self.now), (self.lines()[1]["t"], None))

    def test_the_hour_counts_all_jobs_together(self):
        go(self.d)
        with mock.patch.object(gate, "GAP", 4.0):
            sent = self.starts(150, job="ranks") + self.starts(150, job="games")
        self.assertEqual(self.hour(sent), 250)

    def test_requests_from_before_a_restart_still_count(self):
        """A new program finds only the files. The old gate kept 100 starts, so the log has to know the rest."""
        go(self.d)
        first = self.starts(250, job="ranks")
        old = self.pace()
        for starts in (old["starts"], old["starts"][-100:]):
            gate.pace_file(self.d).write_text(json.dumps({**old, "starts": starts}))
            before = self.now
            next_ = self.starts(1)[0]
            self.assertGreaterEqual(next_ - first[0], 3600)
            self.now = before
            self.lines_back(250)

    def lines_back(self, n):
        f = gate.log_file(self.d, NOW)
        f.write_text("".join(f.read_text().splitlines(True)[:n]))

    def test_the_log_counts_when_the_pace_file_is_gone_or_damaged(self):
        go(self.d)
        midnight = (NOW // 86400 + 1) * 86400
        for text in (None, "{"):
            with self.subTest(text):
                self.now = midnight + 600
                for f in (self.d / "requests").glob("*"):
                    f.unlink()
                self.logged([midnight - 1000 + 6 * i for i in range(250)])      # two days, two files
                if text:
                    gate.pace_file(self.d).write_text(text)
                self.assertGreaterEqual(self.starts(1)[0], midnight - 1000 + 3600)

    def test_a_place_taken_but_not_yet_logged_counts(self):
        """The program ended between taking its place and the answer."""
        go(self.d)
        first = self.starts(250)
        self.lines_back(240)
        self.assertGreaterEqual(self.starts(1)[0] - first[0], 3600)

    def test_a_long_wait_looks_for_a_game_and_the_door_in_between(self):
        go(self.d)
        self.logged([self.now - 10] * 250)
        for halt, door in ((lambda: "game open" if len(slept) > 2 else "", False), (lambda: "", True)):
            slept = []

            def sleep(s):
                slept.append(s)
                self.now += s
                if door and len(slept) > 2:
                    gate.stop(self.d, "answer 403 to another", self.now)
            before = self.now
            g = gate.Gate(self.d, "ranks", lambda: self.now, sleep, halt)
            with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: io.BytesIO(b"{}")) as sent, self.assertRaises(gate.Closed):
                g.open(FILE)
            self.assertEqual(sent.call_count, 0)
            self.assertLessEqual(max(slept), 30)
            self.assertLess(self.now - before, 150)

    def test_a_job_can_ask_whether_the_hour_has_room_for_it(self):
        go(self.d)
        with mock.patch.object(gate, "GAP", 4.0):
            self.starts(210)
        self.assertEqual(gate.no_room(self.d, self.now, 40), "")
        self.assertIn("hour has no room", gate.no_room(self.d, self.now, 41))
        self.assertEqual(gate.no_room(self.d, self.now + 3600, 250), "")
        self.assertEqual(gate.hour_wait(self.d, self.now), 0)
        self.assertGreater(gate.hour_wait(self.d, self.now, 200), 2000)

    def test_a_job_longer_than_an_hour_starts_with_half_an_hours_room_and_the_day_must_hold_all_of_it(self):
        go(self.d)
        self.logged([NOW - 1000] * 125)
        self.assertEqual(gate.no_room(self.d, NOW, 303), "")
        self.logged([NOW - 1000])
        self.assertIn("hour has no room", gate.no_room(self.d, NOW, 303))
        self.logged([NOW - 40000] * (2000 - 126 - 303))
        later = NOW + 3000                       # the hour is empty again
        self.assertEqual(gate.no_room(self.d, later, 303), "")
        self.logged([NOW - 40000])
        self.assertIn("24 hours have no room", gate.no_room(self.d, later, 303))

    def test_two_jobs_at_once_and_a_restart_share_the_hour(self):
        """Three real processes in real time, with an hour of 4 seconds and 8 requests: the first ends, then two at once."""
        go(self.d, time.time() - 100)
        code = f"""
import io, json, sys, time, urllib.request
from tftcoach import gate
gate.HOURLY, gate.HOUR, gate.GAP, gate.NEW_YEAR, gate.END = 8, 4.0, 1e-9, 9e9, 9e9
def site(*a, **k):
    print(time.time(), flush=True)
    return io.BytesIO(b"{{}}")
urllib.request.urlopen = site
door = gate.Gate(sys.argv[1], sys.argv[2])
for _ in range(int(sys.argv[3])):
    door.open("{FILE}")
"""
        def job(name, n):
            return subprocess.Popen([sys.executable, "-c", code, str(self.d), name, str(n)], stdout=subprocess.PIPE, text=True)
        out = job("ranks", 6).communicate(timeout=60)[0]
        both = [job("ranks", 7), job("games", 7)]
        out += "".join(j.communicate(timeout=60)[0] for j in both)
        self.assertEqual([j.returncode for j in both], [0, 0])
        sent = sorted(map(float, out.split()))
        self.assertEqual((len(sent), len(self.lines())), (20, 20))
        self.assertLessEqual(max(sum(t <= x < t + 3.8 for x in sent) for t in sent), 8)

    def test_at_least_a_minute_between_two_requests_of_any_jobs(self):
        go(self.d)
        sent = self.starts(30, took=0.3) + self.starts(30, job="ranks", took=0.3)
        self.assertGreaterEqual(min(b - a for a, b in zip(sent, sent[1:])), 60 - 1e-6)
        self.assertEqual(self.most(sent), 1)

    def test_the_place_is_taken_before_the_request_is_sent(self):
        go(self.d)
        seen = []
        door = gate.Gate(self.d, "games", lambda: self.now, self.sleep)
        with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: seen.append(len(self.pace()["starts"])) or io.BytesIO(b"{}")):
            door.open(FILE)
        self.assertEqual(seen, [1])

    def test_two_jobs_at_once_share_the_limit(self):
        """Two real processes in real time, with a small limit: 5 in 2 seconds."""
        go(self.d, time.time() - 100)
        code = f"""
import io, json, sys, time, urllib.request
from tftcoach import gate
gate.LIMIT, gate.WINDOW, gate.GAP, gate.NEW_YEAR, gate.END = 5, 2.0, 1e-9, 9e9, 9e9
def site(*a, **k):
    print(time.time(), flush=True)
    return io.BytesIO(b"{{}}")
urllib.request.urlopen = site
door = gate.Gate(sys.argv[1], sys.argv[2])
for _ in range(10):
    door.open("{FILE}")
"""
        jobs = [subprocess.Popen([sys.executable, "-c", code, str(self.d), j], stdout=subprocess.PIPE, text=True) for j in ("games", "fights")]
        sent = sorted(float(x) for j in jobs for x in j.communicate(timeout=60)[0].split())
        self.assertEqual([j.returncode for j in jobs], [0, 0])
        self.assertEqual((len(sent), len(self.lines())), (20, 20))
        # 0.1 s: between taking the place and the moment the request leaves
        self.assertLessEqual(max(sum(t <= x < t + 1.9 for x in sent) for t in sent), 5)
        self.assertGreaterEqual(sent[-1] - sent[0], 5.8)

    def test_too_many_requests_makes_every_job_slower_for_a_day(self):
        go(self.d)
        for gap in (2, 4, 8, 8):
            self.starts(1, answer=error(429, {"Retry-After": "7"}))
            told = self.now
            self.again()
            a, b = self.starts(2, job="another")
            self.assertGreaterEqual(a - told, 7, "nobody asks before the time the site gave")
            self.assertAlmostEqual(b - a, gap * gate.GAP)
        self.now += 86400
        a, b = self.starts(2)
        self.assertAlmostEqual(b - a, gate.GAP)

    def test_without_a_time_from_the_site_a_minute(self):
        go(self.d)
        self.starts(1, answer=error(429))
        told = self.now
        self.again()
        self.assertGreaterEqual(self.starts(1)[0] - told, 60)

    def test_a_long_time_to_stay_away_shuts_the_door(self):
        go(self.d)
        self.starts(1, answer=error(429, {"Retry-After": "7200"}))
        self.again()
        self.assertIn("asked us to wait", shut(self.d, self.now + 60))
        with self.assertRaises(gate.Closed):
            self.starts(1)
        self.assertEqual(shut(self.d, self.now + 7201), "")

    def test_a_slow_site_gets_as_much_rest_as_it_took(self):
        go(self.d)
        sent = self.starts(3, took=45.0)
        self.assertEqual([b - a for a, b in zip(sent, sent[1:])], [90.0, 90.0])

    def test_the_door_is_looked_at_again_after_a_wait(self):
        go(self.d)
        self.starts(1)

        def refused_meanwhile(s):
            self.now += s
            gate.stop(self.d, "answer 403 to another", self.now)
        door = gate.Gate(self.d, "games", lambda: self.now, refused_meanwhile)
        with mock.patch("urllib.request.urlopen") as sent, self.assertRaises(gate.Closed):
            door.open(FILE)
        self.assertEqual(sent.call_count, 0)

    def test_a_game_that_starts_during_a_wait_ends_it(self):
        go(self.d)
        self.starts(1)
        door = gate.Gate(self.d, "fights", lambda: self.now, self.sleep, lambda: "stopped for a game")
        with mock.patch("urllib.request.urlopen") as sent, self.assertRaisesRegex(gate.Closed, "a game"):
            door.open(FILE)
        self.assertEqual(sent.call_count, 0)

    def test_the_time_to_stay_away_can_be_a_date(self):
        self.assertEqual(gate.told_to_wait({"Retry-After": email.utils.formatdate(NOW + 90, usegmt=True)}, NOW), 90)
        self.assertEqual(gate.told_to_wait({"Retry-After": "30"}, NOW), 30)
        for headers in (None, {}, {"Retry-After": "soon"}):
            self.assertIsNone(gate.told_to_wait(headers, NOW))

    def test_a_damaged_count_is_taken_as_a_full_minute(self):
        go(self.d)
        for text in ("{", "[]", '{"starts": 3}', '{"starts": ["x"]}', '{"starts": [], "gap": null}'):
            with self.subTest(text):
                gate.pace_file(self.d).parent.mkdir(exist_ok=True)
                gate.pace_file(self.d).write_text(text)
                before = self.now
                a, b = self.starts(2)
                self.assertGreaterEqual(a - before, 60)
                self.assertAlmostEqual(b - a, gate.MAX_GAP, 7, "and what it said about the speed is lost: slowly")

    def test_a_count_that_cannot_be_kept_shuts_the_door(self):
        go(self.d)
        gate.pace_file(self.d).mkdir(parents=True)
        self.assertIn("can't be read", shut(self.d, self.now))
        with self.assertRaises(gate.Closed):
            self.starts(1)
        gate.pace_file(self.d).rmdir()
        with mock.patch("os.replace", side_effect=OSError("disk full")), self.assertRaisesRegex(gate.Closed, "can't be written"):
            self.starts(1)
        self.assertEqual(self.lines(), [])

    def test_a_time_that_was_set_back(self):
        go(self.d)
        self.now += 5000
        self.starts(3)
        self.now -= 5000
        before = self.now
        self.assertLessEqual(self.starts(1)[0] - before, 60, "no hour of waiting for times that never were")

    def test_below_100_gb_free_nothing_is_downloaded(self):
        go(self.d)
        with mock.patch.object(gate, "_free", return_value=99.9e9):
            self.assertIn("100 GB", shut(self.d, self.now))
            with self.assertRaises(gate.Closed):
                self.starts(1)
        with mock.patch.object(gate, "_free", side_effect=OSError("no disk")):
            self.assertIn("disk", shut(self.d, self.now))
        with mock.patch.object(gate, "_free", return_value=100.1e9):
            self.assertEqual(shut(self.d, self.now), "")
        self.assertGreater(gate._free(self.d), 0)

    def test_no_count_no_request(self):
        go(self.d)
        (self.d / "requests").write_text("a file, not a folder")
        self.assertIn("can't be read", shut(self.d, NOW))
        with self.assertRaises(gate.Closed):
            self.ask(FILE)
        self.assertEqual(self.sent, 0)
        (self.d / "requests").unlink()
        gate.log_file(self.d, NOW).mkdir(parents=True)          # there, but not readable as a file
        self.assertIn("can't be read", shut(self.d, NOW))

    def test_a_log_that_cannot_be_written(self):
        go(self.d)
        real = open

        def full(file, mode="r", *a, **k):
            if mode in fails:
                raise OSError("disk full")
            return real(file, mode, *a, **k)
        door = gate.Gate(self.d, "games", lambda: self.now, self.sleep)
        with mock.patch("builtins.open", full), mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"{}")) as sent:
            fails = ("ab",)
            with self.assertRaisesRegex(gate.Closed, "can't be written"):
                door.open(FILE)
            self.assertEqual(sent.call_count, 0)
            fails = ("a",)                       # it fails only after the answer came: that one is kept, no other is asked
            self.assertIsNotNone(door.open(FILE))
            with self.assertRaisesRegex(gate.Closed, "could not be written down"):
                door.open(FILE)
            self.assertEqual(sent.call_count, 1)


class CollectTest(unittest.TestCase):
    def test_metatft_is_left_out_while_the_door_is_shut(self):
        asked = []

        def urlopen(req, timeout=None):
            asked.append(req if isinstance(req, str) else req.full_url)
            raise OSError("offline")
        with tempfile.TemporaryDirectory() as d, mock.patch("urllib.request.urlopen", urlopen):
            logs = []
            collect.run(d, now=NOW, sleep=lambda s: None, log=logs.append, get_tactics=lambda *a, **k: None)
            self.assertFalse([u for u in asked if gate.is_metatft(u)])
            self.assertTrue(asked, "the other sites are still asked")
            self.assertTrue(any("MetaTFT by rank: not asked" in m for m in logs))

    def test_metatft_comes_back_later_when_the_hour_has_no_room(self):
        """It would wait at the door for up to an hour, and the refresh of the PC with it."""
        asked, logs = [], []

        def urlopen(req, timeout=None):
            asked.append(req if isinstance(req, str) else req.full_url)
            raise OSError("offline")
        with tempfile.TemporaryDirectory() as d, mock.patch("urllib.request.urlopen", urlopen), \
                mock.patch.object(gate, "_free", return_value=1e12), mock.patch.object(collect.day, "no_statistics", return_value=""):
            go(Path(d))
            f = gate.log_file(d, NOW)
            f.parent.mkdir()
            f.write_text("".join(json.dumps({"t": NOW - 60, "job": "ranks"}) + "\n" for _ in range(220)))
            collect.run(d, now=NOW, sleep=lambda s: None, log=logs.append, get_tactics=lambda *a, **k: None)
        self.assertFalse([u for u in asked if gate.is_metatft(u)])
        self.assertTrue(any("no room" in m for m in logs))

    def test_a_comp_the_site_lists_twice_is_kept_once(self):
        def group(n):
            return {"code": "TFTSet19_x", "count": n, "place": 4.0, "comps": [], "lvl9Comps": [], "unitItems": [], "unitItemPairs": []}
        for order in ((900, 20), (20, 900)):
            facts, comps = tactics_comps.facts({"groups": [group(n) for n in order]})
            self.assertEqual(([c[0] for c in comps], [f[3] for f in facts if f[0] == "tt_comp"]), (["TFTSet19_x"], [900]))


class DeadKeyTest(unittest.TestCase):
    """A key Riot refused is tried again once a day, by all jobs together. A new key at once."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d, self.now, self.asked = t.name, NOW, 0

    def client(self, key="dead", codes=(401,)):
        codes = iter(codes)

        def opener(req, timeout=None):
            self.asked += 1
            code = next(codes)
            if code == 200:
                return io.BytesIO(b"{}")
            raise error(code)
        return riot.RiotClient(key, opener=opener, sleep=lambda s: None, mark=riot.KeyMark(self.d, lambda: self.now))

    def test_once_a_day(self):
        with self.assertRaises(riot.RiotAuthError):
            self.client()._get("euw1", "/x")
        self.now += 80000
        with self.assertRaises(riot.RiotAuthError):
            self.client()
        self.assertEqual(self.asked, 1)
        self.client("new", (200,))._get("euw1", "/x")
        self.now += 10000
        with self.assertRaises(riot.RiotAuthError):
            self.client()._get("euw1", "/x")
        self.assertEqual(self.asked, 3)
        self.assertNotIn("dead", Path(self.d, "riot-key.json").read_text())

    def test_one_refused_page_does_not_kill_a_working_key(self):
        c = self.client("good", (200, 403))
        c._get("euw1", "/x")
        with self.assertRaises(riot.RiotAuthError):
            c._get("euw1", "/y")
        self.client("good")

    def test_the_jobs_use_it(self):
        from tftcoach import __main__ as m
        riot.KeyMark(self.d).refused("dead")
        with mock.patch.dict(os.environ, {"RIOT_API_KEY": "dead"}), self.assertRaises(riot.RiotAuthError):
            m._client(mock.Mock(platform="euw1"), self.d)


if __name__ == "__main__":
    unittest.main()
