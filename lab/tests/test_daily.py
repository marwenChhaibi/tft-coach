import contextlib
import io
import json
import re
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from tests.test_fights import recording, refused
from tftcoach import challengers, gate
from tftlab import daily, fights, samespot
from tftlab.patches import utc

DAY = 86400
NOON = 12 * 3600


class Daily(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "lab").mkdir()
        (self.d / "challengers").mkdir()
        self.t = utc(2026, 12, 26) + NOON
        self.urls(10)
        self.go(self.t - DAY)
        self.listed(self.t - 600)
        self.get, self.stop = (lambda u, sleep: recording()), (lambda: "")

    def urls(self, n):
        (self.d / "challengers" / "boards.json").write_text(
            json.dumps({"url": {f"g{i}": f"http://x/{i}" for i in range(n)}}), encoding="utf-8")

    def go(self, at):
        gate.write_go(self.d, "fights", "a", "b", at)

    def event(self, t, job, what, **more):
        with open(challengers.record_path(self.d), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": t, "run": t, "job": job, "what": what, **more}) + "\n")

    def listed(self, t):
        self.event(t, "games", "finish", why="complete")
        self.event(t + 1, "boards", "finish", why="complete")

    def run_(self, t=None):
        self.t = t or self.t
        self.asked, self.slept, self.log = [], [], []

        def get(url, sleep):
            self.asked.append(url)
            return self.get(url, sleep)

        def sleep(s):
            self.slept.append(s)
            self.t += s
        return daily.run(self.d, lambda: self.stop(), now=lambda: self.t, get=get, sleep=sleep, log=self.log.append)

    def why(self):
        return [e for e in challengers.read_record(self.d) if e["what"] == "finish" and e["job"] == "fights"][-1]["why"]

    def refuses(self, t, words):
        self.assertIsNone(self.run_(t))
        self.assertEqual(self.asked, [])
        self.assertIn(words, self.log[-1])

    def test_a_day_takes_all_and_pauses_between_requests(self):
        self.assertEqual(self.run_(), 10)
        self.assertEqual((len(self.asked), self.why()), (10, "complete"))
        self.assertEqual(self.slept, [fights.PAUSE] * 11)

    def test_once_after_each_list(self):
        self.run_()
        self.urls(12)
        self.refuses(self.t + 3600, "no new list")
        self.refuses(utc(2026, 12, 26, 23), "no new list")          # not even in the evening
        t = utc(2026, 12, 27) + 1800
        self.listed(t - 600)
        self.assertEqual(self.run_(t), 2)
        self.urls(15)
        self.refuses(t + 11 * 3600, "no new list")
        self.event(t + NOON - 600, "games", "finish", why="complete")
        self.refuses(t + NOON, "no new list")                       # their addresses are not looked up yet
        self.event(t + NOON - 500, "boards", "finish", why="complete")
        self.assertEqual(self.run_(t + NOON), 3)
        self.refuses(t + NOON + 3600, "no new list")

    def test_a_list_that_began_before_the_last_download_ended_is_new_only_if_it_ended_after_its_start(self):
        t = self.t
        self.event(t, "fights", "start")
        self.event(t + 900, "games", "finish", run=t - 60, why="complete")
        self.event(t + 901, "boards", "finish", why="complete")
        self.assertEqual(self.run_(t + 1000), 10)

    def test_a_crashed_run_was_the_run_of_that_list(self):
        self.event(self.t - 60, "fights", "start")
        self.refuses(self.t, "no new list")

    def test_a_run_cut_short_goes_on_the_same_day(self):
        """At one request a minute it takes hours: a game or a stop must not cost the recordings of the day."""
        for why, on in (("stopped for a game", True), ("rate limit", True), ("the last 24 hours are full until 30 Dec 01:00 UTC", True),
                        ("complete", False), ("failures in a row", False), ("offline", False), ("only a part was asked for", False)):
            with self.subTest(why):
                challengers.record_path(self.d).unlink()
                self.listed(self.t - 600)
                self.event(self.t - 300, "fights", "start")
                self.event(self.t - 100, "fights", "finish", run=self.t - 300, why=why, new=1, failed=0)
                self.assertEqual(daily.closed(self.d, self.t), "" if on else "no new list of games since the last download")

    def test_it_waits_for_some_room_instead_of_starting_for_one_game(self):
        log = gate.log_file(self.d, self.t)
        log.parent.mkdir()
        log.write_text("".join(json.dumps({"t": self.t - 10, "job": "games"}) + "\n" for _ in range(gate.HOURLY - daily.WANT + 1)))
        self.refuses(self.t, "the last hour has no room")
        log.write_text("".join(json.dumps({"t": self.t - 5000, "job": "games"}) + "\n" for _ in range(gate.DAILY - daily.WANT + 1)))
        self.refuses(self.t, "24 hours have no room")

    def test_the_go_for_the_ranks_does_not_start_it(self):
        gate.go_file(self.d, "fights").unlink()
        gate.write_go(self.d, "ranks", "a", "b", self.t - DAY)
        self.refuses(self.t, "terms say")

    def test_go_is_for_one_of_the_two(self):
        def say(*args):
            out = io.StringIO()
            with mock.patch("sys.argv", ["daily", *args, "--data", str(self.d)]), contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(io.StringIO()):
                daily.main()
            return out.getvalue()
        gate.go_file(self.d, "fights").unlink()
        with self.assertRaises(SystemExit):
            say("go", "--who", "a", "--terms", "b")
        for name, job, other in (("challenger", "fights", "ranks"), ("ranks", "ranks", "fights")):
            say("go", "--for", name, "--who", "a", "--terms", "b")
            self.assertEqual(json.loads(gate.go_file(self.d, job).read_text())["for"], name)
            self.assertFalse(gate.go_file(self.d, other).exists())
            gate.go_file(self.d, job).unlink()
        say_ = say("status")
        for x in ("challenger go: nobody has written", "ranks go: nobody has written", "step 1 of 4", "0 of 60", "0 of 2000"):
            self.assertIn(x, say_)

    def test_daily_vbs_lets_it_run_for_hours(self):
        p = Path(__file__).parents[2] / "scripts" / "daily.vbs"
        if not p.exists():
            self.skipTest("the repository is not mounted")
        self.assertGreaterEqual(int(re.search(r"For n = 1 To (\d+)", p.read_text())[1]) * 5, 12 * 3600)

    def test_nothing_before_the_first_day_and_nothing_from_the_end_on(self):
        self.refuses(daily.START - 1, "starts on")
        self.go(utc(2027, 1, 2))
        self.refuses(daily.END, "ended")
        self.refuses(daily.END + 400 * DAY, "ended")
        self.assertEqual(daily.END, utc(2027, 1, 10))

    def test_a_run_going_on_at_the_end_stops_there(self):
        self.go(utc(2027, 1, 2))
        self.event(utc(2027, 1, 2), "boards", "game", id="g1", url="http://x/1")
        for i in range(10):
            self.event(utc(2027, 1, 2), "boards", "game", id=f"g{i}", url=f"http://x/{i}")
        self.run_(daily.END - 2.5 * fights.PAUSE)
        self.assertEqual((len(self.asked), self.why()), (2, "ended on 10 January"))

    def test_after_5_january_only_games_known_by_then(self):
        self.go(utc(2027, 1, 2))
        self.event(daily.LIST_END - 5, "boards", "game", id="g1", url="http://x/1")
        self.event(daily.LIST_END + 5, "boards", "game", id="g2", url="http://x/2")
        self.assertEqual(self.run_(daily.LIST_END + 20 * 3600), 1)
        self.assertEqual(self.asked, ["http://x/1"])

    def test_the_list_is_held_back_until_the_same_moment(self):
        self.assertEqual(challengers.LAST_COUNT, samespot.LAST_COUNT)

    def late(self, fixed=True):
        """After the deadline: a whole refresh on 6 January fixes the last count's list, then g5 turns up."""
        z, first = samespot.deadline(), daily.LIST_END + 9 * 3600
        self.go(utc(2027, 1, 2))
        self.urls(0)
        self.event(first, "games", "start")
        for i, created in ((1, z - 1), (2, z), (3, None), (4, z - DAY)):
            self.event(first, "games", "game", id=f"g{i}", url=f"http://x/{i}", created=created)
        self.event(first, "games", "finish", why="complete" if fixed else "rate limit", pages=1, failed_pages=0)
        self.event(first + 60, "boards", "start")
        self.event(first + 60, "boards", "finish", why="complete")
        self.event(first + 120, "games", "game", id="g5", url="http://x/5", created=z - 1)
        return first + 10 * 3600

    def test_late_games_come_only_from_the_fixed_list(self):
        t = self.late()
        self.assertEqual(self.run_(t), 2)
        self.assertEqual(sorted(self.asked), ["http://x/1", "http://x/4"],
                         "not g2 (ended too late), g3 (no end time) or g5 (not on the list)")
        path = self.d / "lab" / "last-list.json"
        before = path.read_bytes()
        self.assertEqual(json.loads(before)["games"], ["g1", "g3", "g4"])
        self.refuses(t + 60, "no new list")
        self.listed(t + DAY - 600)
        self.assertEqual(self.run_(t + DAY), 0)
        self.assertEqual((self.asked, path.read_bytes()), ([], before))
        self.refuses(daily.END, "ended")

    def test_no_late_games_without_a_sound_fixed_list(self):
        self.assertEqual(self.run_(self.late(fixed=False)), 0)
        self.assertEqual(self.asked, [])
        for text in ("{", "[]", '{"games": ["g1"]}'):
            with self.subTest(text):
                self.setUp()
                t = self.late()
                self.event(daily.LIST_END - 5, "boards", "game", id="g0", url="http://x/0")
                (self.d / "lab" / "last-list.json").write_text(text, encoding="utf-8")
                self.assertEqual(self.run_(t), 1)
                self.assertEqual(self.asked, ["http://x/0"], "games known by then are still tried again")
                self.assertEqual((self.d / "lab" / "last-list.json").read_text(encoding="utf-8"), text)

    def test_stops_on_a_refusal_until_a_new_go(self):
        for code in fights.REFUSED:
            with self.subTest(code):
                self.setUp()

                def no(u, sleep):
                    raise refused(code)
                self.get = no
                self.assertEqual(self.run_(), 0)
                self.assertEqual((len(self.asked), self.why()), (1, "refused"))
                self.assertIn(f"answer {code}", " ".join(self.log))
                self.get = lambda u, sleep: recording()
                self.listed(self.t + DAY - 600)
                self.refuses(self.t + DAY, "MetaTFT stopped")
                self.go(self.t)
                self.assertEqual(self.run_(self.t + 1), 10)

    def test_an_unreadable_stop_still_stops(self):
        (self.d / "lab" / "daily-stopped.json").write_text("{", encoding="utf-8")
        self.refuses(self.t, "MetaTFT stopped")

    def limited(self, times):
        """The site says "too many requests" this many times; uses the real helper's way of waiting."""
        left = [times]

        def get(url, sleep):
            while left[0]:
                left[0] -= 1
                sleep(60)
            return recording()
        self.get = get

    def test_one_wait_is_allowed(self):
        self.limited(1)
        self.assertEqual(self.run_(), 10)
        self.assertEqual(self.slept.count(60), 1)

    def test_the_second_too_many_requests_ends_the_day(self):
        self.limited(2)
        self.assertEqual(self.run_(), 0)
        self.assertEqual((self.slept.count(60), len(self.asked), self.why()), (1, 1, "rate limit"))
        self.assertTrue((self.d / "lab" / "daily-stopped.json").exists())

    def test_a_wait_in_the_mornings_run_was_the_one_of_the_day(self):
        log = gate.log_file(self.d, self.t)
        log.parent.mkdir()
        log.write_text(json.dumps({"t": self.t - 60, "job": "fights", "kind": "game", "code": 429}) + "\n", encoding="utf-8")
        self.limited(1)
        self.assertEqual(self.run_(), 0)
        self.assertEqual((self.slept.count(60), self.why()), (0, "rate limit"))
        self.assertTrue(gate.stop_file(self.d).exists())

    def test_the_second_one_counts_in_a_later_request_too(self):
        seen = []

        def get(url, sleep):
            seen.append(url)
            if len(seen) in (1, 4):
                sleep(60)
            return recording()
        self.get = get
        self.assertEqual(self.run_(), 3)
        self.assertEqual((len(self.asked), self.why()), (4, "rate limit"))

    def test_the_control_request_keeps_the_pause_and_the_stops(self):
        self.run_()
        self.urls(11)
        for days, control, asked, why in ((1, None, 2, "complete"), (2, refused(403), 2, "refused")):
            def get(u, sleep):
                if u.endswith("/10"):
                    raise OSError("timed out")
                if control:
                    raise control
                return recording()
            self.get = get
            t = utc(2026, 12, 26 + days) + NOON
            self.listed(t - 600)
            self.assertEqual(self.run_(t), 0)
            self.assertEqual((len(self.asked), self.slept, self.why()), (asked, [fights.PAUSE] * 2, why))
        self.assertTrue((self.d / "lab" / "daily-stopped.json").exists())

    def test_the_control_request_has_no_second_wait(self):
        self.run_()
        self.urls(11)
        def get(u, sleep):
            if u.endswith("/10"):
                raise OSError("timed out")
            sleep(60)
            sleep(60)
        self.get = get
        t = self.t + DAY
        self.listed(t - 600)
        self.run_(t)
        self.assertEqual((self.slept.count(60), self.why()), (1, "rate limit"))
        self.assertTrue((self.d / "lab" / "daily-stopped.json").exists())

    def test_a_game_stops_it_before_the_next_request(self):
        self.stop = lambda: "stopped for a game" if len(self.asked) >= 3 else ""
        self.assertEqual(self.run_(), 3)
        self.assertEqual((len(self.asked), self.why()), (3, "stopped for a game"))
        self.stop = lambda: "stopped for a game"
        self.setUp()
        self.stop = lambda: "stopped for a game"
        self.refuses(self.t, "stopped for a game")
        self.assertFalse([e for e in challengers.read_record(self.d) if e["job"] == "fights"], "the day is not used up")

    def test_a_game_during_the_wait_means_no_second_request(self):
        after = []

        def get(url, sleep):
            self.stop = lambda: "stopped for a game"
            sleep(60)
            after.append(url)
        self.get = get
        self.assertEqual(self.run_(), 0)
        self.assertEqual((after, self.why()), ([], "stopped for a game"))
        self.assertFalse((self.d / "lab" / "daily-stopped.json").exists())

    def test_needs_the_terms_read_and_again_around_new_year(self):
        gate.go_file(self.d, "fights").unlink()
        self.refuses(self.t, "terms say")
        self.go(self.t + 60)
        self.refuses(self.t, "terms say")
        self.go(utc(2026, 12, 30))
        self.refuses(utc(2027, 1, 1) + NOON, "read again")
        self.go(utc(2026, 12, 31) + 60)
        self.listed(utc(2027, 1, 1) + NOON - 600)
        self.assertEqual(self.run_(utc(2027, 1, 1) + NOON), 10)

    def test_waits_for_the_list_of_the_day_but_not_for_ever(self):
        t = self.t + DAY
        self.refuses(t, "list of games")
        self.event(t - 100, "games", "finish", why="complete")
        self.refuses(t, "list of games")
        self.assertEqual(self.run_(utc(2026, 12, 27, daily.EVENING)), 10)

    def test_5_january_waits_for_the_list_after_13_even_in_the_evening(self):
        z, day5 = samespot.deadline(), utc(2027, 1, 5)
        self.go(utc(2027, 1, 2))
        self.event(day5 + 1200, "games", "finish", run=day5 - 600, why="complete", pages=300)      # begun on the 4th
        self.event(day5 + 1300, "boards", "finish", why="complete")
        for t in (day5 + 3600, z + 60, day5 + 23 * 3600):
            self.refuses(t, "comes first")
        self.event(z + 1800, "games", "finish", run=z + 60, why="complete", pages=300)
        self.refuses(z + 1900, "list of games")
        self.event(z + 2000, "boards", "finish", why="complete")
        self.assertEqual(self.run_(z + 2100), 10)

    def test_a_list_that_began_yesterday_is_not_todays(self):
        t = utc(2026, 12, 28) + 1800
        self.event(t - 600, "games", "finish", run=t - 3000, why="complete")
        self.event(t - 500, "boards", "finish", why="complete")
        self.refuses(t, "list of games")

    def test_a_list_cut_at_200_games_counts_and_the_rest_comes_with_the_next(self):
        t = self.t + DAY
        self.event(t - 600, "games", "finish", why="200-game cap")
        self.refuses(t, "list of games")                  # their addresses are not looked up yet
        self.event(t - 500, "boards", "finish", why="complete")
        self.assertEqual(self.run_(t), 10)
        self.urls(13)
        self.event(t + 3600, "games", "finish", why="complete")
        self.event(t + 3700, "boards", "finish", why="complete")
        self.assertEqual(self.run_(t + 7200), 3)

    def test_a_list_that_broke_off_is_still_waited_for(self):
        t = self.t + DAY
        for why in ("rate limit", "offline", "no ladder", "empty ladder page", "player pages failed"):
            self.event(t - 600, "games", "finish", why=why)
            self.event(t - 500, "boards", "finish", why="complete")
            self.refuses(t, "list of games")

    def test_not_beside_the_other_download(self):
        (self.d / "challengers" / "games.json").write_text(json.dumps({"_meta": {"running": self.t - 60}}), encoding="utf-8")
        self.refuses(self.t, "challenger download")

    def test_a_private_recording_is_not_kept(self):
        self.get = lambda u, sleep: dict(recording(), private=u.endswith("/3"))
        self.assertEqual(self.run_(), 9)
        self.assertIsNone(fights._read_raw(self.d, "g3"))
        self.listed(self.t + DAY - 600)
        self.run_(self.t + DAY)
        self.assertEqual(self.asked, [])

    def test_the_sign_of_life(self):
        f, clock = self.d / "alive", [0.0]
        f.write_text("1")
        alive = daily.Alive(f, lambda: clock[0])
        self.assertEqual(alive(), "")
        clock[0] = daily.SILENT + 1
        self.assertEqual(alive(), "stopped for a game", "nobody wrote to it any more")
        f.write_text("22")
        self.assertEqual(alive(), "")
        f.unlink()
        self.assertEqual(alive(), "stopped for a game")


if __name__ == "__main__":
    unittest.main()
