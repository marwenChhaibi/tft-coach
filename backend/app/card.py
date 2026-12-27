"""GET /api/card/plan, last-game and progress: what the small card beside the game asks (tft-card/docs/API.md).

No rule has been tested on games yet, so every answer is `learning`: it says what was recorded in Marwen's own games and
never what to do (`do`, `gap_places` and `range` stay null, `moments` empty). When the patch of the last game is not
known, that answer is `off` and says why, instead of naming a patch that may be wrong. The plan and the habit count stay
on when a patch is out whose date is not entered: they name the last known period and say "patch not confirmed".
"""
from __future__ import annotations

import time
from collections import Counter
from datetime import datetime
from statistics import median

from . import habit, loader, periods, stats

ROUNDS = ("2-1", "3-2", "3-5", "4-2")
MIN_GAMES = 5                    # fewer top-4 games than this: no "usual" worth a line
# On the board, never bought: they stand beside a full board. Pyke's idol, Void Spawn and Ocean Song's instruments.
FREE = ("DA_3StarPyke_InfernalIdol", "DA_VoidSpawn", "DA_OceanSong19_")
# The two forms of the 2-cost Seraphine (jobs/global_stats.py)
FORMS = {"DA_SeraphineRisingStar19": "DA_Seraphine19_Indie", "DA_SeraphineSuperstar19": "DA_Seraphine19_Indie"}


def _envelope(p, name, games, now, payload, sample=None):
    newest = max((g["ended_ts"] or 0 for g in games), default=0)
    out = {"patch": p["patch"], "period": p["period"], "period_from": p["from"],
           "generated_at": datetime.fromtimestamp(now, stats.TZ).isoformat(timespec="seconds"),
           "data_through": stats.day_of(newest) if newest else p["from"],
           "model": {"name": name, "version": "0.1", "trained_games": 0},      # counts only, nothing is trained
           "trust": "learning", "sample": sample, "range": None, "source": "own", "payload": payload}
    return out


def _off(out, why):
    return {**out, "trust": "off", "missing": why, "payload": None}


def _named(name, p):
    """The card shows this name under every answer; the agreed answer has no field of its own for the warning."""
    return f"{name}, {periods.NOT_CONFIRMED}" if p["why"] else name


def _cost(s, set_n):
    known = s.known_units(set_n)

    def cost(u):
        u = loader.normalize_unit(u, set_n, known)
        return s.costs.get(FORMS.get(u, u))
    return cost


def _line(label, top4, period):
    rows = [r for t in top4 for r in t["rounds"] if r["round"] == label and r.get("fight_level")]
    if len(rows) < MIN_GAMES:
        return None
    level, n = Counter(r["fight_level"] for r in rows).most_common(1)[0]
    fact = f"{label}: most often level {level} in your top-4 games on {period} ({n} of {len(rows)})"
    middle = []
    for key, unit in (("fight_gold", "gold left"), ("hp_end", "HP")):
        seen = [r[key] for r in rows if r.get(key) is not None]
        if len(seen) >= MIN_GAMES:
            middle.append(f"{round(median(seen))} {unit}")
    if middle:
        fact += f", in the middle {' and '.join(middle)}"
    return {"when": f"At {label}", "do": None, "fact": fact, "gap_places": None, "trust": "learning",
            "sample": {"games": len(rows), "players": 1}, "range": None}


def plan(s, now=None):
    now = now or time.time()
    set_n = s.newest_set()
    p = periods.at(set_n, now)
    other = set_n != periods.SET                  # no table for this set: the last known period is not even of it
    games = [] if other else [g for g in s.games_of(set_n)
                              if (q := periods.at(set_n, g["ended_ts"]))["period"] == p["period"] and not q["why"]]
    out = _envelope(p, _named("own games", p), games, now, None, {"games": len(games), "players": 1})
    if not games:
        return _off(out, p["why"] if other else f"no finished game on {p['period']} yet")
    ts = [s.by_id[g["match_id"]] for g in games]
    top4 = [t for t in ts if t["placement"] <= 4]
    cost = _cost(s, set_n)
    done = [habit.count(habit.of_game(t, cost)) for t in ts]
    taken, chances = sum(k for k, _ in done), sum(m for _, m in done)
    out["payload"] = {
        "plan_id": f"{p['period']}-{out['data_through']}-{len(games)}", "locked_at": None, "comp": None,
        "table": [x for x in (_line(r, top4, p["period"]) for r in ROUNDS) if x],
        "focus_habit": {"id": habit.ID, "do": None,
                        "fact": f"Level 6 by 3-2, 7 by 3-7, 8 by 4-2, when 10 gold stays after paying: {taken} of "
                                f"{chances} chances on {p['period']}"} if chances else None}
    return out


def _lobby_rank(r, me):
    """Your place by health after this round, players out of the game included; None when the lobby was not recorded."""
    lobby = r.get("lobby") or {}
    mine = lobby.get(me) or {}
    if mine.get("rank"):                          # you went out here: the recorder knows the place
        return mine["rank"]
    hp = [v.get("hp") for v in lobby.values()]
    if len(hp) != 8 or mine.get("hp") is None or None in hp:
        return None
    return 1 + sum(x > mine["hp"] for x in hp)


def _round(r, me, cost):
    prices = [(cost(u["name"]) if u.get("name") else None, u.get("stars") or 1) for u in r.get("board") or []
              if not (u.get("name") or "").startswith(FREE)]
    odds = r.get("win_chance")
    return {"round": r["round"], "health": max(0, r["hp_end"]), "level": r.get("fight_level") or r["level_start"],
            "gold": r.get("fight_gold"),
            "board_cost": sum(c * 3 ** (st - 1) for c, st in prices) if prices and all(c for c, _ in prices) else None,
            "board_score": None,                  # comes with the board model (plan v2, Stage 1)
            "lobby_rank": _lobby_rank(r, me), "fight_odds_metatft": round(odds, 3) if odds is not None else None,
            "won": {"victory": True, "defeat": False}.get(r.get("outcome"))}


def last_game(s, now=None, every=False):
    """every=True (?queues=all): normal games and games only Riot has too. One without a recording has no rounds."""
    now = now or time.time()
    set_n = s.newest_set(every)
    games = s.games_of(set_n, every)[:1]          # the first row of /api/games
    if not games:
        return _off(_envelope(periods.at(set_n, now), "review", [], now, None), "no finished game yet")
    g = games[0]
    p = periods.at(set_n, g["ended_ts"])
    out = _envelope(p, "review", games, now, None)
    if p["why"]:
        return _off(out, p["why"])
    t, cost = s.by_id[g["match_id"]], _cost(s, set_n)
    out["payload"] = {
        "match_id": g["match_id"], "place": g["placement"],
        "rounds": [_round(r, t.get("me"), cost) for r in t.get("rounds") or []
                   if r.get("hp_end") is not None and (r.get("fight_level") or r.get("level_start"))],
        "moments": [],                            # only from tested rules, and there are none yet
        "habit": habit.of_game(t, cost)}
    if every:                                     # only when asked for: the card refuses an answer with fields it does not know
        out["payload"].update({k: g[k] for k in ("queue", "recorded", "level_end", "last_round")}, board=[
            {k: u[k] for k in ("unit", "name", "stars", "cost", "items", "item_names")} for u in g["board"]])
    return out


def progress(s, now=None):
    """How often "level on time" was followed, in blocks of 20 games of the newest set, over all its patches."""
    now = now or time.time()
    set_n = s.newest_set()
    p = periods.at(set_n, now)
    games = s.games_of(set_n, True)[::-1]         # oldest first; normal and unrecorded games only fill `left_out`
    # the agreed payload has no field for this warning, so the name carries it
    out = _envelope(p, _named("habit rate, not a skill score or a rank", p), games, now, None)
    if set_n != periods.SET or not games:
        return _off(out, p["why"] if games else "no finished game yet")
    cost = _cost(s, set_n)
    out["payload"] = habit.progress([(stats.day_of(g["ended_ts"]), habit.of_game(s.by_id[g["match_id"]], cost))
                                     for g in games])
    out["sample"] = {"games": sum(b["games"] for b in out["payload"]["blocks"]), "players": 1}
    return out
