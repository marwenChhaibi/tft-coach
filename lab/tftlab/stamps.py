"""Patch and period of every stored game -> data/lab/stamps.db, table `stamps`.

    python -m tftlab.stamps [--data /data]

Kept apart from collect.db because the refresh job rewrites that file. Made again from scratch on every run.
"""
from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from . import fights, patches


def path(data_dir):
    return Path(data_dir) / "lab" / "stamps.db"


def collect_db(data_dir):
    p = Path(data_dir) / "collect" / "collect.db"
    return closing(sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=60))


def sources(data_dir):
    """(store, id, set, end time in seconds) of every game in every store."""
    with collect_db(data_dir) as db:
        for i, s, t in db.execute("SELECT match_id, set_number, game_datetime FROM matches"):
            yield "matches", i, s, t / 1000 if t else None
        for i, s, t in db.execute("SELECT recording_id, set_number, ended_at FROM recordings"):
            yield "recordings", i, s, t
    for src in ("challengers", "mine"):
        for g in fights.read_all(data_dir, src):
            yield src, g["id"], g["set"], g["ended"]


def make(data_dir):
    rows = []
    for store, i, s, t in sources(data_dir):
        m = patches.stamp(s, t)
        rows.append((store, i, patches.set_number(s), t, m["patch"], m["period"], int(m["uncertain"]), m["why"]))
    path(data_dir).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path(data_dir), timeout=60)) as db, db:
        db.execute("DROP TABLE IF EXISTS stamps")
        db.execute("CREATE TABLE stamps(store TEXT, id TEXT, set_number INTEGER, ended REAL, patch TEXT, period TEXT,"
                   " uncertain INTEGER NOT NULL, why TEXT NOT NULL, PRIMARY KEY(store, id),"
                   " CHECK (uncertain = 1 OR (patch IS NOT NULL AND period IS NOT NULL)))")
        db.executemany("INSERT INTO stamps VALUES(?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def load(data_dir, store):
    """{id: {set, ended, patch, period, uncertain, why}}"""
    with closing(sqlite3.connect(f"{path(data_dir).resolve().as_uri()}?mode=ro", uri=True)) as db:
        return {r[0]: dict(zip(("set", "ended", "patch", "period", "uncertain", "why"), r[1:])) for r in db.execute(
            "SELECT id, set_number, ended, patch, period, uncertain, why FROM stamps WHERE store = ?", (store,))}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/data")
    print(f"stamps: {make(ap.parse_args().data)} games")
