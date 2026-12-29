"""tftcoach/day.py: MetaTFT's list and statistics once per UTC day, in order (list, recordings, statistics). Made-up site."""
import calendar
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tftcoach import challengers, collect, day, gate
from tftcoach.__main__ import main

HOUR = 3600


def utc(y, m, d, h=0, mi=0):
    return calendar.timegm((y, m, d, h, mi, 0))


def leaderboard(url, sleep=None):
    if "leaderboard" in url:
        return {"data": [{"riot_id": "Made Up#T1", "summoner_region": "euw1", "rating": 1}] if "offset=0&" in url else
                [{"riot_id": "", "summoner_region": "euw1"}]}
    return {"app_matches": []}


class DayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name
        (Path(self.d) / "challengers").mkdir()
        self.now, self.asked, self.answer = utc(2026, 12, 29), [], leaderboard
        self.go()

        def through(data_dir, job, now=None, **kw):
            def get(url, sleep=None):
                self.asked.append(("list", self.now))
                return self.answer(url)
            return get

        def fetch_json(url, urlopen=None):
            if gate.is_metatft(url):
                self.asked.append(("statistics", self.now))
            raise OSError("not needed here") if self.broken else ValueError("no such file")
        self.broken = False
        for p in (mock.patch("time.time", lambda: self.now), mock.patch("time.sleep", lambda s: None),
                  mock.patch.object(challengers, "through", through), mock.patch.object(collect, "fetch_json", fetch_json),
                  mock.patch("builtins.print", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)

    def go(self):
        gate.write_go(self.d, "games", "x", "y", self.now)

    def event(self, job, what, t=None, run=None, **more):
        t = self.now if t is None else t
        with open(challengers.record_path(self.d), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": t, "run": t if run is None else run, "job": job, "what": what, **more}) + "\n")

    def list_(self, t=None, **more):
        self.event("games", "finish", t, **{"why": "complete", "pages": 300, **more})

    def tick(self):
        """One tick of refresh.vbs: the list, the statistics by rank, and last the recordings."""
        main(["--data-dir", self.d, "challengers"])
        events = challengers.read_record(self.d)
        collect.run(self.d, now=self.now, sleep=lambda s: None, log=lambda m: None, get_tactics=lambda *a, **k: None)
        today = self.now // day.DAY
        if day.listed(events, self.now) and not any(e["job"] == "fights" and e["run"] // day.DAY == today for e in events):
            self.asked.append(("recordings", self.now))
            self.event("fights", "start")
            self.event("fights", "finish", why="complete")

    def jobs(self, start, hours):
        """Every tick from start on: which job asked, at what hour, in order and each written once."""
        self.asked, seen = [], []
        for n in range(hours * 12):
            self.now = start + n * 300
            self.tick()
        for job, t in self.asked:
            if (job, t) not in seen:
                seen.append((job, t))
        return [(job, (t - start) / HOUR) for job, t in seen]

    def test_a_whole_day_and_the_next(self):
        ran = self.jobs(utc(2026, 12, 29), 48)
        lists = [h for job, h in ran if job == "list"]
        self.assertEqual(lists, [0, 24], "one list a day, nothing around midday")
        first_day = [job for job, h in ran if h < 1]
        self.assertEqual(first_day, ["list", "recordings", "statistics"])
        self.assertEqual([job for job, h in ran if 24 <= h < 24.5][:3], ["list", "recordings", "statistics"])

    def test_5_january_one_list_after_13_and_nothing_before_it(self):
        self.now = utc(2027, 1, 2)
        self.go()
        ran = self.jobs(utc(2027, 1, 4), 72)
        self.assertEqual([h for job, h in ran if job == "list"], [0, 24 + 13 + 5 / 60, 48])
        fifth = [(job, h - 24) for job, h in ran if 24 <= h < 48]
        self.assertEqual([job for job, h in fifth][:3], ["list", "recordings", "statistics"])
        self.assertGreater(min(h for job, h in fifth), 13)
        self.assertGreater(utc(2027, 1, 5) + fifth[0][1] * HOUR, challengers.LAST_COUNT)

    def test_a_list_begun_on_the_4th_is_not_the_one_of_the_5th(self):
        self.event("games", "finish", utc(2027, 1, 5, 0, 20), run=utc(2027, 1, 4, 23, 50), why="complete", pages=300)
        self.assertIn("after 13:00", day.no_list(self.d, utc(2027, 1, 5, 9)))
        self.assertIn("after 13:00", day.no_list(self.d, challengers.LAST_COUNT))
        self.assertEqual(day.no_list(self.d, challengers.LAST_COUNT + 1), "")
        self.assertIn("list", day.no_statistics(self.d, utc(2027, 1, 5, 23)), "not even in the evening")

    def test_a_cut_list_is_done_for_the_day_but_no_answer_is_not(self):
        for why in ("complete", "rate limit", "player pages failed", "stopped"):
            with self.subTest(why):
                challengers.record_path(self.d).unlink(missing_ok=True)
                self.list_(why=why)
                self.assertIn("done", day.no_list(self.d, self.now + 12 * HOUR))
                self.assertEqual(day.no_list(self.d, self.now + 24 * HOUR), "")
        challengers.record_path(self.d).unlink()
        self.list_(why="no ladder", pages=None)
        self.assertEqual(day.no_list(self.d, self.now + 300), "")
        self.list_(why="offline")
        self.assertIn("no answer", day.no_list(self.d, self.now + 300))
        self.assertEqual(day.no_list(self.d, self.now + HOUR), "")

    def test_the_statistics_wait_for_both_but_not_for_ever(self):
        self.assertIn("list", day.no_statistics(self.d, self.now))
        self.list_()
        self.assertIn("recordings", day.no_statistics(self.d, self.now + 60))
        self.assertEqual(day.no_statistics(self.d, self.now + day.EVENING * HOUR), "")
        self.event("fights", "start")
        self.assertIn("recordings", day.no_statistics(self.d, self.now + 60), "they are at work")
        self.event("fights", "finish", why="stopped for a game")
        self.assertIn("recordings", day.no_statistics(self.d, self.now + 60), "cut short: they go on later today")
        self.assertEqual(day.no_statistics(self.d, self.now + day.EVENING * HOUR), "")
        self.event("fights", "start")
        self.event("fights", "finish", why="complete")
        self.assertEqual(day.no_statistics(self.d, self.now + 60), "")
        self.assertIn("list", day.no_statistics(self.d, self.now + 24 * HOUR), "yesterday's do not count")

    def test_a_second_copy_does_not_ask_but_does_the_rest(self):
        self.list_()
        self.event("fights", "finish", why="complete")
        with gate.alone(self.d, "collect"):
            collect.run(self.d, now=self.now, sleep=lambda s: None, log=lambda m: None, get_tactics=lambda *a, **k: None)
            self.assertEqual(self.asked, [])
        collect.run(self.d, now=self.now, sleep=lambda s: None, log=lambda m: None, get_tactics=lambda *a, **k: None)
        self.assertTrue(self.asked)

    def test_the_list_does_not_start_without_room_for_all_of_it(self):
        """Cut in the middle it would cost the same requests again."""
        log = gate.log_file(self.d, self.now)
        log.parent.mkdir()
        want = challengers.TOP + challengers.TOP // 100
        lines = [json.dumps({"t": self.now - 50000 - i, "job": "ranks"}) + "\n" for i in range(gate.DAILY - want + 1)]
        log.write_text("".join(lines), encoding="utf-8")
        main(["--data-dir", self.d, "challengers"])
        self.assertEqual((self.asked, challengers.read_record(self.d)), ([], []))
        log.write_text("".join(lines[1:]), encoding="utf-8")
        main(["--data-dir", self.d, "challengers"])
        self.assertTrue(self.asked)

    def test_the_go_for_the_ranks_starts_neither_list_nor_statistics(self):
        gate.go_file(self.d, "games").unlink()
        gate.write_go(self.d, "ranks", "x", "y", self.now)
        self.tick()
        self.now += day.EVENING * HOUR
        self.tick()
        self.assertEqual(self.asked, [])

    def test_the_next_list(self):
        for now, then in ((utc(2026, 12, 29, 1), utc(2026, 12, 30)), (utc(2027, 1, 3, 23), utc(2027, 1, 4)),
                          (utc(2027, 1, 4, 5), utc(2027, 1, 5, 13)), (utc(2027, 1, 5, 12), utc(2027, 1, 5, 13)),
                          (utc(2027, 1, 5, 14), utc(2027, 1, 6))):
            self.assertEqual(day.next_list(now), then)

    def test_by_hand_an_age_can_still_be_given(self):
        self.list_()
        main(["--data-dir", self.d, "challengers"])
        self.assertEqual(self.asked, [])
        main(["--data-dir", self.d, "challengers", "--max-age-hours", "1"])
        self.assertTrue(self.asked)


if __name__ == "__main__":
    unittest.main()
