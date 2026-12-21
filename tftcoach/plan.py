"""Layer 2: the before-game planner, one page to read before you queue.

It is built from what the other layers already know, never during a game:
- the 3 habits that cost you the most places a game (L3), each with one rule to play by,
- the level pace of the players who finished top 4 in your own lobbies (L4),
- the comps top players win with right now (L0: challenger-ladder boards of the newest set,
  the last WINDOW_DAYS days), with their carry items, core units and final level,
- your own record on each comp over the same days.

Nothing here reads a running game: the page is rebuilt by the after-game refresh.
"""
from __future__ import annotations

import datetime as dt
import html
import json
from collections import Counter, defaultdict
from pathlib import Path

from . import report
from .riot import RANKED_TFT_QUEUE

WINDOW_DAYS = 14
MIN_COMP = 30        # top-player boards before a comp is listed
COMPS = 8            # comps listed
HABITS = 3
CORE_UNITS = 6
MIN_YOURS = 3        # your games on a comp before a verdict is given
MIN_REF = 10         # top-player boards before their average on a comp is shown next to yours
PRIOR = 20           # ranking pulls each comp's average toward 4.5 as if it had 20 more boards
DAY_MS = 86_400_000


def _rule(key, levels):
    """One rule per habit, phrased for before the game. `levels` = {stage: top-4 level}."""
    pace = ", ".join(f"{lv:.0f} at {s}" for s, lv in levels.items()) if levels else ""
    return {
        "streak": "Decide now: after 3 lost fights in a row with your health below the lobby's, "
                  "the next gold goes into rolls or a level, not the bank.",
        "levels": f"Keep the lobby's level pace: {pace}." if pace else
                  "Keep up with the lobby's levels; do not fall a level behind.",
        "ahead": "Levelling ahead only pays when the board wins. If you are ahead and still losing, "
                 "roll for upgrades instead of the next level.",
        "bank": "Interest stops at 50 gold. Going into a fight above 60 while losing is gold doing nothing.",
        "empty": "Before each fight, count your units against your level: every slot filled.",
        "held": "Slam components into items early; a component on the bench does nothing.",
        "passed": "Buy copies of units you are keeping whenever you have 5+ gold.",
    }.get(key, "")


def _window(db, set_number=None, now_ms=None):
    """Newest set's ranked top-player boards from the last WINDOW_DAYS days of data."""
    if set_number is None:
        r = db.conn.execute("SELECT MAX(set_number) FROM boards WHERE queue_id=?",
                            (RANKED_TFT_QUEUE,)).fetchone()
        set_number = r[0]
    if set_number is None:
        return None, None, []
    if now_ms is None:
        now_ms = db.conn.execute("SELECT MAX(game_datetime) FROM boards WHERE set_number=?",
                                 (set_number,)).fetchone()[0]
    rows = db.conn.execute(
        "SELECT b.* FROM boards b JOIN elite e ON e.puuid=b.puuid "
        "WHERE b.queue_id=? AND b.set_number=? AND b.game_datetime >= ?",
        (RANKED_TFT_QUEUE, set_number, now_ms - WINDOW_DAYS * DAY_MS)).fetchall()
    return set_number, now_ms, [db._board(r) for r in rows]


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def comps(boards, name, stats=None, k=COMPS):
    """The k carries top players place best with, each with the items, units and level they use."""
    by = defaultdict(list)
    for b in boards:
        if b["carry"]:
            by[b["carry"]].append(b)
    out = []
    for carry, g in by.items():
        if len(g) < MIN_COMP:
            continue
        items = Counter(i for b in g for i in b["carry_items"])
        units = Counter(u["id"] for b in g for u in {u["id"]: u for u in b["units"]}.values()
                        if u["id"] != carry)
        unit_stat = (stats or {}).get("units", {}).get(carry) or {}
        out.append({
            "carry": carry,
            "label": f"{name(carry)} carry",
            "place": _mean(b["placement"] for b in g),
            "top4": sum(b["placement"] <= 4 for b in g) / len(g),
            "boards": len(g),
            "share": len(g) / len(boards),
            "level": _mean(b["level"] for b in g),
            "two_star": sum((b["carry_tier"] or 1) >= 2 for b in g) / len(g),
            "items": [(name(i), n / len(g)) for i, n in items.most_common(3)],
            "units": [name(u) for u, _ in units.most_common(CORE_UNITS)],
            "wide": unit_stat.get("place"),
        })
    out.sort(key=lambda c: _ranked_place(c["place"], c["boards"]))
    return out[:k]


def _ranked_place(place, n):
    """Average place shrunk toward the 4.5 middle: few boards cannot top the list on luck alone."""
    return (place * n + 4.5 * PRIOR) / (n + PRIOR)


def reference(boards, name):
    """Top players' average place and board count for every carry with MIN_REF+ boards."""
    by = defaultdict(list)
    for b in boards:
        if b["carry"]:
            by[b["carry"]].append(b["placement"])
    return {f"{name(c)} carry": (_mean(p), len(p)) for c, p in by.items() if len(p) >= MIN_REF}


def your_comps(entries, since_ms, ref):
    """Your ranked games since `since_ms`, grouped by comp, against top players on the same comp."""
    by = defaultdict(list)
    for g in entries.values():
        if (g.get("when") or 0) >= since_ms and g.get("comp") and g.get("placement"):
            by[g["comp"]].append(g["placement"])
    rows = []
    for comp, places in by.items():
        mine = _mean(places)
        verdict = ""
        if len(places) >= MIN_YOURS:
            verdict = "keep" if mine <= 4.0 else ("drop" if mine >= 5.0 else "")
        rows.append({"comp": comp, "games": len(places), "place": mine, "top": (ref.get(comp) or (None, 0))[0],
                     "top_n": (ref.get(comp) or (None, 0))[1],
                     "verdict": verdict})
    rows.sort(key=lambda r: (-r["games"], r["place"]))
    return rows


def habits(across):
    hs = [h for h in ((across or {}).get("habits") or {}).get("habits", []) if (h.get("per_game") or 0) > 0]
    hs.sort(key=lambda h: -h["per_game"])
    return hs[:HABITS]


def level_pace(across):
    """{stage: top-4 average level} from your recorded lobbies."""
    return {s: ref for s, _mine, ref, _n in (across or {}).get("levels", []) if ref is not None}


def build(db, across, entries, name, stats=None, now_ms=None):
    set_number, end_ms, boards = _window(db, now_ms=now_ms)
    top = comps(boards, name, stats) if boards else []
    since = (end_ms or 0) - WINDOW_DAYS * DAY_MS
    return {
        "set": set_number, "end": end_ms, "boards": len(boards),
        "matches": len({b["match_id"] for b in boards}),
        "habits": habits(across), "levels": (across or {}).get("levels", []),
        "pace": level_pace(across), "comps": top,
        "yours": your_comps(entries or {}, since, reference(boards, name)) if end_ms else [],
        "games": (across or {}).get("games"),
    }


def _p(v):
    return "–" if v is None else f"{v:.1f}"


def render(p):
    e = html.escape
    body = ["<h1>Before your next game</h1>"]
    when = dt.datetime.fromtimestamp(p["end"] / 1000).strftime("%d %b") if p.get("end") else ""
    body.append(f"<p class='sub'>Read it before you queue. Built from your last {p.get('games') or 0} "
                f"recorded games and {p['matches']} challenger-ladder games"
                + (f" of Set {p['set']} (the {WINDOW_DAYS} days to {e(when)})" if p.get("set") else "")
                + ".</p>")

    body.append(f"<h2>Your plan: {len(p['habits']) or 'no'} thing{'s' if len(p['habits']) != 1 else ''} to watch</h2>")
    if p["habits"]:
        for i, h in enumerate(p["habits"], 1):
            body.append(
                f"<div class='f'><h3>{i}. {e(h['label'])}<span class='cost'>≈ {h['per_game']:.2f} places a game</span></h3>"
                f"<p>{e(_rule(h['key'], p['pace']))}</p>"
                f"<div class='n'>In {h['share']:.0%} of your games ({h['hit']} of {h['games']}); "
                f"average place {h['place_with']:.1f} with it, {h['place_without']:.1f} without.</div></div>")
    else:
        body.append("<p class='ok'>Not enough recorded games yet to rank your habits.</p>")

    if p["levels"]:
        rows = "".join(f"<tr><td>{e(s)}</td><td class='num'>{_p(ref)}</td><td class='num'>{_p(mine)}</td></tr>"
                       for s, mine, ref, _n in p["levels"])
        body.append("<h2>Level pace</h2><p class='small'>Average level of the players who finished top 4 "
                    "in your recorded lobbies, against yours.</p><table class='small'><tr><th>Stage</th>"
                    "<th class='num'>Top 4</th><th class='num'>You</th></tr>" + rows + "</table>")

    if p["comps"]:
        rows = []
        for c in p["comps"]:
            items = ", ".join(f"{e(n)} ({s:.0%})" for n, s in c["items"])
            rows.append(
                f"<div class='f'><h3>{e(c['label'])}<span class='cost'>{c['place']:.2f} avg · "
                f"{c['top4']:.0%} top 4</span></h3>"
                f"<p>Items on the carry: {items or '–'}.</p>"
                f"<p>With: {e(', '.join(c['units'])) or '–'}.</p>"
                f"<div class='n'>{c['boards']} top-player boards ({c['share']:.0%} of them) · final level "
                f"{c['level']:.1f} · carry 2★+ in {c['two_star']:.0%}"
                + (f" · Diamond+ average {c['wide']:.2f} (tactics.tools)" if c.get("wide") else "")
                + "</div></div>")
        body.append(f"<h2>Comps that win right now</h2><p class='small'>The {len(p['comps'])} carries "
                    f"top players place best with (at least {MIN_COMP} boards each), best first; a carry with few boards is ranked as if its average were closer to 4.5, so luck cannot put it on top.</p>"
                    + "".join(rows))
    else:
        body.append("<h2>Comps that win right now</h2><p class='small'>No challenger-ladder games of the "
                    "newest set yet: run the sync.</p>")

    shown = [r for r in p["yours"] if r["games"] >= 2]
    once = [r for r in p["yours"] if r["games"] < 2]
    if p["yours"]:
        rows = "".join(
            f"<tr><td>{e(r['comp'])}</td><td class='num'>{r['games']}</td><td class='num'>{_p(r['place'])}</td>"
            f"<td class='num'>{_p(r['top'])}</td><td>{e(r['verdict'])}</td></tr>" for r in shown)
        more = (f"<p class='small'>Played once: {len(once)} more comps, "
                f"{sum(r['place'] <= 4 for r in once)} of them top 4.</p>") if once else ""
        body.append(f"<h2>Your comps, last {WINDOW_DAYS} days</h2><p class='small'>Keep = you average 4.0 or "
                    f"better over {MIN_YOURS}+ games; drop = 5.0 or worse.</p><table class='small'><tr><th>Comp</th>"
                    "<th class='num'>Games</th><th class='num'>Your avg</th><th class='num'>Top players</th>"
                    "<th></th></tr>" + rows + "</table>" + more)

    body.append("<p class='note'>Comp numbers are what goes with winning on the challenger ladder, not proof "
                "that the comp wins for you. Nothing on this page reads a game in progress: it is rebuilt "
                "after each game.</p><p class='note'><a href='quiz.html'>Practice quiz</a> · <a href='challengers.html'>You vs challengers</a> · <a href='index.html'>All games</a></p>")
    return report._page("TFT coach – before your next game", "".join(body))


def write(out_dir, db, name, stats=None, now_ms=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    across = out / "across.json"
    games = out / "games.json"
    a = json.loads(across.read_text(encoding="utf-8")) if across.exists() else None
    g = json.loads(games.read_text(encoding="utf-8")) if games.exists() else {}
    p = build(db, a, g, name, stats, now_ms)
    path = out / "plan.html"
    path.write_text(render(p), encoding="utf-8")
    return path, p
