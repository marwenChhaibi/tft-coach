"""Numbers over a list of games (one set): units, comps, traits, augments, items, summary.

Every game here is a `Game` record built by state.py: final board, carry, active traits, augments.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Paris")


def _r(x, n=2):
    return round(x, n) if x is not None else None


def agg(places):
    places = [p for p in places if p]
    n = len(places)
    if not n:
        return {"games": 0, "avg_place": None, "top4_rate": None, "wins": 0}
    return {"games": n, "avg_place": _r(sum(places) / n),
            "top4_rate": _r(sum(1 for p in places if p <= 4) / n, 3),
            "wins": sum(1 for p in places if p == 1)}


def _rank(rows):
    rows.sort(key=lambda r: (-r["games"], r["avg_place"] if r["avg_place"] is not None else 9,
                             str(r.get("name") or r.get("comp") or "")))
    return rows


def units(games, name, costs):
    seen, carry = defaultdict(list), defaultdict(int)
    for g in games:
        for u in {u["unit"] for u in g["board"]}:
            seen[u].append(g["placement"])
        if g["carry"]:
            carry[g["carry"]] += 1
    return _rank([{"unit": u, "name": name(u), "cost": costs.get(u), **agg(p), "as_carry": carry[u]}
                  for u, p in seen.items()])


def comp_of(g, name):
    """Carry + its 2 strongest active traits that are not one-unit traits (strongest = colour, then
    unit count). The two trait ids are sorted in the key, so the same comp never splits in two."""
    picked = [t for t in g["traits"] if not t["unique"]][:2]
    carry = g["carry"]
    key = "|".join([carry or "-"] + sorted(t["id"] for t in picked))
    head = name(carry) if carry else "No carry"
    label = head + (" · " + " / ".join(t["name"] for t in picked) if picked else "")
    return key, label, [t["name"] for t in picked], [t["id"] for t in picked]


def comps(games, name):
    by = {}
    for g in games:
        key, label, tnames, tids = comp_of(g, name)
        c = by.setdefault(key, {"comp": label, "key": key, "carry": g["carry"],
                                "carry_name": name(g["carry"]) if g["carry"] else None,
                                "traits": tnames, "trait_ids": tids, "places": []})
        c["places"].append(g["placement"])
    out = []
    for c in by.values():
        out.append({**{k: v for k, v in c.items() if k != "places"}, **agg(c.pop("places"))})
    return _rank(out)


def traits(games, name):
    seen, tiers = defaultdict(list), defaultdict(list)
    for g in games:
        for t in g["traits"]:
            seen[t["id"]].append(g["placement"])
            tiers[t["id"]].append(t["tier"])
    return _rank([{"id": t, "name": name(t), **agg(p), "avg_tier": _r(sum(tiers[t]) / len(tiers[t]))}
                  for t, p in seen.items()])


def augments(games, name):
    seen = defaultdict(list)
    for g in games:
        for a in dict.fromkeys(g["augment_ids"]):
            seen[a].append(g["placement"])
    return _rank([{"id": a, "name": name(a), **agg(p)} for a, p in seen.items()])


def is_component(item_id):
    return "Component" in (item_id or "") or (item_id or "").startswith("TFT_Item_") and item_id[9:] in COMPONENTS


COMPONENTS = {"BFSword", "RecurveBow", "NeedlesslyLargeRod", "TearOfTheGoddess", "ChainVest", "NegatronCloak",
              "GiantsBelt", "SparringGloves", "Spatula", "FryingPan"}


def items(games, name):
    """Items on the end board: a game counts once per item however many copies; on_carry = games where the
    carry held it."""
    seen, carry = defaultdict(list), defaultdict(int)
    for g in games:
        held, on_carry = set(), set()
        for u in g["board"]:
            for i in u.get("items") or []:
                held.add(i)
                if g["carry"] and u["unit"] == g["carry"]:
                    on_carry.add(i)
        for i in held:
            seen[i].append(g["placement"])
        for i in on_carry:
            carry[i] += 1
    return _rank([{"id": i, "name": name(i), **agg(p), "on_carry": carry[i], "component": is_component(i)}
                  for i, p in seen.items()])


def day_of(ts):
    return datetime.fromtimestamp(ts, TZ).date().isoformat() if ts else None


def summary(games):
    s = agg([g["placement"] for g in games])
    places = {str(i): 0 for i in range(1, 9)}
    for g in games:
        if g["placement"] and 1 <= g["placement"] <= 8:
            places[str(g["placement"])] += 1
    days = defaultdict(list)
    for g in games:
        d = day_of(g["ended_ts"])
        if d:
            days[d].append(g["placement"])
    by_day = [{"date": d, "games": len(p), "avg_place": agg(p)["avg_place"],
               "top4_rate": agg(p)["top4_rate"]} for d, p in sorted(days.items())]
    return {"games": s["games"], "avg_place": s["avg_place"], "top4_rate": s["top4_rate"],
            "win_rate": _r(s["wins"] / s["games"], 3) if s["games"] else None, "wins": s["wins"],
            "placements": places, "by_day": by_day}
