"""The lab's games come from its own download. The app's two copies (data/challengers/games.json and boards.json) are
filled from that download, so reading them here would count the same games a second time."""
import re
import unittest
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
# allowed: the addresses of the files to download, and "is the list job running"
ALLOWED = (r'"challengers" / "boards\.json"\)\.read_text\(encoding="utf-8"\)\)\.get\("url"\)',
           r'challengers\.load\(data_dir\)\.get\("_meta"\)')
READS = r'"challengers" ?[/,] ?"(?:games|boards)\.json"|challengers/(?:games|boards)\.json"|challengers\.(?:load|path)\(|challenger_boards'


def reads(text):
    for a in ALLOWED:
        text = re.sub(a, "", text)
    return re.findall(READS, text)


class OneDoor(unittest.TestCase):
    def test_no_module_reads_the_apps_copies(self):
        found = {}
        for p in [*LAB.glob("tftlab/*.py"), *LAB.glob("judging/*.py")]:
            if got := reads(p.read_text(encoding="utf-8")):
                found[p.name] = got
        # table.py counts the addresses, and nothing else: checked below
        self.assertEqual(set(found) - {"table.py"}, set(), found)

    def test_the_table_only_counts_addresses(self):
        text = (LAB / "tftlab" / "table.py").read_text(encoding="utf-8")
        uses = re.findall(r'\bboards(?:\[|\.get\()"(\w+)"', text)
        self.assertEqual((len(reads(text)), set(uses)), (1, {"url"}))

    def test_it_sees_a_read(self):
        for bad in ('json.loads((d / "challengers" / "games.json").read_text())', "challengers.load(data)[\"games\"]",
                    'open(f"{d}/challengers/boards.json")', "from jobs import challenger_boards"):
            self.assertTrue(reads(bad), bad)


if __name__ == "__main__":
    unittest.main()
