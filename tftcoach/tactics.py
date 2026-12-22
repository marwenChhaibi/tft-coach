"""Unit and item stats from tactics.tools, used to grade your final board.

tactics.tools publishes, for the last two days of ranked games at a rank and above, every unit's and
item's average place, top-4 rate and win rate, the five items most built on each unit, and the units
each item does best on. It is one JSON file per rank (about 60 kB), with no key and no public API
promise, so it is fetched at most every 12 hours, cached under data/tactics/, and every other command
reads the cache offline. Its ids are the same as MetaTFT's (DA_Jinx19, DA_InfinityEdge).
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

URL = "https://d3.tft.tools/stats2/general/{queue}/latest/{rank}"
RANKED = 1100
RANKS = {"master": 0, "diamond": 1, "emerald": 2, "platinum": 3, "gm": 4}
LABEL = {"master": "Master+", "diamond": "Diamond+", "emerald": "Emerald+", "platinum": "Platinum+", "gm": "GM+"}
MAX_AGE_H = 12
MATCH = 0.5          # share of a game's board units the stats must know before the game is graded


def _fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "tft-coach"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def path(data_dir, rank="diamond"):
    return Path(data_dir) / "tactics" / f"stats-{rank}.json"


def normalize(raw, rank, now):
    """Keep what the grades use, in a shape that does not depend on tactics.tools' field order."""
    units = {u: {"count": s.get("count"), "place": s.get("place"), "top4": s.get("top4"), "win": s.get("won"),
                 "top_items": s.get("topItems") or [], "three_count": s.get("starCount"),
                 "three_place": s.get("starPlace")}
             for u, s in (raw.get("units") or {}).items() if isinstance(s, dict)}
    items = {i["itemId"]: {"count": i.get("count"), "place": i.get("place"), "top4": i.get("top4"), "win": i.get("won"),
                           "users": {u: d for u, d in i.get("topUsers") or []}}
             for i in raw.get("items") or [] if isinstance(i, dict) and i.get("itemId")}
    traits = {t: {"count": s.get("count"), "place": s.get("place"), "top4": s.get("top4"), "win": s.get("won")}
              for t, s in (raw.get("traits") or {}).items() if isinstance(s, dict)}
    if not units or not items:
        raise ValueError("tactics.tools answered without unit or item stats")
    return {"source": "tactics.tools", "rank": rank, "label": LABEL[rank], "games": raw.get("totalEntries"),
            "updated": raw.get("lastUpdated"), "fetched_at": now, "units": units, "items": items,
            "traits": traits}


def refresh(data_dir, rank="diamond", max_age_h=MAX_AGE_H, fetch=_fetch, log=print, now=None):
    """Download the stats when the cache is older than max_age_h. A failed download keeps the cache."""
    now = time.time() if now is None else now
    p = path(data_dir, rank)
    old = load(data_dir, rank)
    if old and now - old.get("fetched_at", 0) < max_age_h * 3600:
        log(f"tactics.tools {LABEL[rank]} stats are {(now - old['fetched_at']) / 3600:.1f} h old, kept")
        return old
    try:
        stats = normalize(json.loads(fetch(URL.format(queue=RANKED, rank=RANKS[rank]))), rank, now)
    except Exception as exc:                 # offline, site change: never break the reports
        log(f"tactics.tools download failed ({exc}); " + ("keeping the cached stats" if old else "no stats yet"))
        return old
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(stats), encoding="utf-8")
    tmp.replace(p)
    log(f"tactics.tools {LABEL[rank]} stats: {len(stats['units'])} units, {len(stats['items'])} items "
        f"from {stats['games'] or '?'} boards")
    return stats


def load(data_dir, rank="diamond"):
    p = path(data_dir, rank)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _final_board(t):
    return next((r["board"] for r in reversed(t["rounds"]) if r.get("board")), [])


def _completed(items):
    return [i for i in items or [] if "Component" not in i]


def grade(t, stats):
    """Your final board against the stats: each unit's average place, and whether its items are
    among the five most built on it. None when the stats are for another set."""
    board = _final_board(t)
    if not stats or not board:
        return None
    units = stats["units"]
    known = sum(1 for u in board if u.get("name") in units)
    if known < MATCH * len(board):
        return None
    out = []
    for u in board:
        us = units.get(u.get("name"))
        top = (us or {}).get("top_items") or []
        items = [{"id": i, "place": (stats["items"].get(i) or {}).get("place"), "top": i in top,
                  "delta": (stats["items"].get(i) or {}).get("users", {}).get(u["name"])}
                 for i in _completed(u.get("items"))]
        three = u.get("stars") == 3 and us and (us.get("three_count") or 0) >= 30
        out.append({"id": u["name"], "stars": u.get("stars"), "items": items, "top_items": top[:5],
                    "place": (us["three_place"] if three else us["place"]) if us else None,
                    "three": bool(three)})
    out.sort(key=lambda x: (-len(x["items"]), x["place"] if x["place"] is not None else 9))
    carry = [i for x in out if len(x["items"]) >= 2 for i in x["items"]]
    placed = [x["place"] for x in out if x["place"] is not None]
    return {"label": stats["label"], "games": stats.get("games"), "updated": stats.get("updated"),
            "units": out, "board_place": sum(placed) / len(placed) if placed else None,
            "carry_items": len(carry), "carry_on_list": sum(1 for i in carry if i["top"])}


def across(pairs):
    """pairs: (timeline, grade or None). Share of carry items that are on the unit's most-built list,
    in top-4 games against the others."""
    split = {"top4": [0, 0, 0], "bottom4": [0, 0, 0]}          # on list, carry items, games
    for t, g in pairs:
        if not g or not g["carry_items"]:
            continue
        s = split["top4" if t["placement"] <= 4 else "bottom4"]
        s[0] += g["carry_on_list"]
        s[1] += g["carry_items"]
        s[2] += 1
    if not split["top4"][2] and not split["bottom4"][2]:
        return None
    label = next((g["label"] for _, g in pairs if g), "")
    return {"label": label, **{k: {"share": (v[0] / v[1]) if v[1] else None, "games": v[2]}
                               for k, v in split.items()}}
