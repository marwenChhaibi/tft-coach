"""The rule tester: in the same spot of the same lobby, did players who made choice A finish differently from B?

    result = rules.check(rule, rows)

It never opens a file. Real rows must come from games loaded through `lock.games`, so the locked 20% stays unseen, and
from ONE patch period; this module cannot tell either from the rows. No game is replayed: it compares real players.

A rule is plain data:

    {"name": "level 7 at 4-1",
     "when": [["round", "==", "4-1"], ["gold", ">=", 20]],      all must hold; may be empty
     "a":    [["level", ">=", 7]],                              choice A, all must hold
     "b":    [["level", "==", 6]],                              choice B; a row that is neither is left out
     "spot": {"health": [20, 40, 60, 80], "streak": "same"}}    inner bin edges, or "same" for the exact value

An edge belongs to the bin above it: [20, 40] makes under 20, 20 to under 40, 40 and up.

A row is one player in one game at the decision: game, player (a hash), ended, place, health, health_before (two
rounds earlier), and the fields the rule names.

THE SIGN. gap = place of A minus place of B. Place 1 is best, so a NEGATIVE gap means A finishes better.

How it compares. Players of one game in one bin form a group. A group counts only when it holds both choices. Its gap is
the mean place of A minus the mean place of B, with weight a*b/(a+b). The result is the weighted mean of all groups.
It is resampled two ways, never by rows: whole games, because the places of one lobby depend on each other, and whole
players, because the same person in many games is not new evidence each time. `low`, `high`, `agree` are over games;
`by_player` holds the same over players. In the player resample a player comes with all their rows, A in one game and B
in another alike, and each row keeps its own share of the gap. Nobody can be on both sides of one group: a group lies in
one game, and a player twice in a game is refused.

How games are counted. `games` is the number of games with at least one such group. Every one of them has A and B, so it
is the count for both sides. `seen_a` and `seen_b` also count games where the choice was made but had nobody to be
compared with. The minimum of 30 is checked against `games`.

Decisions, first match wins:
  learning  under 30 compared games, or under 30 with an earlier health, or one known in under 90% of them: "cannot say"
  off       health two rounds earlier already differs (either range excludes zero): the groups were not alike
  learning  the range over games includes zero, or under 83% of its resamples agree on the direction
  learning  under 30 different players in the compared groups, or a side worth under 20 equal players: "cannot say"
  learning  the range over players includes zero, or under 83% of its resamples agree
  off       the later half of the compared games points the other way
  learning  the later half points the same way, but under 83% of its resamples agree
  ok        everything held. `better` says which choice. It can be B: then the habit costs places
A rule with much data and no difference stays `learning`; read its range.

Two widths. The range over games is a 95% range, the one over players a 98% range. 98% was chosen because 95% let about
5% of the runs without any effect through as `ok` when the same people play again and again: 20 players 5.5%, 30 players
4.8%, 200 players 4.5% (8,000 runs each), up to 6% in single settings. With 98%, on new seeds: 1.1% to 2.5% in all 16
settings, never above 3.3% at the upper end (`players`, 2,000 runs each). A checker who did not write it got up to 2.65%
with other seeds, 3.45% at the upper end. The price is a little power. The earlier-health
check keeps 95% both ways: it stops a rule when it finds something, so a wider range there would stop less.
The minimum of 30 players was set when 95% was in use (30 was the first size measured with under 5% on average). 20 now
pass that line too; the minimum stays as a margin.
Counting players is not enough: 200 players can hide that choice A is six people. Without a minimum per side such a rule
without any effect was `ok` in up to 5.5% of runs (2,000 runs). So each side must be worth 20 equal players, counted by
how evenly its weight is shared. The results with it are in the changes file and come from `regulars`.

What the guards do NOT catch (rates from made-up games: `python -m tftlab.madeup PART`):
  - HIDDEN SKILL PASSES AS `ok`. If better players also do the habit more and it never shows in health, a habit that does
    nothing was `ok` in 86% of runs at 100 games and 95% at 1,000 (`blind`). More games make this worse, not better.
    So `ok` means "players who do this finish better", not "doing this makes you finish better".
  - Small samples. At 100 games the earlier-health check MISSES 51% of causes worth 8 health and 79% of causes
    worth 4 health per SD (`cause`); most of those end as a false `ok`. It is only reliable towards 1,000 games.
  - Everybody on the same earlier health, as in the first rounds: the check passes because there is nothing to see.
  - AN EFFECT THAT ENDED. A place of 1.0 in the first half and nothing after was still `ok` in 19% of 300 games and 21% of
    1,000 (200 runs each): with nothing left, 83% agreement comes up by luck about one time in six. Use one patch period.
  - The same match stored twice under two ids and other player hashes. Remove doubles before calling.

WIDE HEALTH BINS STOP A REAL EFFECT. When healthier players do the habit more, a wide bin still holds healthy and weak
players together, and the earlier-health check stops a habit that really works. Share of a real 1.0 place stopped (`bins`):
    bins of 20:  50% at 100 games, 100% at 1,000
    bins of 10:  12% at 100 games,  28% at 1,000
    bins of 5:    5% at 100 games,   6% at 1,000
There is no default width: a rule must name its edges, and the [20, 40, 60, 80] above only shows the form. Use 10 with a
few hundred games, because bins of 5 leave too few pairs there (`ok` in fewer runs at 100 games), and 5 from 1,000 games.
The made-up rule itself uses 20, on purpose: it is the hardest case for the health trap.

Bad input raises ValueError instead of giving a number: a place outside 1 to 8, two players of one game on one place, a
player twice in a game, a game with two end times or none, an unknown field, a row that is both A and B, a rule that uses
the final place, or one that uses the earlier health anywhere (the check would then be blind; a copy of that field under
another name is not noticed, so never add one), an earlier health that is not a number above 0 (nobody plays on at 0: it
would be a hole stored as 0). A row without a place
or without a field the rule uses is left out and counted in `left_out`.
"""
from __future__ import annotations

import math
import operator

import numpy as np
from scipy.special import ndtr, stdtrit

MIN_GAMES = 30
MIN_PLAYERS = 30
AGREE = 0.83
RANGE = 0.95
PLAYER_RANGE = 0.98
MIN_SIDE = 20           # each choice must rest on as much as this many equal players
KNOWN = 0.9             # share of the compared games that must have an earlier health
ZERO = 1e-9             # smaller gaps are rounding: 1/3 + 1/3 + 1/3 - 1 is not evidence
RESAMPLES = 2000
SEED = 19
BEFORE = "health_before"
CHOICE = ('players choose their side themselves, and better players may simply choose A more often: "ok" means "players who '
          'do this finish better", not "doing this makes you finish better"')
OPS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def _number(x):
    return isinstance(x, (int, float, np.number)) and not isinstance(x, bool) and math.isfinite(x)


def validate(rule):
    """Raise ValueError when the rule is not one the tester can judge. Returns the fields it uses."""
    if not isinstance(rule, dict) or set(rule) != {"name", "when", "a", "b", "spot"}:
        raise ValueError("a rule has exactly: name, when, a, b, spot")
    if not isinstance(rule["name"], str) or not rule["name"].strip():
        raise ValueError("a rule needs a name")
    if not rule["a"] or not rule["b"]:
        raise ValueError("choice A and choice B each need a condition")
    fields = []
    for part in ("when", "a", "b"):
        if not isinstance(rule[part], (list, tuple)):
            raise ValueError(f"{part} is a list of conditions")
        for c in rule[part]:
            if not (isinstance(c, (list, tuple)) and len(c) == 3 and all(isinstance(x, str) for x in c[:2])
                    and (c[1] in OPS or c[1] == "in")):
                raise ValueError(f"{part}: a condition is [field, one of {' '.join(OPS)} in, value], not {c!r}")
            if c[1] == "in" and (not isinstance(c[2], (list, tuple)) or not c[2]):
                raise ValueError(f"{part}: `in` needs a list")
            if c[1] in ("<", "<=", ">", ">=") and not _number(c[2]):
                raise ValueError(f"{part}: {c[1]} needs a number")
            fields.append(c[0])
    if not isinstance(rule["spot"], dict):
        raise ValueError("spot is {field: edges or \"same\"}")
    for field, edges in rule["spot"].items():
        if edges != "same" and (not isinstance(edges, (list, tuple)) or not edges or not all(map(_number, edges))
                                or any(x >= y for x, y in zip(edges, edges[1:]))):
            raise ValueError(f"spot {field}: give rising edges, or \"same\"")
        fields.append(field)
    if "place" in fields:
        raise ValueError("a rule may not use the final place: it is what we measure")
    if BEFORE in fields:
        raise ValueError(f"a rule that uses {BEFORE} would blind the earlier-health check")
    return sorted(set(fields))


def _missing(x):
    return x is None or (isinstance(x, (float, np.floating)) and math.isnan(x))


def _column(rows, field):
    values = [r[field] for r in rows]
    if all(isinstance(v, (int, float, np.number)) for v in values):      # True and False count as 1 and 0
        return np.array(values, float)
    out = np.empty(len(values), object)
    out[:] = values
    return out


def _holds(columns, conditions, n):
    keep = np.ones(n, bool)
    for field, op, value in conditions if n else ():
        col = columns[field]
        if op == "in":
            if col.dtype != object and any(isinstance(v, str) for v in value):
                raise ValueError(f"{field} is a number, not {value!r}")
            keep &= np.array([v in value for v in col.tolist()], bool)
        elif col.dtype == object and op not in ("==", "!="):
            raise ValueError(f"{field} is not a number, so {op} means nothing")
        elif col.dtype != object and isinstance(value, str):
            raise ValueError(f"{field} is a number, not {value!r}")
        else:
            keep &= np.asarray(OPS[op](col, value), bool)
    return keep


def _spots(columns, spot, n):
    """One whole number per row: the same number means the same spot."""
    code = np.zeros(n, np.int64)
    for field, edges in spot.items() if n else ():
        col = columns[field]
        if edges == "same":
            seen = {v: i for i, v in enumerate(dict.fromkeys(col.tolist()))}
            part = np.array([seen[v] for v in col.tolist()], np.int64)
        elif col.dtype == object:
            raise ValueError(f"{field} is not a number, so it cannot have edges")
        else:
            part = np.digitize(col, edges)
        code = np.unique(code * (part.max(initial=0) + 1) + part, return_inverse=True)[1].reshape(-1)
    return code


def _read(rows):
    """Check what must be true of every row, and number the games by date."""
    ended, players, places = {}, set(), set()
    for r in rows:
        g, t, p = r["game"], r.get("ended"), r.get("place")
        if not _number(t):
            raise ValueError(f"game {g} has no end time")
        if ended.setdefault(g, t) != t:
            raise ValueError(f"game {g} has two end times")
        if _missing(r.get("player")):
            raise ValueError(f"game {g} has a row without a player")
        if (g, r["player"]) in players:
            raise ValueError(f"game {g} has a player twice")
        players.add((g, r["player"]))
        if not _missing(r.get(BEFORE)) and not (_number(r[BEFORE]) and r[BEFORE] > 0):
            raise ValueError(f"game {g} has {BEFORE} {r[BEFORE]!r}")
        if _missing(p):
            continue
        if not _number(p) or p != int(p) or not 1 <= p <= 8:
            raise ValueError(f"game {g} has place {p!r}")
        if (g, p) in places:
            raise ValueError(f"game {g} has two players on place {p}")
        places.add((g, p))
    order = {g: i for i, g in enumerate(sorted(ended, key=lambda g: (ended[g], str(g))))}
    return np.array([order[r["game"]] for r in rows], np.int64)


def _compare(value, game, spot, is_a, who, seed, rank=1.0, player_range=RANGE):
    """One comparison with both ranges. Returns it with the totals per game, oldest first, and which rows were compared.

    Per player: the weighted mean of the group gaps is also a plain sum over rows, of x * value with x = 1 or 0 for A or
    B minus the share of A in the group. So each row, and each player, has its own part of the gap and of the weight.
    The value is taken from the middle of its spot. That changes no gap but keeps healthy and weak spots from adding
    noise, and decides which player a gap belongs to (see `_middle`).

    Drawing players alone would forget that players of one lobby depend on each other (one's gain is another's loss), and
    the range would be too narrow. So it is stretched by the usual two-way formula: the spread over games, plus what the
    spread over players adds to the spread over single rows. That second part is multiplied by `rank` squared. In a
    ranking of 8 a better player also pushes the 7 others down, so the gap to them is 8/7 of what their own place shows.
    """
    width = spot.max(initial=0) + 1
    keys, row_key = np.unique(game * width + spot, return_inverse=True)
    row_key = row_key.reshape(-1)
    na = np.bincount(row_key, is_a * 1.0, len(keys))
    size = np.bincount(row_key, minlength=len(keys))
    used = ((na > 0) & (na < size))[row_key]
    x = (is_a - (na / np.maximum(size, 1))[row_key])[used]
    value, game, spot, who = value[used], game[used], spot[used], who[used]
    value = value - _middle(value, spot, who)[spot]

    def totals(owner):
        ids, idx = np.unique(owner, return_inverse=True)
        idx = idx.reshape(-1)
        return np.bincount(idx, x * value, len(ids)), np.bincount(idx, x * x, len(ids))

    per_game = totals(game)
    out = _measure(*per_game, seed)
    rest = x * value - (per_game[0].sum() / max(per_game[1].sum(), 1e-9)) * x * x        # what the gap leaves over
    spread = lambda owner: (np.bincount(owner, rest) ** 2).sum()
    players = spread(who)
    both = spread(game) + rank ** 2 * (players - (rest ** 2).sum())
    stretch = math.sqrt(max(1.0, both / players)) if players > 0 else 1.0
    by_player = _measure(*totals(who), seed + 10, stretch, player_range)
    out["by_player"] = {"players": by_player["n"], **{k: by_player[k] for k in ("low", "high", "agree")},
                        "alike_a": _alike(who[x > 0], x[x > 0]), "alike_b": _alike(who[x < 0], -x[x < 0])}
    out["games"] = out.pop("n")
    return out, per_game, used


def _alike(who, weight):
    """How many equal players this side is worth. Ten players of whom one brings nearly everything are worth about one."""
    own = np.bincount(who, weight)
    return round(float(own.sum() ** 2 / (own ** 2).sum()), 1) if len(who) else 0.0


def _middle(value, spot, who):
    """Mean value per spot with every player counted once, however many games they have there.

    Counting rows would let one player with many games pull the middle towards themselves. Part of their luck would then
    be booked on their many opponents and look like the evidence of many people.
    """
    if not len(value):
        return np.zeros(1)
    people = who.max() + 1
    pair, idx = np.unique(spot * people + who, return_inverse=True)
    idx = idx.reshape(-1)
    own = np.bincount(idx, value) / np.bincount(idx)
    return np.bincount(pair // people, own) / np.maximum(np.bincount(pair // people), 1)


def _resample(total, weight, seed):
    """The gap in RESAMPLES draws of whole games (or whole players). In slices, so 50,000 games do not fill the memory."""
    n, rng, out = len(total), np.random.default_rng(seed), []
    step = max(1, 2_000_000 // n)
    for at in range(0, RESAMPLES, step):
        pick = rng.integers(0, n, (min(step, RESAMPLES - at), n))
        out.append(total[pick].sum(1) / weight[pick].sum(1))
    return np.concatenate(out)


def _measure(total, weight, seed, stretch=1.0, wide=RANGE):
    """Gap, range, and the share of resamples on the same side of zero as the gap.

    Plain resampling gives ranges a little too narrow with few games. The tails are moved out by the usual small-sample
    correction (Student's t and n/(n-1)): at 30 games 1.9% is cut off each end instead of 2.5%.
    """
    n = len(total)
    if n == 0:
        return {"n": 0, "gap": None, "low": None, "high": None, "agree": None}
    flat = lambda v: np.where(np.abs(v) < ZERO, 0.0, v)
    gap = float(flat(total.sum() / weight.sum()))
    if n == 1:
        return {"n": 1, "gap": gap, "low": None, "high": None, "agree": None}
    draws = flat(gap + stretch * (_resample(total, weight, seed) - gap))
    low, high = np.quantile(draws, [tail(n, wide), 1 - tail(n, wide)])
    return {"n": n, "gap": gap, "low": float(low), "high": float(high),
            "agree": float(np.mean(np.sign(draws) == np.sign(gap))) if gap else 0.0}


def tail(n, wide=RANGE):
    """The share of resamples cut off at each end of the range for n games."""
    return float(ndtr(math.sqrt(n / (n - 1)) * stdtrit(n - 1, (1 - wide) / 2)))


def clear(m):
    """The range excludes zero."""
    return m["low"] is not None and (m["low"] > 0 or m["high"] < 0)


def _judge(main, later, before, seen_a, seen_b):
    n = main["games"]
    if n < MIN_GAMES:
        return "learning", (f"cannot say: only {n} games have both choices in the same spot of the same lobby, "
                            f"{MIN_GAMES} are needed (A was seen in {seen_a} games, B in {seen_b})")
    if before["games"] < MIN_GAMES:
        return "learning", (f"cannot say: the earlier-health check has only {before['games']} games, "
                            f"{MIN_GAMES} are needed")
    if before["games"] < KNOWN * n:
        return "learning", (f"cannot say: the earlier health is known in only {before['games']} of the {n} compared games, "
                            f"{KNOWN:.0%} are needed")
    if clear(before) or clear(before["by_player"]):
        return "off", (f"not a fair comparison: two rounds earlier A already had {abs(before['gap']):.1f} "
                       f"{'more' if before['gap'] > 0 else 'less'} health than B")
    size = f"{abs(main['gap']):.2f} places (range of the gap {main['low']:+.2f} to {main['high']:+.2f}, {n} games)"
    if not clear(main) or main["agree"] < AGREE:
        return "learning", f"too close to call: the gap is {size}"
    who = main["by_player"]
    if who["players"] < MIN_PLAYERS:
        return "learning", (f"cannot say: the gap is {size}, but it comes from only {who['players']} different players, "
                            f"{MIN_PLAYERS} are needed")
    for side in "ab":
        if who["alike_" + side] < MIN_SIDE:
            return "learning", (f"cannot say: the gap is {size}, but choice {side.upper()} rests on a few players: it is "
                                f"worth {who['alike_' + side]:.1f} equal players, {MIN_SIDE} are needed")
    if not clear(who) or who["agree"] < AGREE:
        return "learning", (f"may be a few players: the gap is {size}, but over whole players its range is "
                            f"{who['low']:+.2f} to {who['high']:+.2f}")
    if later["gap"] * main["gap"] <= 0:
        return "off", f"did not hold: the gap is {size}, but not in the later half of the games"
    if later["agree"] < AGREE:
        return "learning", f"not sure yet: the gap is {size}, but the later half of the games is too close to call"
    better, worse = ("A", "B") if main["gap"] < 0 else ("B", "A")
    return "ok", f"{better} finishes better than {worse} by {size}"


def check(rule, rows):
    """Test one rule. The same rows in any order give the same result."""
    fields = validate(rule)
    rows = list(rows)
    game = _read(rows)
    for f in fields:
        if rows and all(_missing(r.get(f)) for r in rows):
            raise ValueError(f"no row has the field {f!r}")
    whole = np.array([not any(_missing(r.get(f)) for f in ("place", *fields)) for r in rows], bool)
    rows, game = [r for r, w in zip(rows, whole) if w], game[whole]
    columns, n = {f: _column(rows, f) for f in fields}, len(rows)
    when = _holds(columns, rule["when"], n)
    a, b = (_holds(columns, rule[x], n) & when for x in "ab")
    if (a & b).any():
        raise ValueError("a row is both choice A and choice B")
    spot, use = _spots(columns, rule["spot"], n), a | b
    # Sorting makes the sums, and so the last digit, independent of the order of the rows.
    place = np.array([r["place"] for r in rows], float)
    order = np.lexsort((place, game))
    order = order[use[order]]
    names = {p: i for i, p in enumerate(sorted({r["player"] for r in rows}, key=lambda p: (str(p), str(type(p)))))}
    who = np.array([names[rows[i]["player"]] for i in order], np.int64)
    early = np.array([np.nan if _missing(r.get(BEFORE)) else r[BEFORE] for r in rows], float)
    place, early, game, spot, a = place[order], early[order], game[order], spot[order], a[order]

    main, (total, weight), used = _compare(place, game, spot, a, who, SEED, 8 / 7, PLAYER_RANGE)
    half = len(total) // 2
    later = _measure(total[half:], weight[half:], SEED + 1)
    later["games"] = later.pop("n")
    known = ~np.isnan(early)
    before = _compare(early[known], game[known], spot[known], a[known], who[known], SEED + 2)[0]
    seen_a, seen_b = len(np.unique(game[a])), len(np.unique(game[~a]))
    state, reason = _judge(main, later, before, seen_a, seen_b)
    return {"rule": rule["name"], "state": state, "reason": reason, "warning": CHOICE,
            "better": None if state != "ok" else "A" if main["gap"] < 0 else "B",
            **main, "seen_a": seen_a, "seen_b": seen_b,
            "rows_a": int((a & used).sum()), "rows_b": int((~a & used).sum()),
            "later": later, "before": before, "left_out": int((~whole).sum())}


def say(result):
    """The lines to print for one result. The warning stands right under the verdict, whatever the verdict is."""
    return [f"{result['rule']}: {result['state']}. {result['reason']}", f"  Note: {result['warning']}"]
