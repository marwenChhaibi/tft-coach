"""Whether a game is open on this PC: "yes", "no" or "unknown".

The API runs in a container and cannot see the programs of the PC. scripts/game-look.vbs can: every 10 seconds it writes
one of the three words to data/game-look, asking only whether the game's program is running. Finished games, recordings
and the round of a game play no part. No file, an old file or any other content is "unknown", never "no".
"""
from __future__ import annotations

import time
from pathlib import Path

FILE = "game-look"
FRESH = 30                  # seconds: three looks missed in a row and nothing is known any more


def look(data_dir, now=None):
    path = Path(data_dir) / FILE
    for again in (True, True, False):
        try:
            age = (time.time() if now is None else now) - path.stat().st_mtime
            word = path.read_text(encoding="ascii").strip()
        except (OSError, ValueError):
            return "unknown"
        if word or not again:
            break
        time.sleep(0.02)    # caught between emptying the file and writing the word
    return word if word in ("yes", "no") and abs(age) <= FRESH else "unknown"
