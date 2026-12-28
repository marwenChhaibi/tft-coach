"""Lobby analysis: the other seven players in your games, and what that says you should play.

Before-game and after-game only (nothing here is meant for a live game).

A lobby game is
    {"match_id", "set", "me": your name, "source": "metatft" | "riot" | "metatft+riot",
     "players": [{"name", "placement", "final": [unit], "level", "traits" (list or None),
                  "stages": {"3-2": {"board": [unit], "level"}, ...}}]}
with unit = {"id", "stars", "items"}. Two sources feed it:
- MetaTFT recordings of your games keep every player's board at every stage (`to_timeline`'s "boards")
  and every player's final place ("final"): `from_timeline`.
- Riot match data in tft.db keeps every player's end board, level and traits: `from_riot`. When both
  exist, `merge` keeps MetaTFT's stage boards and Riot's end boards.
Only matches with you in them are lobby games; the elite matches in tft.db are not.

Comp = carry, as everywhere else: the unit holding the most items (ties: more stars, then cost).

What `analyse` returns:
- lobby_meta: every carry the other players finished with, its play rate among their boards, their
  average place with it, and the challenger and Diamond+ numbers for the same carry.
- open_comps: score = strength x (1 - lobby play share) x your factor, where strength is the
  challenger top-4 rate of the comp (when it has CHALLENGER_MIN games) else the Diamond+ top-4 rate of
  the unit, and your factor is your top-4 rate with it when you have YOUR_MIN games, else NEUTRAL
  (0.5: the top-4 rate of any lobby). crowded_comps: the TOP carries most others played;
  open_comps leaves those out, so a comp is in one list at most.
- contest: your average place by how many others held your carry unit on their board (0, 1, 2+) at
  3-2 and at 4-1 (MetaTFT boards) or at the end (when a game has no stage boards), the same for every
  lobby player as a baseline, and one rule when both buckets it compares have MIN_BUCKET games. The boards
  are the ones that were met and can miss units or a whole player, so 0 means "none seen", never "nobody".
- beat_you: the carries that finished above you most often, and how their boards differed from yours at
  3-2, 4-1 and 4-5: level, 2-star units and board value (cost x 3^(stars-1), the gold it took).
"""
from __future__ import annotations

from collections import Counter, defaultdict

from .academy import round_key

STAGES = ("3-2", "4-1", "4-5")
CONTEST_STAGES = ("3-2", "4-1")
CHALLENGER_MIN = 5   # challenger games a comp needs before its numbers are its strength
YOUR_MIN = 3         # your games with a carry before your result counts in its score
NEUTRAL = 0.5        # your factor without enough games: the top-4 rate of any lobby
MIN_BUCKET = 5       # games each compared bucket needs before the contest rule is said
SHARED_MIN = 4       # units a rival must share with your end board (and at least half of it) to contest you
PIVOT_MIN = 0.5      # places being contested must cost you on average before the rule says pivot
TOP = 5


# --- boards ------------------------------------------------------------------

def carry(board, cost=None):
    """The unit holding the most items (ties: stars, then cost); None when nobody holds an item."""
    held = [u for u in board or [] if u.get("id") and u.get("items")]
    if not held:
        return None
    return max(held, key=lambda u: (len(u["items"]), u.get("stars") or 1,
                                    (cost(u["id"]) if cost else 0) or 0, u["id"]))["id"]


def two_stars(board):
    return sum(1 for u in board or [] if (u.get("stars") or 1) >= 2)


def board_value(board, cost):
    """Gold the board took: cost x 3^(stars-1) per unit (units of unknown cost count 0)."""
    return sum((cost(u["id"]) or 0) * 3 ** ((u.get("stars") or 1) - 1) for u in board or [] if u.get("id"))


def holds(board, uid):
    return any(u.get("id") == uid for u in board or [])


def shared_units(mine, theirs):
    """The distinct units on both boards, in your board's order."""
    other = {u.get("id") for u in theirs or []}
    return [uid for uid in dict.fromkeys(u["id"] for u in mine or [] if u.get("id")) if uid in other]


def _metatft_units(pieces, norm):
    out = []
    for p in pieces or []:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        items = [p.get(f"item_{i}") for i in (1, 2, 3) if p.get(f"item_{i}")]
        try:
            stars = int(p.get("level") or 1)
        except (TypeError, ValueError):
            stars = 1
        out.append({"id": norm(p["name"]), "stars": stars, "items": items})
    return out


def _stage_label(labels, want):
    """The recorded label for a stage: itself, else the latest earlier round of the same stage."""
    if want in labels:
        return want
    main, sub = round_key(want)
    same = [lab for lab in labels if round_key(lab)[0] == main and round_key(lab) < (main, sub)]
    return max(same, key=round_key) if same else None


# --- sources -----------------------------------------------------------------

def from_timeline(t, set_n=None, norm=lambda u: u):
    """A MetaTFT timeline with lobby boards -> a lobby game (None without boards or final places)."""
    boards, final = t.get("boards") or {}, t.get("final") or {}
    ends = t.get("end_boards") or {}
    if not boards or len(final) < 2 or not t.get("me"):
        return None
    labels = sorted(boards, key=round_key)
    levels = {r["round"]: r.get("lobby") or {} for r in t.get("rounds") or []}
    players = []
    for name, place in final.items():
        seen = [lab for lab in labels if name in boards[lab]]
        last = _metatft_units(ends[name], norm) if ends.get(name) else (
            _metatft_units(boards[seen[-1]][name], norm) if seen else [])
        lvl = next((v.get("level") for lab in reversed(seen) for v in [levels.get(lab, {}).get(name) or {}]
                    if v.get("level")), None)
        stages = {lab: {"board": _metatft_units(boards[lab][name], norm),
                        "level": (levels.get(lab, {}).get(name) or {}).get("level")} for lab in seen}
        players.append({"name": name, "placement": place, "final": last, "level": lvl,
                        "traits": None, "stages": stages})
    return {"match_id": t.get("match_id"), "set": set_n if set_n is not None else t.get("set"),
            "me": t["me"], "source": "metatft", "players": sorted(players, key=lambda p: p["placement"])}


def from_riot(raw, me_puuid, norm=lambda u: u):
    """A Riot match (tft.db `matches.raw`) -> a lobby game (None when you are not in it)."""
    info = raw.get("info") or {}
    ps = info.get("participants") or []
    me = next((p for p in ps if p.get("puuid") == me_puuid), None)
    if me is None:
        return None
    name = lambda p: p.get("riotIdGameName") or p.get("puuid", "")[:8]  # noqa: E731
    players = []
    for p in ps:
        players.append({
            "name": name(p), "placement": p.get("placement"), "level": p.get("level"),
            "final": [{"id": norm(u["character_id"]), "stars": u.get("tier", 1),
                       "items": list(u.get("itemNames") or [])} for u in p.get("units") or []],
            "traits": [{"id": t["name"], "units": t.get("num_units", 0), "style": t.get("style", 0)}
                       for t in p.get("traits") or [] if t.get("tier_current", 0) > 0],
            "stages": {}})
    return {"match_id": (raw.get("metadata") or {}).get("match_id"), "set": info.get("tft_set_number"),
            "me": name(me), "source": "riot", "players": sorted(players, key=lambda p: p["placement"])}


def merge(mt, riot):
    """MetaTFT's stage boards with Riot's end boards, levels and traits (matched by name)."""
    if mt is None:
        return riot
    if riot is None:
        return mt
    by_name = {p["name"]: p for p in riot["players"]}
    players = []
    for p in mt["players"]:
        r = by_name.get(p["name"])
        players.append({**p, "final": r["final"], "level": r["level"] or p["level"], "traits": r["traits"]}
                       if r else p)
    return {**mt, "source": "metatft+riot", "players": players}


def find_me(rows, placements):
    """Your puuid: the one whose placement matches your recorded games most often.
    rows: (match_id, puuid, placement); placements: {match_id: your recorded placement}."""
    votes = Counter(puuid for mid, puuid, place in rows if placements.get(mid) == place)
    return votes.most_common(1)[0][0] if votes else None


def costs_from_rarity(rarity, known):
    """Shop cost for units your own boards never priced, from Riot's unit rarity.
    rarity: {unit: rarity}; known: {unit: cost}. The rarity -> cost map is learnt from the units in both
    (Riot's rarity numbers have changed between sets), so a rarity no known unit has stays unpriced."""
    by_rarity = defaultdict(Counter)
    for u, r in rarity.items():
        if u in known and r is not None:
            by_rarity[r][known[u]] += 1
    to_cost = {r: c.most_common(1)[0][0] for r, c in by_rarity.items()}
    return {u: to_cost[r] for u, r in rarity.items() if u not in known and r in to_cost}


# --- analysis ----------------------------------------------------------------

def _stats(places):
    n = len(places)
    if not n:
        return {"games": 0, "avg_place": None, "top4_rate": None}
    return {"games": n, "avg_place": round(sum(places) / n, 2),
            "top4_rate": round(sum(1 for p in places if p <= 4) / n, 3)}


def _me(g):
    return next((p for p in g["players"] if p["name"] == g["me"]), None)


def stage_of(p, stage):
    """A player's recorded stage: that round, else the latest earlier round of the same stage (or None)."""
    st = p.get("stages") or {}
    lab = _stage_label(list(st), stage)
    return st[lab] if lab else None


def _board_at(p, stage):
    """(board, where): the stage board when recorded, else the end board."""
    s = stage_of(p, stage)
    return (s["board"], stage) if s else (p["final"], "end")


def contest_count(g, p, uid, stage):
    """How many other players held `uid` on their board at `stage` (end board when not recorded)."""
    n = 0
    for o in g["players"]:
        if o is p:
            continue
        board, _ = _board_at(o, stage) if stage != "end" else (o["final"], "end")
        n += holds(board, uid)
    return n


def _bucket(n):
    return "2+" if n >= 2 else str(n)


def contest(games, cost=None):
    """Your place and everyone's place by how many others held the same carry unit."""
    out = {}
    for stage in (*CONTEST_STAGES, "end"):
        mine, everyone = defaultdict(list), defaultdict(list)
        from_boards = 0
        for g in games:
            me = _me(g)
            for p in g["players"]:
                c = carry(p["final"], cost)
                if not c:
                    continue
                b = _bucket(contest_count(g, p, c, stage))
                everyone[b].append(p["placement"])
                if p is me:
                    mine[b].append(p["placement"])
                    from_boards += stage != "end" and stage_of(p, stage) is not None
        out[stage] = {"you": {b: _stats(mine[b]) for b in ("0", "1", "2+")},
                      "everyone": {b: _stats(everyone[b]) for b in ("0", "1", "2+")},
                      "your_games_from_stage_boards": from_boards}
    return out


def contest_rule(buckets, pivot=None):
    """One rule from the contest numbers, or None plus the counts when a bucket is too small.
    Compares 0 against 2+ others; when 2+ is too small, 0 against 1 or more."""
    for stage in (*CONTEST_STAGES, "end"):
        you, every = buckets[stage]["you"], buckets[stage]["everyone"]
        cmp = [("0", "2+")]
        merged = None
        if you["2+"]["games"] < MIN_BUCKET:
            n1, n2 = you["1"]["games"], you["2+"]["games"]
            if n1 + n2:
                p = ((you["1"]["avg_place"] or 0) * n1 + (you["2+"]["avg_place"] or 0) * n2) / (n1 + n2)
                merged = {"games": n1 + n2, "avg_place": round(p, 2)}
            cmp = [("0", "1+")]
        lo, hi = cmp[0]
        a = you[lo]
        b = merged if hi == "1+" else you[hi]
        if not b or a["games"] < MIN_BUCKET or b["games"] < MIN_BUCKET:
            continue
        where = "at the end" if stage == "end" else f"at {stage}"
        others = "2 or more" if hi == "2+" else "1 or more"
        base = ""
        if hi == "2+" and every["0"]["games"] and every["2+"]["games"]:
            base = (f" Across all lobby players: {every['2+']['avg_place']:.1f} with 2 or more others seen on it "
                    f"against {every['0']['avg_place']:.1f} with none seen.")
        worse = b["avg_place"] - a["avg_place"]
        if worse >= PIVOT_MIN:
            text = (f"With {others} others seen holding your carry {where} you average {b['avg_place']:.1f} "
                    f"against {a['avg_place']:.1f} when none was seen with it ({b['games']} and {a['games']} games)."
                    + base + (f" The data says pivot {where if stage != 'end' else 'early'} to {pivot}." if pivot else ""))
        elif worse > 0:
            text = (f"Sharing your carry barely costs you: with {others} others seen holding it {where} you "
                    f"average {b['avg_place']:.1f} against {a['avg_place']:.1f} when none was seen with it "
                    f"({b['games']} and {a['games']} games), under {PIVOT_MIN} of a place." + base
                    + " Stay on your comp when it is shared.")
        else:
            text = (f"Sharing your carry has not cost you: with {others} others seen holding it {where} you "
                    f"average {b['avg_place']:.1f} against {a['avg_place']:.1f} when none was seen with it "
                    f"({b['games']} and {a['games']} games)." + base + " Stay on your comp when it is shared.")
        return {"stage": stage, "compared": [lo, hi], "uncontested": a, "contested": b,
                "cost_places": round(worse, 2), "text": text, "counts": None}
    counts = {st: {b: buckets[st]["you"][b]["games"] for b in ("0", "1", "2+")} for st in buckets}
    return {"stage": None, "compared": None, "uncontested": None, "contested": None, "cost_places": None,
            "text": None, "counts": counts}


def _stage_numbers(p, stage, cost):
    s = stage_of(p, stage)
    if not s:
        return None
    return {"level": s.get("level"), "two_stars": two_stars(s["board"]), "units": len(s["board"]),
            "board_value": board_value(s["board"], cost)}


def _avg(rows, key):
    vals = [r[key] for r in rows if r and r.get(key) is not None]
    return round(sum(vals) / len(vals), 2) if vals else None


def _avg_stage(rows):
    rows = [r for r in rows if r]
    return {"games": len(rows), **{k: _avg(rows, k) for k in ("level", "two_stars", "units", "board_value")}}


def beat_you(games, cost, unit=None, top=TOP):
    """Carries that finished above you most often, and the stage boards of everyone above you vs yours."""
    unit = unit or (lambda u: {"id": u})
    above = defaultdict(list)
    yours = {st: [] for st in STAGES}
    theirs = {st: [] for st in STAGES}
    winners = {st: [] for st in STAGES}
    per_carry = defaultdict(lambda: {st: [] for st in STAGES})
    n_games = 0
    for g in games:
        me = _me(g)
        if not me:
            continue
        n_games += 1
        for st in STAGES:
            yours[st].append(_stage_numbers(me, st, cost))
        for p in g["players"]:
            if p is me or p["placement"] >= me["placement"]:
                continue
            c = carry(p["final"], cost)
            if c:
                above[c].append(p["placement"])
            for st in STAGES:
                n = _stage_numbers(p, st, cost)
                theirs[st].append(n)
                if p["placement"] == 1:
                    winners[st].append(n)
                if c:
                    per_carry[c][st].append(n)
    you_avg = {st: _avg_stage(yours[st]) for st in STAGES}
    comps = []
    for c, places in sorted(above.items(), key=lambda kv: (-len(kv[1]), sum(kv[1]) / len(kv[1]), kv[0])):
        u = unit(c)
        comps.append({"carry": c, "carry_name": u.get("name"), "icon": u.get("icon"),
                      "times_above_you": len(places), "share_of_your_games": round(len(places) / n_games, 3),
                      "avg_place": round(sum(places) / len(places), 2),
                      "stages": {st: _avg_stage(per_carry[c][st]) for st in STAGES}})
    stages = {}
    for st in STAGES:
        a, t, w = you_avg[st], _avg_stage(theirs[st]), _avg_stage(winners[st])
        stages[st] = {"you": a, "above_you": t, "winners": w,
                      "difference": {k: (round(t[k] - a[k], 2) if t[k] is not None and a[k] is not None else None)
                                     for k in ("level", "two_stars", "units", "board_value")}}
    return {"games": n_games, "comps": comps[:top], "stages": stages}


def analyse(games, challenger=None, diamond=None, cost=None, unit=None, top=TOP):
    """games: lobby games (yours). challenger: {carry: {games, avg_place, top4_rate}} from challenger comps;
    diamond: {unit: {games, avg_place, top4_rate}} (Diamond+ boards with the unit); cost(uid) -> 1-5 or None;
    unit(uid) -> {"id", "name", "icon"}."""
    challenger, diamond = challenger or {}, diamond or {}
    cost = cost or (lambda u: None)
    unit = unit or (lambda u: {"id": u})
    others, mine = defaultdict(list), defaultdict(list)
    n_other = 0
    for g in games:
        me = _me(g)
        for p in g["players"]:
            c = carry(p["final"], cost)
            if p is me:
                if c:
                    mine[c].append(p["placement"])
                continue
            n_other += 1
            if c:
                others[c].append(p["placement"])

    def numbers(c):
        u = unit(c)
        ch, di, yo = challenger.get(c), diamond.get(c), mine.get(c) or []
        share = round(len(others.get(c) or []) / n_other, 4) if n_other else 0.0
        return u, ch, di, yo, share

    lobby_meta = []
    for c, places in sorted(others.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        u, ch, di, yo, share = numbers(c)
        lobby_meta.append({"carry": c, "carry_name": u.get("name"), "icon": u.get("icon"),
                           "play_rate": share, **_stats(places), "challenger": ch, "diamond": di,
                           "yours": _stats(yo) if yo else None})

    scored = []
    for c in set(challenger) | set(others) | set(mine):
        u, ch, di, yo, share = numbers(c)
        if ch and (ch.get("games") or 0) >= CHALLENGER_MIN and ch.get("top4_rate") is not None:
            strength, basis = ch["top4_rate"], "challenger"
        elif di and di.get("top4_rate") is not None:
            strength, basis = di["top4_rate"], "diamond"
        else:
            strength, basis = None, None      # still listed in crowded_comps, never in open_comps
        you = _stats(yo)
        factor = you["top4_rate"] if you["games"] >= YOUR_MIN else NEUTRAL
        scored.append({"carry": c, "carry_name": u.get("name"), "icon": u.get("icon"),
                       "score": round(strength * (1 - share) * factor, 4) if strength is not None else None,
                       "strength": strength, "strength_from": basis, "lobby_play_rate": share,
                       "lobby_games": len(others.get(c) or []), "your_factor": factor,
                       "your_factor_from": "your games" if you["games"] >= YOUR_MIN else "neutral 0.5",
                       "yours": you, "challenger": ch, "diamond": di})
    # One list per comp: crowded = the `top` carries other players finished with most; open = the best
    # scores among the rest, so a comp the lobby crowds is never also advised as open.
    crowded = sorted([r for r in scored if r["lobby_games"]],
                     key=lambda r: (-r["lobby_play_rate"], r["carry"]))[:top]
    taken = {r["carry"] for r in crowded}
    open_comps = sorted([r for r in scored if r["score"] is not None and r["carry"] not in taken],
                        key=lambda r: (-r["score"], r["carry"]))[:top]

    buckets = contest(games, cost)
    pivot = (open_comps[0]["carry_name"] or open_comps[0]["carry"]) if open_comps else None
    return {"games": len(games), "players": n_other + len(games),
            "stage_games": sum(1 for g in games if any(p.get("stages") for p in g["players"])),
            "lobby_meta": lobby_meta, "open_comps": open_comps, "crowded_comps": crowded,
            "contest": {"buckets": buckets, "rule": contest_rule(buckets, pivot)},
            "beat_you": beat_you(games, cost, unit, top)}


# --- one game ----------------------------------------------------------------

def game_view(g, cost=None, unit=None, item=None, traits_of=None):
    """The eight players of one game, and the winner's stage boards against yours."""
    cost = cost or (lambda u: None)
    unit = unit or (lambda u: {"id": u})
    item = item or (lambda i: {"id": i})
    me = _me(g)
    mine = carry(me["final"], cost) if me else None
    size = len(shared_units(me["final"], me["final"])) if me else 0
    players = []
    for p in sorted(g["players"], key=lambda p: p["placement"]):
        c = carry(p["final"], cost)
        rival = me is not None and p is not me
        common = shared_units(me["final"], p["final"]) if rival else []
        by_units = len(common) >= SHARED_MIN and 2 * len(common) >= size
        by_carry = bool(rival and mine and (
            c == mine or any(holds((stage_of(p, st) or {}).get("board"), mine)
                             for st in CONTEST_STAGES)))
        traits = p.get("traits")
        if traits is None and traits_of:
            traits = traits_of(p["final"])
        cu = unit(c) if c else {}
        players.append({"name": p["name"], "placement": p["placement"], "you": p is me,
                        "carry": c, "carry_name": cu.get("name"), "icon": cu.get("icon"),
                        "level": p.get("level"), "traits": traits or [],
                        "units": [{**unit(u["id"]), "stars": u.get("stars") or 1,
                                   "items": [item(i) for i in u.get("items") or []]} for u in p["final"]],
                        "board_value": board_value(p["final"], cost),
                        "contested_with_you": by_carry or by_units,
                        "contested_by": [k for k, on in (("carry", by_carry), ("units", by_units)) if on],
                        "shared_units": [unit(x) for x in common]})
    top = next((p for p in g["players"] if p is not me), None) if me and me["placement"] == 1 else \
        next((p for p in g["players"] if p["placement"] == 1), None)
    labels = sorted({st for p in (me, top) if p for st in (p.get("stages") or {})}, key=round_key)
    timeline = [{"round": st, "you": _stage_numbers(me, st, cost) if me else None,
                 "them": _stage_numbers(top, st, cost) if top else None} for st in labels]
    return {"match_id": g["match_id"], "set": g["set"], "source": g["source"],
            "your_carry": mine, "your_units": size, "players": players,
            "compared_with": top["name"] if top else None,
            "compared_with_placement": top["placement"] if top else None, "timeline": timeline}
