"""One `fights fetch` after each list of games, 26 December to 5 January, then only games known by then or on a fixed list. Ends on 10 January.

    ... tftlab.daily go --for challenger --who NAME --terms "what the terms page said, with its date"
    ... tftlab.daily run [--alive FILE]        (network; started by scripts/daily.vbs)
    ... tftlab.daily status

Nothing is downloaded without a `go`: a person read MetaTFT's terms and wrote down what they say. A new `go` is needed
from 1 January on, and after every stop by MetaTFT (401, 403, 451, or "too many requests").
There are two goes (tftcoach/gate.py): `--for challenger` for this download, the list and the statistics, and `--for ranks`
for the rank download only (ranks.py). Neither opens the other's door. A stop closes both.
At one request a minute a run can take six hours and more. If a game, a stop or a full day cut it short, it goes on later the same day.
From 6 January on it may still ask for games of the last count's list (samespot.last_list) that ended before its
deadline, 5 January 13:00 UTC. That list is made once and never grows.
`--alive` is the file daily.vbs keeps writing to. It deletes the file when a game starts; the download then stops.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
from pathlib import Path

from tftcoach import challengers, day, gate

from . import fights, lock, ranks, samespot
from .patches import utc

START = utc(2026, 12, 26)      # the Stage 0 download already ran on the 25th
LIST_END = utc(2027, 1, 6)     # later than this only games known by then, or on the fixed list, are asked for
END = gate.END                 # 10 January: nothing after this moment
EVENING = 18                   # hour, UTC: from here on, do not wait for today's list of games any more
LISTED = ("complete", "200-game cap")   # a list cut at its limit is a list too: what it left out comes with the next one
WANT = 50                      # requests that must have room before a download starts
DONE = day.DONE                # ends of a run after which it waits for the next list
SILENT = 20                    # seconds without a sign from daily.vbs before the download stops
DAY = 86400


def closed(data_dir, now):
    """Why no download may start now, or ""."""
    if now < START:
        return "starts on 26 December"
    if why := gate.closed(data_dir, now, "fights"):
        return why
    events = challengers.read_record(data_dir)
    last = max((e["t"] for e in events if e["job"] == "fights" and e["what"] == "start"), default=0)
    again = last // DAY == now // DAY
    if again and not _cut_short(events) and not _list_ready(events, now, last):
        return "no new list of games since the last download"
    if now - ((challengers.load(data_dir).get("_meta") or {}).get("running", 0)) < challengers.RUNNING_H * 3600:
        return "the challenger download is running"
    if day.last_count(now) and not day.listed(events, now):
        return "today's list, after 13:00 UTC, comes first"
    if not again and now % DAY < EVENING * 3600 and not _list_ready(events, now):
        return "waiting for today's list of games"
    return gate.no_room(data_dir, now, WANT)


def _cut_short(events):
    """Did the last run end before it was through? One without an end crashed: it was the run of its list."""
    last = [e for e in events if e["job"] == "fights" and e["what"] in ("start", "finish")][-1:]
    return bool(last) and last[0]["what"] == "finish" and last[0]["why"] not in DONE


def _list_ready(events, now, after=0):
    """Are today's games listed, by a list that started today and ended later than `after`, and their addresses looked
    up after that?"""
    ends = {j: [e for e in events if e["job"] == j and e["what"] == "finish" and e["why"] in ok]
            for j, ok in (("games", LISTED), ("boards", ("complete",)))}
    today = [e["t"] for e in ends["games"] if e["run"] // DAY == now // DAY and e["t"] > after]
    return bool(today) and any(e["t"] >= today[-1] for e in ends["boards"])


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


def run(data_dir, stop=lambda: "", now=time.time, get=None, sleep=time.sleep, log=print):
    """A download, if one may run. Returns the number of new games, or None if it did not start."""
    why = closed(data_dir, now()) or stop()
    if why:
        log(f"daily: not now, {why}")
        return None
    get = get or challengers.through(data_dir, "fights", now, stop)
    waits = [0] if gate.limited_today(data_dir, "fights", now()) else []

    def halted(what):
        gate.stop(data_dir, what, now())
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
                       stop=lambda: stop() or gate.closed(data_dir, now(), "fights"))
    last = [e for e in challengers.read_record(data_dir) if e["job"] == "fights" and e["what"] == "finish"][-1]
    log(f"daily: {new} new games, {last['failed']} failed, ended: {last['why']}")
    return new


PROOF = 300                     # answered requests that one finished run at the present speed needs before the next step


def unproven(data_dir, since, now):
    """What the present speed, which began at `since`, still lacks for the next step, or ""."""
    answers = []
    for d in range(int(since // DAY), int(now // DAY) + 1):
        try:
            lines = gate.log_file(data_dir, d * DAY).read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            continue
        for x in lines:
            if (m := re.match(r'\{"t": ([\d.]+), "job": "(\w+)".*"code": (\d+)', x)) and since <= float(m[1]) <= now:
                answers.append((float(m[1]), m[2], int(m[3])))
    if any(code == 429 or code in gate.REFUSED for _, _, code in answers):
        return "MetaTFT has refused a request since this step began"
    for job, events in (("fights", [e for e in challengers.read_record(data_dir) if e["job"] == "fights"]),
                        ("ranks", ranks.record(data_dir))):
        start = None
        for e in events:
            if e["what"] == "start":
                start = e["t"]
            elif e["what"] == "finish" and start is not None:
                if start >= since and sum(j == job and start <= t <= e["t"] for t, j, _ in answers) >= PROOF:
                    return ""
                start = None
    return f"no finished run of at least {PROOF} answered requests since this step began"


def status(data_dir, now):
    """The two switches, how full the last hour and the last 24 hours are, and what the site last asked for."""
    out = [f"{gate.whose(job)} go: {gate.closed(data_dir, now, job) or 'open'}" for job in ("fights", "ranks")]
    s = gate.speed(data_dir)
    out.append(f"speed: step {s['step']} of {len(gate.STEPS)} (requests a minute) since {time.strftime('%d %b %H:%M', time.gmtime(s['since']))} UTC"
               + (f"; blocked: {', '.join(map(str, s['blocked']))}" if s["blocked"] else "")
               + ("; stopped, somebody must decide" if s["halted"] is not None else ""))
    both = gate.counts(data_dir, now)
    hour, whole = (max(sum(t > now - span for t in times) for times in both) for span in (gate.HOUR, gate.DAY))
    out.append(f"requests: {hour} of {gate.an_hour(s['step'])} in the last hour, {whole} of {gate.a_day(s['step'])} in the last 24 hours")
    if told := gate.last_told(data_dir, now):
        out.append(time.strftime("too many requests on %d %b %H:%M UTC; ", time.gmtime(told[0]))
                   + (f"the site asked for {told[1]:.0f} seconds of silence" if told[1] is not None else "no waiting time is written down"))
    return out


def give_go(data_dir, job, who, terms, at=None):
    """Write a go. The one it replaces is kept: ranks._go_that_day must see it."""
    if old := gate._read(gate.go_file(data_dir, job)):
        with open(ranks.go_before(data_dir, job), "a", encoding="utf-8") as f:
            f.write(json.dumps(old) + "\n")
    gate.write_go(data_dir, job, who, terms, at)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("go", "run", "status", "speed"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--alive")
    ap.add_argument("--for", dest="for_", choices=("challenger", "ranks"))
    ap.add_argument("--who", default="")
    ap.add_argument("--terms", default="")
    ap.add_argument("--step", type=int)
    ap.add_argument("--why", default="")
    a = ap.parse_args()
    if a.what == "go":
        if not a.for_ or not a.who.strip() or not a.terms.strip():
            ap.error("go needs --for, --who and --terms")
        give_go(a.data, a.for_, a.who, a.terms)
    elif a.what == "speed":
        now = time.time()
        try:
            gate.set_speed(a.data, a.step, a.who, a.why, lambda since: unproven(a.data, since, now), now)
        except ValueError as exc:
            ap.error(str(exc))
    elif a.what == "run":
        run(a.data, Alive(a.alive) if a.alive else lambda: "")
        return
    print("\n".join(status(a.data, time.time())))
    print("daily:", closed(a.data, time.time()) or "may run now")
    for e in challengers.read_record(a.data):
        if e["job"] == "fights" and e["what"] == "finish":
            print(time.strftime("%d %b %H:%M UTC", time.gmtime(e["t"])), f"{e['new']} new, {e['failed']} failed, {e['why']}")


if __name__ == "__main__":
    main()
