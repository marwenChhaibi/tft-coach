"""Meta page: openers, comps to play and what to build, all counted from games, nothing graded by hand.

Sources:
- challenger games: data/challengers/games.json (L6: placement, carry, level / HP / rolls each round)
  joined with data/challengers/boards.json (jobs.challenger_boards: the units each round).
- tactics.tools Diamond+ stats (data/tactics/stats-diamond.json): item and carry-item numbers from a far
  bigger sample, shown next to the challenger ones.
- your games, to mark what you play (`yours`).

A game is a dict {placement, carry, rounds: [{round, level, rolls, hp, kind, board}]}, where board is
[{id, stars, items}] (ids already normalized to the set's ids). Rounds are in play order.

Definitions:
- opener: the 3 strongest units (most items, then stars, then cost) on the board at 2-1 (or the last board
  before it). Same 3 units = same opener, whatever their order, stars or items.
- win streak: the game won 3 or more stage-2 fights (PVP rounds) in a row; a fight is won when HP did not drop.
- first item: the first finished (not component) item seen on the board, and the round it appears.
- comp: the carry, as in L6 (most items on the last board, ties: stars).
- level timing: per game the first round at level 7 / 8 / 9; the median over games that got there.
- roll-down: per game the round with the most rolls (at least challengers.BIG_ROLL); the median.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from tftcoach import academy, challengers

from .stats import is_component

MIN_GAMES = 5          # an opener or a comp needs this many challenger games
CORE_SHARE = 0.6       # a unit is core when it is on this share of the comp's final boards
TRAIT_SHARE = 0.5      # a trait is listed when it is active on this share of them
HOLDER_MIN = 3         # games before a unit counts as an item's holder
ITEM_MIN = 3           # games before an item is listed
OPENER_ROUND = (2, 1)
OPENER_UNITS = 2     # 3-unit sets almost never repeat (104 different in 113 challenger games): group by 2
OPENER_SHOWN = 3     # the group's units, then the most common companions among the 3 strongest


def rk(label):
    return academy.round_key(label or "")


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def _median_round(labels):
    labels = sorted((x for x in labels if x), key=rk)
    return labels[(len(labels) - 1) // 2] if labels else None


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    return xs[(len(xs) - 1) // 2] if xs else None


def pct_share(x):
    """tactics.tools gives top-4 as a percent (50.86); every top4_rate here is a 0-1 share."""
    return round(x / 100, 4) if x is not None else None


def _place_stats(places):
    n = len(places)
    return {"games": n, "avg_place": _mean(places),
            "top4_rate": round(sum(p <= 4 for p in places) / n, 3) if n else None}


def finished(items):
    return [i for i in items or [] if i and not is_component(i)]


# --- per game ------------------------------------------------------------------------------------

def opener_board(g):
    best = None
    for r in g["rounds"]:
        if rk(r["round"]) > OPENER_ROUND:
            break
        if r.get("board"):
            best = r["board"]
    return best


def strongest(board, cost):
    """Most items, then stars, then cost."""
    return sorted(board or [], key=lambda u: (-len(u.get("items") or []), -(u.get("stars") or 1),
                                             -(cost(u["id"]) or 0), u["id"]))


def opener_key(board, cost, n=OPENER_UNITS):
    if not board or len(board) < n:
        return None
    return tuple(sorted(u["id"] for u in strongest(board, cost)[:n]))


def won_streak(g, k=3):
    hp, run = 100, 0
    for r in g["rounds"]:
        now = r.get("hp")
        if now is None:
            continue
        if rk(r["round"])[0] == 2 and r.get("kind") == "PVP":
            run = run + 1 if now >= hp else 0
            if run >= k:
                return True
        elif rk(r["round"])[0] > 2:
            break
        hp = now
    return False


def first_item(g):
    """(item id, round) of the first finished item on the board, or None."""
    for r in g["rounds"]:
        for u in r.get("board") or []:
            f = finished(u.get("items"))
            if f:
                return f[0], r["round"]
    return None


def final_board(g):
    return next((r["board"] for r in reversed(g["rounds"]) if r.get("board")), None)


def level_rounds(g):
    out = {}
    for r in g["rounds"]:
        lv = r.get("level") or 0
        for L in (7, 8, 9):
            if lv >= L and L not in out:
                out[L] = r["round"]
    return out


def rolldown(g):
    best = max(g["rounds"], key=lambda r: r.get("rolls") or 0, default=None)
    if not best or (best.get("rolls") or 0) < challengers.BIG_ROLL:
        return None
    return best["round"], best.get("level")


# --- the page ------------------------------------------------------------------------------------

class Ctx:
    """What the page needs from the API state: names, icons, costs, the set's trait model, tactics stats."""

    def __init__(self, names, icon, cost, traits=None, tactics=None):
        self.names, self.icon, self.cost, self.traits, self.tactics = names, icon, cost, traits, tactics

    def unit(self, uid, **extra):
        return {"id": uid, "name": self.names(uid), "icon": self.icon("unit", uid), "cost": self.cost(uid), **extra}

    def item(self, iid):
        return {"id": iid, "name": self.names(iid), "icon": self.icon("item", iid)}

    def items(self, ids):
        return [self.item(i) for i in ids]


def openers(theirs, mine, ctx, n=OPENER_UNITS):
    groups, my_groups = defaultdict(list), defaultdict(list)
    for g in theirs:
        b = opener_board(g)
        key = opener_key(b, ctx.cost, n)
        if key:
            groups[key].append((g, b))
    for g in mine:
        key = opener_key(opener_board(g), ctx.cost, n)
        if key:
            my_groups[key].append(g["placement"])
    out = []
    for key, rows in groups.items():
        if len(rows) < MIN_GAMES:
            continue
        pos = defaultdict(list)
        mates = Counter()
        for _, b in rows:
            top = [u["id"] for u in strongest(b, ctx.cost)]
            for i, uid in enumerate(top):
                pos[uid].append(i)
            mates.update(u for u in top[:OPENER_SHOWN] if u not in key)
        shown = sorted(key, key=lambda u: (sum(pos[u]) / len(pos[u]), u))
        shown += [u for u, _ in mates.most_common(OPENER_SHOWN - len(shown))]
        units = []
        for uid in shown:
            held = [u for _, b in rows for u in b if u["id"] == uid]
            stars = Counter(u.get("stars") or 1 for u in held).most_common(1)[0][0]
            sets = Counter(tuple(sorted(u.get("items") or [])) for u in held).most_common(1)[0][0]
            units.append(ctx.unit(uid, stars=stars, items=ctx.items(sets),
                                 share=1.0 if uid in key else round(mates[uid] / len(rows), 3)))
        firsts = defaultdict(list)
        for g, _ in rows:
            f = first_item(g)
            if f:
                firsts[f[0]].append(f[1])
        common = sorted(firsts.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:3]
        places = [g["placement"] for g, _ in rows]
        mp = my_groups.get(key) or []
        out.append({"key": "+".join(key), "units": units, **_place_stats(places),
                    "win_streak_rate": round(sum(won_streak(g) for g, _ in rows) / len(rows), 3),
                    "common_carousel_or_first_items": [
                        {"item": ctx.item(i), "games": len(rs), "round": _median_round(rs)} for i, rs in common],
                    "yours": _place_stats(mp) if mp else None})
    out.sort(key=lambda o: (o["avg_place"], -o["games"]))
    return out


def _guide(c, ctx):
    lines = []
    lt = c["level_timing"]
    lv = [f"level {L} at {lt[f'lvl{L}']}" for L in (7, 8, 9) if lt.get(f"lvl{L}")]
    if lv:
        s = ", ".join(lv)
        lines.append(s[0].upper() + s[1:])
    if c["rolldown_round"]:
        star = c["carry_stars"]
        goal = (f" for the 3-star {c['carry_name']}" if star["three"] >= 0.5 else
                f" for the 2-star {c['carry_name']}" if star["two_plus"] >= 0.5 else "")
        at = f" at level {c['rolldown_level']}" if c["rolldown_level"] else ""
        lines.append(f"Biggest roll at {c['rolldown_round']}{at}{goal}")
    top = (c["carry_items"] or [None])[0]
    if top and top["games"] >= 2:
        lines.append(f"{c['carry_name']} items: " + ", ".join(i["name"] for i in top["items"])
                     + f" ({top['games']} games, avg place {top['avg_place']:.2f})")
    elif c["carry_item_counts"]:
        nb = c["games_with_boards"]
        lines.append(f"{c['carry_name']} items most built: "
                     + ", ".join(f"{x['item']['name']} ({x['games']} of {nb})" for x in c["carry_item_counts"][:3]))
    core = [u["name"] for u in c["core_units"] if u["id"] != c["carry"]][:6]
    if core:
        lines.append("Core: " + ", ".join(core))
    tr = [f"{t['name']} {t['units']}" for t in c["traits"][:4]]
    if tr:
        lines.append("Traits: " + ", ".join(tr))
    if c["yours"]:
        y = c["yours"]
        lines.append(f"You: {y['games']} games at avg place {y['avg_place']:.2f}; "
                     f"top players {c['avg_place']:.2f}")
    return lines


def comps(theirs, mine, ctx):
    by_carry = defaultdict(list)
    for g in theirs:
        if g.get("carry"):
            by_carry[g["carry"]].append(g)
    total = len(theirs) or 1
    my_by = defaultdict(list)
    for g in mine:
        if g.get("carry"):
            my_by[g["carry"]].append(g["placement"])
    out = []
    for carry, gs in by_carry.items():
        if len(gs) < MIN_GAMES:
            continue
        places = [g["placement"] for g in gs]
        finals = [(g, final_board(g)) for g in gs]
        finals = [(g, b) for g, b in finals if b]
        nb = len(finals)
        present = Counter()
        stars = defaultdict(Counter)
        for _, b in finals:
            for uid in {u["id"] for u in b}:
                present[uid] += 1
            for u in b:
                stars[u["id"]][u.get("stars") or 1] += 1
        core = [ctx.unit(uid, cost=ctx.cost(uid), share=round(n / nb, 3),
                         stars=stars[uid].most_common(1)[0][0])
                for uid, n in present.most_common() if nb and n / nb >= CORE_SHARE]
        sets, others, singles = defaultdict(list), defaultdict(Counter), defaultdict(list)
        carry_st = []
        for g, b in finals:
            for u in b:
                f = tuple(sorted(finished(u.get("items"))))
                if u["id"] == carry:
                    carry_st.append(u.get("stars") or 1)
                    for i in set(f):
                        singles[i].append(g["placement"])
                    if len(f) == 3:
                        sets[f].append(g["placement"])
                elif len(f) >= 2:
                    others[u["id"]][f] += 1
        carry_items = sorted(sets.items(), key=lambda kv: (-len(kv[1]), _mean(kv[1]), kv[0]))[:3]
        other_items = []
        for uid in [u["id"] for u in core if u["id"] != carry]:
            if others[uid]:
                f, n = others[uid].most_common(1)[0]
                if n >= 2:
                    other_items.append({"unit": ctx.unit(uid), "items": ctx.items(f), "games": n})
        traits = []
        if ctx.traits and nb:
            seen = defaultdict(list)
            for _, b in finals:
                for t in ctx.traits.active([{"id": u["id"], "items": u.get("items") or []} for u in b]):
                    if not t.get("unique"):
                        seen[t["id"]].append((t["tier"], t["units"]))
            for tid, xs in sorted(seen.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                if len(xs) / nb >= TRAIT_SHARE:
                    tier, units = Counter(xs).most_common(1)[0][0]
                    traits.append({"id": tid, "name": ctx.names(tid), "icon": ctx.icon("trait", tid),
                                   "tier": tier, "units": units, "share": round(len(xs) / nb, 3)})
        lvls = [level_rounds(g) for g in gs]
        rds = [rolldown(g) for g in gs]
        rds = [r for r in rds if r]
        mp = my_by.get(carry) or []
        diamond = ((ctx.tactics or {}).get("units") or {}).get(carry) or {}
        c = {"key": carry, "name": ctx.names(carry), "carry": carry, "carry_name": ctx.names(carry), "carry_icon": ctx.icon("unit", carry),
             "core_units": core,
             "carry_items": [{"items": ctx.items(f), "games": len(p), "avg_place": _mean(p)} for f, p in carry_items],
             "carry_item_counts": [{"item": ctx.item(i), "games": len(p), "avg_place": _mean(p)}
                                   for i, p in sorted(singles.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:5]],
             "other_items": other_items, "traits": traits,
             "level_timing": {**{f"lvl{L}": _median_round([x.get(L) for x in lvls]) for L in (7, 8, 9)},
                              "reached": {f"lvl{L}": round(sum(L in x for x in lvls) / len(gs), 3) for L in (7, 8, 9)}},
             "rolldown_round": _median_round([r for r, _ in rds]),
             "rolldown_level": _median([lv for _, lv in rds]),
             "carry_stars": {"two_plus": round(sum(s >= 2 for s in carry_st) / len(carry_st), 3) if carry_st else 0,
                             "three": round(sum(s >= 3 for s in carry_st) / len(carry_st), 3) if carry_st else 0},
             **_place_stats(places), "games_with_boards": nb,
             "play_rate": round(len(gs) / total, 3),
             "diamond_items": ctx.items(diamond.get("top_items") or []),
             "yours": _place_stats(mp) if mp else None}
        c["guide"] = _guide(c, ctx)
        out.append(c)
    out.sort(key=lambda c: (c["avg_place"], -c["games"]))
    return out


def items(theirs, ctx):
    held = defaultdict(lambda: defaultdict(list))   # item -> unit -> placements
    on_board = defaultdict(list)
    firsts = Counter()
    with_boards = 0
    for g in theirs:
        b = final_board(g)
        if not b:
            continue
        with_boards += 1
        f = first_item(g)
        if f:
            firsts[f[0]] += 1
        seen = set()
        for u in b:
            for i in set(finished(u.get("items"))):
                held[i][u["id"]].append(g["placement"])
                seen.add(i)
        for i in seen:
            on_board[i].append(g["placement"])
    diamond = (ctx.tactics or {}).get("items") or {}
    out = []
    for i, places in on_board.items():
        if len(places) < ITEM_MIN:
            continue
        holders = [{**ctx.unit(u), **_place_stats(p)}
                   for u, p in held[i].items() if len(p) >= HOLDER_MIN]
        holders.sort(key=lambda h: (h["avg_place"], -h["games"]))
        d = diamond.get(i) or {}
        out.append({**ctx.item(i), **_place_stats(places),
                    "best_holders": holders[:3],
                    "first_slam_rate": round(firsts[i] / with_boards, 3) if with_boards else None,
                    "diamond": {"games": d.get("count"), "avg_place": d.get("place"), "top4_rate": pct_share(d.get("top4"))}
                               if d else None})
    out.sort(key=lambda x: (-x["games"], x["avg_place"]))
    return out


def build(theirs, mine, ctx, sources):
    return {"sources": sources, "openers": openers(theirs, mine, ctx), "starters": openers(theirs, mine, ctx, n=1), "comps": comps(theirs, mine, ctx),
            "items": items(theirs, ctx)}
