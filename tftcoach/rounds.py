"""Layer 4 findings: what went wrong round by round, from a replayed timeline.

Reference = players who finished top 4 in your own recorded lobbies (you
excluded), so "behind on levels" means behind the people who beat you, at
your rank. Every finding is costed in the health you lost in the rounds it
covers, which is a fact from the game, not an estimate.
"""
from __future__ import annotations

LEVEL_GAP = 1.0      # levels behind the top-4 average before it counts
MIN_REF = 8          # top-4 samples needed at a round to compare against
MIN_HP_COST = 10     # a level gap only matters if it cost this much health
BANK_GOLD = 60       # going into a fight with this much is 10+ above interest cap
HELD_ROUNDS = 7      # a component idle on the bench this many rounds in a row
MAX_FINDINGS = 5


def _alive(r):
    return (r["hp_start"] or 0) > 0


def _lost(r):
    return max(0, (r["hp_start"] or 0) - max(r["hp_end"] or 0, 0))


def _fights(t):
    return [r for r in t["rounds"] if r["kind"] in ("PVP", "PVE") and r["fight_level"] and _alive(r)]


def _my_level(t, r):
    """Lobby-reported level, the same source the reference uses."""
    v = r["lobby"].get(t["me"]) or {}
    return v.get("level") or r["fight_level"]


def _span(rounds):
    labs = [r["round"] for r in rounds]
    return labs[0] if len(labs) == 1 else f"{labs[0]} to {labs[-1]}"


def _list(labels, limit=4):
    labels = list(labels)
    more = f" and {len(labels) - limit} more" if len(labels) > limit else ""
    return ", ".join(labels[:limit]) + more


def f_levels(t, ref, name):
    hit = []
    for r in _fights(t):
        b = ref.get(r["round"])
        if r["kind"] == "PVP" and b and b["n"] >= MIN_REF and b["level"] - _my_level(t, r) >= LEVEL_GAP:
            hit.append(r)
    hp = sum(_lost(r) for r in hit)
    if not hit or hp < MIN_HP_COST:
        return None
    mine = sorted({_my_level(t, r) for r in hit})
    theirs = sum(ref[r["round"]]["level"] for r in hit) / len(hit)
    lv = f"level {mine[0]}" if len(mine) == 1 else f"level {mine[0]}–{mine[-1]}"
    return {"key": "levels", "title": f"Behind on levels ({_span(hit)})", "hp": hp,
            "rounds": [r["round"] for r in hit],
            "detail": f"You were {lv} in {_n(len(hit), 'fight')} ({_list(r['round'] for r in hit)}) while the "
                      f"lobby's top 4 averaged {theirs:.1f}. You lost {hp} HP in those fights."}


def f_ahead(t, ref, name):
    """Levelled well ahead of the top 4 but still losing: gold went into levels, not into upgrades."""
    hit = []
    for r in _fights(t):
        b = ref.get(r["round"])
        if (r["kind"] == "PVP" and b and b["n"] >= MIN_REF and _my_level(t, r) - b["level"] >= LEVEL_GAP
                and _lost(r) > 0):
            hit.append(r)
    hp = sum(_lost(r) for r in hit)
    if not hit or hp < MIN_HP_COST:
        return None
    mine = sorted({_my_level(t, r) for r in hit})
    theirs = sum(ref[r["round"]]["level"] for r in hit) / len(hit)
    lv = f"level {mine[0]}" if len(mine) == 1 else f"level {mine[0]}–{mine[-1]}"
    last = hit[-1]
    gap = ""
    if ref[last["round"]].get("hp") is not None:
        gap = (f" By {last['round']} you had {max(last['hp_end'], 0)} HP; the top 4 averaged "
               f"{ref[last['round']]['hp']:.0f}.")
    return {"key": "ahead", "title": f"Levelled ahead but kept losing ({_span(hit)})", "hp": hp,
            "rounds": [r["round"] for r in hit],
            "detail": f"You were {lv} in {_n(len(hit), 'lost fight')} ({_list(r['round'] for r in hit)}) while the "
                      f"lobby's top 4 averaged {theirs:.1f}, and lost {hp} HP in them.{gap} A level adds a slot, "
                      f"but when the board keeps losing, the same gold spent on rerolls for 2-star units "
                      f"usually holds health better."}


def _n(k, word):
    return f"{k} {word}" if k == 1 else f"{k} {word}s"


STREAK = 4           # this many PvP losses in a row is a streak worth a finding


def _streaks(t):
    """Runs of PvP losses; PvE rounds and carousels do not break a run, a PvP win does."""
    runs, cur = [], []
    for r in _fights(t):
        if r["kind"] != "PVP":
            continue
        if r["outcome"] == "defeat":
            cur.append(r)
        else:
            if cur:
                runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return [run for run in runs if len(run) >= STREAK]


def f_streak(t, ref, name):
    runs = _streaks(t)
    if not runs:
        return None
    run = max(runs, key=lambda run: sum(_lost(r) for r in run))
    hp = sum(_lost(r) for r in run)
    if hp < MIN_HP_COST:
        return None
    last = run[-1]
    gold = max(r["fight_gold"] or 0 for r in run)
    b = ref.get(last["round"]) or {}
    vs = (f" The lobby's top 4 averaged {b['hp']:.0f} HP at that point." if b.get("hp") is not None
          and b.get("n", 0) >= MIN_REF else "")
    return {"key": "streak", "title": f"Lost {len(run)} fights in a row ({_span(run)})", "hp": hp,
            "rounds": [r["round"] for r in run],
            "detail": f"You went from {run[0]['hp_start']} to {max(last['hp_end'], 0)} HP while holding up to "
                      f"{gold} gold.{vs} " + (
                          "A lose streak pays a little gold, but once health falls well behind the lobby, "
                          "spend: roll or level to win fights before the HP is gone."
                          if int(run[0]["round"].split("-")[0]) <= 4 else
                          "This late, a run of losses means the board stopped keeping up with the final boards: "
                          "2-star your carries, finish their items, or pivot while you still have HP.")}


def f_bank(t, ref, name):
    hit = [r for r in _fights(t) if (r["fight_gold"] or 0) >= BANK_GOLD and _lost(r) > 0]
    if not hit:
        return None
    hp = sum(_lost(r) for r in hit)
    where = _list(f"{r['round']} ({r['fight_gold']} gold)" for r in hit)
    return {"key": "bank", "title": f"Lost fights while holding {BANK_GOLD}+ gold", "hp": hp,
            "rounds": [r["round"] for r in hit],
            "detail": f"{where}: you lost {hp} HP in these fights. Interest stops at 50 gold, so the "
                      f"gold above it could have bought a level or rolls before the fight."}


def _short(t, r):
    """Units on board at this fight, or None when unsure. The live board feed misses some units
    (summons, transformed forms), so only the end-of-game board snapshot is trusted."""
    snap = (t.get("boards") or {}).get(r["round"], {}).get(t["me"])
    if snap is None or r["fight_level"] is None:
        return None
    n = len(snap)
    return n if n < r["fight_level"] else None


def f_empty(t, ref, name):
    hit = [r for r in _fights(t) if _short(t, r) is not None]
    if not hit:
        return None
    hp = sum(_lost(r) for r in hit)
    where = _list(f"{r['round']} ({_short(t, r)} units at level {r['fight_level']})" for r in hit)
    return {"key": "empty", "title": "Fought with an empty board slot", "hp": hp,
            "rounds": [r["round"] for r in hit],
            "detail": f"{where}. Even a weak unit in the free slot adds a trait or soaks damage. "
                      f"You lost {hp} HP in these fights."}


def held_components(t):
    """Components that sat on your item bench HELD_ROUNDS+ rounds in a row: (name, first, last, n)."""
    snaps = [(r["round"], {n: c for n, c in r["bench_items"]}) for r in t["rounds"]
             if r["bench_items"] is not None and _alive(r)]
    runs, open_ = [], {}
    for lab, items in snaps:
        comps = {n for n in items if "_Component_" in n}
        for n in list(open_):
            if n not in comps:
                first, last, k = open_.pop(n)
                runs.append((n, first, last, k))
        for n in comps:
            first, _, k = open_.get(n, (lab, lab, 0))
            open_[n] = (first, lab, k + 1)
    runs += [(n, f, l, k) for n, (f, l, k) in open_.items()]
    return sorted((r for r in runs if r[3] >= HELD_ROUNDS), key=lambda r: -r[3])


def f_held(t, ref, name):
    runs = held_components(t)
    if not runs:
        return None
    parts = [f"{name(n)} from {a} to {b} ({k} rounds)" for n, a, b, k in runs[:3]]
    return {"key": "held", "title": "Item components left unused on the bench", "hp": 0, "rounds": [],
            "detail": "; ".join(parts) + ". A component on the bench does nothing: slam it into "
                      "an item, or put it on a unit you are keeping."}


PASS_GOLD = 5        # gold left at the fight that could have bought any unit


def _kept(t):
    """Units on your last fielded board: the ones the game was played around."""
    for r in reversed(t["rounds"]):
        if r["board"]:
            return {u["name"] for u in r["board"]}
    return set()


def passed_copies(t):
    """Per round: copies of your own 1-star board units that the shop showed and you skipped
    while ending the round with PASS_GOLD+ gold. Only rounds with shop data count."""
    kept, out = _kept(t), []
    for r in _fights(t):
        if not r.get("shops") or (r["fight_gold"] or 0) < PASS_GOLD or r["round"].startswith("1-"):
            continue
        want = {u["name"] for u in r["board"] if u["stars"] == 1 and u["name"] in kept}
        seen = {}
        for shop in r["shops"]:
            for n in shop:
                if n in want:
                    seen[n] = seen.get(n, 0) + 1
        for n in r.get("bought") or []:
            if n in seen:
                seen[n] -= 1
        missed = {n: k for n, k in seen.items() if k > 0}
        if missed:
            out.append((r, missed))
    return out


def f_passed(t, ref, name):
    hit = passed_copies(t)
    if not hit:
        return None
    hp = sum(_lost(r) for r, _ in hit)
    per = {}
    for r, missed in hit:
        for n, k in missed.items():
            k0, labs = per.get(n, (0, []))
            per[n] = (k0 + k, labs + [r["round"]])
    parts = [f"{name(n)} ×{k} ({_list(labs, 3)})" for n, (k, labs) in sorted(per.items(), key=lambda x: -x[1][0])]
    total = sum(k for k, _ in per.values())
    if hp < MIN_HP_COST and total < 3:      # one stray copy in a cheap round is noise
        return None
    return {"key": "passed", "title": f"Skipped {total} {'copy' if total == 1 else 'copies'} of your own units",
            "hp": hp, "rounds": [r["round"] for r, _ in hit],
            "detail": f"{_list(parts, 4)}. Each was on your board at 1 star, the shop showed another copy, "
                      f"and you still went into the fight with {PASS_GOLD}+ gold. Two more copies make a 2-star, "
                      f"which roughly doubles a unit's strength. You lost {hp} HP in those rounds."}


FINDINGS = (f_streak, f_levels, f_ahead, f_bank, f_empty, f_held, f_passed)


REROLL_COST, XP_COST, MAX_INTEREST = 2, 4, 5


def interest(gold):
    """Interest the game pays on gold held: 1 per 10, at most 5."""
    return min(max(gold or 0, 0) // 10, MAX_INTEREST)


def economy(t):
    """Where the gold went, per stage. Interest is worked out from the gold you held at each
    fight (the game pays it on the gold you end the round with, so it is close, not exact)."""
    stages = {}
    for r in _fights(t):
        st = r["round"].split("-")[0]
        if st == "1":
            continue
        s = stages.setdefault(st, {"stage": st, "fights": 0, "gold": 0, "interest": 0, "max_interest": 0,
                                   "rerolls": 0, "xp": 0, "bought": 0, "full": 0})
        g = r["fight_gold"] or 0
        s["fights"] += 1
        s["gold"] += g
        s["interest"] += interest(g)
        s["max_interest"] += MAX_INTEREST
        s["full"] += g >= 50
        s["rerolls"] += REROLL_COST * r["rolls"]
        s["xp"] += XP_COST * r["xp_buys"]
        s["bought"] += len(r.get("bought") or [])
    rows = [dict(s, avg_gold=s["gold"] / s["fights"]) for _, s in sorted(stages.items(), key=lambda x: int(x[0]))]
    total = {k: sum(s[k] for s in rows) for k in ("fights", "interest", "max_interest", "rerolls", "xp", "bought", "full")}
    return {"stages": rows, "total": total}


def apm(t):
    """Actions a minute of active play, for the game and per stage, from MetaTFT's running counters
    (they start with its session, so only the change between rounds counts; a counter that goes
    backwards means MetaTFT restarted, and that step is skipped). None when the source has no counters."""
    pts = [(r["round"].split("-")[0], r["actions_total"], r["active_min"]) for r in t["rounds"]
           if r.get("actions_total") is not None and r.get("active_min") is not None]
    acts, mins = {}, {}
    for (_, a0, m0), (st, a1, m1) in zip(pts, pts[1:]):
        if a1 < a0 or m1 < m0:
            continue
        acts[st] = acts.get(st, 0) + a1 - a0
        mins[st] = mins.get(st, 0) + m1 - m0
    total_m = sum(mins.values())
    if total_m < 1:
        return None
    return {"game": sum(acts.values()) / total_m,
            "stages": [(st, acts[st] / mins[st]) for st in sorted(mins, key=int) if mins[st] >= 0.5]}


def rolldowns(t, min_rolls=3):
    return [(r["round"], r["rolls"], _my_level(t, r) or r["level_start"], r["gold_start"], r["fight_gold"])
            for r in t["rounds"] if r["rolls"] >= min_rolls]


def analyze(t, ref, name):
    found = [f for f in (fn(t, ref, name) for fn in FINDINGS) if f]
    found.sort(key=lambda f: -f["hp"])
    fights = _fights(t)
    hp_by_stage = {}
    for r in t["rounds"]:
        s = r["round"].split("-")[0]
        hp_by_stage[s] = hp_by_stage.get(s, 0) + _lost(r)
    return {
        "findings": found[:MAX_FINDINGS],
        "rolldowns": rolldowns(t),
        "economy": economy(t),
        "apm": apm(t),
        "summary": {
            "placement": t["placement"], "tier": t["tier"], "out_at": t["rounds"][-1]["round"] if t["rounds"] else "?",
            "final_level": max((r["fight_level"] or 0 for r in t["rounds"]), default=0),
            "rolls": sum(r["rolls"] for r in t["rounds"]),
            "bought": sum(len(r.get("bought") or []) for r in t["rounds"]),
            "xp_buys": sum(r["xp_buys"] for r in t["rounds"]),
            "fights": len(fights), "hp_by_stage": hp_by_stage,
        },
    }


CHECKPOINTS = ("2-1", "3-2", "4-1", "4-2", "5-1")


def across(timelines, ref):
    """Recurring patterns over all imported games (the start of layer 3)."""
    lv = {c: [] for c in CHECKPOINTS}
    bank = empty = held = streaks = with_items = passed = with_shops = 0
    early = {"top4": [], "bottom4": []}    # interest per fight in stages 2-3, everyone still alive
    speed = {"top4": [], "bottom4": []}    # actions a minute, games whose source counted them
    for t in timelines:
        if any(r["bench_items"] is not None for r in t["rounds"]):
            with_items += 1           # only games whose source recorded the item bench
        if any(r.get("shops") for r in t["rounds"]):
            with_shops += 1
            passed += sum(sum(m.values()) for _, m in passed_copies(t))
        for r in t["rounds"]:
            if r["round"] in lv and _alive(r) and _my_level(t, r):
                lv[r["round"]].append(_my_level(t, r))
        bank += sum(1 for r in _fights(t) if (r["fight_gold"] or 0) >= BANK_GOLD)
        empty += sum(1 for r in _fights(t) if _short(t, r) is not None)
        held += len(held_components(t))
        streaks += len(_streaks(t))
        ap = apm(t)
        if ap:
            speed["top4" if t["placement"] <= 4 else "bottom4"].append(ap["game"])
        e = [s for s in economy(t)["stages"] if s["stage"] in ("2", "3")]
        if e:
            early["top4" if t["placement"] <= 4 else "bottom4"].append(
                sum(s["interest"] for s in e) / sum(s["fights"] for s in e))
    n = len(timelines) or 1
    return {
        "games": len(timelines),
        "avg_place": sum(t["placement"] for t in timelines) / n if timelines else None,
        "levels": [(c, sum(v) / len(v) if v else None, ref.get(c, {}).get("level"), ref.get(c, {}).get("n", 0))
                   for c, v in lv.items()],
        "bank_per_game": bank / n, "empty_per_game": empty / n,
        "held_per_game": held / with_items if with_items else None,
        "streaks_per_game": streaks / n,
        "passed_per_game": passed / with_shops if with_shops else None,
        "early_interest": {k: (sum(v) / len(v) if v else None, len(v)) for k, v in early.items()},
        "apm": {k: (sum(v) / len(v) if v else None, len(v)) for k, v in speed.items()},
    }
