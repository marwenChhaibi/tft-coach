"""Unit costs, read from the end-of-game boards of your own recordings -> data/lab/costs.json."""
from __future__ import annotations

import collections
import json
from pathlib import Path

from tftcoach import metatft

SET = "TFTSet19"

# Other names of a unit that has a price: the same unit after it changed form.
FORMS = {"DA_SeraphineRisingStar19": "DA_Seraphine19_Indie", "DA_SeraphineSuperstar19": "DA_Seraphine19_Indie",
         "DA_SeraphineIndie19": "DA_Seraphine19_Indie", "DA_Ahri19": "DA_19_Ahri", "DA_Sona19_Heartsteel": "DA_Sona19",
         "DA_Sona19_KDA": "DA_Sona19", "DA_Sona19_IonicSpark": "DA_Sona19", "DA_Sona19_Pentakill": "DA_Sona19",
         "DA_Sona19_TrueDamage": "DA_Sona19"}
# On the board, but never bought: summons, dummies, instruments, idols.
FREE = ("DA_3StarPyke_InfernalIdol", "DA_Demonvision19_InfernalIdol", "DA_TrainingDummy", "DA_TheTower_TrainingDummy",
        "DA_VoidSpawn", "DA_19_Pentakill_Ghoul", "DA_19_Pentakill_Maiden", "DA_OceanSong19_Rainstick", "DA_OceanSong19_Maracas",
        "DA_OceanSong19_Bongos", "DA_OceanSong19_Panflute", "DA_OceanSong19_Steeldrum", "DA_OceanSong19_Ukelele")
# MetaTFT's damage list also names these, which are never on a board. A name nobody knows counts as a unit: the board then
# reads as short, never wrongly as complete.
NOT_UNITS = frozenset((*FREE, "DA_Pentakill19", "DA_KDA19", "DA_TheDrop", "DA_TheDropGold"))


def prices(cost):
    """The cost list with forms at the price of their unit and things nobody buys at 0. A unit still missing has no known
    price: the caller must stop, not count it as free."""
    return {**dict.fromkeys(FREE, 0), **{form: cost[unit] for form, unit in FORMS.items() if unit in cost}, **cost}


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
