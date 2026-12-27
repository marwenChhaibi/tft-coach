"""Which patch period a game was played in, for the card's envelope.

The table and the rules are those of lab/tftlab/patches.py, which holds the sources and the reasons. lab/ is not in the
API image, so they are repeated here; tests/test_card.py fails when the two differ. Change both together.
"""
from __future__ import annotations

import calendar

SET = 19
MAX_GAME = 3600
# (patch, period, year, month, day)
TABLE = (("19.1", "19.1", 2026, 12, 1), ("19.2", "19.2", 2026, 12, 15), ("19.2", "19.2b", 2026, 12, 18))
# An estimate, not a known date: Riot only wrote that no patch comes before 6 January. From here on a game's patch is
# called unsure until scripts/new_patch.py has entered the real date from Riot's page.
NEXT = (2027, 1, 6)
NOT_CONFIRMED = "patch not confirmed"          # what a page says when `why` below is not empty


def _utc(y, m, d):
    return calendar.timegm((y, m, d, 0, 0, 0))


def _window(y, m, d):
    """From the start of that date in Oceania to its end in California: a game in between may be on either side."""
    return _utc(y, m, d) - 11 * 3600, _utc(y, m, d) + 32 * 3600


def _row(row, why=""):
    patch, name, y, m, d = row
    return {"patch": patch, "period": name, "from": f"{y}-{m:02}-{d:02}", "why": why}


def at(set_n, ended):
    """{patch, period, from, why} for a game that ended then (seconds, UTC), or for now.

    `why` is empty when the period is sure. When it is not, it says so, and the period is the last one known.
    """
    now = TABLE[0]
    if set_n != SET:
        return _row(TABLE[-1], "the patch dates of this set are not entered yet")
    if not ended or ended < _window(*now[2:])[0]:
        return _row(now, "the date of this game does not fit the set")
    if ended > _window(*NEXT)[0]:
        return _row(TABLE[-1], "a new patch is out and its date is not entered yet")
    for row in TABLE[1:]:
        lo, hi = _window(*row[2:])
        if ended <= lo:
            break
        if ended < hi + MAX_GAME:
            return _row(now, f"played around the change from {now[1]} to {row[1]}")
        now = row
    return _row(now)
