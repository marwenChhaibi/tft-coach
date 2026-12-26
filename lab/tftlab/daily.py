"""One `fights fetch` a day, 26 December to 5 January, then only games known by then or on a fixed list. Ends on 10 January.

    ... tftlab.daily go --who NAME --terms "what the terms page said, with its date"
    ... tftlab.daily run [--alive FILE]        (network; started by scripts/daily.vbs)
    ... tftlab.daily status

Nothing is downloaded without a `go`: a person read MetaTFT's terms and wrote down what they say. A new `go` is needed
from 1 January on, and after every stop by MetaTFT (401, 403, 451, or a second "too many requests" in one day).
From 6 January on it may still ask for games of the last count's list (samespot.last_list) that ended before its
deadline, 5 January 13:00 UTC. That list is made once and never grows.
`--alive` is the file daily.vbs keeps writing to. It deletes the file when a game starts; the download then stops.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.error
from pathlib import Path

from tftcoach import challengers

from . import fights, lock, samespot
from .patches import utc

START = utc(2026, 12, 26)      # the Stage 0 download already ran on the 25th
LIST_END = utc(2027, 1, 6)     # later than this only games known by then, or on the fixed list, are asked for
END = utc(2027, 1, 10)         # nothing after this moment
REREAD = utc(2026, 12, 31)     # from 1 January on, the terms must have been read after this
NEW_YEAR = utc(2027, 1, 1)
EVENING = 18                   # hour, UTC: from here on, do not wait for today's list of games any more
LISTED = ("complete", "200-game cap")   # a list cut at its limit is a list too: what it left out comes with the next one
SILENT = 20                    # seconds without a sign from daily.vbs before the download stops
DAY = 86400


def _file(data_dir, name):
    return Path(data_dir) / "lab" / f"daily-{name}.json"


def _read(data_dir, name):
    try:
        out = json.loads(_file(data_dir, name).read_text(encoding="utf-8"))
        return out if isinstance(out, dict) and isinstance(out.get("at"), (int, float)) else None
    except (OSError, ValueError):
        return None


def closed(data_dir, now):
    """Why no download may start now, or ""."""
    if now < START:
        return "starts on 26 December"
    if now >= END:
        return "ended on 10 January"
    go = _read(data_dir, "go")
    if go is None or go["at"] > now:
        return "nobody has written down what the terms say"
    if now >= NEW_YEAR and go["at"] < REREAD:
        return "the terms must be read again"
    if _file(data_dir, "stopped").exists():
        stop = _read(data_dir, "stopped")
        if stop is None or stop["at"] >= go["at"]:
            return "MetaTFT stopped the last download; waiting for a new go"
    events = challengers.read_record(data_dir)
    if any(e["job"] == "fights" and e["what"] == "start" and e["run"] // DAY == now // DAY for e in events):
        return "already ran today"
    if now - ((challengers.load(data_dir).get("_meta") or {}).get("running", 0)) < challengers.RUNNING_H * 3600:
        return "the challenger download is running"
    if now % DAY < EVENING * 3600 and not _list_ready(events, now):
        return "waiting for today's list of games"
    return ""


def _list_ready(events, now):
    """Are today's games listed, and their addresses looked up after that?"""
    ends = {j: [e["t"] for e in events if e["job"] == j and e["what"] == "finish" and e["why"] in ok]
            for j, ok in (("games", LISTED), ("boards", ("complete",)))}
    today = [t for t in ends["games"] if t // DAY == now // DAY]
    return bool(today) and any(t >= today[-1] for t in ends["boards"])


class Alive:
    """The sign that daily.vbs is there and no game is running."""

    def __init__(self, path, clock=time.monotonic):
        self.path, self.clock, self.last, self.seen = Path(path), clock, None, clock()

    def __call__(self):
        try:
            mark = self.path.read_bytes()
        except FileNotFoundError:
            return "stopped for a game"
        except OSError:                          # busy for a moment: no news
            mark = self.last
        if mark != self.last:
            self.last, self.seen = mark, self.clock()
        return "stopped for a game" if self.clock() - self.seen > SILENT else ""


def _late(data_dir, events, log):
    """The games on the last count's fixed list that surely ended before its deadline."""
    try:
        listed = set((samespot.last_list(data_dir) or {"games": []})["games"])
    except (lock.Locked, OSError) as exc:
        log(f"daily: no games from the fixed list, {exc}")
        return set()
    ends = {}
    for e in events:
        if e["what"] in ("game", "got"):
            ends.setdefault(e["id"], []).append(e.get("ended") or e.get("created"))
    return {i for i in listed if (t := [x for x in ends.get(i, []) if x]) and max(t) < samespot.deadline()}


def run(data_dir, stop=lambda: "", now=time.time, get=challengers._get, sleep=time.sleep, log=print):
    """Today's download, if it may run. Returns the number of new games, or None if it did not start."""
    why = closed(data_dir, now()) or stop()
    if why:
        log(f"daily: not now, {why}")
        return None
    waits = []

    def halted(what):
        _file(data_dir, "stopped").write_text(json.dumps({"at": now(), "what": what}), encoding="utf-8")
        log(f"daily: STOPPED by MetaTFT ({what}). It stays stopped until someone gives a new go")

    def once(url):
        def wait(seconds):                       # one wait a day; the second "too many requests" ends the run
            if waits:
                raise challengers.RateLimited(url, seconds)
            waits.append(seconds)
            sleep(seconds)
            if stop():                           # a game started meanwhile: no second request
                raise fights.Halted
        try:
            return get(url, sleep=wait)
        except challengers.RateLimited:
            halted("too many requests")
            raise
        except urllib.error.HTTPError as exc:
            if exc.code in fights.REFUSED:
                halted(f"answer {exc.code}")
            raise

    only = None
    if now() >= LIST_END:
        events = challengers.read_record(data_dir)
        only = {e["id"] for e in events if e.get("url") and e["t"] < LIST_END} | _late(data_dir, events, log)
    sleep(fights.PAUSE)                          # another MetaTFT job may have ended a moment ago
    new = fights.fetch(data_dir, get=once, sleep=sleep, log=log, now=now, only=only,
                       stop=lambda: stop() or ("ended on 10 January" if now() >= END else ""))
    last = [e for e in challengers.read_record(data_dir) if e["job"] == "fights" and e["what"] == "finish"][-1]
    log(f"daily: {new} new games, {last['failed']} failed, ended: {last['why']}")
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("go", "run", "status"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--alive")
    ap.add_argument("--who", default="")
    ap.add_argument("--terms", default="")
    a = ap.parse_args()
    if a.what == "go":
        if not a.who.strip() or not a.terms.strip():
            ap.error("go needs --who and --terms")
        _file(a.data, "go").write_text(json.dumps({"at": time.time(), "who": a.who, "terms": a.terms}), encoding="utf-8")
    elif a.what == "run":
        run(a.data, Alive(a.alive) if a.alive else lambda: "")
        return
    print("daily:", closed(a.data, time.time()) or "may run now")
    for e in challengers.read_record(a.data):
        if e["job"] == "fights" and e["what"] == "finish":
            print(time.strftime("%d %b %H:%M UTC", time.gmtime(e["t"])), f"{e['new']} new, {e['failed']} failed, {e['why']}")


if __name__ == "__main__":
    main()
