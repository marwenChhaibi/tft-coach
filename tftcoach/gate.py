"""The one door to MetaTFT. Every job that asks MetaTFT for something asks through a Gate.

Before every request it looks whether we may ask at all (`closed`), and afterwards it writes the request down. One
switch works for all jobs, the switch of the lab's daily download:
  data/lab/daily-go.json       a person read the terms and wrote down what they say (`tftlab.daily go`)
  data/lab/daily-stopped.json  MetaTFT refused (401, 403, 451): nobody asks again until a newer go
The go must be newer than REREAD from 1 January on, and nothing is asked from END on.

The log is data/requests/YYYY-MM-DD.jsonl (UTC days), one line per request sent, also for the ones that failed:
t, job, kind (ladder, player, game, stats), id (of a game file) and code (null: no answer). No player names.
Other sites pass straight through and are not logged.

The log is also the brake: at most LIMIT requests a day (UTC), all jobs together. At the limit the door is closed until
the next day. It is closed too when the day's log can't be read or written, because then nobody can count. Two jobs that
ask in the same moment may both see the last free place, so the count can end one above LIMIT.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NEW_YEAR = 1798761600.0        # 1 January 2027, 00:00 UTC
REREAD = NEW_YEAR - 86400      # from 1 January on, the terms must have been read after this
END = NEW_YEAR + 9 * 86400     # 10 January 2027: nothing after this moment
LIMIT = 1000                   # requests a day, all jobs together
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


def _brake(data_dir, now):
    """Why today's count forbids another request, or ""."""
    try:
        with open(log_file(data_dir, now), "rb") as f:
            n = sum(1 for line in f if line.strip())
    except FileNotFoundError:                    # nothing asked yet today
        return ""
    except OSError as exc:
        return f"today's request log can't be read ({type(exc).__name__})"
    return f"{n} requests today, the limit is {LIMIT}; it goes on tomorrow (UTC)" if n >= LIMIT else ""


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

    def __init__(self, data_dir, job, now=time.time):
        self.data_dir, self.job, self.now = Path(data_dir), job, now
        self.uncounted = False                   # a request was sent that could not be written down

    def open(self, req, timeout=60):
        url = req if isinstance(req, str) else req.full_url
        if not is_metatft(url):
            return urllib.request.urlopen(req, timeout=timeout)
        if why := closed(self.data_dir, self.now()):
            raise Closed(f"MetaTFT is not asked: {why}")
        self._can_log()
        try:
            answer = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            self._log(url, exc.code)
            if exc.code in REFUSED:
                stop(self.data_dir, f"answer {exc.code} to {self.job}", self.now())
            raise
        except Exception:
            self._log(url, None)
            raise
        self._log(url, getattr(answer, "status", 200))
        return answer

    def _can_log(self):
        """What can't be written down is not asked: it would be missing in the day's count."""
        file = log_file(self.data_dir, self.now())
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            open(file, "ab").close()
        except OSError as exc:
            raise Closed(f"MetaTFT is not asked: today's request log can't be written ({type(exc).__name__})") from exc
        if self.uncounted:
            raise Closed("MetaTFT is not asked: the last request could not be written down")

    def _log(self, url, code):
        t = self.now()
        kind, uid = _kind(url)
        try:
            with open(log_file(self.data_dir, t), "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": round(t, 3), "job": self.job, "kind": kind, "id": uid, "code": code}) + "\n")
        except OSError:                          # the answer is here, so it is kept; the next request is refused
            self.uncounted = True
