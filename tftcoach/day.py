"""When MetaTFT's list (twice per UTC day) and statistics (once) may be asked for, and in which order.

The list runs once in each half of the day (from 00:00 and from 12:00 UTC), at least APART after the one before it: a
player's page shows only the newest games, and with one list a day more of them were gone before we looked.

The list of recorded games comes first, then the recordings (lab/tftlab/daily.py), then the statistics
(collect's rank files and backend/jobs/global_stats.py). So if a day is cut short, it is the statistics
that go without, and they are taken the next day. Nothing is asked here: the answers come from the lasting
record. Whether MetaTFT may be asked at all is gate.py's to say.

5 January: that day's only list starts after 13:00 UTC, and nothing else goes before it. The last same-spot
count needs a list from after its deadline.
"""
from __future__ import annotations

import time

from . import challengers

DAY = 86400
HALF = DAY // 2
EVENING = 20         # hour, UTC: from here on the statistics no longer wait for the list and the recordings
APART = 6 * 3600     # seconds between the starts of two lists: a late morning list moves the midday one
AGAIN = 3600         # seconds before a list that got no answer at all is tried again


def since(now):
    """Seconds since midnight UTC, and one more: anything younger than this was done today."""
    return now % DAY + 1


def last_count(now):
    """Is this the day of the last same-spot count?"""
    return now // DAY == challengers.LAST_COUNT // DAY


def _lists(events, now):
    """Today's list runs that reached the players' pages, by the day they started."""
    return [e for e in events if e["job"] == "games" and e["what"] == "finish" and e["run"] // DAY == now // DAY
            and e.get("pages") and not (last_count(now) and e["run"] <= challengers.LAST_COUNT)]


def listed(events, now):
    """Did today's list run? One that was cut short counts: what it missed comes with the next."""
    return any(e["why"] != "offline" for e in _lists(events, now))


def no_list(data_dir, now):
    """Why the list of recorded games may not be asked for now, or ""."""
    events = challengers.read_record(data_dir)
    if last_count(now):
        done = listed(events, now)
    else:
        done = any(e["run"] >= now // HALF * HALF or now - e["run"] < APART for e in events
                   if e["job"] == "games" and e["what"] == "finish" and e.get("pages") and e["why"] != "offline")
    if done:
        return "this half day's list is done"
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
    if not late and not any(e["job"] == "fights" and e["what"] == "start" and e["run"] // DAY == now // DAY
                            for e in events):
        return "today's recordings come first"
    return ""
