"""Layer 4 input: round-by-round game timelines from the TFTAcademy desktop app.

TFTAcademy (an Overwolf/Electron app) logs every game it sees into a local
SQLite file, %APPDATA%\\TFTAcademy\\tft-events.db: your gold, XP, health, shop,
board, bench items and augment picks, plus every lobby player's health, level
and final rank, round by round. This module replays those events into one
record per round. The original file is never opened: it is copied first,
together with its -wal file (unmerged writes live there), and the copy is read.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

SOLD = "Sold"
ROLL_SLOTS = 3   # a mid-round shop change of >= this many slots is a reroll


def copy_and_open(path):
    """Copy the db (+ -wal/-shm) to a temp dir; return (connection, tempdir)."""
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(f"TFTAcademy database not found at {src}")
    tmp = tempfile.TemporaryDirectory(prefix="tftacademy-")
    for suffix in ("", "-wal", "-shm"):
        f = src.with_name(src.name + suffix)
        if f.exists():
            shutil.copyfile(f, Path(tmp.name) / (src.name + suffix))
    return sqlite3.connect(Path(tmp.name) / src.name), tmp


def load(path):
    """All finished games in the file, each replayed into a timeline (oldest first)."""
    conn, tmp = copy_and_open(path)
    try:
        games = conn.execute(
            "select id, match_id, started_at, ended_at, final_placement, queue_type, "
            "recording_file_path from games where final_placement is not null "
            "order by started_at").fetchall()
        out = []
        for gid, mid, start, end, place, queue, rec in games:
            events = conn.execute(
                "select key, round, data from events where game_id = ? order by id", (gid,)).fetchall()
            t = replay(events)
            t.update(game_id=gid, match_id=mid or gid, started_at=start, ended_at=end,
                     placement=place, queue_type=queue, recording=rec)
            finish_lobby(t)
            out.append(t)
        return out
    finally:
        conn.close()
        tmp.cleanup()


def _json(data):
    if data is None:
        return None
    try:
        return json.loads(data)
    except (TypeError, ValueError):
        return data


def _new_round(label, kind, rtype, st):
    return {"round": label, "kind": kind, "type": rtype,
            "gold_start": st["gold"], "level_start": st["level"], "hp_start": st["hp"],
            "fight_gold": None, "fight_level": None, "units": None, "board": [],
            "hp_end": st["hp"], "outcome": None, "opponent": None,
            "rolls": 0, "xp_buys": 0, "gold_low": st["gold"],
            "augment_offers": [], "augment_pick": None, "item_offers": [], "item_picks": [],
            "lobby": {}, "bench_items": None, "shops": [], "bought": []}


def replay(events):
    """Turn the ordered (key, round, data) events of one game into round records."""
    st = {"gold": 0, "level": 1, "xp": 0, "hp": 100, "board": {}, "shop": None, "phase": "plan",
          "picks": [], "me": None}
    rounds, order, raw_item_bench, boards, tier = {}, [], {}, {}, None
    cur = None

    def R():
        nonlocal cur
        if cur is None:                       # events before the first round_type
            cur = _new_round("1-1", "PVE", "Encounter", st)
            rounds["1-1"] = cur
            order.append("1-1")
        return cur

    for key, label, data in events:
        d = _json(data)
        if key == "round_type" and isinstance(d, dict):
            lab = d.get("stage") or label
            if cur is not None:
                cur["hp_end"] = st["hp"]
            if lab not in rounds:
                rounds[lab] = _new_round(lab, d.get("name"), d.get("type"), st)
                order.append(lab)
            cur = rounds[lab]
            st["phase"] = "transition" if d.get("name") == "Carousel" else "plan"
        elif key == "gold" and isinstance(d, int):
            st["gold"] = d
            if st["phase"] == "plan":
                r = R()
                r["gold_low"] = d if r["gold_low"] is None else min(r["gold_low"], d)
        elif key == "xp" and isinstance(d, dict):
            lvl, xp = d.get("level", st["level"]), d.get("current_xp", 0)
            if st["phase"] == "plan" and (lvl > st["level"] or (lvl == st["level"] and xp > st["xp"])):
                R()["xp_buys"] += 1
            st["level"], st["xp"] = lvl, xp
        elif key == "health" and isinstance(d, int):
            st["hp"] = d
        elif key == "board_pieces" and isinstance(d, dict):
            st["board"] = d
        elif key == "shop_pieces" and isinstance(d, dict):
            names = [v.get("name") for _, v in sorted(d.items())]
            prev = st["shop"]
            fresh = False
            if prev and st["phase"] == "plan" and len(prev) == len(names):
                changed = sum(1 for a, b in zip(prev, names) if b != a and b != SOLD)
                if changed >= ROLL_SLOTS:
                    R()["rolls"] += 1
                    fresh = True
                else:   # a slot that turns "Sold" is a unit you bought
                    R()["bought"] += [a for a, b in zip(prev, names) if b == SOLD and a and a != SOLD]
            if st["phase"] == "plan" and (fresh or not R()["shops"]) and SOLD not in names:
                R()["shops"].append(names)
            st["shop"] = names
        elif key == "battle_start":
            r = R()
            st["phase"] = "fight"
            r["fight_gold"], r["fight_level"] = st["gold"], st["level"]
            r["board"] = [{"name": u.get("name"), "stars": int(u.get("level") or 1),
                           "items": [u.get(f"item_{i}") for i in (1, 2, 3) if u.get(f"item_{i}")]}
                          for u in st["board"].values() if isinstance(u, dict)]
            r["units"] = len(r["board"])
        elif key == "round_end":
            R()["hp_end"] = st["hp"]
            st["phase"] = "transition"
        elif key == "round_outcome" and isinstance(d, dict):
            if st["me"] and st["me"] in d:
                R()["outcome"] = d[st["me"]].get("outcome")
            else:
                R()["_outcomes"] = d
        elif key == "opponent" and isinstance(d, dict):
            R()["opponent"] = d.get("name")
        elif key == "player_status" and isinstance(d, dict):
            lobby = {}
            for name, v in d.items():
                lobby[name] = {"hp": v.get("health"), "level": v.get("xp"), "rank": v.get("rank") or 0}
                if v.get("localplayer"):
                    st["me"] = name
            R()["lobby"] = lobby
        elif key == "me" and isinstance(d, dict):     # augment offer (changes on reroll)
            r = R()
            for i in (1, 2, 3):
                n = (d.get(f"augment_{i}") or {}).get("name")
                if n and n not in r["augment_offers"]:
                    r["augment_offers"].append(n)
        elif key == "picked_augment" and isinstance(d, dict):
            picks = [v.get("name") for _, v in sorted(d.items()) if v.get("name")]
            new = [p for p in picks if p not in st["picks"]]
            if new:
                R()["augment_pick"] = new[-1]
            st["picks"] = picks
        elif key == "item_select" and isinstance(d, dict) and d:
            R()["item_offers"].append([v.get("name") for _, v in sorted(d.items())])
        elif key == "picked_item" and isinstance(d, str):
            R()["item_picks"].append(d)
        elif key == "item_bench" and isinstance(d, list):
            raw_item_bench[cur["round"] if cur else "1-1"] = d
        elif key == "board_players" and isinstance(d, list):
            for s in d:
                sg = s.get("stage") or {}
                boards[f"{sg.get('stage_main')}-{sg.get('stage_sub')}"] = {
                    p.get("summoner"): p.get("board") or [] for p in s.get("board") or []}
        elif key == "player_rank" and isinstance(d, dict) and d.get("tier"):
            tier = f"{d['tier'].title()} {d.get('division', '')}".strip()
    if cur is not None and cur["outcome"] is None:
        cur["hp_end"] = st["hp"]

    me = st["me"]
    for lab in order:
        r = rounds[lab]
        oc = r.pop("_outcomes", None)
        if oc and me in oc and r["outcome"] is None:
            r["outcome"] = oc[me].get("outcome")
        if r["outcome"] is None and r["hp_end"] is not None and r["hp_start"] and r["fight_level"] is not None:
            # the feed sometimes skips the result; a lost fight always costs health, a won PvP fight never does
            if r["hp_end"] < r["hp_start"]:
                r["outcome"] = "defeat"
            elif r["kind"] == "PVP":
                r["outcome"] = "victory"
        snap = boards.get(lab, {}).get(me)
        if snap is not None and r["fight_level"] is not None:
            r["units"] = len(snap)      # the live board feed misses summons and transformed units
        bench = raw_item_bench.get(lab)
        if bench is not None:
            mine = next((p for p in bench if p.get("summoner") == me), None)
            if mine is not None:
                r["bench_items"] = [(i.get("name"), i.get("count", 1)) for i in mine.get("bench_items") or []]
    return {"me": me, "tier": tier, "rounds": [rounds[lab] for lab in order],
            "augments": list(st["picks"]), "boards": boards}


def finish_lobby(t):
    """Final placement of every lobby player (eliminated ranks, survivors by HP)."""
    last = next((r["lobby"] for r in reversed(t["rounds"]) if r["lobby"]), {})
    final = {n: v["rank"] for n, v in last.items() if v["rank"]}
    if t["me"] and t.get("placement"):
        final[t["me"]] = t["placement"]
    free = sorted(set(range(1, len(last) + 1)) - set(final.values()))
    alive = sorted((n for n in last if n not in final), key=lambda n: -(last[n]["hp"] or 0))
    for n, place in zip(alive, free):
        final[n] = place
    t["final"] = final


def round_key(label):
    a, _, b = label.partition("-")
    try:
        return (int(a), int(b))
    except ValueError:
        return (99, 99)


def benchmark(timelines):
    """Per round label: level and HP of players who finished top 4 (you excluded), alive then."""
    acc = {}
    for t in timelines:
        top4 = {n for n, p in t["final"].items() if p <= 4 and n != t["me"]}
        for r in t["rounds"]:
            for n, v in r["lobby"].items():
                if n in top4 and (v["hp"] or 0) > 0 and v["level"]:
                    a = acc.setdefault(r["round"], {"level": [], "hp": []})
                    a["level"].append(v["level"])
                    a["hp"].append(v["hp"])
    return {lab: {"level": sum(a["level"]) / len(a["level"]), "hp": sum(a["hp"]) / len(a["hp"]),
                  "n": len(a["level"])} for lab, a in acc.items()}
