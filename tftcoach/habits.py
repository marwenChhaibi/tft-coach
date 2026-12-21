"""Layer 3: your recurring habits, ranked by what they cost in placement, and how each moves week by week.

A habit is one of the round-by-round findings (rounds.FINDINGS). For each one:
- how often it shows up (share of the games where it could be seen at all),
- the average place in games with it against games without it,
- places a game = that gap times how often it shows up.
The gap is a comparison between your own games, not proof of cause: a habit that comes with losing
(a long losing streak) looks costlier than one that only leads to losing.
"""
from __future__ import annotations

import datetime as dt

from . import rounds

LABELS = {
    "streak": "Long runs of lost fights (4+)",
    "levels": "Behind the lobby's top 4 on levels",
    "ahead": "Levelled ahead but kept losing",
    "bank": f"Lost fights holding {rounds.BANK_GOLD}+ gold",
    "empty": "Fought with an empty board slot",
    "held": "Item components left idle 7+ rounds",
    "passed": "Skipped copies of your own units",
}
MIN_SIDE = 5     # games needed on each side (with / without) before a place gap is shown
WEEKS = 6        # weeks shown in the week-by-week table


def _eligible(t, key):
    """Can this game show the habit at all? Item bench and shops are not recorded by every source."""
    if key == "held":
        return any(r.get("bench_items") is not None for r in t["rounds"])
    if key == "passed":
        return any(r.get("shops") for r in t["rounds"])
    return True


def found_keys(t, ref, name):
    return {f["key"] for f in (fn(t, ref, name) for fn in rounds.FINDINGS) if f}


def week_of(t):
    ts = t.get("started_at") or t.get("ended_at")
    if not ts:
        return None
    y, w, _ = dt.datetime.fromtimestamp(ts, dt.timezone.utc).isocalendar()
    return f"{y}-W{w:02d}"


def _monday(week):
    y, w = week.split("-W")
    return dt.date.fromisocalendar(int(y), int(w), 1)


def _mean(v):
    return sum(v) / len(v) if v else None


def habits(timelines, ref, name):
    games = [(t, found_keys(t, ref, name)) for t in timelines]
    out = []
    for key, label in LABELS.items():
        seen = [(t["placement"], key in keys) for t, keys in games if _eligible(t, key)]
        if not seen:
            continue
        w = [p for p, hit in seen if hit]
        wo = [p for p, hit in seen if not hit]
        gap = _mean(w) - _mean(wo) if len(w) >= MIN_SIDE and len(wo) >= MIN_SIDE else None
        share = len(w) / len(seen)
        out.append({"key": key, "label": label, "games": len(seen), "hit": len(w), "share": share,
                    "place_with": _mean(w), "place_without": _mean(wo), "gap": gap,
                    "per_game": gap * share if gap is not None else None})
    out.sort(key=lambda h: (h["per_game"] is None, -(h["per_game"] or 0), -h["share"]))

    by_week = {}
    for t, keys in games:
        wk = week_of(t)
        if wk:
            by_week.setdefault(wk, []).append((t, keys))
    weeks = []
    for wk in sorted(by_week)[-WEEKS:]:
        gs = by_week[wk]
        share = {}
        for h in out:
            el = [keys for t, keys in gs if _eligible(t, h["key"])]
            share[h["key"]] = (sum(1 for k in el if h["key"] in k) / len(el)) if el else None
        weeks.append({"week": wk, "monday": _monday(wk).strftime("%d %b"), "games": len(gs),
                      "avg_place": _mean([t["placement"] for t, _ in gs]), "share": share})
    return {"habits": out, "weeks": weeks}
