"""The shop and the gold, exactly: how likely is it to find the copies you want with the gold you have?

    python -m tftlab.shop --level 7 --xp 4 --gold 50 --cost 4 --need 3 [--own 0] [--others 0] [--keep 0]
    python -m tftlab.shop ... --players 2 [--fresh]        a unit you unlocked, as 2 players did (you included)

Prints the chance for each plan: roll now, level first, or save a few rounds. It knows shops, copies, gold and
experience. It knows NOTHING about fights: a plan that finds the unit more often can still lose more health on the way.
So it never says which plan is better, only what each one finds.

For an unlocked unit it prints a range. Riot's notes give the rules but not every number, and what they leave out is not
guessed: `unlocked` says which of these things are open.

The numbers are Set 19's. `shop_check.py` compares them with recorded challenger games; run it again after a patch.
"""
from __future__ import annotations

import argparse
import functools
import random

# Where the numbers come from. A new patch may change them: then `stale()` says so.
SOURCE = {"set": 19, "patch": "19.2", "read": "2026-12-25",
          "from": "https://data.metatft.com/lookups/latest_TFTSet19_tables.json; the patch notes of 19.1 and 19.2 change "
                  "none of it; odds, streaks and interest checked in recorded games"}

SLOTS, ROLL, XP_BUY, WIN = 5, 2, 4, 1          # 4 gold buys 4 experience; a won fight against a player pays 1
FREE_XP = 2                                    # every round
PASSIVE = 5                                    # every round once stage 2 is under way; earlier rounds pay less
ODDS = {                                       # level -> chance of a 1-, 2-, 3-, 4-, 5-cost in one slot
    1: (1, 0, 0, 0, 0), 2: (1, 0, 0, 0, 0), 3: (.75, .25, 0, 0, 0), 4: (.55, .30, .15, 0, 0), 5: (.45, .33, .20, .02, 0),
    6: (.30, .40, .25, .05, 0), 7: (.16, .30, .43, .10, .01), 8: (.15, .20, .32, .30, .03), 9: (.10, .17, .25, .33, .15),
    10: (.05, .10, .20, .40, .25)}
COPIES = (30, 25, 18, 10, 9)                   # copies of each unit in the pool everybody shares, by cost
XP_NEXT = {3: 6, 4: 10, 5: 20, 6: 36, 7: 60, 8: 68, 9: 68}

# Measured (shop_check.py), not published. Set 19 has units that must be unlocked first; they are not in everybody's shop.
REGULAR = (14, 13, 14, 13, 8)                  # units of each cost that are always in the shop
LOCKED = (.004, .048, .016, .063, .107)        # fraction of the slots of a cost that show an unlocked unit instead
TAKEN = (0, .013, .021, .02, 0)                  # how much rarer a unit is than with a full pool, on average, once
                                               # the other units of its cost are taken too

# Units you must unlock, from Riot's 19.1 notes (read 2026-12-30; 19.2 changes them only for Double Up).
FADED = .2                                     # unlocked but not owned: less and less often, down to this. How fast: not said
RARER = 3                                      # cost 4 and up, few unlocked it: rarer once you hold this many. How much: not said
MANY = 4                                       # with this many players it is back to normal
OPEN = {"fades": "how fast it fades while you own none (between 20% and all of its normal chance)",
        "room": "whether it takes room from the other units of its cost, or comes on top",
        "rarer": "how much rarer it gets once you hold 3, as fewer than four players unlocked it",
        "odds": "whether a unit above 5 gold follows the odds of a 5-cost (it has their 9 copies; used here)"}


def stale(patch):
    """True when these numbers were not read for this patch."""
    return patch != SOURCE["patch"]


def _cost(cost):
    if cost not in (1, 2, 3, 4, 5):
        raise ValueError(f"no shop sells a {cost}-cost")
    return cost - 1


def slot(level, cost, held=0):
    """Chance that one slot shows one given regular unit when `held` of its copies are out of the pool (yours, and those
    you saw on other boards)."""
    c = _cost(cost)
    if level not in ODDS:
        raise ValueError(f"no odds for level {level}")
    left = max(0, COPIES[c] - held)
    return ODDS[level][c] * (1 - LOCKED[c]) / REGULAR[c] * left / (COPIES[c] * (1 - TAKEN[c]))


@functools.lru_cache(maxsize=None)
def shown(level, cost, held=0):
    """(chance of 0, 1, ... 5 copies in one shop). A copy shown in one slot cannot be shown in the next."""
    out = [1.0] + [0.0] * SLOTS
    for _ in range(SLOTS):
        new = [0.0] * (SLOTS + 1)
        for k, p in enumerate(out):
            if p:
                hit = slot(level, cost, held + k)
                new[k] += p * (1 - hit)
                if hit:
                    new[k + 1] += p * hit
        out = new
    return tuple(out)


def hit(level, cost, need, gold, own=0, others=0, keep=0):
    """Roll until you have bought `need` copies or can no longer pay for a roll and a copy above `keep`.

    Exact. -> {"chance", "bought": chance of 0..need copies, "gold": left on average, "rolls": on average}
    """
    if min(need, gold, own, others, keep) < 0:
        raise ValueError("no negative numbers")
    slot(level, cost)
    return _roll(lambda have, first: shown(level, cost, own + others + have), _cost(cost) + 1, need, gold, keep)


def _roll(shows, price, need, gold, keep):
    """The rolling of `hit`. shows(bought so far, is it the first roll) -> chance of 0, 1, ... copies in that shop."""
    state = {(gold - keep, 0): 1.0}
    bought, left, rolls = [0.0] * (need + 1), 0.0, 0.0
    for g in range(max(gold - keep, 0), -1, -1):               # gold only goes down, so one pass is enough
        for have in range(need + 1):
            p = state.pop((g, have), 0.0)
            if not p:
                continue
            if have == need or g < ROLL + price:
                bought[have] += p
                left += p * (g + keep)
                continue
            rolls += p
            can = min(need - have, (g - ROLL) // price)
            for k, q in enumerate(shows(have, g == gold - keep)):
                if q:
                    b = min(k, can)
                    key = (g - ROLL - b * price, have + b)
                    state[key] = state.get(key, 0.0) + p * q
    for (g, have), p in state.items():                         # already below `keep`: nothing is spent
        bought[have] += p
        left += p * (g + keep)
    return {"chance": bought[need], "bought": bought, "gold": left, "rolls": rolls}


def unlocked_slot(level, cost, held=0, weight=1.0, room=True):
    """Chance that one slot shows a unit you unlocked when `held` copies are out of the pool. weight: how often it comes,
    1 = as a regular unit. room: it takes its places from the others of its cost (True) or comes on top of them (False)."""
    c = 4 if cost == 7 else _cost(cost)                        # above 5 gold: the pool of the 5-costs
    if level not in ODDS:
        raise ValueError(f"no odds for level {level}")
    x, rest = weight * max(0, COPIES[c] - held) / COPIES[c], REGULAR[c] * (1 - TAKEN[c])
    return ODDS[level][c] * x / (rest + x * room)


def unlocked(level, cost, need, gold, own=0, others=0, players=1, keep=0, fresh=False):
    """`hit` for a unit you unlocked. players: how many unlocked it, you included; others: copies the rest of them hold.
    fresh: just unlocked, so the next roll shows it in the far right slot for certain.

    -> {"low", "high": the chance lies between them, "third": (low, high) for reaching 3 copies, "open": what is not known}
    `low` is None when it needs a copy after your third and fewer than four players unlocked it: Riot does not say how rare
    it is then. `third` is only given in that case, and None when you hold 3 already.
    """
    if min(need, gold, own, others, keep) < 0:
        raise ValueError("no negative numbers")
    if not 1 <= players <= 8:
        raise ValueError("1 to 8 players unlocked it, you included")
    if others and players == 1:
        raise ValueError("only players who unlocked it can hold copies")
    if fresh and own:
        raise ValueError("a freshly unlocked unit is one you do not own")
    unlocked_slot(level, cost)
    c = 4 if cost == 7 else cost - 1
    rare = cost >= 4 and players < MANY and need and own + need > RARER

    def chance(need, room, faded):
        def shows(have, first):
            held, gift = own + others + have, first and fresh and own + others < COPIES[c]
            weight = faded if not own + have else 1.0
            out = [1.0]
            for _ in range(SLOTS - gift):
                new = [0.0] * (len(out) + 1)
                for k, p in enumerate(out):
                    q = unlocked_slot(level, cost, held + gift + k, weight, room)
                    new[k] += p * (1 - q)
                    new[k + 1] += p * q
                out = new
            return [0.0] + out if gift else out
        return _roll(shows, cost, need, gold, keep)["chance"]

    names = (["fades"] if not own else []) + ["room"] + (["rarer"] if rare else []) + (["odds"] if cost > 5 else [])
    first = RARER - own
    return {"low": None if rare else chance(need, True, FADED), "high": chance(need, False, 1.0),
            "third": (chance(first, True, FADED), chance(first, False, 1.0)) if rare and first > 0 else None, "open": names}


def rolldown(level, wants, gold, keep=0, n=20000, seed=19):
    """The same for several units at once, played out `n` times. wants: [{"cost", "need", "own", "others"}], the most wanted
    first: with too little gold for everything, that one is bought. -> {"each": [...], "all", "any", "gold", "rolls"}"""
    rnd = random.Random(seed)
    w = [(_cost(x["cost"]) + 1, x["need"], x.get("own", 0) + x.get("others", 0)) for x in wants]
    if not w:
        raise ValueError("say what you want")
    each, all_, any_, left, rolls = [0] * len(w), 0, 0, 0, 0
    p = [[slot(level, c, held + k) for k in range(need + SLOTS + 1)] for c, need, held in w]
    for _ in range(n):
        have, g = [0] * len(w), gold - keep
        while True:
            open_ = [i for i, x in enumerate(w) if have[i] < x[1]]
            if not open_ or g < ROLL + min(w[i][0] for i in open_):
                break
            g -= ROLL
            rolls += 1
            seen = [0] * len(w)
            for _ in range(SLOTS):
                r = rnd.random()
                for i in open_:
                    r -= p[i][have[i] + seen[i]]
                    if r < 0:
                        seen[i] += 1
                        break
            for i in open_:
                b = min(seen[i], w[i][1] - have[i], g // w[i][0])
                have[i] += b
                g -= b * w[i][0]
        done = [h >= x[1] for h, x in zip(have, w)]
        each = [e + d for e, d in zip(each, done)]
        all_ += all(done)
        any_ += any(done)
        left += g + keep
    return {"each": [e / n for e in each], "all": all_ / n, "any": any_ / n, "gold": left / n, "rolls": rolls / n}


def streak_gold(streak):
    """Gold for a run of wins (or of losses) of this length."""
    s = abs(streak)
    return 0 if s < 2 else 1 if s < 5 else 2 if s == 5 else 3


def interest(gold):
    return min(5, max(0, gold) // 10)


def income(gold, streak=0):
    """What arrives between two rounds from stage 2 on. `gold` is what you hold when the fight is over, the gold for winning
    it included. Loot, sold units and gold from traits or augments come on top."""
    return PASSIVE + interest(gold) + streak_gold(streak)


def level_price(level, xp, to):
    """Gold to buy your way from this level and experience to level `to`, and the experience left over there."""
    if to <= level:
        return 0, xp
    if any(x not in XP_NEXT for x in range(level, to)):
        raise ValueError(f"no experience table from level {level} to {to}")
    miss = sum(XP_NEXT[x] for x in range(level, to)) - xp
    buys = max(0, -(-miss // XP_BUY))
    return buys * XP_BUY, buys * XP_BUY - miss


def wait(level, xp, gold, rounds, extra=0):
    """(level, xp, gold) after saving for `rounds` rounds. `extra`: streak and win gold you expect each round."""
    for _ in range(rounds):
        gold += PASSIVE + interest(gold) + extra
        xp += FREE_XP
        while level in XP_NEXT and xp >= XP_NEXT[level]:
            xp, level = xp - XP_NEXT[level], level + 1
    return level, xp, gold


def plans(level, xp, gold, wants, keep=0, rounds=2, extra=0, n=20000):
    """Every plan of the kind "save 0 to `rounds` rounds, stay or buy one level, then roll".

    -> [{"wait", "level", "up": gold spent on experience, "gold": when the rolling starts, "each", "all", "left"}]
    `up` is None when the level cannot be paid; such a plan has no chances.
    A want with "players" is a unit you unlocked (see `unlocked`; "fresh" too): its chance is a pair, low and high, and it is
    asked alone. A fresh one is only asked for now: after a saved round its sure copy has already been in a shop.
    """
    out, own_ = [], any("players" in w for w in wants)
    if own_ and len(wants) > 1:
        raise ValueError("one unlocked unit at a time")
    if own_ and wants[0].get("fresh"):
        rounds = 0
    for r in range(rounds + 1):
        l, x, g = wait(level, xp, gold, r, extra)
        for to in (l, l + 1):
            if to not in ODDS or to > l and l not in XP_NEXT:
                continue
            up = level_price(l, x, to)[0]
            row = {"wait": r, "level": to, "up": up, "gold": g - up}
            if g - up < keep:
                out.append(dict(row, up=None, gold=g, each=None, all=None, left=None))
                continue
            if own_:
                w = wants[0]
                h = unlocked(to, w["cost"], w["need"], g - up, w.get("own", 0), w.get("others", 0), w["players"], keep,
                             w.get("fresh", False))
                got = {"each": [(h["low"], h["high"])], "all": (h["low"], h["high"]), "left": None, "third": h["third"],
                       "open": h["open"]}
            elif len(wants) == 1:
                w = wants[0]
                h = hit(to, w["cost"], w["need"], g - up, w.get("own", 0), w.get("others", 0), keep)
                got = {"each": [h["chance"]], "all": h["chance"], "left": h["gold"]}
            else:
                h = rolldown(to, wants, g - up, keep, n)
                got = {"each": h["each"], "all": h["all"], "left": h["gold"]}
            out.append({**row, **got})
    return out


def say(rows, wants):
    names = [f"{w['need']} more of a {w['cost']}-cost" for w in wants]
    out = ["Chance to find " + ", ".join(names) + ("" if len(wants) == 1 else " (each, then all of them)")]
    for r in rows:
        when = "now" if not r["wait"] else f"after saving {r['wait']} round{'s' * (r['wait'] > 1)}"
        what = f"roll at level {r['level']} {when}"
        if r["all"] is None:
            out.append(f"  {what}: not enough gold for the level ({r['gold']})")
            continue
        if "open" in r:
            show = lambda x: f"{100 * x:.0f}%"
            span = lambda x: f"at most {100 * x[1]:.0f}%" if x[0] is None else show(x[1]) if show(x[0]) == show(x[1]) else f"{100 * x[0]:.0f} to {show(x[1])}"
            third = f", your third copy {span(r['third'])}" if r["third"] else ""
            out.append(f"  {what}: {span(r['all'])}{third}  ({r['up']} gold on experience, {r['gold']} to roll with)")
            continue
        pc = [f"{100 * x:.0f}%" for x in (r["each"] if len(wants) == 1 else (*r["each"], r["all"]))]
        out.append(f"  {what}: {', '.join(pc)}  ({r['up']} gold on experience, {r['gold']} to roll with, "
                   f"{r['left']:.0f} left on average)")
    out.append("Shops and gold only. Fights are not in it: saving or levelling can cost health that this does not count.")
    open_ = next((r["open"] for r in rows if "open" in r), None)
    if open_:
        c = min(wants[0]["cost"], 5) - 1
        out.append("An unlocked unit. A range, because Riot does not say, so not known: " + "; ".join(OPEN[k] for k in open_) + ".")
        out.append(f"If it takes room, each other unit of its cost comes up to {100 / (REGULAR[c] + 1):.0f}% less often; if not, "
                   "as often as before. Other units you unlocked at this cost are not counted.")
    out.append(f"Set {SOURCE['set']}, patch {SOURCE['patch']}." + (
        "" if "players" in wants[0] else " Regular units only, not those you must unlock."))
    return "\n".join(out)


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for k, d in (("level", None), ("xp", 0), ("gold", None), ("cost", None), ("need", None), ("own", 0), ("others", 0),
                 ("keep", 0), ("rounds", 2), ("extra", 0)):
        a.add_argument("--" + k, type=int, default=d, required=d is None)
    a.add_argument("--players", type=int, help="a unit you unlocked: how many players did, you included")
    a.add_argument("--fresh", action="store_true", help="just unlocked: its sure copy is still to come")
    a = a.parse_args()
    if a.fresh and a.players is None:
        raise SystemExit("--fresh is for an unlocked unit: say --players too")
    wants = [{"cost": a.cost, "need": a.need, "own": a.own, "others": a.others,
              **({} if a.players is None else {"players": a.players, "fresh": a.fresh})}]
    print(say(plans(a.level, a.xp, a.gold, wants, a.keep, a.rounds, a.extra), wants))


if __name__ == "__main__":
    main()
