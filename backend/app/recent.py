"""Games that are shown but never counted: normal games, and games only Riot knows (nothing was recorded).

Every average, trend and habit is made from ranked, recorded games. `?queues=all` adds these to the games list and to the
card's last game, each with `queue` ("ranked" or "normal") and `recorded`. A Riot-only game has the place, the final board,
the level and the last round; its `rounds` stay empty.
"""
from __future__ import annotations

import json

from tftcoach import metatft
from tftcoach.report import stage

NORMAL = "1090"
QUEUES = {metatft.RANKED: "ranked", NORMAL: "normal"}      # other modes (Hyper Roll, Double Up, events) stay out
# Riot's time is the end of the whole lobby, the recorder's is when you went out: 0 to 16 minutes apart in the games
# that have both.
EARLIER, LATER = 120, 1800


def split(timelines):
    """(counted, normal games)"""
    normal = [t for t in timelines if str(t.get("queue_type")) == NORMAL]
    return [t for t in timelines if str(t.get("queue_type")) != NORMAL], normal


def _last(t):
    return t["rounds"][-1]["round"] if t.get("rounds") else None


def _same(t, g):
    """A recording without Riot's match id is the same game when queue, place and last round agree at about the time."""
    gap = g["ended_at"] - (t.get("ended_at") or 0)
    return (str(t.get("queue_type")), t.get("placement"), _last(t)) == (g["queue_type"], g["placement"], g["last_round"]) \
        and -EARLIER <= gap <= LATER


def riot_only(rows, timelines):
    """rows: your own rows of `boards`. The games among them that no recorder has, in the shape of a timeline."""
    ids = {t["match_id"] for t in timelines}
    out = []
    for r in rows:
        if str(r["queue_id"]) not in QUEUES or r["match_id"] in ids or not r["game_datetime"]:
            continue
        g = {"match_id": r["match_id"], "ended_at": r["game_datetime"] / 1000, "placement": r["placement"],
             "queue_type": str(r["queue_id"]), "set_n": r["set_number"], "set_from": "riot", "source": "riot",
             "recorded": False, "rounds": [], "level": r["level"] or None,
             "last_round": stage(r["last_round"]) if r["last_round"] else None,
             "augments": json.loads(r["augments"] or "[]"),
             "final_board": [{"id": u["id"], "stars": u.get("tier") or 1, "items": u.get("items") or []}
                             for u in json.loads(r["units"] or "[]")]}
        if not any(_same(t, g) for t in timelines):
            out.append(g)
    return out


def carry(board):
    """The unit holding the most items on the final board (ties: more stars), as for a recorded game."""
    best = max(board or [], key=lambda u: (len(u["items"]), u["stars"]), default=None)
    return best["id"] if best and best["items"] else None
