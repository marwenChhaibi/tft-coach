"""The one door to MetaTFT. Every job that asks MetaTFT for something asks through a Gate.

Before every request it looks whether we may ask at all (`closed`), and afterwards it writes the request down. One
switch works for all jobs, the switch of the lab's daily download:
  data/lab/daily-go.json       a person read the terms and wrote down what they say (`tftlab.daily go`)
  data/lab/daily-stopped.json  MetaTFT refused (401, 403, 451) or said "too many requests" (429): nobody asks
                               again until a newer go
The go must be newer than REREAD from 1 January on, and nothing is asked from END on.

The log is data/requests/YYYY-MM-DD.jsonl (UTC days), one line per request sent, also for the ones that failed:
t, job, kind (ladder, player, game, stats), id (of a game file) and code (null: no answer). No player names.
Other sites pass straight through and are not logged.

The brake, for all jobs together, is data/requests/pace.json: when the last requests were sent. At most LIMIT requests
in any WINDOW seconds, never two within GAP seconds, and at most HOURLY requests in any HOUR. A job takes its place there,
under a lock, before it sends, so two jobs at once can't pass the limit. When there is no place the job waits; it does not
stop. For the hour the request logs are counted too, and the higher count holds: so a restart, a lost pace file or a
program with an older gate can't hide requests that were made.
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
GAP = 1.0                      # seconds between the starts of two requests: about 60 a minute
HOURLY, HOUR = 500, 3600.0     # and at most this many in any hour. On 28 December the site answered "too many requests,
#                                come back in an hour" after 1,423 in an hour; 927 in an hour had been fine the night before
STEP = 30                      # seconds: a longer wait looks in between whether a game started or the door was closed
MAX_GAP = 8.0                  # the longest gap that "too many requests" leads to
SLOW_S = 86400                 # seconds that a longer gap lasts after the last "too many requests"
RETRY_WAIT = 60                # seconds to stay away when the site does not say how long
MAX_WAIT = 120                 # asked to stay away longer than this: the door is closed instead of waiting
FREE = 100e9                   # bytes that must stay free on the disk
REFUSED = (401, 403, 451)      # the site says no
GAME = re.compile(r"/([0-9a-f]{8}-[0-9a-f-]{27})\.json$")


class Closed(Exception):
    """We may not ask MetaTFT now."""


def go_file(data_dir):
    return Path(data_dir) / "lab" / "daily-go.json"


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
    new.write_text(json.dumps({**pace, "starts": pace["starts"][-max(LIMIT, HOURLY):], "at": now}), encoding="utf-8")
    os.replace(new, pace_file(data_dir))


def _logged(data_dir, now):
    """When the requests of the last hour were answered, by the logs of all jobs, oldest first."""
    times = []
    for f in {log_file(data_dir, now - HOUR), log_file(data_dir, now)}:
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            continue
        found = (re.match(r'\{"t": ([\d.]+)', x) for x in lines)
        times += [float(m[1]) for m in found if m and now - HOUR < float(m[1]) <= now]
    return sorted(times)


def _hour_over(times, most):
    """The moment from which the hour before it holds fewer than `most` of these."""
    return times[-most] + HOUR if len(times) >= most else 0.0


def hour_wait(data_dir, now, most=None):
    """Seconds until the last hour holds fewer than `most` requests of all jobs together (HOURLY when not said)."""
    most = HOURLY if most is None else most
    with _locked(data_dir, write=False):
        starts = _pace(data_dir, now)["starts"]
    return max(0.0, max(_hour_over(starts, most), _hour_over(_logged(data_dir, now), most)) - now)


def no_room(data_dir, now, want):
    """Why a job of `want` requests should come back later instead of waiting at the door, or ""."""
    try:
        wait = hour_wait(data_dir, now, HOURLY - want + 1)
    except OSError as exc:
        return f"the last hour can't be counted ({type(exc).__name__})"
    return f"the last hour has no room for {want} more requests" if wait > 0 else ""


def _next(pace, logged=()):
    """The earliest moment for another request."""
    starts, times = pace["starts"], [pace["until"]]
    if starts:
        times.append(starts[-1] + max(GAP, pace["gap"]))
    if len(starts) >= LIMIT:
        times.append(starts[-LIMIT] + WINDOW)
    times += [_hour_over(starts, HOURLY), _hour_over(logged, HOURLY)]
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
    return ""


def closed(data_dir, now=None):
    """Why nobody may ask MetaTFT now, or ""."""
    now = time.time() if now is None else now
    if now >= END:
        return "ended on 10 January"
    go = _read(go_file(data_dir))
    if go is None or go["at"] > now:
        return "nobody has written down what the terms say"
    if now >= NEW_YEAR and go["at"] < REREAD:
        return "the terms must be read again"
    if stop_file(data_dir).exists():
        stop = _read(stop_file(data_dir))
        if stop is None or stop["at"] >= go["at"]:
            return "MetaTFT stopped the last download; waiting for a new go"
    return _brake(data_dir, now)


def stop(data_dir, what, now=None):
    """Close the door for every job, until a newer go."""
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

    def __init__(self, data_dir, job, now=time.time, sleep=None, halt=lambda: ""):
        self.data_dir, self.job, self.now = Path(data_dir), job, now
        self.sleep = sleep or (lambda s: time.sleep(s))
        self.halt = halt                         # says why the job must end (a game started); asked after a wait
        self.uncounted = False                   # a request was sent that could not be written down

    def open(self, req, timeout=60):
        url = req if isinstance(req, str) else req.full_url
        if not is_metatft(url):
            return urllib.request.urlopen(req, timeout=timeout)
        if why := closed(self.data_dir, self.now()):
            raise Closed(f"MetaTFT is not asked: {why}")
        self._can_log()
        self._take_place()
        try:
            answer = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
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
            try:
                with _locked(self.data_dir):
                    now = self.now()
                    pace = _pace(self.data_dir, now)
                    wait = _next(pace, _logged(self.data_dir, now)) - now
                    if wait <= 0:
                        pace["starts"].append(now)
                        self.sent = now
                    _keep(self.data_dir, pace, now)     # also before a wait: a damaged file or a time set back is put right once
                    if wait <= 0:
                        return
            except OSError as exc:
                raise Closed(f"MetaTFT is not asked: the pace file can't be written or the last hour not counted ({type(exc).__name__})") from exc
            if pace["until"] - now <= MAX_WAIT:
                self.sleep(min(max(wait, 1e-6), STEP))
            if why := closed(self.data_dir, self.now()) or self.halt():
                raise Closed(f"MetaTFT is not asked: {why}")
            self._can_log()                      # it may be another day by now

    def _answered(self, code, headers):
        """What this answer says about the speed, for every job."""
        with _locked(self.data_dir):
            now = self.now()
            pace = _pace(self.data_dir, now)
            pace["until"] = max(pace["until"], now + max(0.0, now - self.sent))
            if code == 429:
                told = told_to_wait(headers, now)
                pace["until"] = max(pace["until"], now + (RETRY_WAIT if told is None else told))
                pace["gap"], pace["slowed"] = min(MAX_GAP, 2 * max(GAP, pace["gap"])), now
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
        try:
            with open(log_file(self.data_dir, t), "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": round(t, 3), "job": self.job, "kind": kind, "id": uid, "code": code}) + "\n")
            self._answered(code, headers)
        except OSError:                          # the answer is here, so it is kept; the next request is refused
            self.uncounted = True
