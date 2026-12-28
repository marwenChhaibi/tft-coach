"""The one door to MetaTFT: when it is shut, what a refusal does, and what the request log says."""
import io
import json
import os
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


def go(d, at=NOW - 100):
    gate.go_file(d).parent.mkdir(parents=True, exist_ok=True)
    gate.go_file(d).write_text(json.dumps({"at": at, "who": "x", "terms": "y"}), encoding="utf-8")


def error(code, headers=None):
    return urllib.error.HTTPError("u", code, "no", headers or {}, io.BytesIO())


class GateTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d, self.now = Path(t.name), NOW

    def lines(self):
        return [json.loads(x) for p in sorted((self.d / "requests").glob("*.jsonl")) for x in p.read_text().splitlines()]

    def ask(self, url, answer=None, job="games"):
        door = gate.Gate(self.d, job, lambda: self.now)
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
        self.assertIn("nobody has written", gate.closed(self.d, NOW))
        go(self.d, NOW + 5)
        self.assertIn("nobody has written", gate.closed(self.d, NOW))
        go(self.d)
        self.assertEqual(gate.closed(self.d, NOW), "")
        self.assertIn("read again", gate.closed(self.d, gate.NEW_YEAR))
        go(self.d, gate.REREAD + 1)
        self.assertEqual(gate.closed(self.d, gate.NEW_YEAR), "")
        self.assertIn("ended", gate.closed(self.d, gate.END))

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
        text = next((self.d / "requests").glob("*")).read_text()
        self.assertNotIn("Somebody", text)
        self.assertEqual([p.name for p in (self.d / "requests").iterdir()], [time.strftime("%Y-%m-%d.jsonl", time.gmtime(NOW))])

    def test_each_try_counts(self):
        go(self.d)
        with self.assertRaises(challengers.RateLimited):
            self.ask(FILE, error(429))
        self.assertEqual([x["code"] for x in self.lines()], [429] * (1 + challengers.RETRIES))
        with self.assertRaises(OSError):
            self.ask(FILE, OSError("offline"))
        self.assertIsNone(self.lines()[-1]["code"])

    def test_a_refusal_shuts_the_door_for_every_job(self):
        for code in gate.REFUSED:
            go(self.d, self.now - 1)
            self.assertEqual(gate.closed(self.d, self.now), "")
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

    def fill(self, n, at=NOW):
        gate.log_file(self.d, at).parent.mkdir(exist_ok=True)
        gate.log_file(self.d, at).write_text('{"job": "x"}\n' * n)

    def test_the_day_has_a_limit_for_all_jobs_together(self):
        go(self.d)
        self.fill(gate.LIMIT - 1)
        self.ask(FILE)
        self.assertEqual((self.sent, len(self.lines())), (1, gate.LIMIT))
        for job in ("games", "fights", "global", "collect"):
            with self.assertRaisesRegex(gate.Closed, "1000 requests today, the limit is 1000; it goes on tomorrow"):
                self.ask(FILE, job=job)
            self.assertEqual(self.sent, 0)
        self.assertFalse(gate.stop_file(self.d).exists(), "no lasting stop")
        self.now = (NOW // 86400 + 1) * 86400 - 1
        self.assertIn("limit", gate.closed(self.d, self.now))
        self.now += 1                            # midnight UTC
        self.ask(FILE)
        self.assertEqual(self.sent, 1)

    def test_retries_count_too(self):
        go(self.d)
        self.fill(gate.LIMIT - 2)
        with self.assertRaises(gate.Closed):
            self.ask(FILE, error(429))
        self.assertEqual((self.sent, len(self.lines())), (2, gate.LIMIT))

    def test_no_count_no_request(self):
        go(self.d)
        (self.d / "requests").write_text("a file, not a folder")
        self.assertIn("can't be read", gate.closed(self.d, NOW))
        with self.assertRaises(gate.Closed):
            self.ask(FILE)
        self.assertEqual(self.sent, 0)
        (self.d / "requests").unlink()
        gate.log_file(self.d, NOW).mkdir(parents=True)          # there, but not readable as a file
        self.assertIn("can't be read", gate.closed(self.d, NOW))

    def test_a_log_that_cannot_be_written(self):
        go(self.d)
        real = open

        def full(file, mode="r", *a, **k):
            if mode in fails:
                raise OSError("disk full")
            return real(file, mode, *a, **k)
        door = gate.Gate(self.d, "games", lambda: NOW)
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
