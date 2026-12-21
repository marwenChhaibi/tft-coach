"""Synthetic games and a synthetic data/ folder for the API tests (no recorder, no network)."""
from __future__ import annotations

import json
import random
from pathlib import Path

from tftcoach import academy, challengers, metatft
from tftcoach.db import DB

from app import loader

DAY = 86400
T0 = 1_797_000_000          # 2026-12-13 or so
LABELS = ["1-1", "1-2", "1-3", "1-4", "2-1", "2-2", "2-3", "2-5", "2-6", "3-1", "3-2", "3-3", "3-5",
          "4-1", "4-2"]
PLAYERS = ["Me", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]

# Set 19: three traits. Alpha = A, B, C (2 / 3 / 4 breakpoints, 4 needs an emblem or a 4th unit);
# Beta = C, D, E (2 / 4); Solo = F (1, a one-unit trait).
S19_TRAITS = {"TFT19_Alpha": ({"DA_A19", "DA_B19", "DA_C19", "DA_G19"}, [(2, 1), (3, 3), (4, 4)]),
              "TFT19_Beta": ({"DA_C19", "DA_D19", "DA_E19"}, [(2, 1), (3, 3)]),
              "TFT19_Solo": ({"DA_F19"}, [(1, 4)])}
S19_UNITS = ["DA_A19", "DA_B19", "DA_C19", "DA_D19", "DA_E19", "DA_F19", "DA_G19", "DA_H19"]


def riot_traits(ids, items_by_unit=None):
    out = []
    for t, (members, bps) in S19_TRAITS.items():
        n = len(set(ids) & members)
        n += sum(1 for its in (items_by_unit or {}).values() for i in its if i == f"{t}_EmblemItem")
        reached = [b for b in bps if b[0] <= n]
        if reached:
            out.append({"name": t, "num_units": n, "style": reached[-1][1]})
    return out


def write_tft_db(path, mine=()):
    """tft.db with 300 random Set 19 boards plus a Riot row for each (match_id, placement, augments)."""
    db = DB(path)
    rnd = random.Random(3)
    rows = []
    for k in range(300):
        ids = rnd.sample(S19_UNITS, rnd.randint(3, 7))
        rows.append((f"EUW1_{9000 + k // 8}", f"p{k}", ids, {}, [], 1 + k % 8))
    for match_id, placement, ids, augs in mine:
        rows.append((match_id, "me", ids, {}, augs, placement))
    with db.conn:
        for r in rows:
            match_id, puuid, ids, items, augs = r[:5]
            placement = r[5]
            units = [{"id": u, "tier": 1, "items": items.get(u, [])} for u in ids]
            db.conn.execute(
                "INSERT INTO boards(match_id, puuid, patch, set_number, queue_id, game_datetime, placement,"
                " level, units, traits, augments) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (match_id, puuid, "16.24", 19, 1100, T0 * 1000, placement, 8, json.dumps(units),
                 json.dumps(riot_traits(ids, items)), json.dumps(augs)))
    db.conn.close()


def stage(label, level, hp, rank, board, rerolls=1):
    pieces = {f"c{i}": {"name": u, "level": str(s), **{f"item_{j + 1}": it for j, it in enumerate(items)}}
              for i, (u, s, items) in enumerate(board)}
    roster = {p: {"health": hp if p == "Me" else 60 + 5 * i, "xp": level + (i % 2), "rank": 0}
              for i, p in enumerate(PLAYERS)}
    roster["Me"]["rank"] = rank
    return {"match_info": {"round_type": {"stage": label, "type": "PVP", "name": "x"}},
            "me": {"gold": "30", "health": str(hp), "xp": {"level": level, "current_xp": 0, "xp_max": 10}},
            "board": {"board_pieces": pieces},
            "roster": {"player_status": roster},
            "round_start_health": {"player_status": {"Me": {"health": hp, "xp": level}}},
            "rerolls": rerolls}


def game(match_id, place, ended, set_name, board, final_board=None, augments=None, level=7):
    """A MetaTFT-like recording -> timeline, the way loader.load_metatft makes it."""
    st = [stage(lab, level if lab >= "3" else 4, 100 - 4 * i, 0, board) for i, lab in enumerate(LABELS)]
    st[-1]["roster"]["player_status"]["Me"]["rank"] = place
    g = {"summoner_name": "Me", "queue_id": "1100", "set": set_name, "datetime": ended * 1000,
         "match_id": match_id, "stage_data": st,
         "end_game": {"localPlayer": {"ffaStanding": place, "augments": augments or [],
                                      "boardPieces": final_board or []}}}
    t = metatft.to_timeline(g)
    t["final_board"] = loader._eog_board(g)
    academy.finish_lobby(t)
    return t


def piece(uid, stars=2, items=(), price=1):
    return {"championId": uid, "starLevel": stars, "itemNames": list(items), "price": price}


IE = "TFT_Item_InfinityEdge"
GS = "TFT_Item_GuinsoosRageblade"


def games():
    """6 Set 19 games (two comps), 2 games with no set whose units say Set 18, 1 with no clue at all."""
    out = []
    ab = [("DA_A19", 2, [IE, GS]), ("DA_B19", 2, []), ("DA_C19", 1, [])]
    ab_end = [piece("DA_A19", 2, [IE, GS], 4), piece("DA_B19", 2, [], 2), piece("DA_C19", 1, [], 3),
              piece("DA_F19", 1, [], 5)]
    de = [("DA_D19", 2, [IE]), ("DA_E19", 2, []), ("DA_C19", 1, [])]
    # round boards may still use the old id (DA_18_D), as MetaTFT does after a set change
    de_rounds = [("DA_18_D", 2, [IE, GS]), ("DA_E19", 2, []), ("DA_C19", 1, [])]
    de_end = [piece("DA_D19", 2, [IE, GS], 4), piece("DA_E19", 2, [], 1), piece("DA_C19", 1, [], 3)]
    for k, place in enumerate([1, 3, 5]):
        out.append(game(f"EUW1_{100 + k}", place, T0 + k * DAY, "TFTSet19", ab, ab_end,
                        augments=["TFT19_Augment_Speed"]))
    for k, place in enumerate([2, 6, 8]):
        out.append(game(f"EUW1_{200 + k}", place, T0 + k * DAY + 3600, "TFTSet19", de_rounds, de_end))
    s18 = [("DA_18_Ezreal", 2, [IE, GS]), ("DA_Elderwood18_Lifeblossom", 1, [])]
    for k, place in enumerate([4, 7]):
        t = game(f"academy-{k}", place, T0 - 90 * DAY + k * DAY, None, s18)
        t.pop("source", None)
        t["final_board"] = None
        out.append(t)
    t = game("academy-x", 5, T0 - 89 * DAY + 600, None, [("Mystery", 1, [])])
    t.pop("source", None)
    t["final_board"] = None
    out.append(t)
    loader.assign_sets(out)
    out.sort(key=loader.when)
    return out


def data_dir(root, timelines):
    """data/ with tft.db (one of my games has a Riot row), challengers, a debrief, reports."""
    d = Path(root)
    (d / "challengers").mkdir(parents=True)
    (d / "debriefs").mkdir()
    (d / "reports").mkdir()
    write_tft_db(d / "tft.db", mine=[("EUW1_200", 2, ["DA_D19", "DA_E19", "DA_C19"], ["TFT19_Augment_Riot"])])
    store = {"games": {}, "_meta": {"fetched_at": T0 + 5 * DAY}}
    for k in range(4):
        t = game(f"KR_{k}", 1 + k, T0 + DAY + k * 60, "TFTSet19", [("DA_A19", 2, [IE, GS])])
        store["games"][f"g{k}"] = {**challengers.compact(t), "set": "TFTSet19"}
    store["games"]["old"] = {"player": "X", "placement": 1, "ended_at": T0 - 90 * DAY, "carry": "DA_18_Ezreal",
                             "rounds": [], "set": "TFTSet18"}
    (d / "challengers" / "games.json").write_text(json.dumps(store), encoding="utf-8")
    (d / "debriefs" / "EUW1_100.json").write_text(json.dumps({"text": "Good game.", "model": "m"}), encoding="utf-8")
    (d / "reports" / "moments.json").write_text(json.dumps([{"kind": "moment", "title": "Roll now?"}]),
                                                encoding="utf-8")
    for kind, ids in ICONS.items():
        (d / "assets" / kind).mkdir(parents=True)
        for i in ids:
            (d / "assets" / kind / f"{i}.png").write_bytes(PNG)
    (d / "profile").mkdir()
    (d / "profile" / "rank.json").write_text(json.dumps(
        {"riot_id": "Me#EUW", "region": "EUW1", "rank": {"tier": "GOLD", "division": "II", "lp": 40, "wins": 9,
                                                         "losses": 30},
         "rank_at": T0 + 5 * DAY, "checked_at": T0 + 6 * DAY, "error": "Riot key missing, rejected or expired"}),
        encoding="utf-8")
    return d


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16
ICONS = {"unit": ["DA_A19", "DA_D19"], "item": [IE], "trait": ["TFT19_Alpha"], "augment": ["TFT19_Augment_Speed"]}
