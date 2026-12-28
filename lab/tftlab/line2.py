"""Where your units stood, what your shops showed and which encounter it was: a second line for every stored game.

    python -m tftlab.line2 run [--data /data] [--metatft /metatft]     adds what is missing, no network
    python -m tftlab.line2 count                                       how many games have it, numbers only

The line of `fights.py` leaves these three out. They stand in a file of their own, `data/lab/<store>-2.jsonl.gz`, so the old
line, everything that reads it and every fingerprint made from it stay as they are. One line:

    {"id", "v": 2, "player", "encounter", "rounds": [{"r", "at", "shops"}]}

* `at`: the cell of each unit in `me` of the old line, in the same order ("A1" to "D7", A is the front row). None for a unit
  without a cell; None instead of the list when the recording has no board with cells for that round.
* `shops`: every shop of the round in the order they opened, each a list of [unit, bought], [None, false] for an empty slot.
  None when the round was recorded twice, as in `offers.shops`.
* `encounter`: `encounters.which`. "not known" never means that there was none.

Augments are not in it: the recordings leave them empty. `games` gives the open games only, like `lock.games`. A game whose
recording is gone, or reads differently from its stored line today, gets no second line and is counted.
"""
from __future__ import annotations

import argparse
import collections
from pathlib import Path

from tftcoach import metatft
from tftlab import encounters, fights, lock, names, offers

VERSION = 2
STORES = ("mine", "challengers")
SAVE_EVERY = 200


def store2(store):
    return f"{store}-{VERSION}"


def line(raw, row):
    """The second line of one recording, or None when the recording does not hold the boards of the stored line."""
    first, shops, out = encounters.first(raw), offers.shops(raw), []
    for r in row["rounds"]:
        s = first.get(r["r"])
        if s is None:
            return None
        pair = fights._json(s.get("matchup_boards"))
        board = (pair.get("player_board") if isinstance(pair, dict) else None) or []
        at = None
        if fights._units(board):                    # else `me` was read from a list without cells
            if fights._units(board) != r["me"]:
                return None
            at = [u.get("loc") or None for u in board if isinstance(u, dict) and u.get("unit")]
        opened = shops.get(r["r"])
        out.append({"r": r["r"], "at": at, "shops": None if opened is None else [[[u, b] for u, _, b in x] for x in opened]})
    return {"id": row["id"], "v": VERSION, "player": row["player"], "encounter": encounters.which(raw), "rounds": out}


def _own(root, missing, who):
    """The recordings in MetaTFT's local store that belong to these stored games: (row, recording)."""
    for f in Path(root).rglob("*") if missing else ():
        try:
            raw = metatft.decode(f.read_bytes()) if f.is_file() else None
        except Exception:                           # the folder also holds files that are not games
            continue
        c = fights.compact(raw, "mine", who) if isinstance(raw, dict) else None
        if c and c["id"] in missing:
            yield missing[c["id"]], raw


def add(data_dir, store, root=None, log=print):
    """Give every stored game without a second line its line. Lines already there stay as they are,
    unless a fuller copy of the game has replaced the stored one since. -> how many were added"""
    rows = fights.read_all(data_dir, store)
    rounds = {g["id"]: [r["r"] for r in g["rounds"]] for g in rows}
    have = {g["id"]: g for g in fights.read_all(data_dir, store2(store)) if [r["r"] for r in g["rounds"]] == rounds.get(g["id"])}
    missing, new, seen = {g["id"]: g for g in rows if g["id"] not in have}, {}, set()

    def save():
        both = {**have, **new}
        fights.write(data_dir, store2(store), [both[g["id"]] for g in rows if g["id"] in both])
    found = (_own(root, missing, names.Hasher(data_dir)) if store == "mine" else
             ((g, raw) for i, g in missing.items() if (raw := fights._read_raw(data_dir, i)) is not None))
    for row, raw in found:
        seen.add(row["id"])
        if (got := line(raw, row)) is not None:
            new[row["id"]] = got
            if len(new) % SAVE_EVERY == 0:
                save()
    if new:
        save()
    log(f"line2: {store}: {len(new)} added, {len(have) + len(new)} of {len(rows)} games have it; "
        f"{len(missing.keys() - seen)} without a recording, {len(seen - new.keys())} read differently")
    return len(new)


def run(data_dir, root, log=print):
    """The daily step: your new games into the store, then the second lines of both stores."""
    if Path(root).is_dir():
        fights.mine(data_dir, root, log, only_new=True)
    for store in STORES:
        add(data_dir, store, root, log)


def games(data_dir, store):
    """{id: second line} of the open games. The locked ones never come out."""
    open_ = {g["id"] for g in lock.games(data_dir, store)}
    return {g["id"]: g for g in fights.read_all(data_dir, store2(store)) if g["id"] in open_}


def count(data_dir, log=print):
    """Numbers only: how many games and rounds have it, and the encounters of the open games."""
    for store in STORES:
        rows, lines = fights.read_all(data_dir, store), fights.read_all(data_dir, store2(store))
        rounds = [r for g in lines for r in g["rounds"]]
        log(f"{store}: {len(lines)} of {len(rows)} games; {len(rounds)} rounds, {sum(r['at'] is not None for r in rounds)} with cells, "
            f"{sum(bool(r['shops']) for r in rounds)} with shops")
        log(f"  encounters, open games: {dict(collections.Counter(g['encounter'] for g in games(data_dir, store).values()).most_common())}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("run", "count"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--metatft", default="/metatft")
    a = ap.parse_args()
    if a.what == "run":
        run(a.data, a.metatft)
    else:
        count(a.data)


if __name__ == "__main__":
    main()
