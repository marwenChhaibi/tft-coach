"""The one door to MetaTFT. Every job that asks MetaTFT for something asks through a Gate.

Before every request it looks whether we may ask at all (`closed`), and afterwards it writes the request down. There
are two switches, and neither opens the other's door:
  data/lab/challenger-go.json  for the daily Challenger download and the statistics (every job but "ranks")
  data/lab/ranks-go.json       for the rank download (job "ranks")
  data/lab/daily-stopped.json  MetaTFT refused (401, 403, 451) or said "too many requests" (429): both doors are closed,
                               each until a newer go of its own
A go says that a person read the terms, and what they say (`tftlab.daily go --for ...`). The single go for everything
that we had until 29 December (daily-go.json) opens nothing any more, also not under another name.
A go must be newer than REREAD from 1 January on, and nothing is asked from END on.

The log is data/requests/YYYY-MM-DD.jsonl (UTC days), one line per request sent, also for the ones that failed:
t, job, kind (ladder, player, game, stats), id (of a game file) and code (null: no answer). After "too many requests" also
told: the seconds the site asked us to stay away (null: it named none). No player names.
Other sites pass straight through and are not logged.

The brake, for all jobs together, is data/requests/pace.json: when the last requests were sent. At most LIMIT requests
in any WINDOW seconds, never two within GAP seconds, at most HOURLY in any HOUR and at most DAILY in any DAY. These are
ceilings, not a target, and we don't raise them to find out where the site's own limit lies. Since 29 December GAP is a
minute, so it is GAP that holds everybody back; the hour and the day stay as a second stop.
The speed has four steps, 1 to 4 requests a minute (`gap`, `an_hour`, `a_day`), and data/requests/speed.json says which one
holds; without that file it is the first. Up goes only by command (`tftlab.daily speed`), one step at a time, and only when
the present step has had a finished run without a refusal. After "too many requests" we go down by ourselves, to the step
below the one that was sent too fast; that one is blocked and can't be chosen again. The file never forgets it: everything ends
on 10 January. At the first step "too many requests" stops everything until somebody decides. A plain no (401, 403, 451) is not
about the speed: the door closes and the step stays.
A list of games now takes five hours, so a game can start in the middle of a job. The recordings and the ranks then end
(`halt`) and go on later; the list and the statistics can't go on later, so they wait at the door (`quiet`).
A job takes its place there, under a lock, before it sends, so two jobs at once can't pass a limit. When there is no place
the job waits, but not for a full day: that closes the door until there is room. For the hour and the day the request logs
are counted too, and the higher count holds: so a restart, a lost pace file or a program with an older gate can't hide
requests that were made.
We get slower by ourselves: after "too many requests" nobody asks before the time the site gave (a minute if it gave
none), also not with a newer go, and for a day the gap is doubled each time, up to MAX_GAP; after a slow answer the site gets as much rest as it
took. The door is closed when the site asks for more than MAX_WAIT seconds, when the log or the pace file can't be read
or written (nobody can count then), and when the disk has less than FREE bytes left.
"""
from __future__ import annotations

import contextlib
import email.utils
import fcntl
import json
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NEW_YEAR = 1798761600.0        # 1 January 2027, 00:00 UTC
REREAD = NEW_YEAR - 86400      # from 1 January on, the terms must have been read after this
END = NEW_YEAR + 9 * 86400     # 10 January 2027: nothing after this moment
LIMIT, WINDOW = 100, 60.0      # at most this many requests in any so many seconds, all jobs together
STEPS = (1, 2, 3, 4)           # requests a minute that somebody may choose
GAP = 60.0                     # seconds between the starts of two requests at the first step, all jobs together
BEGAN = NEW_YEAR - 2.5 * 86400 # 29 December 2026, 12:00 UTC: the first step begins; faster runs before it prove nothing
# Twice within ten hours the site said "too many requests, come back in an hour": on 28 December after 1,423 in an hour, and
# on the 29th at 00:13 UTC after only 345 in an hour, but 2,821 in six hours and 6,171 in a day. So the day counts too.
HOURLY, HOUR = 250, 3600.0     # at most this many in any hour
DAILY, DAY = 2000, 86400.0     # and in any 24 hours
STEP = 30                      # seconds: a longer wait looks in between whether a game started or the door was closed
MAX_GAP = 8 * GAP              # the longest gap that "too many requests" leads to: never shorter than the usual one
SLOW_S = 86400                 # seconds that a longer gap lasts after the last "too many requests"
RETRY_WAIT = 60                # seconds to stay away when the site does not say how long
MAX_WAIT = 120                 # asked to stay away longer than this: the door is closed instead of waiting
FRESH = 30                     # seconds for which game-look.vbs's word counts; it writes every 10
LOOK = 10                      # seconds between two looks while a game is open
PAUSED = 12 * 3600             # a job that had to wait this long for the end of a game gives up
FREE = 100e9                   # bytes that must stay free on the disk
REFUSED = (401, 403, 451)      # the site says no
GAME = re.compile(r"/([0-9a-f]{8}-[0-9a-f-]{27})\.json$")


def game_open(data_dir, now):
    """Why to keep quiet for the player of this PC, or "". Only a fresh "no" of scripts/game-look.vbs means free."""
    p = Path(data_dir) / "game-look"
    try:
        word, age = p.read_text(encoding="utf-8").strip(), now - p.stat().st_mtime
    except OSError:
        word, age = "", 0
    if age > FRESH or word not in ("yes", "no"):
        return "no fresh look for a running game"
    return "game open" if word == "yes" else ""


@contextlib.contextmanager
def alone(data_dir, job):
    """Whether this is the only copy of a job at work. A job outlives the tick that started it, so a later tick may start it
    again. The lock belongs to the process: it is free as soon as its container is gone, the file means nothing."""
    p = Path(data_dir) / "requests" / f"{job}.lock"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


class Closed(Exception):
    """We may not ask MetaTFT now."""


def whose(job):
    """Which of the two switches a job hangs on."""
    return "ranks" if job == "ranks" else "challenger"


def go_file(data_dir, job):
    return Path(data_dir) / "lab" / f"{whose(job)}-go.json"


def write_go(data_dir, job, who, terms, at=None):
    """Open one of the two doors; the other stays as it is."""
    go_file(data_dir, job).parent.mkdir(parents=True, exist_ok=True)
    go_file(data_dir, job).write_text(json.dumps({"for": whose(job), "at": time.time() if at is None else at, "who": who,
                                                  "terms": terms}), encoding="utf-8")


def gap(step):
    """Seconds between the starts of two requests at this step."""
    return GAP / step


def an_hour(step):
    """At most this many requests in any HOUR at this step."""
    return int(min(HOURLY, HOUR * step / GAP))


def a_day(step):
    """And in any DAY. At the first step DAILY stays: it counts the faster requests of the days before, too."""
    return DAILY if step == STEPS[0] else int(DAY * step / GAP)


def speed_file(data_dir):
    return Path(data_dir) / "requests" / "speed.json"


def speed(data_dir):
    """step; since: when it began; blocked: steps nobody may choose again; halted: when the first step was too fast, or None;
    history. What can't be understood is taken as the first step with every other one blocked."""
    try:
        s = json.loads(speed_file(data_dir).read_text(encoding="utf-8"))
        if (type(s["step"]) is int and s["step"] in STEPS and isinstance(s["since"], (int, float)) and isinstance(s["blocked"], list)
                and set(s["blocked"]) <= set(STEPS) and isinstance(s["halted"], (int, float, type(None))) and isinstance(s["history"], list)):
            return s
    except FileNotFoundError:
        return {"step": 1, "since": BEGAN, "blocked": [], "halted": None, "history": []}
    except (ValueError, TypeError, KeyError):
        pass
    return {"step": 1, "since": BEGAN, "blocked": list(STEPS[1:]), "halted": None, "history": []}


def _write_speed(data_dir, s):
    new = speed_file(data_dir).with_name("speed.new")
    new.write_text(json.dumps(s), encoding="utf-8")
    os.replace(new, speed_file(data_dir))


def _new_step(data_dir, s, step, who, why, now, **more):
    line = {"at": now, "from": s["step"], "to": step, "who": who, "why": why}
    _write_speed(data_dir, {**s, "step": step, "since": now, **more, "history": s["history"] + [line]})


def set_speed(data_dir, step, who, why, unproven, now=None):
    """Somebody chooses the step; ValueError says why not. `unproven(since)` says what the present step, which began at `since`,
    still lacks for the next one, or "". The present step or a lower one can always be chosen; it also ends a halt."""
    now = time.time() if now is None else now
    if step not in STEPS:
        raise ValueError("the speed is 1, 2, 3 or 4 requests a minute")
    if not who.strip() or not why.strip():
        raise ValueError("a new speed needs who decided it and why")
    speed_file(data_dir).parent.mkdir(parents=True, exist_ok=True)
    with _locked(data_dir):
        s = speed(data_dir)
        if step in s["blocked"]:
            raise ValueError(f"step {step} is blocked: it was too fast for MetaTFT, or the speed file was damaged")
        if step > s["step"]:
            if s["halted"] is not None:
                raise ValueError("one request a minute was too fast; first decide to go on at step 1")
            if step > s["step"] + 1:
                raise ValueError(f"only one step at a time: after {s['step']} comes {s['step'] + 1}")
            if lacks := unproven(s["since"]):
                raise ValueError(lacks)
        _new_step(data_dir, s, step, who, why, now, halted=None)


def stop_file(data_dir):
    return Path(data_dir) / "lab" / "daily-stopped.json"


def _read(path):
    try:
        out = json.loads(path.read_text(encoding="utf-8"))
        return out if isinstance(out, dict) and isinstance(out.get("at"), (int, float)) else None
    except (OSError, ValueError):
        return None


def log_file(data_dir, now):
    return Path(data_dir) / "requests" / time.strftime("%Y-%m-%d.jsonl", time.gmtime(now))


def pace_file(data_dir):
    return Path(data_dir) / "requests" / "pace.json"


@contextlib.contextmanager
def _locked(data_dir, write=True):
    """Alone with the pace file. A reader makes no lock file: where there is none, nobody has asked yet."""
    fd = None
    try:
        fd = os.open(pace_file(data_dir).with_name("pace.lock"), os.O_RDWR | os.O_CREAT if write else os.O_RDONLY, 0o666)
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
    except FileNotFoundError:
        if write:
            raise
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)


def _pace(data_dir, now):
    """starts: when the last requests were sent; until: nobody asks before; gap, slowed: the longer gap and since when;
    at: when this was written. What can't be understood is taken as a full minute at the slowest speed."""
    try:
        p = json.loads(pace_file(data_dir).read_text(encoding="utf-8"))
        p = {"starts": [float(t) for t in p["starts"]], **{k: float(p[k]) for k in ("until", "gap", "slowed", "at")}}
    except FileNotFoundError:
        return {"starts": [], "until": 0.0, "gap": 0.0, "slowed": 0.0, "at": now}
    except (ValueError, TypeError, KeyError):
        return {"starts": [], "until": now + WINDOW, "gap": MAX_GAP, "slowed": now, "at": now}
    if (back := p["at"] - now) > 0:              # the time was set back: so are these
        p["starts"] = [t - back for t in p["starts"]]
        p["until"], p["slowed"] = p["until"] - back, p["slowed"] - back
    if now - p["slowed"] >= SLOW_S:
        p["gap"] = 0.0
    return p


def _keep(data_dir, pace, now):
    new = pace_file(data_dir).with_name("pace.new")
    new.write_text(json.dumps({**pace, "starts": pace["starts"][-max(LIMIT, a_day(STEPS[-1])):], "at": now}), encoding="utf-8")
    os.replace(new, pace_file(data_dir))


def _logged(data_dir, now):
    """When the requests of the last DAY were answered, by the logs of all jobs, oldest first."""
    times = []
    for f in {log_file(data_dir, now - DAY), log_file(data_dir, now)}:
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            continue
        found = (re.match(r'\{"t": ([\d.]+)', x) for x in lines)
        times += [float(m[1]) for m in found if m and now - DAY < float(m[1]) <= now]
    return sorted(times)


def counts(data_dir, now):
    """When the requests of the last DAY were sent, oldest first, counted twice: by the pace file and by the logs. The higher
    count holds."""
    with _locked(data_dir, write=False):
        starts = _pace(data_dir, now)["starts"]
    return [t for t in starts if t > now - DAY], _logged(data_dir, now)


def _free_at(times, most, span):
    """The moment from which the `span` seconds before it hold fewer than `most` of these."""
    return times[-most] + span if len(times) >= most else 0.0


def _wait(data_dir, now, most, span):
    return max(0.0, max(_free_at(times, most, span) for times in counts(data_dir, now)) - now)


def hour_wait(data_dir, now, most=None):
    """Seconds until the last hour holds fewer than `most` requests of all jobs together (HOURLY when not said)."""
    return _wait(data_dir, now, HOURLY if most is None else most, HOUR)


def no_room(data_dir, now, want):
    """Why a job of `want` requests should come back later instead of waiting at the door, or "". The day must have room for
    all of them. A job longer than half an hour's worth may start with that half: the rest waits its turn."""
    try:
        if _wait(data_dir, now, a_day(speed(data_dir)["step"]) - want + 1, DAY) > 0:
            return f"the last 24 hours have no room for {want} more requests"
        if _wait(data_dir, now, HOURLY - min(want, HOURLY // 2) + 1, HOUR) > 0:
            return f"the last hour has no room for {want} more requests"
    except OSError as exc:
        return f"the last requests can't be counted ({type(exc).__name__})"
    return ""


def _next(pace, logged=(), step=1):
    """The earliest moment for another request at this step."""
    starts, times = pace["starts"], [pace["until"]]
    if starts:
        times.append(starts[-1] + max(gap(step), pace["gap"]))
    if len(starts) >= LIMIT:
        times.append(starts[-LIMIT] + WINDOW)
    times += [_free_at(t, most, span) for t in (starts, logged) for most, span in ((an_hour(step), HOUR), (a_day(step), DAY))]
    return max(times)


def told_to_wait(headers, now):
    """Seconds the site asks us to stay away (Retry-After: seconds or a date), or None."""
    told = ((headers.get("Retry-After") if headers else None) or "").strip()
    if told.isdigit():
        return int(told)
    try:
        return max(0.0, email.utils.parsedate_to_datetime(told).timestamp() - now)
    except (ValueError, TypeError):
        return None


def limited_today(data_dir, job, now):
    """Did this job already get "too many requests" today (UTC)?"""
    try:
        lines = log_file(data_dir, now).read_text(encoding="utf-8").splitlines()
    except OSError:                              # none yet, or not readable: then the door is closed anyway
        return False
    return any(f'"job": "{job}"' in line and '"code": 429' in line for line in lines)


def last_told(data_dir, now):
    """(when, seconds the site named or None) of the last "too many requests", today or yesterday, or None."""
    for f in (log_file(data_dir, now), log_file(data_dir, now - 86400)):
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for x in reversed(lines):
            if '"code": 429' in x:
                line = json.loads(x)
                return line["t"], line.get("told")
    return None


def _free(data_dir):
    return shutil.disk_usage(data_dir).free


def _brake(data_dir, now):
    """Why the disk, the log or the pace forbid another request, or ""."""
    try:
        if _free(data_dir) < FREE:
            return f"less than {FREE / 1e9:.0f} GB free on the disk"
    except OSError as exc:
        return f"the free space on the disk can't be read ({type(exc).__name__})"
    try:
        open(log_file(data_dir, now), "rb").close()
    except FileNotFoundError:                    # nothing asked yet today
        pass
    except OSError as exc:
        return f"today's request log can't be read ({type(exc).__name__})"
    try:
        with _locked(data_dir, write=False):
            until = _pace(data_dir, now)["until"]
    except OSError as exc:
        return f"the pace file can't be read ({type(exc).__name__})"
    if until - now > MAX_WAIT:
        return f"MetaTFT asked us to wait until {time.strftime('%d %b %H:%M', time.gmtime(until))} UTC"
    try:
        full = _wait(data_dir, now, a_day(speed(data_dir)["step"]), DAY)
    except OSError as exc:
        return f"the last requests can't be read ({type(exc).__name__})"
    if full > MAX_WAIT:
        return f"the last 24 hours are full until {time.strftime('%d %b %H:%M', time.gmtime(now + full))} UTC"
    return ""


def closed(data_dir, now, job):
    """Why this job may not ask MetaTFT now, or ""."""
    now = time.time() if now is None else now
    if now >= END:
        return "ended on 10 January"
    go = _read(go_file(data_dir, job))
    if go is None or go.get("for") != whose(job) or go["at"] > now:
        return "nobody has written down what the terms say"
    if now >= NEW_YEAR and go["at"] < REREAD:
        return "the terms must be read again"
    if stop_file(data_dir).exists():
        stop = _read(stop_file(data_dir))
        if stop is None or stop["at"] >= go["at"]:
            return "MetaTFT stopped the last download; waiting for a new go"
    try:
        if speed(data_dir)["halted"] is not None:
            return "too many requests even at one request a minute; somebody must decide how to go on"
    except OSError as exc:
        return f"the speed file can't be read ({type(exc).__name__})"
    return _brake(data_dir, now)


def stop(data_dir, what, now=None):
    """Close both doors, each until a newer go of its own."""
    stop_file(data_dir).parent.mkdir(parents=True, exist_ok=True)
    stop_file(data_dir).write_text(json.dumps({"at": time.time() if now is None else now, "what": what}), encoding="utf-8")


def over(exc):
    """Must the whole run end because of this? (Refused, or the door is closed.)"""
    return isinstance(exc, Closed) or getattr(exc, "code", None) in REFUSED


def is_metatft(url):
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return host == "metatft.com" or host.endswith(".metatft.com")


def _kind(url):
    path = urllib.parse.urlsplit(url).path
    if game := GAME.search(path):
        return "game", game[1]
    return ("ladder" if "leaderboard" in path else "player" if "/profile/" in path else "stats"), None


class Gate:
    """`open` takes the place of urllib.request.urlopen."""

    def __init__(self, data_dir, job, now=time.time, sleep=None, halt=lambda: "", quiet=False, beat=lambda why: None):
        self.data_dir, self.job, self.now = Path(data_dir), job, now
        self.sleep = sleep or (lambda s: time.sleep(s))
        self.halt = halt                         # says why the job must end (a game started); asked after a wait
        self.quiet, self.beat = quiet, beat      # wait while a game is open instead of ending; called at each look meanwhile
        self.uncounted = False                   # a request was sent that could not be written down

    def open(self, req, timeout=60):
        url = req if isinstance(req, str) else req.full_url
        if not is_metatft(url):
            return urllib.request.urlopen(req, timeout=timeout)
        if why := closed(self.data_dir, self.now(), self.job):
            raise Closed(f"MetaTFT is not asked: {why}")
        self._can_log()
        self._take_place()
        try:
            answer = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                self._too_fast()
            self._log(url, exc.code, exc.headers)
            if exc.code in REFUSED or exc.code == 429:
                stop(self.data_dir, f"answer {exc.code} to {self.job}", self.now())
            raise
        except Exception:
            self._log(url, None)
            raise
        self._log(url, getattr(answer, "status", 200))
        return answer

    def _take_place(self):
        """Wait for a free place and write it down before the request is sent."""
        while True:
            self._wait_out()
            try:
                with _locked(self.data_dir):
                    now = self.now()
                    pace = _pace(self.data_dir, now)
                    step = speed(self.data_dir)["step"]
                    wait = _next(pace, _logged(self.data_dir, now), step) - now
                    if wait <= 0:
                        pace["starts"].append(now)
                        self.sent, self.step = now, step
                    _keep(self.data_dir, pace, now)     # also before a wait: a damaged file or a time set back is put right once
                    if wait <= 0:
                        return
            except OSError as exc:
                raise Closed(f"MetaTFT is not asked: the pace file can't be written or the last requests not counted ({type(exc).__name__})") from exc
            if pace["until"] - now <= MAX_WAIT:
                self.sleep(min(max(wait, 1e-6), STEP))
            if why := closed(self.data_dir, self.now(), self.job) or self.halt():
                raise Closed(f"MetaTFT is not asked: {why}")
            self._can_log()                      # it may be another day by now

    def _wait_out(self):
        """Ask nothing while a game is open."""
        since = self.now()
        while self.quiet and (why := game_open(self.data_dir, self.now())):
            if self.now() - since >= PAUSED:
                raise Closed(f"MetaTFT is not asked: {why}, for {PAUSED / 3600:.0f} hours")
            self.beat(why)
            self.sleep(LOOK)
            if shut := closed(self.data_dir, self.now(), self.job):
                raise Closed(f"MetaTFT is not asked: {shut}")

    def _too_fast(self):
        """Down to the step below the one this request was sent at, and that one is blocked. Below the first there is none."""
        try:
            with _locked(self.data_dir):
                now, s = self.now(), speed(self.data_dir)
                why = f"too many requests at step {self.step}, job {self.job}"
                if self.step == STEPS[0]:
                    _new_step(self.data_dir, s, self.step, "gate", why, now, halted=now)
                else:
                    _new_step(self.data_dir, s, min(s["step"], self.step - 1), "gate", why, now,
                              blocked=sorted({*s["blocked"], self.step}))
        except OSError:                          # this door stays closed for the job, and the stop closes it for the others
            self.uncounted = True

    def _answered(self, code, headers):
        """What this answer says about the speed, for every job."""
        with _locked(self.data_dir):
            now = self.now()
            pace = _pace(self.data_dir, now)
            pace["until"] = max(pace["until"], now + max(0.0, now - self.sent))
            if code == 429:
                told = told_to_wait(headers, now)
                pace["until"] = max(pace["until"], now + (RETRY_WAIT if told is None else told))
                pace["gap"], pace["slowed"] = min(MAX_GAP, 2 * max(gap(self.step), pace["gap"])), now
            _keep(self.data_dir, pace, now)

    def _can_log(self):
        """What can't be written down is not asked: it would be missing in the count."""
        file = log_file(self.data_dir, self.now())
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            open(file, "ab").close()
        except OSError as exc:
            raise Closed(f"MetaTFT is not asked: today's request log can't be written ({type(exc).__name__})") from exc
        if self.uncounted:
            raise Closed("MetaTFT is not asked: the last request could not be written down")

    def _log(self, url, code, headers=None):
        t = self.now()
        kind, uid = _kind(url)
        told = {"told": told_to_wait(headers, t)} if code == 429 else {}
        try:
            with open(log_file(self.data_dir, t), "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": round(t, 3), "job": self.job, "kind": kind, "id": uid, "code": code, **told}) + "\n")
            self._answered(code, headers)
        except OSError:                          # the answer is here, so it is kept; the next request is refused
            self.uncounted = True
