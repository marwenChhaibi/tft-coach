"""/api/pregame: the page is built from the text file, each line with its label and source. Made-up page."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import periods, pregame, state
from app.main import create_app

PAGE = """# A page

Set 19, patch 19.2b. Read it before.

## 1. Short form

| Line | Label | Source |
|---|---|---|
| Build **early** | Opinion | Report A |
| One \\| two | Arithmetic | `shop.py` |

## 2. Odds

One line
goes on. **Label: arithmetic. Source: `shop.py`.**

| Level | 1-cost |
|:---|---:|
| 4 | 55% |

| Bare | Table |
|---|---|
| a |

## 3. Augments that pay

**Not checked in games.** Sorted by kind.

## 4. Encounters

| Kind | Label | Source |
|---|---|---|
| x | Opinion | y |
"""
DEC28 = periods._utc(2026, 12, 28)


class TestPregame(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def write(self, text=PAGE):
        (self.data / pregame.FILE).write_text(text, encoding="utf-8")

    def client(self, base="http://127.0.0.1:8780"):
        h = state.Holder(None)
        h.state, h.interval = state.State([], self.data, store={}), 0
        c = TestClient(create_app(h, watch=False), base_url=base)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        return c

    def test_every_line_keeps_its_label_and_source(self):
        p = pregame.parse(PAGE)
        self.assertEqual((p["title"], p["patch"]), ("A page", "19.2b"))
        self.assertEqual([s["title"] for s in p["sections"]],
                         ["1. Short form", "2. Odds", "3. Augments that pay", "4. Encounters"])
        self.assertEqual(p["sections"][0]["blocks"], [{"columns": ["Line", "Label", "Source"], "labelled": True, "rows": [
            ["Build **early**", "Opinion", "Report A"], ["One | two", "Arithmetic", "`shop.py`"]]}])

    def test_a_table_without_a_label_is_marked(self):
        text, odds, bare = pregame.parse(PAGE)["sections"][1]["blocks"]
        self.assertTrue(text["text"].startswith("One line goes on."))
        self.assertEqual((odds["labelled"], odds["rows"]), (True, [["4", "55%"]]))
        self.assertEqual((bare["labelled"], bare["rows"]), (False, [["a", ""]]))

    def test_says_how_the_three_things_are_handled_or_that_it_does_not(self):
        says = {h["topic"]: h["says"] for h in pregame.parse(PAGE)["handled"]}
        self.assertEqual(says, {"Augments": "**Not checked in games.** Sorted by kind.",
                                "Positioning": pregame.SILENT, "Encounters": pregame.SILENT})

    def test_an_older_patch_is_marked(self):
        self.write()
        self.assertFalse(pregame.view(self.data, DEC28)["old_patch"])
        self.assertTrue(pregame.view(self.data, periods._utc(*periods.NEXT) + 86400)["old_patch"])
        self.write(PAGE.replace("19.2b", "19.1"))
        self.assertTrue(pregame.view(self.data, DEC28)["old_patch"])

    def test_no_file_name_reaches_the_screen(self):
        self.write(PAGE + "\nSee `Some report.md` too.\n")
        shown = str(pregame.view(self.data, DEC28))
        self.assertNotRegex(shown, r"\.(md|py)\b")
        self.assertIn("See Some report too.", shown)
        self.assertIn("our calculator", shown)

    def test_the_column_for_the_team_stays_out(self):
        self.write("# P\n\npatch 19.2b\n\n**Sources.** *Our source* is ours.\n\n## 1. Short form\n\n"
                   "| Line | Label | Source | Our source |\n|---|---|---|---|\n| a | Opinion | Our plan | Notes 1A |\n")
        p = pregame.view(self.data, DEC28)
        self.assertEqual(p["intro"], [{"text": "patch 19.2b"}])
        self.assertEqual(p["sections"][0]["blocks"][0]["columns"], ["Line", "Label", "Source"])
        self.assertEqual(p["sections"][0]["blocks"][0]["rows"], [["a", "Opinion", "Our plan"]])

    def test_the_address(self):
        self.assertEqual(self.client().get("/api/pregame").status_code, 404)
        self.write()
        self.assertEqual(len(self.client().get("/api/pregame").json()["sections"]), 4)
        self.assertEqual(self.client("https://some.example").get("/api/pregame").status_code, 404)     # not on the public link


if __name__ == "__main__":
    unittest.main()
