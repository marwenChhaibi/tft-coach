"""The habit "level on time", counted in one place for the plan, the last game and the progress blocks.

Level 6 by 3-2, level 7 by 3-7, level 8 by 4-2. Each is a chance only when, in the round before it, you were exactly one
level below and buying the level would have kept 10 gold. The unit counted is the chance, not the game. It is a rate of
one habit: it says nothing about skill or rank.

How a chance is judged (the same way as the count the improvement plan was written from):
- only the round just before is looked at (3-1, 3-6, 4-1). Already at the level there, or two levels below: no chance.
- gold = the gold held at that round's fight + interest (at most 5) + 5 income. No streak or win gold.
- price = what is missing after the 2 free XP of the round, in buys of 4 gold for 4 XP.
- 6 or more copies of one 1, 2 or 3-cost unit on board and bench in that round (a 2-star is 3 copies): a reroll, no
  chance there. A unit with no known cost never makes a reroll.
- a round, a level, the gold or the XP that was not recorded, or a game that ended before: no chance, never a miss.
"""
from __future__ import annotations

from collections import Counter
from math import ceil, sqrt

from tftcoach import metatft

ID = "level-on-time"
STEPS = ((6, "3-1", "3-2"), (7, "3-6", "3-7"), (8, "4-1", "4-2"))     # level, the round before, the round it is due
KEEP = 10                # gold left after buying the level
COPIES = 6               # copies of one cheap unit that make a reroll
CHEAP = (1, 2, 3)
INCOME, MAX_INTEREST, FREE_XP, XP_BUY = 5, 5, 2, 4
TARGET = 0.69            # the one goal of both habits over the next 20 games; two_habits.py reads it here too
BLOCK = 20
Z = 1.96


def gold_left(r):
    """Gold after buying the next level in the round after `r`; None when gold or XP was not recorded."""
    gold, xp, full = r.get("fight_gold"), r.get("xp"), r.get("xp_max")
    if gold is None or xp is None or not full:
        return None
    price = max(0, ceil((full - xp - FREE_XP) / XP_BUY) * XP_BUY)
    return gold + min(MAX_INTEREST, gold // 10) + INCOME - price


def rerolls(r, cost):
    copies = Counter()
    for u in (r.get("board") or []) + (r.get("bench") or []):
        if u.get("name") and cost(u["name"]) in CHEAP:
            copies[u["name"]] += 3 ** ((u.get("stars") or 1) - 1)
    return max(copies.values(), default=0) >= COPIES


def of_game(t, cost):
    """The habit in one game: {id, counted, why_not, chances: [{level, by, result, round?}]}.

    A game is left out as a reroll when it was one in a round looked at and no chance is left. A game that only turned
    into a reroll later keeps the chance it had before.
    """
    def out(why):
        return {"id": ID, "counted": False, "why_not": why, "chances": []}

    if str(t.get("queue_type")) != metatft.RANKED:
        return out("not_standard")
    at = {}
    for r in t.get("rounds") or []:
        at.setdefault(r["round"], r)
    chances, recorded, rerolled = [], False, False
    for level, before, due in STEPS:
        chance = {"level": level, "by": due, "result": "no_chance"}
        chances.append(chance)
        a, b = at.get(before) or {}, at.get(due) or {}
        left = gold_left(a)
        if left is None or not a.get("fight_level") or not b.get("fight_level"):
            continue
        recorded = True
        if rerolls(a, cost):
            rerolled = True
        elif a["fight_level"] == level - 1 and left >= KEEP:
            chance.update(result="taken" if b["fight_level"] >= level else "missed", round=due)
    if not recorded:
        return out("no_data")
    if rerolled and not any("round" in c for c in chances):
        return out("reroll")
    return {"id": ID, "counted": True, "why_not": None, "chances": chances}


def count(habit):
    """(taken, chances) of one game."""
    results = [c["result"] for c in habit["chances"]]
    return results.count("taken"), results.count("taken") + results.count("missed")


def wilson(p, n):
    mid, spread = p + Z * Z / (2 * n), Z * sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return max(0.0, (mid - spread) / (1 + Z * Z / n)), min(1.0, (mid + spread) / (1 + Z * Z / n))


def rate_range(games):
    """95% range of taken / chances over [(taken, chances)] per game; None without a chance.

    Chances of one game go together (a rich game has all three), so they count for less than separate ones: the number of
    chances is divided by the design effect, how much more the games differ than single chances would. It is never below 1,
    so the range is never narrower than the plain Wilson range. One game shows no spread between games: it counts as one
    chance.
    """
    games = [g for g in games if g[1]]
    n = sum(m for _, m in games)
    if not n:
        return None
    p = sum(k for k, _ in games) / n
    if len(games) == 1:
        effect = n
    elif p in (0, 1):
        effect = 1                                # every game the same: no spread to measure
    else:
        between = len(games) / (len(games) - 1) * sum((k - p * m) ** 2 for k, m in games)
        effect = between * (n - 1) / (n * n * p * (1 - p))         # 1 when every game has one chance
    low, high = wilson(p, n / max(1, effect))
    return {"low": round(low, 3), "high": round(high, 3)}


def blocks(games):
    """games: [(day, habit)] oldest first. Blocks of 20 counted games from the first one, so a full block never changes;
    the last one holds what is left and says how many games that is."""
    counted = [(day, count(h)) for day, h in games if h["counted"]]
    out = []
    for i in range(0, len(counted), BLOCK):
        part = counted[i:i + BLOCK]
        ks = [c for _, c in part]
        out.append({"games": len(part), "from": part[0][0], "to": part[-1][0], "chances": sum(m for _, m in ks),
                    "taken": sum(k for k, _ in ks), "range": rate_range(ks)})
    return out


def progress(games):
    why = Counter(h["why_not"] for _, h in games)
    return {"habit": ID, "blocks": blocks(games),
            "left_out": {k: why[k] for k in ("reroll", "not_standard", "no_data")}, "target": TARGET}
