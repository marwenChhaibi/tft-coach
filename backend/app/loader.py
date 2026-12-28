"""Read Marwen's games from the recorders (read-only) and give each one a set number.

Same sources as `tft-coach rounds` (TFTAcademy's tft-events.db and MetaTFT's IndexedDB blob folder),
decoded with the tftcoach parsers. MetaTFT games are read with a small copy of `metatft.load` that also
keeps the end-of-game board Riot sends (`end_game.localPlayer.boardPieces`): it has the unit ids the
game itself uses (`DA_Kennen19`, where the round snapshots sometimes still say `DA_18_Kennen`) and
each unit's cost (`price`).

Set of a game: MetaTFT writes it (`TFTSet19`). TFTAcademy does not, so for those games the set is the
set number most unit ids on the game's boards carry (`DA_18_Ezreal`, `DA_Lucian19`,
`DA_Elderwood18_Lifeblossom`). When no unit id carries one, the set is the one of the nearest game by
end time that has a set.
"""
from __future__ import annotations

import re
import struct
from collections import Counter
from pathlib import Path

from tftcoach import academy, metatft

_SET_ID = re.compile(r"^(?:DA|TFT)_?(\d+)_|(?<=[A-Za-z])(\d+)(?:_|$)")
_ALIAS = re.compile(r"^DA_(\d+)_(\w+)$")


def set_of_label(label):
    """'TFTSet19' -> 19; None when it has no number."""
    m = re.search(r"(\d+)", str(label or ""))
    return int(m.group(1)) if m else None


def unit_set(unit_id):
    """The set number an id carries: DA_18_Ezreal -> 18, DA_Lucian19 -> 19, DA_Elderwood18_X -> 18."""
    m = _SET_ID.search(unit_id or "")
    if not m:
        return None
    n = int(m.group(1) or m.group(2))
    return n if 1 <= n <= 99 else None


def _ids(t):
    ids = [u.get("name") for r in t.get("rounds") or [] for u in r.get("board") or []]
    ids += [u.get("id") for u in t.get("final_board") or []]
    return [i for i in ids if i]


def guess_set(t):
    votes = Counter(s for s in map(unit_set, _ids(t)) if s)
    return votes.most_common(1)[0][0] if votes else None


def assign_sets(games):
    """Set number on every game: the recorder's label, else unit ids, else the nearest dated game.
    Writes t['set_n'] and t['set_from'] ('recorder', 'units' or 'date')."""
    for t in games:
        n = set_of_label(t.get("set"))
        if n:
            t["set_n"], t["set_from"] = n, "recorder"
        else:
            n = guess_set(t)
            t["set_n"], t["set_from"] = (n, "units") if n else (None, None)
    dated = [(when(t), t["set_n"]) for t in games if t["set_n"] and when(t)]
    for t in games:
        if t["set_n"] is None and dated:
            w = when(t) or 0
            t["set_n"] = min(dated, key=lambda d: abs(d[0] - w))[1]
            t["set_from"] = "date"
    return games


def when(t):
    return t.get("ended_at") or t.get("started_at") or 0


def normalize_unit(unit_id, set_n, known):
    """DA_18_Kennen in a Set 19 game -> DA_Kennen19 when the set's data knows that id."""
    m = _ALIAS.match(unit_id or "")
    if m and set_n and int(m.group(1)) != set_n:
        alt = f"DA_{m.group(2)}{set_n}"
        if alt in known:
            return alt
    return unit_id


def _eog_board(g):
    lp = (g.get("end_game") or {}).get("localPlayer") or {}
    out = []
    for p in lp.get("boardPieces") or []:
        if not isinstance(p, dict):
            continue
        uid = p.get("championId") or p.get("championName")
        if not uid:
            continue
        out.append({"id": uid, "stars": metatft._int(p.get("starLevel") or p.get("level"), 1),
                    "items": [i for i in p.get("itemNames") or [] if i],
                    "cost": metatft._int(p.get("price"))})
    return out or None


def _own_cells(g):
    """{round: [{unit, stars, items, loc}]}: your own board at the start of the fight, the first record of each round."""
    out = {}
    for stage in g.get("stage_data") or []:
        label = ((stage.get("match_info") or {}).get("round_type") or {}).get("stage")
        board = (stage.get("matchup_boards") or {}).get("player_board")
        if label and label not in out and isinstance(board, list) and board:
            out[label] = [{"unit": u["unit"], "stars": metatft._int(u.get("tier"), 1), "loc": u.get("loc"),
                           "items": [i for i in u.get("items") or [] if i]}
                          for u in board if isinstance(u, dict) and u.get("unit")]
    return out


def load_metatft(path, queues=(metatft.RANKED,)):
    """metatft.load, plus t['final_board'] from the end-of-game board and t['cells'] (own boards, never a rival's)."""
    root = Path(path)
    if not root.is_dir():
        raise FileNotFoundError(f"MetaTFT game store not found at {root}")
    best = {}
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        try:
            g = metatft.decode(f.read_bytes())
        except (ValueError, IndexError, UnicodeDecodeError, struct.error):
            continue
        if not isinstance(g, dict) or (queues and str(g.get("queue_id")) not in queues):
            continue
        t = metatft.to_timeline(g)
        if t is None:
            continue
        t["final_board"] = _eog_board(g)
        t["cells"] = _own_cells(g)
        key = t["match_id"]
        if key not in best or len(t["rounds"]) > len(best[key]["rounds"]):
            best[key] = t
    games = sorted(best.values(), key=lambda t: t["ended_at"])
    out = []
    for t in games:      # same de-duplication as metatft.load
        if out and abs(t["ended_at"] - out[-1]["ended_at"]) < 300:
            prev, has, had = out[-1], t["game_id"] is not None, out[-1]["game_id"] is not None
            if (has and not had) or (has == had and len(t["rounds"]) > len(prev["rounds"])):
                out[-1] = t
            continue
        out.append(t)
    return out


def load_games(academy_db=None, metatft_dir=None, queues=(metatft.RANKED,)):
    """Every game from every recorder found (as `_round_games` in tftcoach/__main__.py), oldest first,
    each with a set number. Returns (games, sources found)."""
    games, found = [], []
    if academy_db and Path(academy_db).exists():
        games += academy.load(academy_db)
        found.append("TFTAcademy")
    if metatft_dir and Path(metatft_dir).is_dir():
        seen = {t["match_id"] for t in games}
        games += [t for t in load_metatft(metatft_dir, queues) if t["match_id"] not in seen]
        found.append("MetaTFT")
    for t in games:
        if len(t.get("final") or {}) < 8:
            academy.finish_lobby(t)
    games.sort(key=when)
    return assign_sets(games), found
