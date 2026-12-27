"""Comps from tactics.tools: about 35 groups of boards per rank, over the last two to three days.

One JSON file per rank (1 to 3 MB, no key, no public API promise), so it is asked at most every 12 hours
and cached under data/tactics/comps-{rank}.json. The answer also holds other players' names (`topPlayers`)
and empty augment lists. `clean` copies only the fields named here, so neither ever reaches the disk.

Reading the numbers:
- they are tactics.tools' own groups: never add or average them with MetaTFT's comps, show both side by side;
- compare items inside one comp and at the same number of items on the unit;
- the level a board ended on is not advice: boards that live longer also reach higher levels;
- `count` can differ by a board or two from the sum of the places (the site's own rounding).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

URL = "https://api.tft.tools/team-compositions/{rank}/latest"
RANKS = {"master": 0, "diamond": 1, "emerald": 2, "platinum": 3}
MAX_AGE_H = 12
MIN_COMPS = 10                      # fewer groups than this is a broken answer
MIN_CELL = 30                       # boards behind one item count
# plain numbers, and lists that hold only ids, dates, regions and numbers
KEEP = ("code", "count", "place", "top4", "win", "placementDistribution", "countNoSpat", "placeNoSpat",
        "countSingleSpat", "placeSingleSpat", "carryUnits", "starUnits", "itemDeltas", "unitItemCounts", "dateStats",
        "regionDateStats")
KEEP_ROWS = {"comps": ("units", "spatItems", "extraTraits", "count", "place", "top4", "win"),
             "lvl9Comps": ("units", "spatItems", "extraTraits", "count", "place", "top4", "win"),
             "unitItems": ("unitId", "itemId", "count", "place", "top4", "won"),
             "unitItemPairs": ("unitId", "items", "count", "place", "top4", "won")}


def path(data_dir, rank):
    return Path(data_dir) / "tactics" / f"comps-{rank}.json"


def load(data_dir, rank):
    try:
        return json.loads(path(data_dir, rank).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def clean(answer, rank, now):
    """The fields we use, and nothing else."""
    groups = []
    for g in answer.get("groups") or []:
        full = g.get("full") or {}
        if full.get("code") and full.get("count"):
            groups.append({**{k: full[k] for k in KEEP if k in full},
                           **{k: [{f: r[f] for f in fields if f in r} for r in full.get(k) or []]
                              for k, fields in KEEP_ROWS.items()}})
    if len(groups) < MIN_COMPS:
        raise ValueError(f"only {len(groups)} comps")
    return {"source": "tactics.tools", "rank": rank, "fetched_at": now, "count": answer.get("count"),
            "place": answer.get("place"), "groups": groups}


def refresh(data_dir, rank, fetch, log=print, now=None, max_age_h=MAX_AGE_H):
    """(comps, downloaded?). Asks the site only when the file is older than max_age_h. A failure is raised and
    the file on disk stays as it was."""
    now = time.time() if now is None else now
    old = load(data_dir, rank)
    if old and now - old["fetched_at"] < max_age_h * 3600:
        return old, False
    new = clean(fetch(URL.format(rank=RANKS[rank])), rank, now)
    p = path(data_dir, rank)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(new, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)
    log(f"tactics.tools comps, {rank} and up: {len(new['groups'])} comps from {new['count'] or 0:,} boards")
    return new, True


def _key(row):
    """A board as text: units, then the emblems on it and the traits they add. Repeats matter (two +1s)."""
    parts = ["+".join(sorted(row["units"]))]
    parts += [f"{word} {'+'.join(sorted(row[f]))}" for word, f in (("emblems", "spatItems"), ("extra", "extraTraits"))
              if row.get(f)]
    return ", ".join(parts)


def facts(s):
    """(facts, comps) for collect.store. Every kind starts with tt_, so no view can mix these groups with
    MetaTFT's comps. key = the group's code; top4 and win are shares."""
    out, comps = {}, []

    def add(kind, code, detail, n, avg, top4=None, win=None, places=None):
        if n:                       # the site repeats some boards word for word: one row each
            out[(kind, code, detail.lower())] = (kind, code, detail, n, avg, None if top4 is None else top4 / n,
                                                 None if win is None else win / n, places)

    groups = {}                     # the site can list a comp twice under one code: the one with more games counts
    for g in s["groups"]:
        if g["code"] not in groups or g["count"] > groups[g["code"]]["count"]:
            groups[g["code"]] = g
    for g in groups.values():
        code = g["code"]
        add("tt_comp", code, "", g["count"], g["place"], g.get("top4"), g.get("win"), g.get("placementDistribution"))
        for detail, n, avg in (("no emblem", "countNoSpat", "placeNoSpat"),
                               ("one emblem", "countSingleSpat", "placeSingleSpat")):
            add("tt_comp_emblems", code, detail, g.get(n), g.get(avg))
        for kind, rows in (("tt_comp_board", g["comps"]), ("tt_comp_board_9", g["lvl9Comps"])):
            for r in rows:
                add(kind, code, _key(r), r["count"], r["place"], r.get("top4"), r.get("win"))
        for r in g["unitItems"]:
            add("tt_comp_item", code, f"{r['unitId']} {r['itemId']}", r["count"], r["place"], r.get("top4"), r.get("won"))
        for r in g["unitItemPairs"]:
            add("tt_comp_item_pair", code, f"{r['unitId']} {'+'.join(sorted(r['items']))}", r["count"], r["place"],
                r.get("top4"), r.get("won"))
        for k, (n, avg) in (g.get("unitItemCounts") or {}).items():
            unit, _, held = k.rpartition("-")
            if n >= MIN_CELL:
                add("tt_comp_item_count", code, f"{unit} {held}", n, avg)
        boards = sorted(g["comps"], key=lambda r: -r["count"])
        carries = [u for u, _ in (g.get("carryUnits") or [])[:3]]
        comps.append((code, " + ".join(carries), boards[0]["units"] if boards else [], [], None, None,
                      {k: g.get(k) for k in ("carryUnits", "starUnits", "itemDeltas", "dateStats", "regionDateStats")}))
    return list(out.values()), comps


def set_number(s):
    nums = [int(m.group(1)) for g in s["groups"] if (m := re.search(r"TFTSet(\d+)", g["code"]))]
    return max(set(nums), key=nums.count) if nums else None


def days(s):
    """How many dates the comps cover; the first one is often a part of a day."""
    return len({d[0] for g in s["groups"] for d in g.get("dateStats") or []}) or None
