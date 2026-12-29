"""When MetaTFT's list and statistics may be asked for: each once per UTC day, and in one order.

The list of recorded games comes first, then the recordings (lab/tftlab/daily.py), then the statistics
(collect's rank files and backend/jobs/global_stats.py), each once the one before has ended: they have one request a
minute, so side by side they would only hold each other up. So if a day is cut short, it is the statistics
that go without, and they are taken the next day. Nothing is asked here: the answers come from the lasting
record. Whether MetaTFT may be asked at all is gate.py's to say.

5 January: that day's only list starts after 13:00 UTC, and nothing else goes before it. The last same-spot
count needs a list from after its deadline.
"""
from __future__ import annotations

import time

from . import challengers

DAY = 86400
EVENING = 20         # hour, UTC: from here on the statistics no longer wait for the list and the recordings
DONE = ("complete", "failures in a row", "offline", "only a part was asked for")   # ends of the recordings after which the day has no more
AGAIN = 3600         # seconds before a list that got no answer at all is tried again


def since(now):
    """Seconds since midnight UTC, and one more: anything younger than this was done today."""
    return now % DAY + 1


def last_count(now):
    """Is this the day of the last same-spot count?"""
    return now // DAY == challengers.LAST_COUNT // DAY


def next_list(now):
    """When the next list starts: at midnight UTC, and on the day of the last count at that hour."""
    if now < challengers.LAST_COUNT and (last_count(now) or last_count(now + DAY)):
        return challengers.LAST_COUNT
    return (now // DAY + 1) * DAY


def _lists(events, now):
    """Today's list runs that reached the players' pages, by the day they started."""
    return [e for e in events if e["job"] == "games" and e["what"] == "finish" and e["run"] // DAY == now // DAY
            and e.get("pages") and not (last_count(now) and e["run"] <= challengers.LAST_COUNT)]


def listed(events, now):
    """Did today's list run? One that was cut short counts: what it missed comes with tomorrow's."""
    return any(e["why"] != "offline" for e in _lists(events, now))


def no_list(data_dir, now):
    """Why the list of recorded games may not be asked for now, or ""."""
    events = challengers.read_record(data_dir)
    if listed(events, now):
        return "today's list is done"
    if last_count(now) and now <= challengers.LAST_COUNT:
        return f"today's only list starts after {time.strftime('%H:%M', time.gmtime(challengers.LAST_COUNT))} UTC"
    if any(now - e["t"] < AGAIN for e in _lists(events, now)):
        return "no answer a moment ago"
    return ""


def no_statistics(data_dir, now):
    """Why it is not yet the statistics' turn today, or ""."""
    events = challengers.read_record(data_dir)
    late = now % DAY >= EVENING * 3600
    if not listed(events, now) and (last_count(now) or not late):
        return "today's list of games comes first"
    runs = [e for e in events if e["job"] == "fights" and e["what"] in ("start", "finish") and e["run"] // DAY == now // DAY]
    if not late and not (runs and runs[-1]["what"] == "finish" and runs[-1]["why"] in DONE):    # at work, or cut short: it goes on later
        return "today's recordings come first"
    return ""
