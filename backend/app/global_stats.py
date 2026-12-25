"""GET /api/global: the strongest boards at each level, what they can become, and who wants which component,
from data/global/stats.json (jobs/global_stats.py). Everybody's games, not yours.

Two kinds of board, never compared with each other:
  levels 4-7   boards held on the way to a comp, ranked by the share of rounds they won;
  levels 8-10  boards the game ended on, ranked by average place (compare within one level only).

Component and item values are "places gained": the champion's average place with three normal items, minus
its average when the component (or item) is among them. Each champion is compared with itself, so a strong
champion does not make its items look strong; small samples are pulled towards 0 (SHRINK boards).
"""
from __future__ import annotations

from collections import defaultdict
from math import sqrt

from tftcoach.collect import TIERS, rank_span

HELD, FINAL = ("4", "5", "6", "7"), ("8", "9", "10")
MIN_HELD, MIN_FINAL = 1000, 300
MAX_BOARDS = 120
MIN_CHAMPION, MIN_CELL = 1000, 100      # boards: a champion with three items; one component on it
SHRINK = 500
NEXT, ENDS, OTHERS, HOLDERS = 3, 4, 4, 5
PLACE_SD = 2.2
LESS_PLAYED_MIN = 3000
MIN_RANK = 1000                         # boards of a comp at one rank, or its average there is not shown
# The smallest ranks have too few boards on their own, so they share an entry.
RANKS = [("BRONZE", "Iron and Bronze", ("IRON", "BRONZE")), ("SILVER", "Silver", ("SILVER",)), ("GOLD", "Gold", ("GOLD",)),
         ("PLATINUM", "Platinum", ("PLATINUM",)), ("EMERALD", "Emerald", ("EMERALD",)), ("DIAMOND", "Diamond", ("DIAMOND",)),
         ("MASTER", "Master and up", ("MASTER", "GRANDMASTER", "CHALLENGER"))]


def _mean(rows):
    n = sum(r[0] for r in rows)
    return n, (sum(r[0] * r[1] for r in rows) / n if n else None)


def _merge_boards(rows, kind):
    """One entry per set of units, over all the comps it was seen in."""
    by = defaultdict(list)
    for r in rows:
        by[tuple(r[0])].append(r)
    out = []
    for units, rs in by.items():
        n, avg = _mean([(r[1], r[2]) for r in rs])
        comps = defaultdict(list)
        for r in rs:
            comps[r[-1]].append((r[1], r[2]))
        b = {"units": list(units), "games": n, "avg": round(avg, 2),
             "win": round(_mean([(r[1], r[3]) for r in rs])[1], 3) if kind == "held" else None,
             "ends": [{"comp": c, "games": _mean(v)[0], "avg": round(_mean(v)[1], 2)} for c, v in comps.items()]}
        b["ends"].sort(key=lambda e: -e["games"])
        out.append(b)
    return out


def _strength(b):
    return (-b["win"], b["avg"]) if b["win"] is not None else (b["avg"], -b["games"])


def levels(raw):
    pools = {}
    for lvl in HELD + FINAL:
        kind = "held" if lvl in HELD else "final"
        rows = (raw.get(kind) or {}).get(lvl) or []
        low = MIN_HELD if kind == "held" else MIN_FINAL
        pools[lvl] = (kind, low, sorted((b for b in _merge_boards(rows, kind) if b["games"] >= low), key=_strength))
    out = []
    for lvl, (kind, low, boards) in pools.items():
        after = pools.get(str(int(lvl) + 1), (None, 0, []))[2]
        shown = []
        for b in boards[:MAX_BOARDS]:
            have, ways = set(b["units"]), {e["comp"] for e in b["ends"]}
            nxt = []
            for a in after:                                   # already strongest first
                add = [u for u in a["units"] if u not in have]
                if len(add) <= 2 and ways & {e["comp"] for e in a["ends"]}:
                    nxt.append({"units": a["units"], "add": add, "drop": [u for u in b["units"] if u not in a["units"]],
                                "games": a["games"], "avg": a["avg"], "win": a["win"]})
            nxt.sort(key=lambda x: len(x["drop"]))            # stable: keep the most units, then the strongest
            shown.append({**b, "ends": b["ends"][:ENDS], "next": nxt[:NEXT]})
        if boards:
            out.append({"level": int(lvl), "kind": kind, "min_games": low, "total": len(boards), "boards": shown})
    return out


def _gain(base, n, avg):
    return round((base - avg) * n / (n + SHRINK), 3)


def champions(raw):
    """[{unit, games, avg, components: [{id, gain, games}], items: [...], builds: [...]}], best component first."""
    recipes, per = raw.get("recipes") or {}, defaultdict(list)
    for unit, items, n, avg in raw.get("builds") or []:
        per[unit].append((n, avg, items))
    out = []
    for unit, rows in per.items():
        n, base = _mean(rows)
        if n < MIN_CHAMPION:
            continue
        comp, item = defaultdict(list), defaultdict(list)
        for r in rows:
            for i in set(r[2]):
                item[i].append(r)
            for c in {c for i in r[2] for c in recipes.get(i, ())}:
                comp[c].append(r)

        def values(groups):
            got = [(k, *_mean(v)) for k, v in groups.items()]
            return sorted(({"id": k, "gain": _gain(base, g, a), "games": g} for k, g, a in got if g >= MIN_CELL),
                          key=lambda x: -x["gain"])

        good = [r for r in rows if r[0] >= max(200, 0.01 * n)]
        good.sort(key=lambda r: r[1] + 2 * PLACE_SD / sqrt(r[0]))
        out.append({"unit": unit, "games": n, "avg": round(base, 2), "components": values(comp), "items": values(item),
                    "builds": [{"items": r[2], "games": r[0], "avg": round(r[1], 2)} for r in sorted(good[:5], key=lambda r: r[1])]})
    return sorted(out, key=lambda c: -c["games"])


def components(champs, recipes):
    """[{id, gain, games, champions, items: [{id, other, gain, games, holders}]}] for each normal component."""
    by_comp, by_item = defaultdict(list), defaultdict(list)
    for c in champs:
        for groups, key in ((by_comp, "components"), (by_item, "items")):
            for v in c[key]:
                groups[v["id"]].append({"unit": c["unit"], "gain": v["gain"], "games": v["games"]})

    def overall(rows):
        n, g = _mean([(r["games"], r["gain"]) for r in rows])
        return {"gain": round(g or 0, 3), "games": n}

    def best(rows):
        return sorted((r for r in rows if r["gain"] > 0), key=lambda r: -r["gain"])[:HOLDERS]

    out = []
    for cid, rows in by_comp.items():
        items = [{"id": i, "other": (r[1] if r[0] == cid else r[0]), **overall(by_item[i]), "holders": best(by_item[i])}
                 for i, r in recipes.items() if cid in r and i in by_item]
        out.append({"id": cid, **overall(rows), "champions": best(rows), "items": sorted(items, key=lambda x: -x["gain"])})
    return sorted(out, key=lambda c: -c["gain"])


def _parts(build, recipes):
    return sorted(c for i in build[1] for c in recipes.get(i, ()))


def _common(a, b):
    """How many components two sorted lists share, copies counted."""
    b, n = list(b), 0
    for x in a:
        if x in b:
            b.remove(x)
            n += 1
    return n


def comps(raw, name):
    """Every comp, best average first, with the comps that use the same units or the same components."""
    recipes, src = raw.get("recipes") or {}, raw.get("comps") or {}
    openers = defaultdict(dict)
    for lvl, rows in (raw.get("held") or {}).items():
        for r in sorted((r for r in rows if r[1] >= MIN_CELL), key=lambda r: -r[1]):
            openers[r[-1]].setdefault(lvl, {"units": r[0], "games": r[1], "avg": round(r[2], 2), "win": round(r[3], 3)})
    total = sum(c["games"] for c in src.values()) or 1
    by_games = sorted(c["games"] for c in src.values())
    by_avg = sorted(c["avg"] for c in src.values())
    median = by_games[len(by_games) // 2] if by_games else 0
    third = by_avg[len(by_avg) // 3] if by_avg else 0
    out = []
    for cid, c in src.items():
        others = []
        mine = _parts(c["builds"][0], recipes) if c["builds"] else []
        for oid, o in src.items():
            if oid == cid:
                continue
            shared = [u for u in c["units"] if u in o["units"]]
            parts = _common(mine, _parts(o["builds"][0], recipes)) if mine and o["builds"] else 0
            if len(shared) >= 4 or (len(shared) >= 2 and parts >= 4):
                others.append({"comp": oid, "shared": shared, "add": [u for u in o["units"] if u not in c["units"]],
                               "components": parts, "avg": round(o["avg"], 2)})
        others.sort(key=lambda x: (x["avg"], -len(x["shared"])))
        out.append({"id": cid, "label": " ".join(name(i) for i, _ in c["name"]) or name(c["units"][0]),
                    "carry": next((i for i, _ in c["name"] if i in c["units"]), c["units"][0]),  # then come the variants
                    "units": c["units"], "games": c["games"], "share": round(c["games"] / total, 4),
                    "avg": round(c["avg"], 2), "style": c["style"], "reach": c["reach"],
                    "less_played": LESS_PLAYED_MIN <= c["games"] < median and c["avg"] <= third,
                    "openers": [{"level": int(k), **v} for k, v in sorted(openers[cid].items())],
                    "builds": [{"unit": u, "items": i, "games": n, "avg": round(a, 2)} for u, i, n, a in c["builds"]],
                    "others": others[:OTHERS]})
    return sorted(out, key=lambda c: c["avg"])


def rank_group(tier):
    """The entry of RANKS a tier belongs to; None when unranked."""
    return next((k for k, _, tiers in RANKS if (tier or "").upper() in tiers), None)


def scope(raw):
    """{id, label}: the ranks behind each comp's own `games` and `avg`. MetaTFT does not say and changes it (Emerald and
    up until 24 December 2026, Diamond and up since). None when the numbers fit no group."""
    src = (raw.get("comps") or {}).values()
    span = rank_span(sum(c["games"] for c in src),
                     {t: sum((c.get("ranks") or {}).get(t, (0,))[0] for c in src) for t in TIERS})
    if not span:
        return None
    word = span.rstrip("+").capitalize()
    return {"id": span, "label": "All ranks" if span == "ALL" else f"{word} and up" if span.endswith("+") else word}


def by_rank(raw):
    """([{id, label, games}], {comp: {rank: {games, share, avg, less_played}}}). A comp is only ever compared with
    the other comps at the same rank: the comp's own `games` and `avg` cover several ranks (scope)."""
    src, ranks, out = raw.get("comps") or {}, [], defaultdict(dict)
    for key, label, tiers in RANKS:
        got = {cid: _mean([v for t, v in (c.get("ranks") or {}).items() if t in tiers]) for cid, c in src.items()}
        got = {cid: v for cid, v in got.items() if v[0]}
        total = sum(n for n, _ in got.values())
        if not total:
            continue
        ranks.append({"id": key, "label": label, "games": total})
        median = sorted(n for n, _ in got.values())[len(got) // 2]
        avgs = sorted(a for n, a in got.values() if n >= MIN_RANK)
        third = avgs[len(avgs) // 3] if avgs else 0
        for cid, (n, a) in got.items():
            enough = n >= MIN_RANK
            out[cid][key] = {"games": n, "share": round(n / total, 4), "avg": round(a, 2) if enough else None,
                             "less_played": enough and n < median and a <= third}
    return ranks, out


def _ids(x, units, items):
    """Collects every unit and item id used, so the page gets each name and icon once."""
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ("unit", "carry"):
                units.add(v)
            elif k in ("units", "add", "drop", "shared"):
                units.update(v)
            elif k == "other":
                items.add(v)
            elif k == "items" and v and isinstance(v[0], str):
                items.update(v)
            else:
                _ids(v, units, items)
    elif isinstance(x, list):
        for v in x:
            _ids(v, units, items)


def view(raw, name, unit, item, tier=None):
    """raw = the job's file; name(id), unit(id) and item(id) = display data; tier = your own rank.
    None when there is no file yet."""
    if not raw.get("comps"):
        return None
    champs = champions(raw)
    out = {"levels": levels(raw), "champions": champs, "components": components(champs, raw.get("recipes") or {}),
           "comps": comps(raw, name)}
    ranks, per = by_rank(raw)
    for c in out["comps"]:
        c["ranks"] = per.get(c["id"], {})
    mine = rank_group(tier)
    out.update(ranks=ranks, scope=scope(raw), your_rank=mine if any(r["id"] == mine for r in ranks) else None)
    units, items = set(), set()
    _ids(out, units, items)
    for c in champs:
        items |= {v["id"] for v in c["items"] + c["components"]}
    for c in out["components"]:
        items |= {c["id"]} | {i["id"] for i in c["items"]}
    return {"set": raw.get("set"), "source": "MetaTFT", "games": sum(c["games"] for c in out["comps"]), **out,
            "units": {u: unit(u) for u in sorted(units)}, "items": {i: item(i) for i in sorted(items)}}
