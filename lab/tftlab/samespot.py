"""Rule tests across games: the same spot in different games, one player per game.

Our files hold one player per game, so `rules.py`, which pairs players of ONE lobby, finds almost no pairs in them.
Here a game with choice A is compared with games with choice B that were in the same spot, group by group.
Every number and word comes from `reports/TFT rules to test.md`, written before any rule was run. It must not change
after the first run, so neither may the five rules below.

    python -m tftlab.samespot count [--data /data]                   (clean games per side; never a place)
    python -m tftlab.samespot run --rule N --step 1|2 --who NAME     (once per rule and step; saves the result)

Places: 1 is best, so a gap (A minus B) below zero means A finished better.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import time
import traceback
import uuid
from pathlib import Path

import numpy as np

from tftcoach import challengers, metatft

from . import costs, fights, lock, names, patches, stamps

CLEAN_FROM = 1798243200        # 26 December 2026, 00:00 UTC: nobody looked at games from here on
LOBBY_GAP = 60                 # seconds between the ends of two recordings of one lobby
RESAMPLES = 2000
SEED = 19
MIN_SIDE = 30                  # fewer counted games on a side: no verdict
OPEN_SIDE = 100                # clean games per side before the locked games are opened
PRICES = "costs-2026-12-25.json", "e7113ca0721e03ef"
REROLL_COPIES = 6
PERIOD = "19.2b"               # the clean games of step 2
LIST = "list-2026-12-25.json", "5102164992926d31"  # the ids of the 25 December download list
# "on the games stored at that moment": the open old games stored when that list was finished. Games of an earlier date
# that a later download brought in stay out. Settled before any place was read, and saved before the first run.
STEP1 = "step1-games-2026-12-25.json", "d64eb404659a74bc"
LIST_BY = 1798718400           # 31 December 2026, 12:00 UTC: step 1 may run even if that list is not finished
LAST_COUNT = 1799154000        # 5 January 2027, 13:00 UTC: patches.py marks games uncertain from here on
ROUND = "r", "lvl", "hp0", "hp1", "gold", "xp", "xpm", "rolls", "me", "bench"


# ---- the words of the file, as named fields ------------------------------------------------------------------------

def level_cost(xp, xpm):
    """Gold to gain one level next round. 2 XP come free; XP is sold in fours."""
    return max(0, 4 * math.ceil((xpm - xp - 2) / 4))


def available(gold):
    """Gold next round, before spending: what was carried, interest, and the 5 every round gives."""
    return gold + min(5, gold // 10) + 5


def health_band(hp):
    return "under 40" if hp < 40 else "40-59" if hp < 60 else "60-79" if hp < 80 else "80 and up"


def copies(units):
    """{unit: single copies it is made of} over [[unit, stars, ...]]: 1, 3, 9, 27 for 1 to 4 stars"""
    out = {}
    for u in units:
        out[u[0]] = out.get(u[0], 0) + 3 ** (u[1] - 1)
    return out


def fields(game, p, r, prices, early=None):
    """The named fields of one game, or None when a board is missing. p: round before the choice; r: its round.

    A missing value is None. The final place is left out on purpose: `run` adds it, nothing else does.
    """
    rounds = {}
    for x in game["rounds"]:
        rounds.setdefault(x.get("r"), x)
    a, b = rounds.get(p), rounds.get(r)
    if not a or not b or not a.get("me") or a.get("bench") is None:
        return None
    f = {"lvl": a.get("lvl"), "gold": a.get("gold"), "xp": a.get("xp"), "xpm": a.get("xpm"), "hp": a.get("hp1"),
         "lvl_r": b.get("lvl"), "rolls_r": b.get("rolls"), "early_hp": (rounds.get(early) or {}).get("hp0")}
    units = [*a["me"], *a["bench"]]
    f["copies"] = copies(units)
    f["reroll"] = any(n >= REROLL_COPIES and prices.get(u) in (1, 2, 3) for u, n in f["copies"].items())
    f["two_stars"] = sum(u[1] >= 2 for u in units)
    f["level_cost"] = None if f["xp"] is None or f["xpm"] is None else level_cost(f["xp"], f["xpm"])
    f["available"] = None if f["gold"] is None else available(f["gold"])
    f["left"] = None if None in (f["level_cost"], f["available"]) else f["available"] - f["level_cost"]
    f["health_band"] = None if f["hp"] is None else health_band(f["hp"])
    return f


# ---- the five rules --------------------------------------------------------------------------------------------------
# uses: fields that must be there. spot: who faced the choice. side: "A", "B" or None (left out). group: compared inside.
# early: the round of the earlier-health check; none for rule 1, where everyone still has 100.

def _level(up):
    return lambda f: "A" if f["lvl_r"] >= up else "B" if f["lvl_r"] == up - 1 else None


def _left(f):
    return "10-29" if f["left"] < 30 else "30+"


SPEND = ("lvl", "gold", "xp", "xpm", "lvl_r")
RULES = {
    1: {"name": "stay level 3 at 2-1", "p": "1-4", "r": "2-1", "early": None, "uses": SPEND,
        "spot": lambda f: f["lvl"] == 3 and f["level_cost"] == 4,
        "side": lambda f: "A" if f["lvl_r"] == 3 else "B" if f["lvl_r"] >= 4 else None,
        "group": lambda f: (f["two_stars"] > 0, f["gold"] >= 5), "same": ("two_stars", "gold")},
    2: {"name": "pay for level 6 at 3-2", "p": "3-1", "r": "3-2", "early": "2-6", "uses": (*SPEND, "hp"),
        "spot": lambda f: f["lvl"] == 5 and f["level_cost"] > 0 and f["left"] >= 10,
        "side": _level(6), "group": lambda f: (f["health_band"],), "same": ("two_stars",)},
    3: {"name": "pay for level 7 at 3-5", "p": "3-3", "r": "3-5", "early": "3-1", "uses": (*SPEND, "hp"),
        "spot": lambda f: f["lvl"] == 6 and f["level_cost"] > 0 and f["gold"] >= 50,
        "side": _level(7), "group": lambda f: (f["health_band"], f["gold"] >= 60), "same": ("two_stars",)},
    4: {"name": "pay for level 8 at 4-2", "p": "4-1", "r": "4-2", "early": "3-6", "uses": (*SPEND, "hp"),
        "spot": lambda f: f["lvl"] == 7 and f["level_cost"] > 0 and f["left"] >= 10,
        "side": _level(8), "group": lambda f: (f["health_band"], _left(f)), "same": ("two_stars",)},
    5: {"name": "roll at level 8 at 4-2", "p": "4-1", "r": "4-2", "early": "3-6", "uses": (*SPEND, "hp", "rolls_r"),
        "spot": lambda f: f["lvl"] == 7 and f["left"] >= 10 and f["lvl_r"] >= 8,
        "side": lambda f: "A" if f["rolls_r"] >= 4 else "B" if f["rolls_r"] <= 2 else None,
        "group": lambda f: (f["health_band"], _left(f)), "same": ("two_stars",)},
}


def lobbies(games):
    """{game id: lobby number}. The file has no match id: a recording that ends within a minute of the last shares its lobby.

    Give it every challenger game of the step, before any filter, and never work it out again for a part of them.
    """
    out, n, last = {}, -1, None
    for g in sorted(games, key=lambda g: (g["ended"], g["id"])):
        if last is None or g["ended"] - last >= LOBBY_GAP:
            n += 1
        out[g["id"]], last = n, g["ended"]
    return out


def rows(games, rule, prices, lobby):
    """The games that enter a rule, oldest first: {id, ended, player, lobby, side, group, and the checks' values}."""
    out = []
    for g in games:
        if g["stamp"]["uncertain"]:
            continue
        f = fields(g, rule["p"], rule["r"], prices, rule["early"])
        if f is None or any(f[k] is None for k in rule["uses"]) or f["reroll"] or not rule["spot"](f):
            continue
        side = rule["side"](f)
        if side:
            out.append({"id": g["id"], "ended": g["ended"], "player": g["player"], "lobby": lobby[g["id"]], "side": side,
                        "group": (g["src"], g["stamp"]["period"], *rule["group"](f)),
                        "two_stars": f["two_stars"], "gold": f["gold"], "early_hp": f["early_hp"]})
    return sorted(out, key=lambda r: (r["ended"], r["id"]))


# ---- the comparison --------------------------------------------------------------------------------------------------

def counted(rs):
    """The games in groups that hold both choices."""
    have = {}
    for r in rs:
        have.setdefault(r["group"], set()).add(r["side"])
    return [r for r in rs if len(have[r["group"]]) == 2]


def sides(rs):
    return {s: sum(r["side"] == s for r in rs) for s in "AB"}


class Sample:
    """Counted games as arrays. `gap(times)` is the averaged group difference when row i is taken times[i] times."""

    def __init__(self, rs, value):
        self.rows = counted([r for r in rs if r[value] is not None])
        ids = {g: i for i, g in enumerate(dict.fromkeys(r["group"] for r in self.rows))}
        self.k = len(ids)
        self.g = np.array([ids[r["group"]] for r in self.rows], int)
        self.a = np.array([r["side"] == "A" for r in self.rows], bool)
        self.v = np.array([r[value] for r in self.rows], float)

    def _sums(self, side, weights):
        return np.bincount(self.g[side], weights[side], self.k)

    def gap(self, times=None):
        if not self.rows:
            return None
        t = np.ones(len(self.rows)) if times is None else times
        na, nb = self._sums(self.a, t), self._sums(~self.a, t)
        ok = (na > 0) & (nb > 0)
        if not ok.any():
            return None
        sa, sb = self._sums(self.a, t * self.v)[ok], self._sums(~self.a, t * self.v)[ok]
        na, nb = na[ok], nb[ok]
        w = na * nb / (na + nb)
        # rounded, so that adding tiny errors never turns an exact zero into "above zero"
        return round(float(np.sum(w * (sa / na - sb / nb)) / np.sum(w)), 9)

    def range(self, unit):
        """2.5 to 97.5% of the gap when whole lobbies, or whole players, are drawn again."""
        seen = {}
        which = np.array([seen.setdefault(r[unit], len(seen)) for r in self.rows], int)
        n, rng, out = len(seen), np.random.default_rng(SEED), []
        while len(out) < RESAMPLES:
            gap = self.gap(np.bincount(rng.integers(0, n, n), minlength=n)[which].astype(float))
            if gap is not None:
                out.append(gap)
        return [float(x) for x in np.quantile(out, [0.025, 0.975])]


def compare(rs, value):
    """{gap, lobby: [low, high], player: [low, high], A, B}, or None when no group holds both choices."""
    s = Sample(rs, value)
    if not s.rows:
        return None
    return {"gap": s.gap(), "lobby": s.range("lobby"), "player": s.range("player"), **sides(s.rows)}


def halves(rs):
    """The earlier and the later half of the counted games, each compared as if it were all there is."""
    rs = counted(rs)
    n = len(rs) // 2
    return compare(rs[:n], "place"), compare(rs[n:], "place")


def shows_nothing(c):
    return c is not None and all(c[u][0] <= 0 <= c[u][1] for u in ("lobby", "player"))


NOTE = "later half alone does not prove it; recheck next patch"
MISSING = "too many recordings missing"
CHOICE = ("players choose their side themselves, and better players may pick one side more often: \"confirmed\" means \"players who do A "
          "finish better\", not \"doing A makes you finish better\"")          # words beside the verdict, never part of it


def verdict(rs, rule, step):
    """The whole test of one rule, on rows that carry `place`, oldest first."""
    main = compare(rs, "place")
    checks = {"same boards, " + k: compare(rs, k) for k in rule["same"]}
    if rule["early"]:
        checks["earlier health"] = compare(rs, "early_hp")
    passed = {k: shows_nothing(c) for k, c in checks.items()}
    early, late = halves(rs)
    out = {"verdict": "can't say yet", "why": "", "note": "", "result": main, "earlier_half": early, "later_half": late,
           "checks": checks, "passed": passed}
    few = main is None or min(main["A"], main["B"]) < MIN_SIDE
    above = main is not None and min(main["lobby"][0], main["player"][0]) > 0
    below = main is not None and max(main["lobby"][1], main["player"][1]) < 0
    holds = late is not None and late["gap"] < 0
    if not few and above and all(passed.values()):
        return dict(out, verdict="rejected", why="B finished better")
    if not few and below and all(passed.values()) and holds:
        if step == 1:
            return dict(out, why="A finished better, but old games can only reject")
        # the later half only has to point the same way: an effect that ended halfway still passes 4 times in 10
        note = NOTE if max(late["lobby"][1], late["player"][1]) >= 0 else ""
        return dict(out, verdict="confirmed", why="A finished better", note=note)
    failed = [k for k, v in passed.items() if not v]
    small = ["too few games on one side"] if few else []
    zero = ["a range includes zero"] if main is not None and not above and not below else []
    later = ["it does not hold in the later half"] if not holds and not above else []
    if step == 1:                                            # as step 1 was run: the first reason only
        return dict(out, why=[*small, *["the two sides already differed: " + ", ".join(failed)] * bool(failed), *zero, *later][0])
    same = [k.removeprefix("same boards, ") for k in failed if k != "earlier health"]
    four = ["check 4 failed: earlier health"] if "earlier health" in failed else []
    five = ["check 5 failed: same boards, " + " and ".join(same)] if same else []
    return dict(out, why="; ".join([*small, *zero, *four, *five, *later]))    # every reason, in the page's order


def line(name, c):
    if c is None:
        return f"{name}: no group left"
    return (f"{name}: gap {c['gap']:+.2f}, range by lobby {c['lobby'][0]:+.2f} to {c['lobby'][1]:+.2f}, by player "
            f"{c['player'][0]:+.2f} to {c['player'][1]:+.2f}, games A {c['A']} / B {c['B']}")


def report(res):
    """The saved result of `run`, in lines."""
    out = [f"rule {res['rule']}, {RULES[res['rule']]['name']}, step {res['step']}: {res['verdict']} ({res['why']})"]
    if res["note"]:
        out.append(res["note"])
    if res["result"] is None and "passed" not in res:
        return out + ["not opened: no place was read"] + about(res["recordings"])
    out.append(CHOICE)
    out += [line(k, res[v]) for k, v in (("all games", "result"), ("earlier half", "earlier_half"), ("later half", "later_half"))]
    out += [line(("passed" if res["passed"][k] else "FAILED") + ", " + k, c) for k, c in res["checks"].items()]
    out.append(line("beside it, not part of the verdict: your own open games", res["mine"]))
    return out + about(res["recordings"])


# ---- real games ------------------------------------------------------------------------------------------------------

def _pinned(data_dir, name, sha):
    raw = (Path(data_dir) / "lab" / name).read_bytes()
    if not hashlib.sha256(raw).hexdigest().startswith(sha):
        raise ValueError(f"{name} is not the file the rules were written with")
    return json.loads(raw)


def prices(data_dir):
    return _pinned(data_dir, *PRICES)


def _clean(games):
    return [g for g in games if (g["ended"] or 0) >= CLEAN_FROM]


def _of_period(games):
    return [g for g in games if g["stamp"]["period"] == PERIOD]


def _early(r):
    a, _, b = str(r.get("r") or "").partition("-")
    return a.isdigit() and b.isdigit() and (int(a), int(b)) <= (4, 2)


def blind(data_dir):
    """The clean challenger games without what tells how they ended: no place, no round after 4-2, only fields in use.

    They are locked games, but nothing here can answer a rule, so this is not an opening and is not logged as one.
    """
    start = lock.manifest(data_dir)["stores"]["challengers"]["from"]
    if start > CLEAN_FROM:
        raise lock.Locked("the lock starts after 26 December, so some clean games were already open")
    return [{**{k: g[k] for k in ("id", "src", "player", "ended", "stamp")},
             "rounds": [{k: r[k] for k in ROUND if k in r} for r in g["rounds"] if _early(r)]}
            for g in _clean(lock._split(data_dir, "challengers", True))]


def count(data_dir, only=None):
    """(clean games of the period, {rule: {A, B}}), counting only groups that hold both choices. only: a set of ids."""
    games, cost = blind(data_dir), prices(data_dir)
    lobby = lobbies(games)                                   # over every clean game, before any filter
    games = [g for g in _of_period(games) if only is None or g["id"] in only]
    return len(games), {n: sides(counted(rows(games, rule, cost, lobby))) for n, rule in RULES.items()}


def _json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


# ---- the last count's game list -------------------------------------------------------------------------------------

def deadline():
    """Clean games end before this moment: 5 January 2027, 13:00 UTC, or the mark of an earlier patch."""
    after = [r[1] for r in patches.TABLE].index(PERIOD) + 1
    marks = [patches.window(*r[2:5])[0] for r in patches.TABLE[after:]] + [patches.window(*patches.NEXT)[0]]
    return min(LAST_COUNT, *marks)


def _known(events, end):
    """The known games that ended from CLEAN_FROM to `end`, or whose end nobody could read."""
    ended, created, useless, seen = {}, {}, set(), []
    for e in events:
        if e["what"] == "game":
            seen.append(e["id"])
            created[e["id"]] = e.get("created")
        elif e["what"] == "got":
            ended[e["id"]] = e.get("ended") or ended.get(e["id"])
        elif e["what"] == "unusable":
            useless.add(e["id"])

    def inside(uid):
        t = ended.get(uid) or created.get(uid)
        return t is None or CLEAN_FROM <= t < end
    return sorted(i for i in set(seen) - useless if inside(i))


def last_list(data_dir):
    """The game list of the last count, or None while it cannot be fixed. Written once, never changed.

    It is fixed by the first game refresh and the first address refresh after it that both started after the
    deadline and ran to the end. Only what the record held at that moment counts, whenever this is called.
    """
    path = Path(data_dir) / "lab" / "last-list.json"
    try:
        saved = _json(path)
        if saved is not None or path.exists():
            saved["games"], saved["until"]
            return saved
    except (ValueError, KeyError, TypeError):                # never made again: later code could give another list
        raise lock.Locked(f"{path.name} is damaged, and the last count must keep its first list") from None
    events, end, began, refreshes = challengers.read_record(data_dir), deadline(), {}, []
    for i, e in enumerate(events):
        run_ = e["job"], e["run"]
        if e["what"] == "start":
            began[run_] = i
        if e["what"] != "finish" or e["why"] != "complete" or e["run"] <= end or run_ not in began:
            continue
        if e["job"] == "games":
            refreshes.append((i, e))
        before = [x for j, x in refreshes if j < began[run_]]
        if e["job"] == "boards" and before:
            part = events[:i]
            known = {x["id"] for x in part if x["what"] == "game"}
            older = {x["id"] for x in part if x["what"] == "beyond" and CLEAN_FROM <= x["created"] < end}
            out = {"fixed": e["t"], "until": end, "games": _known(part, end), "pages": before[-1]["pages"],
                   "failed_pages": before[-1]["failed_pages"], "beyond": len(older - known)}
            _save(path, out, "w")
            return out
    return None


def recordings(data_dir):
    """How the games of the last count's list stand, or None while there is no list.

    {listed, missing: ids lost for good, waiting: ids still to download, pages, failed_pages, beyond}
    """
    fixed = last_list(data_dir)
    if fixed is None:
        return None
    events = challengers.read_record(data_dir)
    here, gone = fights.downloaded(data_dir, events), fights.lost(events)
    left = [i for i in fixed["games"] if not here(i)]
    return {"listed": len(fixed["games"]), "missing": [i for i in left if i in gone],
            "waiting": [i for i in left if i not in gone], **{k: fixed[k] for k in ("pages", "failed_pages", "beyond")}}


def about(rec):
    """`recordings`, in lines."""
    if rec is None:
        return []
    out = [f"last count's list: {rec['listed']} games, {len(rec['missing'])} permanently missing, "
           f"{len(rec['waiting'])} still to download",
           f"player pages that failed when the list was made: {rec['failed_pages']} of {rec['pages']}",
           f"recordings left out because they were older than a player's newest {challengers.PER_PLAYER}: {rec['beyond']}"]
    return out + ["missing: " + ", ".join(rec["missing"])] * bool(rec["missing"])


# ---- one run per rule and step ---------------------------------------------------------------------------------------

def left_to_try(data_dir):
    """How many games of the 25 December list were never tried."""
    events = challengers.read_record(data_dir)
    here, failed = fights.downloaded(data_dir, events), fights.failures(events)
    return sum(1 for i in _pinned(data_dir, *LIST) if not here(i) and i not in failed)


def result_path(data_dir, n, step):
    return Path(data_dir) / "lab" / "rules" / f"rule{n}-step{step}.json"


def _fetch_finished(data_dir):
    """Did the last `fights fetch` run to its end?"""
    runs = [e for e in challengers.read_record(data_dir) if e["job"] == "fights" and e["what"] in ("start", "finish")]
    return bool(runs) and runs[-1]["what"] == "finish" and runs[-1]["why"] == "complete"


def _may_start(data_dir, n, step, last, now):
    """Refuse unless the file's "when" is met. Reads no place.

    Returns (why the rule stays closed or "", the recordings of the last count, is this the last count).
    """
    if step == 1:
        if now < LIST_BY and left_to_try(data_dir):
            raise lock.Locked("step 1 waits until the 25 December download list has been tried, or 31 December 12:00 UTC")
        return "", None, False
    first = _json(result_path(data_dir, n, 1))
    if first is None:
        raise lock.Locked(f"rule {n} needs its step 1 first")
    if first["verdict"] == "rejected":
        raise lock.Locked(f"rule {n} was rejected in step 1")
    if not _fetch_finished(data_dir):
        raise lock.Locked("step 2 opens after a finished `fights fetch`; the last one is running, stopped early, or missing")
    have, rec = min(count(data_dir)[1][n].values()), recordings(data_dir)
    if have >= OPEN_SIDE:
        return "", rec, False
    if not last:
        raise lock.Locked(f"rule {n} has {have} clean games on its smaller side and needs {OPEN_SIDE}")
    if rec is None:
        raise lock.Locked("the last count needs a whole game refresh, then a whole address refresh, both started after "
                          + time.strftime("%d %B %Y, %H:%M UTC", time.gmtime(deadline())))
    if rec["waiting"]:
        raise lock.Locked(f"the last count waits for {len(rec['waiting'])} of {rec['listed']} listed games")
    if len(rec["missing"]) * 50 > rec["listed"]:
        return MISSING, rec, True
    have = min(count(data_dir, set(last_list(data_dir)["games"]))[1][n].values())
    return "" if have >= MIN_SIDE else "too few games on one side", rec, True


def _placed(games, use, rule, cost):
    """The rows of `use`, numbered over the lobbies of `games`, with their places."""
    place, lobby = {g["id"]: g["place"] for g in games}, lobbies(games)
    return [dict(r, place=place[r["id"]]) for r in rows(use, rule, cost, lobby)]


def code():
    """A fingerprint of every file a run depends on, to show that a rerun used the same code."""
    here = [Path(__file__), *(Path(m.__file__) for m in (challengers, metatft, costs, fights, lock, names, patches, stamps))]
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in here}


def _save(path, what, mode="x"):
    """Write a file whole or not at all: first under another name, then moved into place. "x": refuse if it exists."""
    text = json.dumps(what, indent=1)
    draft = path.with_name(f".{path.name}.{uuid.uuid4().hex}")
    try:
        with open(draft, "x", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if mode == "x":
            os.link(draft, path)                             # in one step: refused if the name exists, never an empty file
        else:
            os.replace(draft, path)
    finally:                                                 # after a full disk the draft is still there
        draft.unlink(missing_ok=True)


class Crashed(Exception):
    pass


def _tries(data_dir, n, step):
    """The files of the tries so far: the first one, then its reruns."""
    out = result_path(data_dir, n, step)
    first = out.with_suffix(".begun")
    return [first] * first.exists() + sorted(out.parent.glob(f"{out.stem}.rerun-*"))


def _changed(tries):
    """The files that differ from the first try's, for the lead to read before allowing a rerun."""
    then, today = tries[0].get("code") or {}, code()
    return sorted(f for f in set(then) | set(today) if then.get(f) != today.get(f))


def _begin_again(data_dir, n, step, who, ok, at, present):
    """Allow one rerun after a crash: the ids of the first try, and the log brought up to date. Returns .begun.

    The OK must be the exact words asked for. They name the rule, the step, the crash and the code as it is now, so
    they fit one rerun of one version only. A try that left no crash file may still be running: the words then also
    say that it is dead, which nobody but the lead can know.
    """
    why, out, files = f"rule {n}, step {step}", result_path(data_dir, n, step), _tries(data_dir, n, step)
    if out.exists() or not files:
        raise lock.Locked(f"{why}: a rerun needs a run that was begun and left no result")
    try:
        tries = [_json(p) for p in files]
        games = set(tries[0]["games"])
    except (ValueError, KeyError, TypeError):
        raise lock.Locked(f"{why}: the file of an earlier try is cut short, so its games are not known") from None
    print_ = hashlib.sha256(json.dumps(code(), sort_keys=True).encode()).hexdigest()[:8]
    words = f"OK rerun {why}, after crash {len(files)}, code {print_}"
    if not out.with_suffix(f".crash-{len(files):02d}").exists():
        words += ", that run is dead"
    changed = _changed(tries)
    if ok.strip() != words:
        raise lock.Locked(f"a rerun needs the lead's written OK, in these words: {words!r}. Files changed since the "
                          f"first try: {', '.join(changed) or 'none'}")
    if gone := games - present:
        raise lock.Locked(f"{len(gone)} games of the first try are no longer here")
    log = lock.openings(data_dir)
    seen = sum(o["why"] == why for o in log)
    crashed = "crashed before opening"
    if any(o.get("cut short") for o in log):
        crashed = "crashed; a line of this log is cut short, so it may have opened the games"
    try:
        _save(out.with_suffix(f".rerun-{len(files):02d}"),
              {"at": at, "who": who, "ok": ok, "code": code(), "changed": changed})
    except FileExistsError:
        raise lock.Locked(f"{why}: another rerun with this OK has just begun") from None
    for _ in range(len(files) - seen):
        lock.note(data_dir, "challengers", who, why, 0, crashed=crashed)
    return tries[0]


def run(data_dir, n, step, who, last=False, now=time.time, ok=None):
    """One rule, once. Step 1: old open games. Step 2: the clean locked ones, after step 1 and with enough of them.

    Everything that can fail on a missing or broken file is read first, so that it does not use up the one try. Then
    `.begun` is written with the ids of the games, and only those are used. After that a crash is final, unless the
    lead allows one rerun in writing (`ok`), on the same ids.
    A last count that finds too many recordings missing opens nothing and does not use up the try.
    """
    rule, why = RULES[n], f"rule {n}, step {step}"
    out = result_path(data_dir, n, step)
    begun = out.with_suffix(".begun")
    if ok is None and (out.exists() or begun.exists() or any(o["why"] == why for o in lock.openings(data_dir))):
        raise lock.Locked(f"{why} was already run or begun: see {out.name}, {begun.name} and {lock.log_path(data_dir).name}")
    if not who.strip():
        raise lock.Locked("a run needs a name")
    cost, at = prices(data_dir), now()
    base = {"rule": n, "step": step, "who": who, "at": at}
    if ok is None:
        closed, rec, final = _may_start(data_dir, n, step, last, at)
        if closed:                                           # no place is read, no game opened
            res = dict(base, verdict="can't say yet", why=closed, note="", result=None, recordings=rec)
            out.parent.mkdir(parents=True, exist_ok=True)
            _save(out.with_suffix(".missing") if closed == MISSING else out, res, "w" if closed == MISSING else "x")
            if closed != MISSING:
                out.with_suffix(".missing").unlink(missing_ok=True)
            return res
    own = lock.games(data_dir, "mine")
    own = compare(_placed(own, own, rule, cost), "place")    # your open games: beside the result, never in it
    old = [g for g in lock.games(data_dir, "challengers") if g["ended"] < CLEAN_FROM]
    present = {g["id"] for g in (old if step == 1 else blind(data_dir))}
    if step == 1:
        stored = set(_pinned(data_dir, *STEP1))
        if ok is None and (gone := stored - present):
            raise lock.Locked(f"{len(gone)} of the {len(stored)} games of step 1 are no longer here as open old games")
        present &= stored
    if ok is None:
        begin = {"at": at, "who": who, "games": sorted(present), "code": code(), "recordings": rec,
                 "only": last_list(data_dir)["games"] if final else None}
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            _save(begun, begin)
        except FileExistsError:
            raise lock.Locked(f"{why} was already begun by another run") from None
    else:
        begin = _begin_again(data_dir, n, step, who, ok, at, present)
    ids, stage = set(begin["games"]), "opening"
    try:
        if step == 1:
            lock.note(data_dir, "challengers", who, why, len(ids), locked=False)
            games = use = [g for g in old if g["id"] in ids]
        else:
            games = lock.opened(data_dir, "challengers", who, why, ids)
            use = _of_period(games)
            if begin["only"] is not None:                    # the last count: the games of its list, no others
                use = [g for g in use if g["id"] in set(begin["only"])]
        stage = "comparing"
        rs = _placed(games, use, rule, cost)
        res = dict(verdict(rs, rule, step), **base, mine=own, recordings=begin["recordings"], games=sorted(ids),
                   used=[r["id"] for r in counted(rs)], code=code(), tries=len(_tries(data_dir, n, step)))
        stage = "saving"
        _save(out, res)
    except BaseException as exc:
        # its message may hold a place, so only its kind and where it happened are kept or shown
        where = [f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(exc.__traceback__)]
        kept = "the details are saved"
        try:
            _save(out.with_suffix(f".crash-{len(_tries(data_dir, n, step)):02d}"),
                  dict(base, error=type(exc).__name__, where=where, stage=stage, result_written=out.exists(),
                       printed=False, code=code()))
        except BaseException as again:                       # a full disk, perhaps; still not a word of `exc`
            kept = f"the details could not be saved ({type(again).__name__})"
        raise Crashed(f"{why} crashed while {stage}: {type(exc).__name__} at {where[-1]}. Nothing was printed; {kept}; "
                      f"result written: {out.exists()}. The rule stays blocked until the lead allows a rerun") from None
    out.with_suffix(".missing").unlink(missing_ok=True)      # this outcome replaces "too many recordings missing"
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("count", "run"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--rule", type=int, choices=RULES)
    ap.add_argument("--step", type=int, choices=(1, 2))
    ap.add_argument("--who", default="")
    ap.add_argument("--last", action="store_true", help="the last count of the period: open with 30 a side")
    ap.add_argument("--rerun-ok", help="after a crash: the lead's written OK, word for word as the refusal asks for it")
    a = ap.parse_args()
    if a.what == "count":
        n, by_rule = count(a.data)
        print(f"clean challenger games: {n}")
        for i, c in by_rule.items():
            print(f"rule {i}, {RULES[i]['name']}: A {c['A']}, B {c['B']}")
        print("\n".join(about(recordings(a.data))))
        return
    if not (a.rule and a.step and a.who.strip()):
        ap.error("run needs --rule, --step and --who")
    try:
        print("\n".join(report(run(a.data, a.rule, a.step, a.who, a.last, ok=a.rerun_ok))))
    except Crashed as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
