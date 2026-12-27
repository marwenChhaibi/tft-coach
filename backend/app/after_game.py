"""What Marwen notes after a finished game: the opening encounter and the augment taken at 2-1, 3-2 and 4-2.

No recording and no Riot answer holds these for Set 19. Every field can stay empty; an answer with nothing in it means
"skipped", so the game is not asked again. No win rate, no grade, no advice: names only.

The answers live in one file in the folder TFT_NOTES_DIR (compose: data/after-game, git-ignored). It is the only thing
the API writes. They are served to this PC only (see `local`), never through the optional public link.
Nothing is asked during a game: scripts/refresh.vbs leaves the file data/in-game while one runs (see `playing`).
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import two_habits

FILE = "answers.json"
IN_GAME = "in-game"
FRESH = 600                 # seconds the sign counts; the scheduled task renews it every 5 minutes
SAME_GAME = 600             # two games never end this close together
ROUNDS = ("2-1", "3-2", "4-2")
HOSTS = ("127.0.0.1", "localhost", "[::1]")
ENCOUNTERS = [
    {"group": "Gold, experience, rerolls", "names": [
        "Beat Drop", "Cheaper Levels", "Gold Subscription", "Reroll Subscription", "Scuttle Party"]},
    {"group": "Items and champions", "names": [
        "2 Cost Start", "3 Cost Start", "Completed Item Anvil", "Component Anvils", "Emblem Ensemble", "Gwen's Gifts",
        "Item Forge", "Lucky Treasure", "Star Attraction", "Superstar", "Upgraded Start"]},
    {"group": "Augments", "names": [
        "Augment Crescendo", "Golden Finale", "Golden Gala", "Golden Prelude", "Prismatic Finale", "Prismatic Opener",
        "Prismatic Party", "Prismatic Tour", "Scouting Party"]},
]
KNOWN = {n for g in ENCOUNTERS for n in g["names"]}
_lock = threading.Lock()


class Broken(Exception):
    """The answers file is there but cannot be read: never write over it."""


def local(host):
    """True when the page was opened on this PC. The public link arrives under its own host name."""
    return re.sub(r":\d+$", "", host or "").lower() in HOSTS


def playing(data_dir, last_ended, now=None):
    """A game runs now: a fresh sign, newer than the end of the newest finished game."""
    try:
        seen = (Path(data_dir) / IN_GAME).stat().st_mtime
    except OSError:
        return False
    now = time.time() if now is None else now
    return now - seen < FRESH and seen > last_ended


def augment_names(data_dir):
    """The current set's names, from Data Dragon's list (jobs/assets.py keeps it in data/assets/catalog.json)."""
    try:
        cat = json.loads((Path(data_dir) / "assets" / "catalog.json").read_text(encoding="utf-8"))
        return sorted({v["name"] for v in cat["dd"]["augment"].values() if v.get("name")}, key=str.lower)
    except (OSError, ValueError, KeyError):
        return []


def _read(folder):
    try:
        return json.loads((Path(folder) / FILE).read_text(encoding="utf-8"))["games"]
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Broken(str(e)) from e


def _key(saved, g):
    """The id this game's answer is kept under: its own, or the one the other recorder gave it. None = no answer."""
    if g["match_id"] in saved:
        return g["match_id"]
    return next((k for k, a in saved.items() if abs(a["ended"] - g["ended_ts"]) < SAME_GAME), None)


def _games(s):
    return list(reversed(two_habits.choose(s)[2]))


def _in_game(s):
    return playing(s.data_dir, max((g["ended_ts"] or 0 for g in s.shown), default=0))


def view(s, folder):
    busy, saved = _in_game(s), _read(folder)

    def row(g):
        a = saved.get(_key(saved, g))
        return {"match_id": g["match_id"], "ended_at": g["ended_at"], "placement": g["placement"],
                "answer": a and {"encounter": a["encounter"], "augments": a["augments"]}}

    return {"in_game": busy, "games": [] if busy else [row(g) for g in _games(s)], "rounds": ROUNDS,
            "encounters": ENCOUNTERS, "augments": augment_names(s.data_dir)}


def check(s, body):
    """The answer to keep; ValueError on anything that is not a listed name."""
    augments = body.get("augments") or {}
    if set(body) - {"encounter", "augments"} or not isinstance(augments, dict) or set(augments) - set(ROUNDS):
        raise ValueError("only an encounter and the augments of 2-1, 3-2 and 4-2")
    out = {"encounter": body.get("encounter") or None, "augments": {r: augments.get(r) or None for r in ROUNDS}}
    names = set(augment_names(s.data_dir))
    if out["encounter"] is not None and out["encounter"] not in list(KNOWN):
        raise ValueError("not an encounter of this set")
    for a in out["augments"].values():
        if a is not None and a not in list(names):
            raise ValueError("not an augment of this set")
    return out


def save(s, folder, match_id, body):
    """Keeps the answer. None: no such finished ranked game. PermissionError: a game is running."""
    if _in_game(s):
        raise PermissionError
    g = next((g for g in _games(s) if g["match_id"] == match_id), None)
    if g is None:
        return None
    answer = check(s, body)
    with _lock:
        saved = _read(folder)
        saved.pop(_key(saved, g), None)
        saved[match_id] = {"ended": g["ended_ts"], "noted": int(time.time()), **answer}
        path = Path(folder) / FILE
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"games": saved}, indent=1), encoding="utf-8")
        tmp.replace(path)
    return answer
