"""The newest 20% of games stay unseen until a rule or a model is finished.

    python -m tftlab.lock make   [--data /data]       (once; refuses to replace an existing lock)
    python -m tftlab.lock status [--data /data]

data/lab/lock.json holds, per store, the ids of the locked games and the end time of the oldest one. A game that
ended at or after that time is locked too, so games downloaded later cannot slip into the open part.
Each store has its own 20%, over Set 19 games. `recordings` (collect.db) are the same games as `challengers`, so both
use one lock.

Use the loaders here. `games` and `matches` give open games only; `opened` gives the locked ones, needs a name and a
reason, and writes a line to data/lab/lock-openings.jsonl BEFORE handing anything over. This stops mistakes, not
intent: the files themselves are readable.
"""
from __future__ import annotations

import argparse
import json
import os
import math
import time
from pathlib import Path

from . import fights, patches, stamps

SHARE = 0.2
STORES = ("mine", "challengers", "matches")
SAME = {"recordings": "challengers"}


class Locked(Exception):
    pass


def path(data_dir):
    return Path(data_dir) / "lab" / "lock.json"


def log_path(data_dir):
    return Path(data_dir) / "lab" / "lock-openings.jsonl"


def manifest(data_dir):
    try:
        return json.loads(path(data_dir).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Locked("there is no lock yet: run `python -m tftlab.lock make` first") from None


def choose(games):
    """[(id, end time)] -> {from, ids}: the newest SHARE of them, and any that ended at the same moment."""
    games = sorted(games, key=lambda g: (g[1], g[0]))
    if not games:
        raise ValueError("no games to lock")
    start = games[len(games) - math.ceil(len(games) * SHARE)][1]
    return {"from": start, "of": len(games), "ids": [i for i, t in games if t >= start]}


def make(data_dir, now=time.time):
    stamps.make(data_dir)
    out = {}
    for store in STORES:
        rows = stamps.load(data_dir, store)
        if any(r["ended"] is None for r in rows.values()):
            raise ValueError(f"{store}: a game has no end time")
        out[store] = choose([(i, r["ended"]) for i, r in rows.items() if r["set"] == patches.SET])
    with open(path(data_dir), "x", encoding="utf-8") as f:
        json.dump({"made": now(), "share": SHARE, "set": patches.SET, "stores": out}, f)
    return out


def is_locked(lock, store, id_, ended):
    part = lock["stores"][SAME.get(store, store)]
    return id_ in part["ids"] or ended is None or ended >= part["from"]


def _rows(data_dir, store):
    """Every row of a store with its stamp. Games that arrived after the last stamping are stamped here."""
    if store in ("mine", "challengers"):
        for g in fights.read_all(data_dir, store):
            yield g["id"], g["ended"], dict(g, stamp=patches.stamp(g["set"], g["ended"]))
    elif store in ("matches", "recordings"):
        for s, i, set_, t in stamps.sources(data_dir):
            if s == store:
                yield i, t, {"id": i, "ended": t, "set": set_, "stamp": patches.stamp(set_, t)}
    else:
        raise ValueError(f"unknown store {store!r}")


def _split(data_dir, store, want_locked):
    lock = manifest(data_dir)
    lock["stores"] = {k: dict(v, ids=set(v["ids"])) for k, v in lock["stores"].items()}
    return [g for i, t, g in _rows(data_dir, store) if is_locked(lock, store, i, t) == want_locked]


def games(data_dir, store):
    """The open games of "mine" or "challengers", each with its `stamp`."""
    if store not in ("mine", "challengers"):
        raise ValueError(f"unknown store {store!r}")
    return _split(data_dir, store, False)


def matches(data_dir, store="matches"):
    """The open rows of collect.db ("matches" or "recordings"): id, ended, set, stamp."""
    return _split(data_dir, store, False)


def get(data_dir, store, id_):
    """One open game; Locked when it is a locked one."""
    lock = manifest(data_dir)
    for i, t, g in _rows(data_dir, store):
        if i == id_:
            if is_locked(lock, store, i, t):
                raise Locked(f"{store} {id_} is in the locked 20%")
            return g
    raise KeyError(id_)


def note(data_dir, store, who, why, games, **more):
    """One line in the opening log."""
    line = {"at": time.time(), "store": store, "who": who, "why": why, "games": games, **more}
    text = json.dumps(line, ensure_ascii=False) + "\n"
    path = log_path(data_dir)
    before = path.read_bytes() if path.exists() else b""
    if before and not before.endswith(b"\n"):               # an earlier line was cut short: do not write on behind it
        text = "\n" + text
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
    except OSError:                                          # a full disk: no half line, unless another run wrote too
        after = path.read_bytes() if path.exists() else b""
        if after != before and after.startswith(before) and text.encode().startswith(after[len(before):]):
            os.truncate(path, len(before))
        raise


def opened(data_dir, store, who, why, ids=None):
    """The LOCKED games of a store, or those of them in `ids`. Logged. For the checker, once per finished rule or model."""
    if not (who or "").strip() or not (why or "").strip():
        raise Locked("opening the locked games needs who and why")
    out = [g for g in _split(data_dir, store, True) if ids is None or g["id"] in ids]
    note(data_dir, store, who, why, len(out))
    return out


def openings(data_dir):
    """Every line of the opening log. One cut short (full disk, power failure) stands as an opening without a reason: it
    was written before any game was handed over, and it must not block the other rules."""
    out = []
    try:
        lines = log_path(data_dir).read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return out
    for x in filter(None, lines):
        try:
            out.append(json.loads(x))
        except ValueError:
            out.append({"store": None, "who": None, "why": None, "games": None, "cut short": True})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("make", "status"))
    ap.add_argument("--data", default="/data")
    a = ap.parse_args()
    parts = make(a.data) if a.what == "make" else manifest(a.data)["stores"]
    for k, v in parts.items():
        print(f"{k}: {len(v['ids'])} of {v['of']} locked, from "
              + time.strftime("%d %b %Y %H:%M UTC", time.gmtime(v["from"])))
    print(f"opened {sum(o.get('locked', True) and not o.get('crashed') for o in openings(a.data))} times")
