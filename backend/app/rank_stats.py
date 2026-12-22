"""GET /api/global/ranks: how every unit, item and trait finishes at each rank, from data/collect/collect.db
(written by tftcoach/collect.py, view `latest`). MetaTFT's counts only: sources are never added together.

`avg` is the average place of the boards that had it, so it says who has it as much as how good it is: expensive
units, late items and high trait steps are on boards that were already doing well. Compare like with like.
"""
from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from pathlib import Path

from .global_stats import MIN_RANK, RANKS, rank_group

KINDS = {"unit": "units", "item": "items", "trait": "traits"}
# Loose components, the game's own placeholder, items a trait or champion makes for itself, and one-champion
# traits (the same boards as the champion itself).
SKIP = re.compile(r"_Component_|CHANGEME|_UniqueItem$|^DA_Heavenscale19_(?!Emblem)|Trait_\d+$")
ARTIFACTS = {"DA_ZZRotPortal"}

EMPTY = {"set": None, "patch": None, "days": None, "source": "MetaTFT", "min_games": MIN_RANK, "boards": dict.fromkeys(KINDS.values(), 0),
         "ranks": [], "your_rank": None, "fetched_at": None, "units": [], "items": [], "traits": []}


def path(data_dir):
    return Path(data_dir) / "collect" / "collect.db"


def read(p):
    """The rows of the newest set. Read only; raises sqlite3.Error while the collector holds the file."""
    con = sqlite3.connect(f"{Path(p).resolve().as_uri()}?mode=ro", uri=True, timeout=2)
    con.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT kind, key, rank, n, avg, top4, win, boards, days, set_number, patch, fetched_at FROM latest"
            " WHERE source='metatft' AND kind IN ('unit', 'item', 'trait') AND n > 0")]
    finally:
        con.close()
    newest = max((r["set_number"] or 0 for r in rows), default=0)
    return [r for r in rows if (r["set_number"] or 0) == newest]


def item_group(i):
    if i.endswith("_Emblem"):
        return "emblem"
    if "Artifact_" in i or i in ARTIFACTS:
        return "artifact"
    if i.endswith("Radiant"):
        return "radiant"
    return "tactician" if "Tacticians" in i else "normal"


def _merge(rows, boards):
    """One line for a group of ranks, each rank weighted by its own count."""
    n = sum(r["n"] for r in rows)
    out = {"games": n, "per_board": round(n / boards, 4), "avg": None, "top4": None, "win": None}
    if n >= MIN_RANK:
        for k, digits in (("avg", 2), ("top4", 3), ("win", 3)):
            out[k] = round(sum(r["n"] * r[k] for r in rows) / n, digits)
    return out


def view(rows, named, tier=None, breakpoints=None):
    """named(kind, id) = display data; breakpoints = {trait: [(units, style)]} learned from Riot boards."""
    if not rows:
        return EMPTY
    breakpoints = breakpoints or {}
    groups = [(k, tiers) for k, _, tiers in RANKS] + [("all", ("ALL",))]
    boards = defaultdict(dict)                                  # kind -> tier -> boards looked at
    per = {k: defaultdict(list) for k in KINDS}
    for r in rows:
        boards[r["kind"]][r["rank"]] = r["boards"] or 0
        if not SKIP.search(r["key"]) and (r["kind"] != "trait" or re.search(r"_[1-9]\d*$", r["key"])):
            per[r["kind"]][r["key"]].append(r)
    total = {k: {g: sum(boards[k].get(t, 0) for t in tiers) for g, tiers in groups} for k in KINDS}

    out = {}
    for kind, name in KINDS.items():
        steps = defaultdict(int)
        if kind == "trait":
            for key in per[kind]:
                base, step = key.rsplit("_", 1)
                steps[base] = max(steps[base], int(step))
        lines = []
        for key, rs in per[kind].items():
            at = {}
            for g, tiers in groups:
                got = [r for r in rs if r["rank"] in tiers]
                if got and total[kind][g]:
                    at[g] = _merge(got, total[kind][g])
            row = {"key": key, "at": at}
            if kind == "trait":
                base, step = key.rsplit("_", 1)
                bp = breakpoints.get(base) or []
                # Only when both sources know the same number of steps is step 2 surely the second breakpoint.
                units, style = bp[int(step) - 1] if len(bp) == steps[base] else (None, None)
                row.update(named(kind, base), step=int(step), steps=steps[base], units=units, style=style)
            else:
                row.update(named(kind, key))
            if kind == "item":
                row["group"] = item_group(key)
            lines.append(row)
        out[name] = sorted(lines, key=lambda r: -r["at"].get("all", {}).get("games", 0))

    def counted(g):                                         # each kind is counted on its own number of boards
        return {name: total[kind][g] for kind, name in KINDS.items()}
    ranks = [{"id": k, "label": label, "boards": counted(k)} for k, label, _ in RANKS if any(counted(k).values())]
    mine, one = rank_group(tier), rows[0]
    return {"set": one["set_number"], "patch": one["patch"], "days": one["days"], "source": "MetaTFT",
            "min_games": MIN_RANK, "boards": counted("all"), "ranks": ranks,
            "your_rank": mine if any(r["id"] == mine for r in ranks) else None,
            "fetched_at": min(r["fetched_at"] for r in rows), **out}
