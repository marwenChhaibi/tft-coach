"""SQLite store: raw matches, one board row per player, and the elite ladder."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from .boards import board_from_participant
from .riot import RANKED_TFT_QUEUE

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches(
    match_id TEXT PRIMARY KEY, game_datetime INTEGER, patch TEXT,
    set_number INTEGER, queue_id INTEGER, raw TEXT);
CREATE TABLE IF NOT EXISTS boards(
    match_id TEXT, puuid TEXT, patch TEXT, set_number INTEGER, queue_id INTEGER,
    game_datetime INTEGER, placement INTEGER, level INTEGER, gold_left INTEGER,
    last_round INTEGER, damage INTEGER, carry TEXT, carry_tier INTEGER,
    carry_items TEXT, top_trait TEXT, augments TEXT, units TEXT, traits TEXT,
    PRIMARY KEY(match_id, puuid));
CREATE INDEX IF NOT EXISTS boards_patch ON boards(patch, queue_id);
CREATE INDEX IF NOT EXISTS boards_puuid ON boards(puuid, game_datetime);
CREATE TABLE IF NOT EXISTS elite(puuid TEXT PRIMARY KEY, tier TEXT, lp INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
"""
# The ladder sync and the coach write to tft.db side by side: the second one waits this long for the file. sqlite's own
# 5 seconds stopped a sync half-way ("database is locked").
WAIT_S = 60
_JSON_COLS = ("carry_items", "augments", "units", "traits")
_BOARD_COLS = ("match_id", "puuid", "patch", "set_number", "queue_id", "game_datetime",
               "placement", "level", "gold_left", "last_round", "damage", "carry",
               "carry_tier", "carry_items", "top_trait", "augments", "units", "traits")


class DB:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), timeout=WAIT_S)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    # --- matches ---------------------------------------------------------
    def has_match(self, match_id):
        return self.conn.execute("SELECT 1 FROM matches WHERE match_id=?", (match_id,)).fetchone() is not None

    def set_of(self, match_id):
        """The set number of a stored match (None when it is not stored)."""
        r = self.conn.execute("SELECT set_number FROM matches WHERE match_id=?", (match_id,)).fetchone()
        return r[0] if r else None

    def store_match(self, match):
        boards = [board_from_participant(match, p) for p in match["info"].get("participants", [])]
        if not boards:
            return
        b0 = boards[0]
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO matches VALUES(?,?,?,?,?,?)",
                (b0["match_id"], b0["game_datetime"], b0["patch"], b0["set_number"],
                 b0["queue_id"], json.dumps(match)))
            for b in boards:
                row = [json.dumps(b[c]) if c in _JSON_COLS else b[c] for c in _BOARD_COLS]
                self.conn.execute(
                    f"INSERT OR REPLACE INTO boards({','.join(_BOARD_COLS)}) "
                    f"VALUES({','.join('?' * len(_BOARD_COLS))})", row)

    def _board(self, row):
        d = dict(row)
        for c in _JSON_COLS:
            d[c] = json.loads(d[c]) if d[c] else []
        return d

    def board(self, match_id, puuid):
        r = self.conn.execute("SELECT * FROM boards WHERE match_id=? AND puuid=?",
                              (match_id, puuid)).fetchone()
        return self._board(r) if r else None

    def benchmark(self, patch, exclude_puuid=None, queue_id=RANKED_TFT_QUEUE,
                  set_number=None, before_ms=None, window_days=14):
        """Ranked boards on this patch played by players currently on the elite ladder.

        When Riot gives no patch ("unknown"), the boards of the same set from the `window_days`
        before `before_ms` (plus one day after, for games played the same evening) stand in."""
        sql = ("SELECT b.* FROM boards b JOIN elite e ON e.puuid=b.puuid "
               "WHERE b.queue_id=? AND b.puuid IS NOT ? ")
        args = [queue_id, exclude_puuid]
        if patch == "unknown" and set_number is not None and before_ms:
            day = 86_400_000
            sql += "AND b.set_number=? AND b.game_datetime BETWEEN ? AND ?"
            args += [set_number, before_ms - window_days * day, before_ms + day]
        else:
            sql += "AND b.patch=?"
            args.append(patch)
        return [self._board(r) for r in self.conn.execute(sql, args).fetchall()]

    # --- elite ladder ----------------------------------------------------
    def set_elite(self, tier, entries):
        now = int(time.time())
        with self.conn:
            self.conn.execute("DELETE FROM elite WHERE tier=?", (tier,))
            self.conn.executemany("INSERT OR REPLACE INTO elite VALUES(?,?,?,?)",
                                  [(p, tier, lp, now) for p, lp in entries])

    def elite_puuids(self):
        return [r[0] for r in self.conn.execute("SELECT puuid FROM elite ORDER BY lp DESC")]

    # --- meta ------------------------------------------------------------
    def get_meta(self, key, default=None):
        r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set_meta(self, key, value):
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, str(value)))

    def status(self):
        rows = self.conn.execute(
            "SELECT b.patch, COUNT(DISTINCT b.match_id), "
            "SUM(CASE WHEN e.puuid IS NOT NULL THEN 1 ELSE 0 END) "
            "FROM boards b LEFT JOIN elite e ON e.puuid=b.puuid "
            "WHERE b.queue_id=? GROUP BY b.patch ORDER BY b.patch DESC",
            (RANKED_TFT_QUEUE,)).fetchall()
        elite = self.conn.execute("SELECT tier, COUNT(*) FROM elite GROUP BY tier").fetchall()
        return {"patches": [tuple(r) for r in rows], "elite": dict(tuple(r) for r in elite),
                "last_sync": self.get_meta("last_sync")}
