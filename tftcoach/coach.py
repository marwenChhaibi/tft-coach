"""L1: compare one finished game with top players' boards on the same patch.

Each finding splits the top players' boards into "like yours" and "the better
choice", and reports the gap in average placement between the two groups.
These gaps are associations from end-of-game data, not proof of cause: a board
that survived longer also ends with a higher level and more upgrades. The
report says so. Findings need minimum sample sizes; below them they stay quiet.
"""
from __future__ import annotations

from collections import Counter, defaultdict

MIN_BENCH = 200     # boards on the patch before any comparison is made
MIN_COMP = 30       # boards needed to call something "this comp"
MIN_BUCKET = 10     # boards needed on each side of a comparison
MIN_SHARE = 0.25    # the better option must be something top players reach often
MIN_EFFECT = 0.2    # placement gap worth mentioning
MIN_AUGMENT = 15
WEAK_AUGMENT = 0.25
GOLD_WASTE = 10
MAX_FINDINGS = 5
# Riot's new game client reports "TFT Unreal Version ?.?.?.?", with no patch number. For those
# games the comparison uses top players' games of the same set from the days before the game.
WINDOW_DAYS = 14


def period(game):
    """What the top-player boards cover, in words: the patch when Riot names it."""
    if game.get("patch") and game["patch"] != "unknown":
        return f"patch {game['patch']}"
    return f"Set {game.get('set_number')}, {WINDOW_DAYS} days before this game"


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def avg_place(boards):
    return mean(b["placement"] for b in boards)


def _gap(low, high):
    """Average placement of `low` minus `high` (positive = `high` placed better)."""
    if len(low) < MIN_BUCKET or len(high) < MIN_BUCKET:
        return None
    lo, hi = avg_place(low), avg_place(high)
    return lo - hi, lo, hi


def _finding(key, title, detail, places, n):
    return {"key": key, "title": title, "detail": detail, "places": round(places, 2), "n": n}


def comp_group(game, bench):
    if game.get("carry"):
        g = [b for b in bench if b["carry"] == game["carry"]]
        if len(g) >= MIN_COMP:
            return "carry", g
    if game.get("top_trait"):
        g = [b for b in bench if b["top_trait"] == game["top_trait"]]
        if len(g) >= MIN_COMP:
            return "trait", g
    return None, []


def best_comps(bench, exclude=None, k=3):
    by = defaultdict(list)
    for b in bench:
        if b["carry"]:
            by[b["carry"]].append(b["placement"])
    ranked = sorted((mean(p), c, len(p)) for c, p in by.items()
                    if len(p) >= MIN_COMP and c != exclude)
    return ranked[:k]


def comp_label(game, kind, name):
    if kind == "trait":
        return f"{name(game['top_trait'])} comps"
    return f"{name(game['carry'])} carry"


# --- findings ----------------------------------------------------------------
def f_comp(game, kind, group, bench, name):
    if not group:
        return None
    base, comp = avg_place(bench), avg_place(group)
    gap = comp - base
    if gap < MIN_EFFECT:
        return None
    alts = best_comps(bench, exclude=game.get("carry"))
    alt_txt = ", ".join(f"{name(c)} carry ({a:.1f})" for a, c, _ in alts)
    detail = (f"Top players' boards built around {comp_label(game, kind, name)} average "
              f"{comp:.1f} place ({period(game)}), against {base:.1f} for all their boards.")
    if alt_txt:
        detail += f" Strongest comps right now: {alt_txt}."
    return _finding("comp", "Weak comp right now", detail, gap, len(group))


def f_stars(game, kind, group, name):
    if kind != "carry":
        return None
    t = game.get("carry_tier") or 1
    low = [b for b in group if (b["carry_tier"] or 1) <= t]
    high = [b for b in group if (b["carry_tier"] or 1) > t]
    r = _gap(low, high)
    share = len(high) / len(group)
    if not r or share < MIN_SHARE or r[0] < MIN_EFFECT:
        return None
    gap, lo, hi = r
    detail = (f"Your {name(game['carry'])} was {t}★. {share:.0%} of top players on this comp "
              f"got it to {t + 1}★ or more; they average {hi:.1f} place against {lo:.1f} "
              f"at {t}★ or less.")
    return _finding("stars", f"Carry stayed {t}★", detail, gap, len(group))


def f_items(game, kind, group, name):
    if kind != "carry":
        return None
    counts = Counter(i for b in group for i in set(b["carry_items"]))
    top = [i for i, _ in counts.most_common(3)]
    if len(top) < 3:
        return None

    def overlap(items):
        return len(set(items) & set(top))

    if overlap(game.get("carry_items") or []) >= 2:
        return None
    low = [b for b in group if overlap(b["carry_items"]) <= 1]
    high = [b for b in group if overlap(b["carry_items"]) >= 2]
    r = _gap(low, high)
    share = len(high) / len(group)
    if not r or share < MIN_SHARE or r[0] < MIN_EFFECT:
        return None
    gap, lo, hi = r
    yours = ", ".join(name(i) for i in game.get("carry_items") or []) or "no items"
    theirs = ", ".join(f"{name(i)} ({counts[i] / len(group):.0%})" for i in top)
    detail = (f"Your {name(game['carry'])} had: {yours}. Top players' most common items on it: "
              f"{theirs}. Boards with at least 2 of those average {hi:.1f} place against "
              f"{lo:.1f} without.")
    return _finding("items", "Off-meta items on your carry", detail, gap, len(group))


def f_level(game, group):
    lvl = game.get("level") or 0
    low = [b for b in group if (b["level"] or 0) <= lvl]
    high = [b for b in group if (b["level"] or 0) > lvl]
    r = _gap(low, high)
    share = len(high) / len(group) if group else 0
    if not r or share < MIN_SHARE or r[0] < MIN_EFFECT:
        return None
    gap, lo, hi = r
    detail = (f"You finished at level {lvl}. {share:.0%} of top players on this comp reached "
              f"level {lvl + 1}+; they average {hi:.1f} place against {lo:.1f} at level {lvl} "
              f"or below. Part of this gap is survival (longer games mean more levels), so "
              f"read it as: level earlier when you are stable.")
    return _finding("level", f"Finished at level {lvl}", detail, gap, len(group))


def f_gold(game, bench):
    gold = game.get("gold_left") or 0
    if game["placement"] == 1 or gold < GOLD_WASTE:
        return None
    out = [b for b in bench if b["placement"] >= 2]
    if len(out) < MIN_BUCKET:
        return None
    avg_gold = mean(b["gold_left"] or 0 for b in out)
    r = _gap([b for b in out if (b["gold_left"] or 0) >= GOLD_WASTE],
             [b for b in out if (b["gold_left"] or 0) < GOLD_WASTE])
    gap = max(r[0], 0.0) if r else 0.0
    detail = (f"You were knocked out with {gold} gold unspent. Top players have {avg_gold:.0f} "
              f"gold left on average when they go out: they spend it rolling or levelling "
              f"to survive.")
    return _finding("gold", f"Died with {gold} gold", detail, gap, len(out))


def f_augments(game, bench, name):
    base = avg_place(bench)
    weak = []
    for a in game.get("augments") or []:
        with_a = [b for b in bench if a in b["augments"]]
        if len(with_a) >= MIN_AUGMENT:
            avg = avg_place(with_a)
            if avg - base >= WEAK_AUGMENT:
                weak.append((avg - base, a, avg, len(with_a)))
    if not weak:
        return None
    weak.sort(reverse=True)
    parts = "; ".join(f"{name(a)} averages {avg:.1f} place ({n} games)" for _, a, avg, n in weak)
    detail = f"{parts}, against {base:.1f} for all top-player boards."
    title = "Weak augment pick" if len(weak) == 1 else "Weak augment picks"
    return _finding("augments", title, detail, weak[0][0], sum(w[3] for w in weak))


def analyze(game, bench, name=lambda x: x):
    kind, group = comp_group(game, bench)
    summary = {
        "placement": game["placement"], "level": game["level"], "patch": game["patch"],
        "period": period(game),
        "carry": game.get("carry"), "carry_tier": game.get("carry_tier"),
        "carry_items": game.get("carry_items") or [], "top_trait": game.get("top_trait"),
        "augments": game.get("augments") or [], "gold_left": game.get("gold_left"),
        "last_round": game.get("last_round"),
        "comp": comp_label(game, kind or "carry", name) if game.get("carry") else "unknown comp",
        "comp_n": len(group), "bench_n": len(bench),
        "comp_avg": avg_place(group), "bench_avg": avg_place(bench),
    }
    if len(bench) < MIN_BENCH:
        return {"summary": summary, "findings": [],
                "note": (f"Only {len(bench)} top-player boards for {period(game)} so far "
                         f"(need {MIN_BENCH}). Run sync again later.")}
    candidates = [
        f_comp(game, kind, group, bench, name),
        f_stars(game, kind, group, name),
        f_items(game, kind, group, name),
        f_level(game, group) if group else None,
        f_gold(game, bench),
        f_augments(game, bench, name),
    ]
    findings = sorted((f for f in candidates if f), key=lambda f: f["places"], reverse=True)
    note = None
    if not group:
        note = "Not enough top-player games on your comp yet for comp-specific checks."
    return {"summary": summary, "findings": findings[:MAX_FINDINGS], "note": note}
