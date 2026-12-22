"""Levels and gold: what you could have done better in one game, and how your timing compares.

Every check reads only what you could see before the fight: your level, XP, gold, board, bench and the
fights already lost. It then says what the gold would have paid for. The rules come from comparing your
games with challenger recordings (see `overview`), so they are habits of players who place well, not proof
that the other choice would have won. Comps built on a 1-3-cost carry stay low on purpose and roll there:
the level rules do not apply to them.
"""
from __future__ import annotations

from .academy import round_key
from .challengers import compact, main_carry
from .rounds import _list, _lost, _n

XP_NEXT = {3: 6, 4: 10, 5: 20, 6: 36, 7: 60, 8: 68, 9: 68}      # XP from a level to the next one
XP_BUY = 4                 # one buy: 4 gold for 4 XP
CHEAP = 3                  # a carry of this cost or less is a reroll comp
FLOOR = 10                 # gold to keep when levelling, unless you just lost
HOLD = 40                  # gold kept into a fight while losing, that should have been spent
HOLD_FROM = (4, 2)         # challengers also sit on 50 through stage 3; they spend from 4-2
HOLD_CHEAP = 60            # reroll comps roll above 50, so only more than that is idle
PAIR_GOLD = 30             # gold left at the fight that pays for ROLLS rolls and keeps 20
ROLLS = 5
# level wanted, its round, the check's key, and the rounds where being late is still worth naming
TARGETS = ((6, "3-2", "level6", ("3-2", "3-3")),
           (7, "3-5", "level7", ("3-5", "3-6", "3-7")), (8, "4-2", "level8", ("4-2", "4-3", "4-5")))
STEPS = ((6, "3-2"), (7, "3-5"), (7, "3-7"), (8, "4-2"), (8, "4-5"))
GOLD_ROUNDS = ("4-1", "4-2", "4-3", "4-5")
LABELS = {"level6": "Level 6 later than you could afford it",
          "level7": "Level 7 later than you could afford it",
          "level8": "Level 8 later than you could afford it",
          "hold": "Still saving while losing",
          "pairs": "Pairs and gold, but no rolls after a loss"}


def cheap_carry(name, cost):
    c = cost(name) if name else None
    return bool(c and c <= CHEAP)


def is_reroll(t, cost):
    """A cheap carry is a reroll plan, unless a 4 or 5-cost unit holds as many items and the cheap one
    never got to 3 stars: then it only carried the items until the real carry came."""
    if not cheap_carry(main_carry(t), cost):
        return False
    board = next((b for r in reversed(t.get("rounds") or [])
                  if (b := [u for u in r.get("board") or [] if u.get("name")])), [])
    most = max(len(u.get("items") or []) for u in board)
    held = [u for u in board if len(u.get("items") or []) == most]
    return (any(cheap_carry(u["name"], cost) and (u.get("stars") or 1) >= 3 for u in held)
            or not any((cost(u["name"]) or 0) > CHEAP for u in held))


def gold_for(r, level):
    """Gold to be `level` at this round's fight, from the level and XP held there (None: not recorded)."""
    have, xp = r.get("fight_level"), r.get("xp")
    if not have or xp is None:
        return None
    if have >= level:
        return 0
    if any(k not in XP_NEXT for k in range(have, level)):
        return None
    need = (r.get("xp_max") or XP_NEXT[have]) - xp + sum(XP_NEXT[k] for k in range(have + 1, level))
    return -(-need // XP_BUY) * XP_BUY


def _fights(t):
    return [r for r in t.get("rounds") or [] if r.get("fight_level") and (r.get("hp_start") or 0) > 0]


def _lost_before(rounds, i, k):
    """The k player fights before round i were all lost."""
    last = [r for r in rounds[:i] if r.get("kind") == "PVP"][-k:]
    return len(last) == k and all(r.get("outcome") == "defeat" for r in last)


def _carry_at(r):
    held = [u for u in r.get("board") or [] if u.get("name") and u.get("items")]
    return max(held, key=lambda u: (len(u["items"]), u.get("stars") or 1), default=None)


def pairs(r, keep):
    """Units of `keep` with exactly two 1-star copies on board and bench: one more copy makes a 2-star."""
    if r.get("bench") is None:
        return []
    n = {}
    for u in (r.get("board") or []) + r["bench"]:
        if u.get("name"):
            n.setdefault(u["name"], []).append(u.get("stars") or 1)
    return sorted(k for k, stars in n.items() if stars == [1, 1] and k in keep)


def _late(rounds, level, window, key):
    """The first round where the level was affordable but not bought, and what waiting cost."""
    for i, r in enumerate(rounds):
        if r["round"] not in window or r["fight_level"] >= level:
            continue
        need, gold = gold_for(r, level), r.get("fight_gold")
        losing = _lost_before(rounds, i, 1)
        if need is None or gold is None or gold - need < (0 if losing else FLOOR):
            continue
        late = []
        for x in rounds[i:]:
            if x["fight_level"] >= level:
                break
            late.append(x)
        hp = sum(_lost(x) for x in late)
        if not hp:
            return None
        end = i + len(late)
        reached = (f"You got there at {rounds[end]['round']}, and lost {hp} HP before that" if end < len(rounds)
                   else f"You never got there, and lost {hp} HP from then on")
        run = " You had just lost, so it was time to spend." if losing else ""
        return {"key": key, "hp": hp, "rounds": [x["round"] for x in late],
                "title": f"{r['round']}: level {level} was affordable",
                "detail": f"You fought at level {r['fight_level']} with {gold} gold left; level {level} cost {need}. "
                          f"{reached}.{run}",
                "better": f"Buy XP to level {level} at {r['round']}; that leaves {gold - need} gold."
                          + (" Then roll until your carry and tank are 2-star." if level == 8 else "")}
    return None


def _losing(rounds, i):
    """Two player fights lost in a row, or one with the carry still 1-star."""
    c = _carry_at(rounds[i])
    return _lost_before(rounds, i, 2) or (
        _lost_before(rounds, i, 1) and bool(c) and (c.get("stars") or 1) < 2)


def _hold(rounds, skip, cheap, name):
    first, gold = ((3, 1), HOLD_CHEAP) if cheap else (HOLD_FROM, HOLD)
    hit = [r for i, r in enumerate(rounds)
           if r.get("kind") == "PVP" and round_key(r["round"]) >= first and r["round"] not in skip
           and (r.get("fight_gold") or 0) >= gold and _losing(rounds, i) and _lost(r) > 0]
    if not hit:
        return None
    hp = sum(_lost(r) for r in hit)
    worst = max(hit, key=_lost)
    c = _carry_at(worst)
    stars = (c.get("stars") or 1) if c else None
    star = f" Your carry {name(c['name'])} was {stars}-star at {worst['round']}." if c else ""
    if stars and stars >= 2:
        better = "Your carry was done: spend on your tank's second star, or on a level if it is close."
    else:
        better = "Roll until your carry and your tank are 2-star, then save again."
    golds, labs = [r["fight_gold"] for r in hit], [r["round"] for r in hit]
    gold = f"{golds[0]}" if min(golds) == max(golds) else f"{min(golds)} to {max(golds)}"
    return {"key": "hold", "hp": hp, "rounds": labs, "title": f"{_list(labs)}: still saving while losing",
            "detail": f"You were losing, then lost {_n(len(hit), 'more fight')} "
                      f"with {gold} gold unspent. That cost {hp} HP.{star}", "better": better}


def _can_roll(r, cheap):
    """Enough gold for ROLLS rolls; a level-8 comp must still be able to pay its next level."""
    gold = r.get("fight_gold") or 0
    if gold < PAIR_GOLD:
        return False
    if cheap or r["fight_level"] >= 8:
        return True
    need = gold_for(r, r["fight_level"] + 1)
    return need is not None and gold - 2 * ROLLS >= need


def _pairs(rounds, skip, keep, cheap, name):
    best = None
    for i, r in enumerate(rounds):
        if (r.get("kind") != "PVP" or round_key(r["round"]) < (3, 3) or r["round"] in skip or r.get("rolls")
                or not _can_roll(r, cheap) or not _lost_before(rounds, i, 1) or not _lost(r)):
            continue
        ps = pairs(r, keep)
        if len(ps) >= 2 and (best is None or _lost(r) > _lost(best[0])):
            best = (r, ps)
    if not best:
        return None
    r, ps = best
    return {"key": "pairs", "hp": _lost(r), "rounds": [r["round"]],
            "title": f"{r['round']}: {len(ps)} pairs and no rolls",
            "detail": f"You had just lost, held {r['fight_gold']} gold and two copies each of "
                      f"{_list(name(p) for p in ps)}, and did not roll. You lost {_lost(r)} HP.",
            "better": f"Roll about {ROLLS} times ({ROLLS * 2} gold): a copy of any of the {len(ps)} makes a 2-star."}


def review(t, cost, name=lambda x: x):
    """{"reroll", "steps", "checks"} for one game; `cost` gives a unit's cost, or None when unknown."""
    rounds = _fights(t)
    cheap = is_reroll(t, cost)
    by = {r["round"]: r for r in rounds}
    steps, checks, skip = [], [], set()

    def add(c):
        if c:
            checks.append(c)
            skip.update(c["rounds"])         # the same gold is never blamed twice

    if not cheap:
        for level, lab, key, window in TARGETS:
            r = by.get(lab)
            if r:
                steps.append({"round": lab, "want": level, "level": r["fight_level"], "gold": r.get("fight_gold"),
                              "need": gold_for(r, level), "ok": r["fight_level"] >= level})
            add(_late(rounds, level, window, key))
    add(_hold(rounds, skip, cheap, name))
    keep = {u["name"] for r in rounds[-1:] for u in r.get("board") or [] if u.get("name")}
    add(_pairs(rounds, skip, keep, cheap, name))
    checks.sort(key=lambda c: round_key(c["rounds"][0]))
    return {"reroll": cheap, "steps": steps, "checks": checks}


# --- all games ---------------------------------------------------------------------------------------

def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _side(games):
    at = [({r["round"]: r for r in g["rounds"]}, g.get("placement")) for g in games]
    steps = []
    for level, lab in STEPS:
        seen = [r[lab]["level"] for r, _ in at if r.get(lab) and r[lab].get("level")]
        steps.append(sum(v >= level for v in seen) / len(seen) if seen else None)
    gold = [_mean([r[lab].get("gold") for r, _ in at if lab in r]) for lab in GOLD_ROUNDS]
    at42 = [(r["4-2"]["level"], p) for r, p in at if p and (r.get("4-2") or {}).get("level")]
    split = {k: {"n": len(ps), "place": _mean(ps)} for k, ps in
             (("yes", [p for lv, p in at42 if lv >= 8]), ("no", [p for lv, p in at42 if lv < 8]))}
    rolls = _mean([sum(x.get("rolls") or 0 for x in g["rounds"] if round_key(x["round"]) < (4, 1)) for g in games])
    return {"games": len(games), "steps": steps, "gold": gold, "rolls": rolls, "split": split}


def overview(timelines, theirs, cost):
    """Your timing next to challenger recordings, on 4-5-cost carries, and how often each check hits you.

    `theirs`: compact challenger games (challengers.py) of the same set."""
    def level_comp(carry):
        return bool(carry) and (cost(carry) or 0) > CHEAP
    ts = [t for t in timelines if t.get("placement")]
    pool = [g for g in theirs if level_comp(g.get("carry"))]
    you, them = _side([compact(t) for t in ts if level_comp(main_carry(t))]), _side(pool)
    found = [({c["key"] for c in review(t, cost)["checks"]}, t["placement"]) for t in ts]
    checks = []
    for key, label in LABELS.items():
        w, wo = [p for ks, p in found if key in ks], [p for ks, p in found if key not in ks]
        checks.append({"key": key, "label": label, "hit": len(w), "games": len(found),
                       "place_with": _mean(w), "place_without": _mean(wo)})
    checks.sort(key=lambda c: -c["hit"])
    return {"games": len(ts), "you": you["games"], "challengers": them["games"],
            "players": len({g.get("player") for g in pool}),
            "steps": [{"level": lv, "round": lab, "you": a, "challengers": b}
                      for (lv, lab), a, b in zip(STEPS, you["steps"], them["steps"])],
            "gold": [{"round": lab, "you": a, "challengers": b}
                     for lab, a, b in zip(GOLD_ROUNDS, you["gold"], them["gold"])],
            "rolls": {"you": you["rolls"], "challengers": them["rolls"]},
            "eight_at_42": {"you": you["split"], "challengers": them["split"]}, "checks": checks}
