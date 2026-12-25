"""Unit costs, read from the end-of-game boards of your own recordings -> data/lab/costs.json."""
from __future__ import annotations

import collections
import json
from pathlib import Path

from tftcoach import metatft

SET = "TFTSet19"


def path(data_dir):
    return Path(data_dir) / "lab" / "costs.json"


def load(data_dir):
    try:
        return json.loads(path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def counter():
    return collections.defaultdict(collections.Counter)


def add(seen, g):
    """Count one raw recording's {unit: cost} into `seen`."""
    if g.get("set") != SET:
        return
    eg = g.get("end_game") or {}
    for p in (eg.get("players") or []) + [eg.get("localPlayer") or {}]:
        for u in (p or {}).get("boardPieces") or []:
            if not isinstance(u, dict):
                continue
            name, price = u.get("championId") or u.get("championName"), metatft._int(u.get("price"))
            if name and price:
                seen[name][price] += 1


def save(data_dir, seen):
    out = {k: c.most_common(1)[0][0] for k, c in sorted(seen.items())}
    path(data_dir).parent.mkdir(parents=True, exist_ok=True)
    path(data_dir).write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out
