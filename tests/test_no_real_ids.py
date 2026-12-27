"""The repo is public: a real match ID lets anyone look up the game and everyone who played it.

Reads every text file of the project, so run it with the repo mounted over /app (see README). Inside the plain image
only tftcoach/ and tests/ exist, and only those are read. A failure names the file and line, never the ID.
"""
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".git", "data", "node_modules", "dist", "__pycache__", ".claude"}      # not in git, or not ours
TEXT = {".py", ".md", ".ts", ".tsx", ".js", ".json", ".html", ".txt", ".yml", ".ps1", ".vbs", ".css", ".svg", ".example",
        ".template"}
REAL = re.compile("|".join((
    r"(?<![A-Za-z])[A-Za-z]{2,4}\d?_\d{6,}",                                    # Riot match id
    r"(?<!\d)[78]\d{9}(?![\d.])",                                              # its number alone
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",  # recorder id
    r"(?<![\w-])(?=[\w-]*[a-z])(?=[\w-]*[A-Z])(?=[\w-]*\d)[\w-]{78}(?![\w-])",   # puuid
)))


def files(root):
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            if Path(n).suffix in TEXT or n == "Dockerfile":
                yield Path(folder) / n


def places(root):
    """["docs/x.md:12"], one for each line that holds a real-looking ID."""
    return sorted(f"{p.relative_to(root).as_posix()}:{i}" for p in files(root)
                  for i, line in enumerate(p.read_text("utf-8", errors="replace").splitlines(), 1) if REAL.search(line))


class NoRealIds(unittest.TestCase):
    def test_spots_each_kind(self):
        n = "7" * 10            # built from pieces, so this file passes its own check
        uuid = "-".join(("a" * 8, "b" * 4, "c" * 4, "d" * 4, "e" * 12))
        for text in ("EUW1_" + n, "/games/KR_" + n, f"game(gid={n},", uuid, "aB3" * 26):
            self.assertTrue(REAL.search(text))
        for text in ("MOCK_094", "EUW1_94", "EUW1_100", "1766000000000.0", "-" * 90):
            self.assertIsNone(REAL.search(text))

    def test_none_in_the_project(self):
        found = places(ROOT)
        self.assertFalse(found, f"real-looking match, recorder or player ID at: {', '.join(found)}")

    def test_docs_are_read_when_the_repo_is_there(self):
        if not (ROOT / "docs").is_dir():
            self.skipTest("only the image's files are here: mount the repo over /app to check docs, backend and frontend")
        seen = {p.relative_to(ROOT).parts[0] for p in files(ROOT)}
        self.assertLessEqual({"docs", "tests", "backend", "frontend", "lab"}, seen)


if __name__ == "__main__":
    unittest.main()
