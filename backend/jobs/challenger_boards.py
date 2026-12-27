"""Round-by-round boards of the challenger games -> data/challengers/boards.json.

The list job (tftcoach.challengers) only writes down which games there are, and the lab's daily download fetches each
game file once, into data/raw/challengers/. This job asks nobody for anything (scripts/refresh.vbs runs it without
network, right after the list job): it reads those files and keeps {round: [unit, stars, items]} for the meta page
(the opener at 2-1, the final board, the first finished item). It first has the list job's own summaries filled in
from the same files (challengers.fill). A game whose file is not here yet waits.
Until 28 December 2026 it downloaded every game file a second time.

Usage: python -m jobs.challenger_boards [--data /data]
File: {"_meta": {fetched_at}, "games": {uid: {"rounds": {"2-1": [{name, stars, items}]}}},
       "url": {uid: address of the file}, "skip": [uid]}
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from tftcoach import challengers, metatft


def path(data_dir):
    return Path(data_dir) / "challengers" / "boards.json"


def load(data_dir):
    try:
        return json.loads(path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(data_dir, store):
    p = path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)


def boards_of(g):
    """One downloaded MetaTFT game file -> {round: board} for every round with units, or None."""
    st = g.get("stage_data")
    if isinstance(st, str):
        try:
            st = json.loads(st)
        except ValueError:
            return None
    info = g.get("summoner_info")
    if isinstance(info, str):
        try:
            info = json.loads(info)
        except ValueError:
            info = None
    t = metatft.to_timeline(dict(g, stage_data=st or [], summoner_info=info if isinstance(info, dict) else {}))
    if not t:
        return None
    out = {}
    for r in t.get("rounds") or []:
        board = [{"name": u["name"], "stars": u.get("stars") or 1, "items": u.get("items") or []}
                 for u in r.get("board") or [] if u.get("name")]
        if board:
            out[r["round"]] = board
    return out or None


def refresh(data_dir, now=None, log=print):
    """Boards for the challenger games that have none yet, from the files the lab downloaded. No network."""
    now = time.time() if now is None else now
    if challengers.running(data_dir, now):
        log("challenger boards: the list job is running; skipped")
        return
    challengers.fill(data_dir, now, log)
    listed = challengers.load(data_dir)
    games, waiting = listed.get("games") or {}, listed.get("waiting") or {}
    store = load(data_dir)
    # games that left the list (older than its window) leave here too
    have = {k: v for k, v in (store.get("games") or {}).items() if k in games}
    skip = set(store.get("skip") or []) & set(games)
    rec = challengers.Record(data_dir, "boards", now, log, start=False)
    urls = {**(store.get("url") or {}), **rec.urls}
    urls = {k: v for k, v in urls.items() if k in games or k in waiting}
    new = 0
    for uid in [k for k in games if k not in have and k not in skip]:
        raw = challengers.read_raw(data_dir, uid)
        if raw is None:
            continue
        try:
            b = boards_of(raw)
        except Exception as exc:                  # here, but not in a form we can read
            log(f"  {uid}: game failed ({exc})")
            b = None
        if b is None:
            skip.add(uid)
        else:
            have[uid] = {"rounds": b}
            new += 1
    after = {"games": have, "url": urls, "skip": sorted(skip)}
    if any(after[k] != store.get(k) for k in after):    # runs every few minutes, mostly with nothing new
        _save(data_dir, {"_meta": {"fetched_at": now}, **after})
    left = sum(1 for k in games if k not in have and k not in skip) + len(waiting)
    # the lab waits for this line after each list: the addresses are looked up
    done, seen = rec.last.get("boards"), rec.last.get("games")
    if not done or done["why"] != "complete" or (seen and seen["t"] > done["run"]):
        rec.add("start")
        rec.finish("complete", new=new, left=left)
    log(f"challenger boards: {len(have)} of {len(games)} games have boards ({new} new; {left} listed games wait for the lab's file)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="/data")
    refresh(ap.parse_args(argv).data)


if __name__ == "__main__":
    main()
