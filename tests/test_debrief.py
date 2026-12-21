import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from tftcoach import debrief, report


def name(x):
    return x.replace("DA_", "")


def game(mid="EUW1_1", when=100, place=6):
    return {"match_id": mid, "placement": place, "tier": "DIAMOND", "started_at": when,
            "rounds": [{"board": [{"name": "DA_Jinx19", "stars": 2, "items": ["DA_InfinityEdge"]}]}]}


def analysis(tactics=None):
    return {"summary": {"placement": 6, "out_at": "5-3", "final_level": 8, "rolls": 30, "xp_buys": 12,
                        "bought": 40, "fights": 20, "hp_by_stage": {"4": 40}},
            "findings": [{"key": "streak", "title": "Lost 4 fights in a row (4-1 to 4-5)", "hp": 38,
                          "detail": "You went from 70 to 32 HP while holding up to 50 gold."}],
            "economy": {"stages": [{"stage": "2", "fights": 5, "avg_gold": 12.333, "interest": 4,
                                    "max_interest": 25, "rerolls": 0, "xp": 8, "bought": 6}]},
            "apm": {"game": 41.6}, "tactics": tactics}


class FakeClient:
    """Stands in for anthropic.Anthropic: records each request and answers with a canned response."""
    def __init__(self, stop="end_turn", text="- Roll at 4-1.\n- Keep 50 gold."):
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))
        self.stop, self.text = stop, text

    def _create(self, **kw):
        self.calls.append(kw)
        content = [] if self.stop == "refusal" else [NS(type="thinking", thinking=""), NS(type="text", text=self.text)]
        return NS(model=kw["model"], stop_reason=self.stop, content=content,
                  usage=NS(input_tokens=3000, output_tokens=500))


class DebriefTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_facts_keep_only_computed_numbers(self):
        f = debrief.facts(game(), analysis(), name)
        self.assertEqual(f["placement"], 6)
        self.assertEqual(f["mistakes"][0]["hp_lost"], 38)
        self.assertEqual(f["gold_by_stage"][0]["avg_gold_at_fight"], 12.3)
        self.assertEqual(f["actions_per_minute"], 42)
        self.assertEqual(f["final_board"]["units"][0], {"unit": "Jinx19", "stars": 2, "items": ["InfinityEdge"]})
        g = {"label": "Diamond+", "board_place": 4.4012, "units": [
            {"id": "DA_Jinx19", "stars": 2, "place": 4.54, "top_items": ["DA_GuinsoosRageblade"],
             "items": [{"id": "DA_InfinityEdge", "place": 4.3, "top": True}]}]}
        b = debrief.facts(game(), analysis(g), name)["final_board"]
        self.assertEqual(b["board_avg_place"], 4.4)
        self.assertEqual(b["units"][0]["items"][0], {"item": "InfinityEdge", "avg_place_on_unit": 4.3,
                                                     "among_5_most_built": True})

    def test_write_facts_leaves_unchanged_file_alone(self):
        p = debrief.write_facts(self.d, game(), analysis(), name)
        before = p.stat().st_mtime_ns
        os.utime(p, ns=(before - 10**9, before - 10**9))
        debrief.write_facts(self.d, game(), analysis(), name)
        self.assertEqual(p.stat().st_mtime_ns, before - 10**9)
        self.assertEqual(json.loads(p.read_text())["match_id"], "EUW1_1")

    def test_run_asks_once_per_game_and_only_recent_ones(self):
        for i in range(3):
            debrief.write_facts(self.d, game(f"EUW1_{i}", when=i), analysis(), name)
        c = FakeClient()
        self.assertEqual(debrief.run(self.d, last=2, client=c), ["EUW1_1", "EUW1_2"])
        kw = c.calls[0]
        self.assertEqual(kw["model"], "claude-opus-5-5")
        self.assertEqual(kw["fallbacks"], "default")
        self.assertIn("server-side-fallback-2026-07-01", kw["betas"])
        self.assertNotIn("temperature", kw)
        self.assertEqual(json.loads(kw["messages"][0]["content"])["placement"], 6)
        rec = debrief.load(self.d, "EUW1_2")
        self.assertEqual(rec["text"], "- Roll at 4-1.\n- Keep 50 gold.")
        self.assertAlmostEqual(rec["cost_usd"], 3000 * 4 / 1e6 + 500 * 20 / 1e6)
        self.assertEqual(debrief.run(self.d, last=2, client=c), [])     # cached: never paid twice
        self.assertEqual(len(c.calls), 2)

    def test_refusal_is_kept_without_text(self):
        debrief.write_facts(self.d, game(), analysis(), name)
        debrief.run(self.d, client=FakeClient(stop="refusal"))
        rec = debrief.load(self.d, "EUW1_1")
        self.assertEqual((rec["stop_reason"], rec["text"]), ("refusal", ""))
        self.assertEqual(report._debrief_block(rec), "")

    def test_failure_is_retried_next_run(self):
        debrief.write_facts(self.d, game(), analysis(), name)
        bad = FakeClient()
        bad.beta.messages.create = mock.Mock(side_effect=RuntimeError("503"))
        self.assertEqual(debrief.run(self.d, client=bad), [])
        self.assertIsNone(debrief.load(self.d, "EUW1_1"))
        self.assertEqual(debrief.run(self.d, client=FakeClient()), ["EUW1_1"])

    def test_no_key_skips(self):
        debrief.write_facts(self.d, game(), analysis(), name)
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(debrief, "KEY_FILE", str(self.d / "missing")):
            self.assertEqual(debrief.run(self.d), [])
        self.assertIsNone(debrief.load(self.d, "EUW1_1"))

    def test_key_from_file_with_label(self):
        k = self.d / "key.txt"
        k.write_text("claude api key: sk-ant-api03-abc_DEF-123\n")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), mock.patch.object(debrief, "KEY_FILE", str(k)):
            self.assertEqual(debrief._key(), "sk-ant-api03-abc_DEF-123")

    def test_page_block(self):
        html = report._debrief_block({"model": "claude-opus-5-5", "text": "- Roll at <4-1>.\n\n* Keep gold."})
        self.assertIn("<h2>Coach's notes</h2>", html)
        self.assertIn("<li>Roll at &lt;4-1&gt;.</li><li>Keep gold.</li>", html)
        self.assertIn("trust the number", html)
        self.assertEqual(report._debrief_block(None), "")


if __name__ == "__main__":
    unittest.main()
