"""Layer 4 input: round-by-round games from MetaTFT's local store.

MetaTFT (an Overwolf app) keeps every game it tracks in its browser-side
IndexedDB. Large values live as files in
%LOCALAPPDATA%\\Overwolf\\CefBrowserCache\\Default\\IndexedDB\\
overwolf-extension_<MetaTFT id>_0.indexeddb.blob\\1\\<xx>\\<n>, one file per game:
a snappy-compressed V8 structured clone holding one snapshot per round (your
gold, level, health, board, bench, rerolls), every lobby player's health and
level at the start and end of the round, and the end-of-game result. This module
decodes those files (read only, stdlib only) into the same timeline shape that
academy.replay produces, so rounds.py and report.py work on both sources.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

RANKED = "1100"
PASSIVE_XP = 2          # free XP per player round; buying XP gives 4


# ---- snappy (raw block format) ---------------------------------------------

def _varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        s += 7
        if not c & 0x80:
            return r, i


def unsnappy(b):
    n, i = _varint(b, 0)
    out = bytearray()
    while i < len(b):
        tag = b[i]
        i += 1
        kind = tag & 3
        if kind == 0:                                   # literal
            ln = tag >> 2
            if ln >= 60:
                nb = ln - 59
                ln = int.from_bytes(b[i:i + nb], "little")
                i += nb
            ln += 1
            out += b[i:i + ln]
            i += ln
            continue
        if kind == 1:
            ln, off = ((tag >> 2) & 7) + 4, ((tag >> 5) << 8) | b[i]
            i += 1
        elif kind == 2:
            ln, off = (tag >> 2) + 1, int.from_bytes(b[i:i + 2], "little")
            i += 2
        else:
            ln, off = (tag >> 2) + 1, int.from_bytes(b[i:i + 4], "little")
            i += 4
        if off <= 0 or off > len(out):
            raise ValueError("bad snappy offset")
        start = len(out) - off
        if off >= ln:
            out += out[start:start + ln]
        else:                                           # overlapping copy repeats the last `off` bytes
            pat = out[start:]
            out += (pat * (ln // off + 1))[:ln]
    if len(out) != n:
        raise ValueError(f"snappy length {len(out)} != {n}")
    return bytes(out)


# ---- V8 structured clone ------------------------------------------------------

class _Hole:
    pass


HOLE = _Hole()


class _V8:
    """Reader for the V8 ValueSerializer format (the subset plain JSON-like data uses)."""

    def __init__(self, b, i=0):
        self.b, self.i, self.ids = b, i, []

    def byte(self):
        c = self.b[self.i]
        self.i += 1
        return c

    def varint(self):
        v, self.i = _varint(self.b, self.i)
        return v

    def read(self):
        while True:
            t = self.byte()
            if t != 0:                       # 0x00 is alignment padding
                break
        c = chr(t)
        if c == "_":
            return None
        if c == "0":
            return None
        if c == "T":
            return True
        if c == "F":
            return False
        if c == "I":
            z = self.varint()
            return (z >> 1) ^ -(z & 1)
        if c == "U":
            return self.varint()
        if c == "N":
            v = struct.unpack_from("<d", self.b, self.i)[0]
            self.i += 8
            return int(v) if v.is_integer() and abs(v) < 2 ** 53 else v
        if c in '"cS':
            n = self.varint()
            raw = self.b[self.i:self.i + n]
            self.i += n
            return raw.decode({'"': "latin-1", "c": "utf-16-le", "S": "utf-8"}[c])
        if c == "^":
            return self.ids[self.varint()]
        if c == "o":
            obj = {}
            self.ids.append(obj)
            self._props(obj, "{")
            return obj
        if c == "A":
            n = self.varint()
            arr = []
            self.ids.append(arr)
            for _ in range(n):
                if self.b[self.i] == ord("-"):        # the_hole
                    self.i += 1
                    arr.append(None)
                else:
                    arr.append(self.read())
            extra = {}
            self._props(extra, "$")
            self.varint()
            return arr
        if c == "a":
            n = self.varint()
            arr = [None] * n
            self.ids.append(arr)
            extra = {}
            self._props(extra, "@")
            self.varint()
            for k, v in extra.items():
                if isinstance(k, int) and 0 <= k < n:
                    arr[k] = v
            return arr
        if c == "D":
            v = struct.unpack_from("<d", self.b, self.i)[0]
            self.i += 8
            self.ids.append(v)
            return v
        if c == "-":
            return None
        raise ValueError(f"unsupported V8 tag {c!r} at {self.i - 1}")

    def _props(self, obj, end):
        while True:
            while self.b[self.i] == 0:
                self.i += 1
            if self.b[self.i] == ord(end):
                self.i += 1
                self.varint()
                return
            k = self.read()
            obj[k] = self.read()


def decode(raw):
    """One IndexedDB blob file -> Python value."""
    b = bytes(raw)
    if b[:2] == b"\xff\x11":                    # Chromium IndexedDB wrapper
        b = unsnappy(b[3:]) if b[2] == 2 else b[3:]
    i = 0
    if b[0] == 0xFF:                            # Blink envelope: version, optional trailer offset
        _, j = _varint(b, 1)
        if b[j] == 0xFE:
            j += 1 + 8 + 4
        if b[j] == 0xFF:                        # otherwise b[0] was already the V8 header
            i = j
    if b[i] != 0xFF:
        raise ValueError("no V8 header")
    _, i = _varint(b, i + 1)
    return _V8(b, i).read()


# ---- games -> timelines -------------------------------------------------------

def _int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _total_xp(level, xp, cost):
    return sum(cost.get(lv, 0) for lv in range(1, level)) + (xp or 0)


def _jsonish(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return None
    return v


def _names(d):
    """{slot_1: {name}, ...} or {augment_1: {name}, ...} -> the non-empty names, in slot order."""
    d = _jsonish(d)
    if not isinstance(d, dict):
        return []
    out = []
    for k in sorted(d, key=lambda k: _int(str(k).rsplit("_", 1)[-1], 0)):
        n = (d[k] or {}).get("name") if isinstance(d[k], dict) else None
        if n:
            out.append(n)
    return out


def _augments(stages):
    """Per round label: (pick, final offers, offers rerolled away). Set 19 games carry none."""
    out, had, sets = {}, [], []
    for s in stages:
        lab = ((s.get("match_info") or {}).get("round_type") or {}).get("stage")
        hist = [x for x in (_names(h) for h in _jsonish(s.get("overwolf_augment_history")) or []) if x]
        if hist:
            sets = hist                       # the history restarts at every augment choice
        picked = _names((s.get("overwolf_augments") or {}).get("picked_augment"))
        new = [a for a in picked if a not in had]
        if lab and new and len(picked) > len(had):
            pick = new[-1]
            final = next((x for x in reversed(sets) if pick in x), sets[-1] if sets else [])
            seen = [a for x in sets for a in x]
            gone = [a for a in dict.fromkeys(seen) if a not in final]
            out[lab] = (pick, final, gone)
            had, sets = picked, []
    return out, had


def _piece(name, stars, items):
    """A unit in the board_players shape (name, level, item_1..3)."""
    return {"name": name, "level": stars, **{f"item_{i}": it for i, it in enumerate([x for x in items if x][:3], 1)}}


def _matchup_boards(stages, me):
    """Set 19 recordings have no board_players: per PVP round, your board and your opponent's
    (`matchup_boards`, the opponent named in match_info) -> {round: {name: units}}."""
    out = {}
    for s in stages:
        mb, mi = s.get("matchup_boards") or {}, s.get("match_info") or {}
        lab, foe = (mi.get("round_type") or {}).get("stage"), (mi.get("opponent") or {}).get("name")
        if not lab or not isinstance(mb, dict):
            continue
        for name, units in ((me, mb.get("player_board")), (foe, mb.get("opponent_board"))):
            if name and units:
                out.setdefault(lab, {})[name] = [_piece(x.get("unit"), _int(x.get("tier"), 1), x.get("items") or [])
                                                 for x in units if isinstance(x, dict) and x.get("unit")]
    return out


def _end_boards(eg):
    """Everyone's board when the game ended (end_game.players boardPieces), by name.
    Set 18 pieces carry no starLevel or itemNames, so those are left out."""
    out = {}
    for p in eg.get("players") or []:
        name, pieces = p.get("riotIdGameName") or p.get("summonerName"), p.get("boardPieces")
        if name and pieces:
            units = [_piece(x.get("championId"), _int(x.get("starLevel"), 1), x.get("itemNames") or [])
                     for x in pieces if isinstance(x, dict) and x.get("championId") and "starLevel" in x]
            if units:
                out[name] = units
    return out


def to_timeline(g):
    """One stored MetaTFT game -> the academy-style timeline (or None if unusable)."""
    me = g.get("summoner_name")
    stages = g.get("stage_data") or []
    if not me or not stages:
        return None
    eg = g.get("end_game") or {}
    cost = {}
    for s in stages:
        xp = (s.get("me") or {}).get("xp") or {}
        if xp.get("level") and xp.get("xp_max"):
            cost[xp["level"]] = xp["xp_max"]

    boards = {}
    for snap in g.get("board_players") or []:
        sg = snap.get("stage") or {}
        boards[f"{sg.get('stage_main')}-{sg.get('stage_sub')}"] = {
            p.get("summoner"): p.get("board") or [] for p in snap.get("board") or []}
    if not boards:
        boards = _matchup_boards(stages, me)

    augs, picked = _augments(stages)
    rounds, prev_xp, prev_gold, hp, last_odds = [], None, None, 100, None
    for s in stages:
        mi = s.get("match_info") or {}
        rt = mi.get("round_type") or {}
        lab = rt.get("stage")
        if not lab or any(r["round"] == lab for r in rounds):
            continue
        mine = s.get("me") or {}
        start = (s.get("round_start_health") or {}).get("player_status") or {}
        end = (s.get("roster") or {}).get("player_status") or {}
        xp = mine.get("xp") or {}
        level = xp.get("level") or (end.get(me) or {}).get("xp")
        hp_start = _int((start.get(me) or {}).get("health"), hp)
        hp_end = _int(mine.get("health"), _int((end.get(me) or {}).get("health"), hp_start))
        gold = _int(mine.get("gold"))
        total = _total_xp(level or 1, xp.get("current_xp"), cost)
        buys = 0
        if prev_xp is not None and level:
            buys = max(0, round((total - prev_xp - PASSIVE_XP) / 4))
        prev_xp = total if level else prev_xp
        units = (s.get("board") or {}).get("board_pieces") or {}
        board = [{"name": u.get("name"), "stars": _int(u.get("level"), 1),
                  "items": [u.get(f"item_{i}") for i in (1, 2, 3) if u.get(f"item_{i}")]}
                 for u in units.values() if isinstance(u, dict)]
        spare = s.get("bench")
        bench = None if not isinstance(spare, dict) else [
            {"name": u.get("name"), "stars": _int(u.get("level"), 1)}
            for u in (spare.get("bench_pieces") or {}).values() if isinstance(u, dict) and u.get("name")]
        oc = (mi.get("round_outcome") or {}).get(me) or {}
        outcome = oc.get("outcome") or None
        if outcome is None and rt.get("type") == "PVP":
            outcome = "defeat" if hp_end < hp_start else "victory"
        lobby = {n: {"hp": v.get("health"), "level": v.get("xp"), "rank": v.get("rank") or 0}
                 for n, v in end.items() if isinstance(v, dict)}
        shops, bought = [], []
        for sh in s.get("shops") or []:
            pieces = (sh or {}).get("shop_pieces") or {}
            slots = [pieces[k] if isinstance(pieces[k], dict) else {}
                     for k in sorted(pieces, key=lambda k: _int(str(k).rsplit("_", 1)[-1], 0))]
            shops.append([p.get("name") or None for p in slots])
            bought += [p["name"] for p in slots if p.get("bought") and p.get("name")]
        mine_items = next((p for p in s.get("item_bench") or [] if isinstance(p, dict) and p.get("summoner") == me), None)
        bench_items = None if mine_items is None else [
            (b.get("name"), _int(b.get("count"), 1)) for b in mine_items.get("bench_items") or [] if isinstance(b, dict)]
        act = s.get("actions") if isinstance(s.get("actions"), dict) else {}
        odds = s.get("winrate_info") if isinstance(s.get("winrate_info"), dict) else {}
        odds = odds.get("model_data") if isinstance(odds.get("model_data"), dict) else {}
        # MetaTFT's own chance, 0 to 1, that you win this fight. It leaves the last fight's number in place in rounds it
        # did not judge (every monster round, some fights), so a repeated number says nothing about this one.
        odds = _num(odds.get("prediction"))
        chance = odds if rt.get("type") == "PVP" and odds != last_odds else None
        last_odds = last_odds if odds is None else odds
        clicks = (_int(act.get("mouse_actions"), 0) + _int(act.get("keyboard_actions"), 0)) if act else None
        rounds.append({
            "round": lab, "kind": rt.get("type"), "type": rt.get("name"),
            "gold_start": prev_gold, "level_start": (start.get(me) or {}).get("xp"), "hp_start": hp_start,
            "fight_gold": gold, "fight_level": level, "units": len(board), "board": board,
            "xp": _int(xp.get("current_xp")), "xp_max": _int(xp.get("xp_max")), "bench": bench,
            "hp_end": hp_end, "outcome": outcome, "opponent": (mi.get("opponent") or {}).get("name"),
            "win_chance": chance,
            # the counter includes the free shop refresh every round
            "rolls": max(0, (_int(s.get("rerolls"), 0)) - 1), "xp_buys": buys, "gold_low": gold,
            "augment_offers": [], "augment_pick": None, "item_offers": [], "item_picks": [],
            "lobby": lobby, "bench_items": bench_items, "shops": shops, "bought": bought,
            # MetaTFT counts actions and active minutes from the start of its session, not the game
            "actions_total": clicks, "active_min": _num(act.get("aTime")) if act else None})
        if lab in augs:
            rounds[-1]["augment_pick"], rounds[-1]["augment_offers"], rounds[-1]["augment_rerolled"] = augs[lab]
        prev_gold, hp = gold, hp_end
    if not rounds:
        return None

    lp = eg.get("localPlayer") or {}
    place = lp.get("ffaStanding") or lp.get("rank")
    if not place:
        last = next((r["lobby"].get(me) for r in reversed(rounds) if me in r["lobby"]), {}) or {}
        place = last.get("rank") or None
    if not place:
        return None
    final = {p.get("riotIdGameName") or p.get("summonerName"): p.get("ffaStanding")
             for p in eg.get("players") or [] if p.get("ffaStanding")}
    tier = (g.get("summoner_info") or {}).get("tier")
    gid = eg.get("gameId")
    region = (g.get("summoner_info") or {}).get("platform_id") or "EUW1"
    return {"me": me, "tier": tier.title() if tier else None, "rounds": rounds,
            "augments": [a for a in lp.get("augments") or [] if a] or picked, "boards": boards,
            "game_id": gid, "match_id": f"{region}_{gid}" if gid else g.get("match_id"),
            "started_at": (g.get("datetime") or 0) / 1000 - (eg.get("gameLength") or 0),
            "ended_at": (g.get("datetime") or 0) / 1000, "placement": place,
            "queue_type": g.get("queue_id"), "set": g.get("set"), "recording": None,
            "final": final, "end_boards": _end_boards(eg), "source": "metatft"}


def load(path, queues=(RANKED,)):
    """Every usable game in a MetaTFT blob folder, deduplicated, oldest first."""
    root = Path(path)
    if not root.is_dir():
        raise FileNotFoundError(f"MetaTFT game store not found at {root}")
    best = {}
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        try:
            g = decode(f.read_bytes())
        except (ValueError, IndexError, UnicodeDecodeError, struct.error):
            continue
        if not isinstance(g, dict) or (queues and str(g.get("queue_id")) not in queues):
            continue
        t = to_timeline(g)
        if t is None:
            continue
        key = t["match_id"]
        if key not in best or len(t["rounds"]) > len(best[key]["rounds"]):
            best[key] = t
    games = sorted(best.values(), key=lambda t: t["ended_at"])
    # a game saved twice (once before Riot's game id was known) shows up close in time: keep the fuller one
    out = []
    for t in games:
        if out and abs(t["ended_at"] - out[-1]["ended_at"]) < 300:
            prev, has, had = out[-1], t["game_id"] is not None, out[-1]["game_id"] is not None
            if (has and not had) or (has == had and len(t["rounds"]) > len(prev["rounds"])):
                out[-1] = t
            continue
        out.append(t)
    return out
