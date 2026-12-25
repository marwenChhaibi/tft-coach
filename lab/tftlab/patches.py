"""Which patch was a game played on? One small dated table, because our stored matches do not say.

Riot's `game_version` reads "TFT Unreal Version ?.?.?.?" in all 2,067 raw matches kept in tft.db (checked
25 Dec 2026), so the only evidence is the time a game was played.

Riot states the DATE of a patch but not the hour it reaches each server. `CUT` is the one time used per change:
19:00 UTC, the time printed on the patch notes page (11:00 in California), taken for the mid-patch too, whose hour is
not given. It is the time of the article, not proof of the switch. So around each change there is a window in
which a game is marked uncertain instead of being guessed: from the moment that date begins in the first Riot
region (Oceania, UTC+11) to the moment it ends in California (UTC-8), the zone of Riot's schedule.

A game runs on the version it started on. The files hold the end time, so a game that ended less than
MAX_GAME after a window closed may have started inside it, and is uncertain too.
"""
from __future__ import annotations

import calendar

NOTES = "https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-{}/"
SCHEDULE = "https://support.riotgames.com/en-us/tft/events/patch-schedule-teamfight-tactics"
SET = 19
MAX_GAME = 3600                  # seconds; the longest of 2,067 stored matches took 2,664 s from creation to end


def utc(y, m, d, h=0):
    return calendar.timegm((y, m, d, h, 0, 0))


# (patch, period, year, month, day, source)
TABLE = (
    ("19.1", "19.1", 2026, 12, 1, NOTES.format("19-1") + " and " + SCHEDULE),
    ("19.2", "19.2", 2026, 12, 15, NOTES.format("19-2") + " and " + SCHEDULE),
    ("19.2", "19.2b", 2026, 12, 18, NOTES.format("19-2") + " (section December 18th)"),
)
# Mid-patches of 19.1, from its notes page. Not periods of their own: the table prints how many games predate the last.
NOT_SPLIT = ((2026, 12, 2, "balance"), (2026, 12, 7, "bug fixes only"), (2026, 12, 8, "balance"))
# The next patch. Riot's date for it is 6 Jan 2027; a game from then on is uncertain until TABLE has its line.
NEXT = (2027, 1, 6)


def cut(y, m, d):
    return utc(y, m, d, 19)


def window(y, m, d):
    return utc(y, m, d) - 11 * 3600, utc(y, m, d) + (24 + 8) * 3600


def set_number(x):
    """19 from 19, "19" or "TFTSet19"; None when there is none."""
    digits = str(x if x is not None else "").removeprefix("TFTSet")
    return int(digits) if digits.isdigit() else None


def stamp(set_, ended):
    """{patch, period, uncertain, why} for a game of that set which ended then (seconds, UTC).

    `patch` is given when it is sure even if the period is not (19.2 or 19.2b). `why` is empty when all is sure.
    """
    def unsure(why, patch=None):
        return {"patch": patch, "period": None, "uncertain": True, "why": why}

    if set_number(set_) != SET:
        return unsure("no dated patch table for this set")
    if not ended:
        return unsure("no end time")
    if ended < utc(*TABLE[0][2:5]) - 11 * 3600:
        return unsure("ended before the set was released")
    if ended > window(*NEXT)[0]:
        return unsure("after the last patch in the table")
    now = TABLE[0]                                 # the set did not exist before its first patch: no window there
    for row in TABLE[1:]:
        lo, hi = window(*row[2:5])
        if ended <= lo:
            break
        if ended < hi + MAX_GAME:
            return unsure(f"played around the change from {now[1]} to {row[1]}", now[0] if now[0] == row[0] else None)
        now = row
    return {"patch": now[0], "period": now[1], "uncertain": False, "why": ""}


def side(ended):
    """The period by the single cut time alone, for comparing with older counts. Not a stamp."""
    return [r[1] for r in TABLE if r is TABLE[0] or ended >= cut(*r[2:5])][-1]
