"""Which exam paper a newer challenger game belongs to: A (the final exam) or B (kept closed to the bot for a later version).

    from tftlab import papers
    papers.paper(game_id)       "A" or "B"
    papers.split(game_ids)      {"A": [...], "B": [...]}, or everything in A when there are too few games

Fixed on 27 December 2026, before any game that ended on or after 26 December was opened for the exam. Do not change it: a
game must never move from one paper to the other. The paper comes from the id of the recording and nothing else, so nothing in
the game can influence it.

`split` wants every game that can be used: patch period 19.2b, certain period, ended from FROM on. Two recordings can come from one
lobby. If one is in A and the other in B, the one in B is left out of B; A never changes. That is done when the lists are made,
before any answer is read.

B is closed to the bot, not untouched: the rule tests, the leads and the fight test use the same games.
"""
from __future__ import annotations

import hashlib

from . import patches

SIGN = "tft-exam-papers-1"
FROM = patches.utc(2026, 12, 26)
ENOUGH = 2000                                               # fewer games than this: one paper


def paper(id_):
    if not isinstance(id_, str) or not id_.strip():
        raise ValueError("a game needs its id")
    return "AB"[hashlib.sha256(f"{SIGN}|{id_.strip().lower()}".encode()).digest()[0] % 2]


def split(ids):
    ids = sorted(ids)
    if len({i.strip().lower() for i in ids}) != len(ids):
        raise ValueError("a game is listed twice")
    if len(ids) < ENOUGH:
        return {"A": ids, "B": []}
    return {k: [i for i in ids if paper(i) == k] for k in "AB"}
