"""The two habits of the improvement plan, counted over Marwen's first 20 recorded ranked games after a fixed start.

1. Level on time: app/habit.py, unchanged (6 by 3-2, 7 by 3-7, 8 by 4-2, each only with 10+ gold left, no reroll games).
2. Items built: at most one loose component at the 3-2 and at the 4-2 fight. Loose = on the item bench, or alone on a
   unit. Spatula and Frying Pan do not count. A component kept on purpose cannot be told apart: it counts as loose.

Which games: ranked, begun after START, the first GOAL with a recording. A reroll game uses one of them (its items still
count). A game without a recording is named, is never a miss and uses none. A round that is missing leaves out that part
only. A game whose patch is not sure counts like the others and is named (`patch_not_confirmed`). Finished games only: a recorder's game has no place, and is not loaded, before it ends.

A skipped level 8 at 4-2 after a real roll at 7 (a 3-cost or 4-cost item holder) keeps its reason next to it. It still
lowers the number.
"""
from __future__ import annotations

import datetime

from . import habit, periods, stats
from .card import _cost

START = int(datetime.datetime(2026, 12, 25, 23, 30, tzinfo=datetime.timezone.utc).timestamp())   # fixed by the plan
GOAL = 20
FIGHTS = ("3-2", "4-2")
LOOSE_OK = 1
ITEMS = "items-built"
SKIP = ("Spatula", "FryingPan")
ROLLS = 5                            # rolls over 4-1 and 4-2 that make a real roll
LENGTH = 1800                        # Riot gives only the end: a game is taken to have begun this long before
EARLIER, LATER = 120, 1800           # Riot's copy of a recorded game ends within this of it
NO_RECORDING, ENDED = "no recording", "the game ended before"


def component(item):
    return "Component" in str(item) and not any(s in str(item) for s in SKIP)


def loose(r):
    """(loose components at this fight, None), or (None, why it cannot be counted)."""
    if not r:
        return None, "round not in the recording"
    if r.get("bench_items") is None:
        return None, "item bench not recorded"
    bench = sum(int(c or 1) for i, c in r["bench_items"] if component(i))
    return bench + sum(component(i) for u in r.get("board") or [] for i in u.get("items") or []), None


def why_rolled(at, cost):
    """What a skipped level 8 at 4-2 was rolled away for; None without a real roll or a known reason."""
    a, b = at["4-1"], at["4-2"]
    rolls = (a.get("rolls") or 0) + (b.get("rolls") or 0)
    if rolls < ROLLS:
        return None
    held = [(len(u.get("items") or []), u.get("stars") or 1, cost(u["name"])) for u in b.get("board") or [] if u.get("name")]
    items, _, price = max(held, default=(0, 0, None), key=lambda x: x[:2])
    spend = a["fight_gold"] + min(5, a["fight_gold"] // 10) + 5
    if items and price == 3:
        return f"{rolls} rolls, main item holder is a 3-cost"
    if items and price == 4 and 50 <= spend < 80:
        return f"{rolls} rolls, main item holder is a 4-cost, {spend} gold to spend"
    return None


def of_game(t, cost):
    """One recorded game: {levels: [good, of], items: [good, of], missed: [...], not_counted: [...]}."""
    at = {}
    for r in t.get("rounds") or []:
        at.setdefault(r["round"], r)
    end = max(at, default="0-0", key=_order)
    missed, left_out = [], []

    def skip(which, label, why):
        if label and label not in at and _order(label) > _order(end):
            why = ENDED
        left_out.append({"habit": which, "round": label, "why": why})

    h = habit.of_game(t, cost)
    taken, chances = habit.count(h)
    if h["why_not"] == "reroll":
        skip(habit.ID, None, "reroll game")
    elif h["why_not"] == "no_data":
        skip(habit.ID, None, ENDED if _order(end) < _order("3-2") else "levels not recorded")
    for c, (_, before, due) in zip(h["chances"], habit.STEPS):
        if c["result"] == "missed":
            missed.append({"habit": habit.ID, "round": due, "level": c["level"],
                           "reason": why_rolled(at, cost) if due == "4-2" else None})
        elif due not in at or before not in at:
            skip(habit.ID, due, "round not in the recording")
        elif habit.gold_left(at[before]) is None or not at[before].get("fight_level") or not at[due].get("fight_level"):
            skip(habit.ID, due, "level or gold not recorded")
    good = fights = 0
    for label in FIGHTS:
        n, why = loose(at.get(label))
        if n is None:
            skip(ITEMS, label, why)
            continue
        fights += 1
        good += n <= LOOSE_OK
        if n > LOOSE_OK:
            missed.append({"habit": ITEMS, "round": label, "loose": n, "reason": None})
    return {"levels": [taken, chances], "items": [good, fights], "missed": missed, "not_counted": left_out}


def _order(label):
    return tuple(int(x) for x in label.split("-"))


def choose(s, start=START, goal=GOAL):
    """(the first `goal` recorded ranked games begun after start, the unrecorded ones up to the last of them, and every
    ranked game since the start, oldest first)."""
    def begun(g):
        return s.by_id[g["match_id"]].get("started_at") or g["ended_ts"] - LENGTH

    own = sorted((g for g in s.shown if g["queue"] == "ranked" and g["ended_ts"] and begun(g) >= start),
                 key=lambda g: g["ended_ts"])
    recorded = [g for g in own if g["recorded"]]

    def copy(g):
        return any(r["last_round"] == g["last_round"] and r["level_end"] == g["level_end"]
                   and -EARLIER <= g["ended_ts"] - r["ended_ts"] <= LATER for r in recorded)

    chosen = recorded[:goal]
    last = chosen[-1]["ended_ts"] if len(chosen) == goal else float("inf")
    own = [g for g in own if g["recorded"] or not copy(g)]
    return chosen, [g for g in own if not g["recorded"] and g["ended_ts"] <= last], own


def judge(s, games):
    """of_game for each of these recorded games."""
    costs = {n: _cost(s, n) for n in {g["set"] for g in games}}
    return [of_game(s.by_id[g["match_id"]], costs[g["set"]]) for g in games]


def _rate(which, target, pairs, full, rolled=0):
    good, of = sum(p[0] for p in pairs), sum(p[1] for p in pairs)
    done = full and of > 0               # no verdict before the last game
    return {"id": which, "good": good, "of": of, "target": target, "reached": good / of >= target if done else None,
            "rolled_for_a_reason": rolled,
            "short_only_by_rolls": done and good / of < target <= (good + rolled) / of}


def _row(g):
    return {k: g[k] for k in ("match_id", "ended_at", "placement", "last_round", "recorded")}


def view(s, start=START, goal=GOAL):
    games, gone, every = choose(s, start, goal)
    checked = s.own_checked if s.own_checked and s.own_checked > start else None
    judged = judge(s, games)
    full = len(games) == goal
    rolled = sum(bool(m["reason"]) for j in judged for m in j["missed"])
    newest = max(games + gone, key=lambda g: g["ended_ts"], default=None)
    last = None
    if newest:
        found = judged[-1] if newest["recorded"] else {"missed": [], "not_counted": [
            {"habit": h, "round": None, "why": NO_RECORDING} for h in (habit.ID, ITEMS)]}
        last = {**_row(newest), "missed": found["missed"], "not_counted": found["not_counted"]}
    return {"games": len(games), "goal_games": goal, "start": start,
            "habits": [_rate(habit.ID, habit.TARGET, [j["levels"] for j in judged], full, rolled),
                       _rate(ITEMS, habit.TARGET, [j["items"] for j in judged], full)],
            "last_game": last, "not_recorded": [_row(g) for g in gone],
            "ranked_games": [_row(g) for g in reversed(every)],
            "patch_not_confirmed": sum(bool(periods.at(g["set"], g["ended_ts"])["why"]) for g in games),
            # Games without a recording are known up to here only; None = Riot was not asked since the start.
            "checked_until": datetime.datetime.fromtimestamp(checked, stats.TZ).isoformat() if checked else None,
            "parts_missing": sum(x["why"] not in (ENDED, "reroll game") for j in judged for x in j["not_counted"])}
