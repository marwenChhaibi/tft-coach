"""Layer 5: practice quiz."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from tftcoach import quiz

from tests.test_academy import name, ref_for, rnd, shop_round, timeline


def streak_game(mid="EUW1_1", start=1756900000):
    rs = [rnd(f"2-{i}", hp_start=100 - 6 * (i - 1), hp_end=100 - 6 * i, outcome="defeat", gold=30 + i)
          for i in range(1, 6)]
    t = timeline(rs)
    t.update(match_id=mid, started_at=start)
    return t, ref_for([r["round"] for r in rs], level=5.5, hp=98)


PLAN = {
    "comps": [
        {"label": "Jinx carry", "place": 2.5, "boards": 200, "items": [("Infinity Edge", 0.9), ("Last Whisper", 0.5)]},
        {"label": "Zed carry", "place": 3.0, "boards": 150, "items": [("Bloodthirster", 0.8)]},
        {"label": "Vi carry", "place": 3.5, "boards": 120, "items": [("Sterak's Gage", 0.7)]},
        {"label": "Ahri carry", "place": 4.0, "boards": 90, "items": [("Blue Buff", 0.6)]},
    ],
    "pace": {"3-2": 5.6, "4-1": 6.8},
    "levels": [["3-2", 5.7, 5.6, 80], ["4-1", 6.4, 6.8, 80]],
}


class MomentTest(unittest.TestCase):
    def test_streak_moment_shows_state_at_third_loss(self):
        t, ref = streak_game()
        qs = quiz.moments([t], ref, name, {"streak": 0.94})
        self.assertEqual(len(qs), 1)
        q = qs[0]
        self.assertEqual((q["key"], q["round"]), ("streak", "2-3"))
        self.assertIn("lost 3 fights in a row", q["prompt"])
        self.assertIn("level 5 with 33 gold and 88 HP", q["prompt"])
        self.assertIn("top 4 average level 5.5 and 98 HP", q["prompt"])
        self.assertEqual(q["choices"][q["answer"]], "Spend now: roll or level to win the next fights")
        self.assertIn("about 0.94 places a game", q["why"])

    def test_no_streak_question_while_health_keeps_up(self):
        t, ref = streak_game()
        even = {k: dict(v, hp=80) for k, v in ref.items()}           # you are never 10+ HP behind
        self.assertEqual(quiz.moments([t], even, name), [])
        later = {k: dict(v, hp=88) for k, v in ref.items()}          # 10 behind only from 2-5
        q = quiz.moments([t], later, name)[0]
        self.assertEqual(q["round"], "2-5")
        self.assertIn("lost 5 fights in a row", q["prompt"])

    def test_tiny_habit_cost_is_not_quoted(self):
        t, ref = streak_game()
        self.assertNotIn("places a game", quiz.moments([t], ref, name, {"streak": 0.01})[0]["why"])

    def test_one_question_per_game_and_cap_per_habit(self):
        games = [streak_game(f"EUW1_{i}", 1756900000 + i)[0] for i in range(4)]
        _, ref = streak_game()
        qs = quiz.moments(games, ref, name)
        self.assertEqual(len(qs), quiz.PER_KEY)
        self.assertEqual([q["match_id"] for q in qs], ["EUW1_3", "EUW1_2"])    # newest first

    def test_skipped_copy_moment(self):
        t = timeline([shop_round("3-2", [("Ahri", 1)], [["Ahri", "X"]], hp_end=90, outcome="defeat")])
        q = quiz.moments([t], {}, name)[0]
        self.assertEqual(q["key"], "passed")
        self.assertIn("Ahri is on your board at 1 star", q["prompt"])
        self.assertEqual(q["choices"][q["answer"]], "Buy the copy")

    def test_quiet_game_gives_no_question(self):
        self.assertEqual(quiz.moments([timeline([rnd("2-1")])], {}, name), [])


class KnowledgeTest(unittest.TestCase):
    def test_items_best_carry_and_pace(self):
        qs = quiz.knowledge(PLAN)
        items = [q for q in qs if q["title"] == "Items on a winning carry"]
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]["choices"][1], "Infinity Edge")
        self.assertNotIn("Last Whisper", items[0]["choices"])          # never a right item as a wrong choice
        best = next(q for q in qs if q["title"] == "What wins right now")
        self.assertEqual(best["choices"][best["answer"]], "Jinx carry")
        pace = next(q for q in qs if q["title"] == "Level pace")
        self.assertEqual(pace["choices"][pace["answer"]], "Level 7")
        self.assertIn("You average 6.4", pace["why"])

    def test_empty_plan(self):
        self.assertEqual(quiz.knowledge({}), [])


class PageTest(unittest.TestCase):
    def test_page_shuffles_but_keeps_the_answer(self):
        t, ref = streak_game()
        with tempfile.TemporaryDirectory() as d:
            quiz.save_moments(d, quiz.moments([t], ref, name))
            path, qs = quiz.write(d, PLAN)
            page = path.read_text(encoding="utf-8")
        self.assertEqual(path.name, "quiz.html")
        self.assertIn("Practice quiz", page)
        cards = re.findall(r"<div class='f q' data-a='(\d)'>.*?</div>", page)
        self.assertEqual(len(cards), len(qs))
        for card, q in zip(re.finditer(r"<div class='f q' data-a='(\d)'>(.*?)</div>", page), qs):
            buttons = re.findall(r"<button data-i='\d'>(.*?)</button>", card.group(2))
            right = buttons[int(card.group(1))].replace("&#x27;", "'")
            self.assertEqual(right, q["choices"][q["answer"]])
        self.assertIn("href='plan.html'", page)

    def test_no_data(self):
        with tempfile.TemporaryDirectory() as d:
            path, qs = quiz.write(d, {})
            self.assertEqual(qs, [])
            self.assertIn("Not enough recorded games", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
