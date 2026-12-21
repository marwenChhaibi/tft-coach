"""Which traits a final board has active, for games whose recorder gives no traits.

Neither recorder writes traits, and the cached patch data (names.json) keeps names only. tft.db does
have, for every top-player board Riot sent (about 5,700 boards per set), the units on it and the
active traits with their unit count (`num_units`) and colour (`style`). From those boards this module
works out, per set:

- the breakpoints: the smallest `num_units` seen with each style is that style's breakpoint.
- the members of each trait: the set of units that best explains every board. On a board where Riot
  lists the trait, the member units plus emblems should add up to Riot's `num_units`; on a board where
  it does not, they should stay under the first breakpoint. Local search: toggle the unit that lowers
  the total miss the most, until no toggle helps. `fit` keeps, per trait, the share of boards it
  explains exactly, so a weak trait can be spotted.
  Emblems are items named `<trait>_Emblem`, compared without case (`DA_IllBeats19_Emblem` is the
  emblem of `DA_Illbeats19`).

A board's trait then counts its distinct member units plus emblems; it is active at the first
breakpoint, and its tier is the number of breakpoints reached.
"""
from __future__ import annotations

from collections import defaultdict

MIN_BOARDS = 5         # boards with the trait active before its members are worked out
MIN_WITH = 3           # a unit must be on at least this many of those boards to be a candidate


def _emblem_counts(units):
    """{trait id lower-cased: emblems on the board}."""
    out = defaultdict(int)
    for u in units:
        for i in u.get("items") or []:
            if i and "_emblem" in i.lower():
                out[i.lower().split("_emblem", 1)[0]] += 1
    return out


def _members(pos, neg, first):
    """pos: [(units, target)] boards with the trait; neg: [units] boards without it (count must stay
    under `first`). The unit set that misses least, and the share of boards it explains exactly."""
    with_t = defaultdict(int)
    for units, _ in pos:
        for u in units:
            with_t[u] += 1
    cand = {u for u, n in with_t.items() if n >= MIN_WITH}
    rows = [(frozenset(units & cand), t) for units, t in pos]
    rows += [(frozenset(units & cand), None) for units in neg]
    rows = [r for r in rows if r[0] or r[1]]
    by_unit = defaultdict(list)
    for k, (units, _) in enumerate(rows):
        for u in units:
            by_unit[u].append(k)
    cap = first - 1
    count = [0] * len(rows)
    target = [t for _, t in rows]

    def miss(c, t):
        return abs(c - t) if t is not None else max(0, c - cap)

    chosen = set()
    while True:
        best, best_d = None, 0
        for u, ks in by_unit.items():
            step = -1 if u in chosen else 1
            d = 0
            for k in ks:
                c, t = count[k], target[k]
                d += miss(c + step, t) - miss(c, t)
            if d < best_d:
                best, best_d = u, d
        if best is None:
            break
        step = -1 if best in chosen else 1
        chosen.symmetric_difference_update({best})
        for k in by_unit[best]:
            count[k] += step
    exact = sum(1 for c, t in zip(count, target) if miss(c, t) == 0)
    return chosen, exact / len(rows) if rows else 0.0


class TraitModel:
    def __init__(self, members=None, breakpoints=None, fit=None):
        self.members = members or {}          # trait -> set of unit ids
        self.breakpoints = breakpoints or {}  # trait -> [(min units, style)], ascending
        self.fit = fit or {}                  # trait -> share of boards the members explain exactly
        self.unit_traits = defaultdict(set)
        for t, us in self.members.items():
            for u in us:
                self.unit_traits[u].add(t)

    @property
    def known_units(self):
        return set(self.unit_traits)

    @classmethod
    def learn(cls, boards):
        """boards: tft.db rows (dicts with 'units' and 'traits')."""
        pos, styles, flat = defaultdict(list), defaultdict(dict), []
        for b in boards:
            units = b.get("units") or []
            ids = frozenset(u["id"] for u in units if u.get("id"))
            em = _emblem_counts(units)
            listed = set()
            for tr in b.get("traits") or []:
                name, n, st = tr.get("name"), tr.get("num_units") or 0, tr.get("style") or 0
                if not name or n <= 0:
                    continue
                listed.add(name)
                pos[name].append((ids, n - em.get(name.lower(), 0)))
                if st and (st not in styles[name] or n < styles[name][st]):
                    styles[name][st] = n
            flat.append((ids, listed, em))
        members, bps, fit = {}, {}, {}
        for name, rs in pos.items():
            if len(rs) < MIN_BOARDS or not styles[name]:
                continue
            seen = {}
            for st, n in styles[name].items():        # one breakpoint per unit count, the higher style wins
                seen[n] = max(seen.get(n, 0), st)
            bps[name] = sorted(seen.items())
            first, low = bps[name][0][0], name.lower()
            neg = [ids for ids, listed, em in flat if name not in listed and em.get(low, 0) == 0]
            m, f = _members(rs, neg, first)
            if m:
                members[name], fit[name] = m, f
        return cls(members, {t: bps[t] for t in members}, fit)

    def active(self, board):
        """board: [{'id', 'items'}]. -> [{'id', 'units', 'tier', 'style', 'unique'}], strongest first."""
        ids = {u["id"] for u in board if u.get("id")}
        em = _emblem_counts(board)
        out = []
        for t, ms in self.members.items():
            n = len(ids & ms) + em.get(t.lower(), 0)
            bp = self.breakpoints.get(t) or []
            if not bp or n < bp[0][0]:
                continue
            reached = [b for b in bp if b[0] <= n]
            out.append({"id": t, "units": n, "tier": len(reached), "style": reached[-1][1],
                        "unique": bp[-1][0] <= 1})
        out.sort(key=lambda x: (-x["style"], -x["units"], x["id"]))
        return out


def from_riot(traits, breakpoints=None):
    """tft.db traits of one board -> the same shape as TraitModel.active."""
    out = []
    for tr in traits or []:
        bp = (breakpoints or {}).get(tr["name"]) or []
        n = tr.get("num_units") or 0
        tier = len([b for b in bp if b[0] <= n]) or 1
        unique = bp[-1][0] <= 1 if bp else n <= 1
        out.append({"id": tr["name"], "units": n, "tier": tier, "style": tr.get("style") or 0, "unique": unique})
    out.sort(key=lambda x: (-x["style"], -x["units"], x["id"]))
    return out
