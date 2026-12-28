"""Which recordings come from one lobby. The rule written down on 28 December 2026, used by the gate 2 replay and the comp leads:

Two recordings are the same lobby when they ended at most 25 minutes apart and have at least six player names in common, the recording
player's included, OR when both hold the same fight (same round, same two boards) and ended at most an hour apart. If A and B
are the same lobby, and B and C are, all three are.

Names are read from the raw recording, only to compare them. They are never printed or stored.
The tests that were frozen or judged before that day keep the rule written in them; nothing here changes `stage1.lobbies`.
"""
from __future__ import annotations

import zlib

from . import exam, fights, stage1

NEAR, SHARED = 25 * 60, 6
HOUR = stage1.GAP


def names(data_dir, ids):
    """{game id: the names of its lobby}, without the games that have no names. A game whose raw file is gone or damaged counts
    as one of those: this runs after a one-time opening, and must not lose it to one bad file."""
    out = {}
    for i in ids:
        try:
            raw = fights._read_raw(data_dir, i)
            got = exam.lobby(raw) if raw else frozenset()
        except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError):
            got = frozenset()
        got = frozenset(n for n in got if n)
        if got:
            out[i] = got
    return out


def same(games, known):
    """{game id: lobby}. `known`: what `names` gave for these games."""
    lobby = stage1.lobbies(games)
    line = sorted((g for g in games if g["id"] in known), key=lambda g: g["ended"])
    for k, a in enumerate(line):
        for b in line[k + 1:]:
            if b["ended"] - a["ended"] > NEAR:
                break
            x, y = lobby[a["id"]], lobby[b["id"]]
            if x != y and len(known[a["id"]] & known[b["id"]]) >= SHARED:
                lobby = {i: x if v == y else v for i, v in lobby.items()}
    return lobby


def unseen(games, judged, known):
    """Ids of the `games` a judged fight model may learn from: not made by a judging player, not of the same lobby as such a
    recording, not without names and within an hour of one, and not within 25 minutes of a judged game that has no names."""
    every = list({g["id"]: g for g in [*games, *judged]}.values())
    who, ids = {g["player"] for g in judged}, {g["id"] for g in judged}
    lobby = same(every, known)
    theirs = [g for g in every if g["player"] in who or g["id"] in ids]
    met = {lobby[g["id"]] for g in theirs}

    def close(g):
        bare = g["id"] not in known and any(abs(g["ended"] - t["ended"]) <= HOUR for t in theirs)
        return bare or any(abs(g["ended"] - t["ended"]) <= NEAR for t in judged if t["id"] not in known)

    return {g["id"] for g in games if lobby[g["id"]] not in met and not close(g)}
