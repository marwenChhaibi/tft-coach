"""Turn one player's end-of-game data into a flat 'board' record."""
from __future__ import annotations

import re

_RELEASE = re.compile(r"<Releases/(\d+)\.(\d+)>")
_VERSION = re.compile(r"Version (\d+)\.(\d+)")


def parse_patch(game_version):
    m = _RELEASE.search(game_version or "") or _VERSION.search(game_version or "")
    return f"{int(m.group(1))}.{int(m.group(2))}" if m else "unknown"


def unit_items(unit):
    return list(unit.get("itemNames") or [])


def pick_carry(units):
    """The carry is the unit holding the most items; ties go to higher star, then cost."""
    if not units:
        return None
    return max(units, key=lambda u: (len(unit_items(u)), u.get("tier", 1), u.get("rarity", 0)))


def top_trait(traits):
    """The comp's main trait: the active non-unique trait with the most units."""
    active = [t for t in traits or [] if t.get("tier_current", 0) > 0]
    multi = [t for t in active if t.get("tier_total", 2) > 1] or active
    if not multi:
        return None
    return max(multi, key=lambda t: (t.get("num_units", 0), t.get("style", 0)))["name"]


def board_from_participant(match, p):
    info = match["info"]
    carry = pick_carry(p.get("units", []))
    return {
        "match_id": match["metadata"]["match_id"],
        "puuid": p["puuid"],
        "patch": parse_patch(info.get("game_version")),
        "set_number": info.get("tft_set_number"),
        "queue_id": info.get("queue_id", info.get("queueId")),
        "game_datetime": info.get("game_datetime"),
        "placement": p["placement"],
        "level": p.get("level", 0),
        "gold_left": p.get("gold_left", 0),
        "last_round": p.get("last_round", 0),
        "damage": p.get("total_damage_to_players", 0),
        "carry": carry["character_id"] if carry else None,
        "carry_tier": carry.get("tier", 1) if carry else None,
        "carry_items": unit_items(carry) if carry else [],
        "top_trait": top_trait(p.get("traits")),
        "augments": list(p.get("augments") or []),
        "units": [{"id": u["character_id"], "tier": u.get("tier", 1), "items": unit_items(u)}
                  for u in p.get("units", [])],
        "traits": [{"name": t["name"], "num_units": t.get("num_units", 0), "style": t.get("style", 0)}
                   for t in p.get("traits", []) if t.get("tier_current", 0) > 0],
    }
