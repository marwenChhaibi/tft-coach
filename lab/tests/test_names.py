"""No tracked file may hold a player's name, Riot id or puuid. The names come from the ignored data, never from here.

Needs the repository and the data, read-only (from the repository root):

    docker run --rm --memory 2g --network none -v "$PWD:/repo:ro" -v "$PWD/data:/data:ro" tft-lab \
        python -m unittest tests.test_names -v

Two groups of names:
- the players we record or follow (you, the challengers): any match fails, in any case, no exceptions;
- strangers met in lobbies: thousands of names, some of them plain words ("Table" could be one). A match fails unless
  someone has looked at that name in that file and written it in the ignored data/lab/name-words.json:
  {"<name>": {"<file>": "<what the word means there>"}}.
Full Riot ids (name#tag) and puuids fail for everybody.
"""
import json
import os
import re
import sqlite3
import struct
import unittest
from contextlib import closing
from pathlib import Path

from tftlab import fights, names

REPO, DATA = Path(os.environ.get("TFT_REPO", "/repo")), Path(os.environ.get("TFT_DATA", "/data"))


def tracked(repo):
    """Paths in git's index (tracked and staged files). Read directly: the image has no git."""
    raw = (repo / ".git" / "index").read_bytes()
    sign, version, count = struct.unpack(">4sLL", raw[:12])
    if sign != b"DIRC" or version not in (2, 3):
        raise ValueError(f"git index version {version} is not supported")
    at, out = 12, []
    for _ in range(count):
        flags = struct.unpack(">H", raw[at + 60:at + 62])[0]
        start = at + (64 if flags & 0x4000 else 62)
        end = raw.index(b"\0", start)
        out.append(raw[start:end].decode("utf-8"))
        at += (end - at + 8) // 8 * 8
    return out


def texts(repo):
    out = {}
    for f in tracked(repo):
        p = repo / f
        if p.is_file():
            out[f] = f + "\n" + p.read_bytes().decode("utf-8", "replace")
    return out


def find(wanted, files, fold=False):
    """{(name, file)}: the name standing on its own, not inside a longer word."""
    def norm(s):
        return " ".join((s.casefold() if fold else s).split())
    by = {norm(n): n for n in wanted if n and n.strip()}
    hits = set()
    for f, t in files.items():
        t = norm(t)
        words = set(re.findall(r"\w+", t))
        for k, n in by.items():
            if k in words if re.fullmatch(r"\w+", k) else (
                    k in t and re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", t)):
                hits.add((n, f))
    return hits


def unexplained(hits, reviewed):
    return {(n, f) for n, f in hits if not (reviewed.get(n) or {}).get(f)}


def people(data):
    """(followed names, strangers' names, full Riot ids, puuids)"""
    followed = set(names.known(data).values())
    store = json.loads((data / "challengers" / "games.json").read_text(encoding="utf-8"))
    followed |= {g["player"] for g in store["games"].values()}
    strangers, ids, puuids = set(), set(), set()
    with closing(sqlite3.connect(f"{(data / 'tft.db').as_uri()}?mode=ro", uri=True, timeout=60)) as db:
        for (raw,) in db.execute("SELECT raw FROM matches"):
            for p in json.loads(raw)["info"]["participants"]:
                puuids.add(p["puuid"])
                if p.get("riotIdGameName"):
                    strangers.add(p["riotIdGameName"])
                    ids.add(f"{p['riotIdGameName']}#{p.get('riotIdTagline')}")
    with closing(sqlite3.connect(f"{(data / 'collect' / 'collect.db').as_uri()}?mode=ro", uri=True,
                                 timeout=60)) as db:
        puuids |= {r[0] for r in db.execute("SELECT puuid FROM players UNION SELECT puuid FROM boards")}
    for p in (data / "raw" / "challengers").glob("*.json.gz"):
        g = fights._read_raw(data, p.name.removesuffix(".json.gz"))
        followed.add(g.get("summoner_name"))
        stages = fights._json(g.get("stage_data"))
        for s in stages if isinstance(stages, list) else []:
            strangers |= set((s.get("roster") or {}).get("player_status") or {})
    listed = data / "ranks" / "list.json"             # the ladder lists of the rank comparison
    if listed.exists():
        have = {p.name for p in (data / "raw" / "ranks").glob("*.json.gz")}
        players = json.loads(listed.read_text(encoding="utf-8"))["players"]
        ids |= {p["riot_id"] for p in players}
        if have:
            got = {json.loads(x).get("who") for x in (data / "ranks" / "record.jsonl").read_text(encoding="utf-8").splitlines()}
            strangers |= {p["riot_id"].partition("#")[0] for p in players if p["id"] in got}
    followed.discard(None)
    return followed, strangers - followed, ids, puuids - {None, "", "BOT"}


class Finder(unittest.TestCase):
    """The check itself must be able to fail."""

    def test_finds_a_name_but_not_a_part_of_a_word(self):
        files = {"a.md": "the player Zed Zum won", "b.md": "ZedZum1", "c.md": "by zed zum"}
        self.assertEqual(find({"Zed Zum"}, files), {("Zed Zum", "a.md")})
        self.assertEqual(find({"Zed Zum"}, files, fold=True), {("Zed Zum", "a.md"), ("Zed Zum", "c.md")})
        self.assertEqual(find({"ZedZum"}, files), set())
        self.assertEqual(find({"이름"}, {"a": "x 이름, y"}), {("이름", "a")})

    def test_a_reviewed_word_counts_for_its_file_only(self):
        hits = {("Table", "a.md"), ("Table", "b.md")}
        self.assertEqual(unexplained(hits, {"Table": {"a.md": "the furniture"}}), {("Table", "b.md")})


@unittest.skipUnless((REPO / ".git" / "index").is_file() and (DATA / "tft.db").is_file(),
                     "needs the repository at /repo and the data at /data")
class Repository(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = texts(REPO)
        cls.followed, cls.strangers, cls.ids, cls.puuids = people(DATA)

    def test_there_is_something_to_check(self):
        for what in (self.files, self.followed, self.strangers, self.ids, self.puuids):
            self.assertGreater(len(what), 20)
        self.assertIn("README.md", self.files)
        self.assertFalse([f for f in self.files if f.startswith("data/") or f == ".env"])

    def test_no_followed_player(self):
        self.assertEqual(find(self.followed, self.files, fold=True), set())

    def test_no_riot_id_or_puuid(self):
        self.assertEqual(find(self.ids, self.files, fold=True), set())
        self.assertEqual(find(self.puuids, self.files), set())

    def test_no_stranger(self):
        try:
            reviewed = json.loads((DATA / "lab" / "name-words.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            reviewed = {}
        self.assertEqual(unexplained(find(self.strangers, self.files), reviewed), set())


if __name__ == "__main__":
    unittest.main()
