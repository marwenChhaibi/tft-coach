"""The speed at MetaTFT's door: 1 to 4 requests a minute, up only by command, down by itself."""
import json
import unittest
from unittest import mock

from tests import test_gate
from tests.test_gate import FILE, NOW, error, go
from tftcoach import gate



class SpeedTest(unittest.TestCase):
    setUp, sleep, ask, starts, pace, logged = (
        test_gate.GateTest.setUp, test_gate.GateTest.sleep, test_gate.GateTest.ask, test_gate.GateTest.starts, test_gate.GateTest.pace, test_gate.GateTest.logged)

    def at(self, step):
        """Go up to this step, with a run that is taken for granted."""
        for n in range(gate.speed(self.d)["step"] + 1, step + 1):
            self.order(n)

    def order(self, step, who="lead", why="a test", unproven=""):
        return gate.set_speed(self.d, step, who, why, lambda since: unproven, self.now)

    def step(self):
        return gate.speed(self.d)["step"]

    def test_it_starts_at_one_a_minute(self):
        self.assertEqual(self.step(), 1)
        go(self.d)
        a, b = self.starts(2)
        self.assertAlmostEqual(b - a, 60)

    def test_each_step_has_its_own_gap_and_ceilings(self):
        self.assertEqual([gate.gap(n) for n in gate.STEPS], [60, 30, 20, 15])
        self.assertEqual([gate.an_hour(n) for n in gate.STEPS], [60, 120, 180, 240])
        self.assertEqual([gate.a_day(n) for n in gate.STEPS], [2000, 2880, 4320, 5760], "2000 stays at the first step")
        go(self.d)
        for n in gate.STEPS:
            self.at(n)
            a, b, c = self.starts(3)[-3:]
            self.assertAlmostEqual(c - b, 60 / n)

    def test_the_hour_and_the_day_are_counted_too(self):
        """Also requests that only the log knows and that did not keep the gap."""
        for step, hour, day in ((1, 60, 2000), (2, 120, 2880), (3, 180, 4320), (4, 240, 5760)):
            with self.subTest(step=step):
                self.setUp()
                go(self.d)
                self.at(step)
                self.logged([self.now - 1000] * hour)
                self.assertAlmostEqual(self.starts(1)[0], NOW + 2600)
                self.now += 3600
                self.logged([self.now - 40000] * (day - hour - 2))
                self.assertEqual(gate.closed(self.d, self.now, "games"), "")
                self.starts(1)
                self.assertIn("24 hours are full", gate.closed(self.d, self.now, "games"))

    def test_the_pace_file_remembers_a_whole_day_of_the_fastest_step(self):
        go(self.d)
        self.at(4)
        self.starts(1)
        gate.pace_file(self.d).write_text(json.dumps({**self.pace(), "starts": [self.now - 90000 + i for i in range(7000)]}))
        self.now += 100
        self.starts(1)
        self.assertGreaterEqual(len(self.pace()["starts"]), 5760)

    def test_up_needs_who_why_and_a_proven_step_and_goes_one_at_a_time(self):
        for bad, words in (((2, "", "x"), "who"), ((2, "x", " "), "who"), ((3, "x", "x"), "one step"),
                           ((5, "x", "x"), "1, 2, 3 or 4"), ((0, "x", "x"), "1, 2, 3 or 4"),
                           ((2, "x", "x", "no finished run"), "no finished run")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, words):
                self.order(*bad)
            self.assertEqual(self.step(), 1)
        self.order(2, "lead", "300 went well")
        last = gate.speed(self.d)["history"][-1]
        self.assertEqual((last["from"], last["to"], last["who"], last["why"], last["at"]), (1, 2, "lead", "300 went well", NOW))

    def test_the_proof_is_asked_for_the_time_since_the_step_began(self):
        asked = []
        gate.set_speed(self.d, 2, "x", "y", lambda since: asked.append(since) or "", NOW)
        gate.set_speed(self.d, 3, "x", "y", lambda since: asked.append(since) or "", NOW + 50)
        self.assertEqual(asked, [gate.BEGAN, NOW])

    def test_it_never_goes_up_by_itself(self):
        go(self.d)
        self.starts(700)
        self.now += 10 * 86400 - 700 * 60 - 1000
        self.assertEqual(self.step(), 1)

    def test_too_many_requests_goes_one_step_down_and_blocks_the_step(self):
        for step in (2, 3, 4):
            with self.subTest(step=step):
                self.setUp()
                go(self.d)
                self.at(step)
                self.starts(1, answer=error(429, {"Retry-After": "7"}))
                now = gate.speed(self.d)
                self.assertEqual((now["step"], now["blocked"], now["halted"]), (step - 1, [step], None))
                self.assertEqual((now["history"][-1]["from"], now["history"][-1]["to"]), (step, step - 1))
                self.assertIn("waiting for a new go", gate.closed(self.d, self.now, "games"))
                self.assertIn("waiting for a new go", gate.closed(self.d, self.now, "ranks"))
                self.now += .001
                go(self.d, self.now)
                a, b = self.starts(2)
                self.assertGreaterEqual(b - a, 60 / (step - 1) - 1e-6)
                with self.assertRaisesRegex(ValueError, "blocked"):
                    self.order(step)
                self.assertEqual(self.step(), step - 1)

    def test_at_the_first_step_it_stops_everything_until_somebody_decides(self):
        go(self.d)
        self.starts(1, answer=error(429))
        self.now += 7200
        go(self.d, self.now)
        for job in ("games", "ranks"):
            self.assertIn("one request a minute", gate.closed(self.d, self.now, job), "a new go alone is not enough")
        with self.assertRaisesRegex(ValueError, "decide"):
            self.order(2)
        self.order(1, "lead", "we go on")
        self.assertEqual(gate.closed(self.d, self.now, "games"), "")

    def test_the_decision_alone_does_not_open_the_door(self):
        go(self.d)
        self.starts(1, answer=error(429))
        self.now += 7200
        self.order(1)
        self.assertIn("waiting for a new go", gate.closed(self.d, self.now, "games"))

    def test_a_no_is_not_a_speed_problem(self):
        for code in gate.REFUSED:
            with self.subTest(code=code):
                self.setUp()
                go(self.d)
                self.at(3)
                before = gate.speed(self.d)
                self.starts(1, answer=error(code))
                self.assertEqual(gate.speed(self.d), before)
                self.assertIn("waiting for a new go", gate.closed(self.d, self.now, "games"))

    def test_after_a_refusal_the_same_job_does_not_ask_again(self):
        go(self.d)
        self.at(2)
        with self.assertRaises(gate.Closed):
            self.ask(FILE, error(429, {"Retry-After": "1"}))
        self.assertEqual(self.sent, 1)

    def test_two_answers_from_the_same_step_are_one_step_down(self):
        go(self.d)
        self.at(3)
        one, two = (gate.Gate(self.d, j, lambda: self.now, self.sleep) for j in ("games", "ranks"))
        one._take_place()
        two._take_place()
        one._too_fast()
        two._too_fast()
        self.assertEqual((self.step(), gate.speed(self.d)["blocked"]), (2, [3]))

    def test_down_by_command_is_always_allowed(self):
        self.at(3)
        self.order(1, unproven="nothing proven")
        self.assertEqual((self.step(), gate.speed(self.d)["blocked"]), (1, []))

    def test_a_damaged_file_means_the_first_step_and_no_way_up(self):
        go(self.d)
        self.at(3)
        for text in ("", "[]", '{"step": 9}', '{"step": 3}', '{"step": "3", "since": 1, "blocked": [], "halted": null, "history": []}'):
            with self.subTest(text=text):
                gate.speed_file(self.d).write_text(text)
                self.assertEqual(self.step(), 1)
                with self.assertRaisesRegex(ValueError, "blocked"):
                    self.order(2)

    def test_a_file_that_cannot_be_read_shuts_the_door(self):
        go(self.d)
        gate.speed_file(self.d).mkdir(parents=True)
        self.assertIn("speed file can't be read", gate.closed(self.d, self.now, "games"))
        with self.assertRaises(gate.Closed):
            self.ask(FILE)
        self.assertEqual(self.sent, 0)

    def test_a_step_down_that_cannot_be_written_still_shuts_the_door(self):
        go(self.d)
        self.at(2)
        with mock.patch.object(gate, "_write_speed", side_effect=OSError):
            self.starts(1, answer=error(429))
        self.assertIn("waiting for a new go", gate.closed(self.d, self.now, "games"))


if __name__ == "__main__":
    unittest.main()
