"""/api/games/{id}/review: "rule / what you did" for a finished game. Augments, the encounter, your placement.

The rules come from a text file written outside this repository; scripts/refresh.vbs copies it to data/rules.md. None is
typed here. What you did comes from the recording: your own cells, levels, gold, health and items. The augments and the
encounter come from your own notes after the game (after_game.py); no recording holds them.

A match does not explain a win, and a miss does not explain a loss: no grade, no chance, no advice. What cannot be read is
"not seen", or "only you know". Rival cells are never used. While a game runs there is nothing here.

Definitions, the same as in lab/tftlab/places.py:
- a cell is a row A (front) to D (back) and a column 1 to 7. Summons, dummies and instruments are not units.
- main carry: of the units that are not tanks, the one with the most finished items, then components, stars, cost. Main
  tank: the same among tanks. Two units equal, or nobody with an item: not clear, and that fight is left out.
- a board with an unknown unit, a unit without a cell, or two units on one cell is left out.
Cost and role of each unit: data/lab/places/units.json, made on this PC. Without it the lines about cells say "not seen".
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from . import after_game, periods, pregame, two_habits
from .card import FORMS

FILE = "rules.md"
UNITS = ("lab", "places", "units.json")
MORE_FORMS = {"DA_Ahri19": "DA_19_Ahri"}
PROPS = re.compile(r"InfernalIdol|VoidSpawn|TrainingDummy|Pentakill_(Ghoul|Maiden)|^DA_OceanSong19_")
INSTRUMENT = "DA_OceanSong19_"
CELL = re.compile(r"^([A-D])_?([1-7])$")
NOT_SEEN, ONLY_YOU, NO_RULE = "not seen", "only you know", "no rule for this yet"
NOT_READ = "not worked out by the app"
PLAN = (("3-2", 6), ("3-7", 7), ("4-2", 8))
FRONT, BACK = 0, 3


# ---------- the rules file ----------

def rules(data_dir):
    """{patch, augments: {name: row}, placement: [row], together: [row], encounters: {name: row}}, or None: no file."""
    try:
        page = pregame.parse(pregame.plain((Path(data_dir) / FILE).read_text(encoding="utf-8").lstrip("\ufeff")))
    except OSError:
        return None
    # "# Block" headings end up as the page title, so the block is known by what its tables ask for
    out = {"patch": page["patch"], "augments": {}, "placement": [], "together": [], "encounters": {}}
    for s in page["sections"]:
        for b in s["blocks"]:
            if "Check after the game" not in b.get("columns", ()):
                continue
            for r in (dict(zip(b["columns"], cells)) for cells in b["rows"]):
                row = {"name": next(iter(r.values())), "rule": r.get("Rule", ""), "asks": r.get("What it asks", ""),
                       "question": r["Check after the game"], "needs": re.split(r",\s*", r.get("Needs", "")),
                       "checked": r.get("Checked in games", ""), "label": r.get("Label", "")}
                names = [n.strip() for n in row["name"].split(";")]
                if set(names) & after_game.KNOWN:      # first: this table may follow another without a heading of its own
                    out["encounters"].update(dict.fromkeys(names, row))
                elif s["title"].lower() == "when rules meet":
                    out["together"].append(row)
                elif s["title"].lower() == "units, traits and items":
                    out["placement"].append(row)
                else:
                    out["augments"].update(dict.fromkeys(names, row))
    return out


def trait_names(data_dir):
    """Riot's own trait names by id: the app's name can differ (DA_OceanSong19 is "Beach Pop" in the game)."""
    try:
        cat = json.loads((Path(data_dir) / "assets" / "catalog.json").read_text(encoding="utf-8"))
        return {k: v.get("name") for k, v in cat["dd"]["trait"].items()}
    except (OSError, ValueError, KeyError):
        return {}


def norm(name):
    return re.sub(r"[^a-z0-9+]", "", (name or "").lower())


# ---------- the boards ----------

def cell(loc):
    m = CELL.match(loc or "")
    return ("ABCD".index(m[1]), int(m[2]) - 1) if m else None


def steps(a, b):
    """Steps between two cells. Rows B and D stand half a cell to the right of A and C."""
    (r1, c1), (r2, c2) = a, b
    q1, q2 = c1 - (r1 - r1 % 2) // 2, c2 - (r2 - r2 % 2) // 2
    return max(abs(q1 - q2), abs(r1 - r2), abs(q1 + r1 - q2 - r2))


def known_units(data_dir):
    try:
        return json.loads(Path(data_dir).joinpath(*UNITS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def board_of(cells, known):
    """(units, instruments) of one board, or None when it is left out."""
    units, props = [], []
    for u in cells or []:
        name = FORMS.get(u["unit"], MORE_FORMS.get(u["unit"], u["unit"]))
        at = cell(u.get("loc"))
        if PROPS.search(name) or known.get(name, {}).get("cost") == 0:
            if at and name.startswith(INSTRUMENT):
                props.append(at)
            continue
        if at is None or name not in known:
            return None
        units.append({"id": name, "at": at, "stars": u.get("stars") or 1, "items": u.get("items") or [], **known[name]})
    return (units, props) if units and len({u["at"] for u in units}) == len(units) else None


def _rank(u):
    parts = sum("Component" in i for i in u["items"])
    return len(u["items"]) - parts, parts, u["stars"], u["cost"]


def holders(units, tank):
    return sorted((u for u in units if (u["role"] == "Tank") == tank and u["items"]), key=_rank, reverse=True)


def main_one(units, tank):
    held = holders(units, tank)
    return None if not held or len(held) > 1 and _rank(held[0]) == _rank(held[1]) else held[0]


def near(units, u, reach=1):
    return [v for v in units if v is not u and steps(u["at"], v["at"]) <= reach]


def pairs(units):
    """Units that stand in a group of exactly two."""
    return [u for u in units if len(near(units, u)) == 1 and len(near(units, near(units, u)[0])) == 1]


# ---------- answers ----------

class Game:
    """What the recording says. `since` = the round of the pick: earlier rounds do not count for that line."""

    def __init__(self, s, t, set_n, since=None):
        self.s, self.names = s, s.names
        order = two_habits._order
        first = {}
        for r in t["rounds"]:
            first.setdefault(r["round"], r)
        self.at = first
        self.rounds = [r for r in first.values() if not since or order(r["round"]) >= order(since)]
        self.fights = [r for r in self.rounds if r.get("kind") == "PVP"]
        known = known_units(s.data_dir)
        self.boards = []
        for r in self.fights:
            b = board_of((t.get("cells") or {}).get(r["round"]), known) if known else None
            if b:
                self.boards.append((r["round"], *b))
        self.model = s.models.get(set_n)
        self.official = trait_names(s.data_dir)
        self.since = since

    def has(self, unit, name):
        """An item on the unit, also its radiant copy. "Sunfire" is Sunfire Cape; an emblem is never the item."""
        want = norm(name)
        for i in unit["items"]:
            got = norm(self.names(i)).removeprefix("radiant")
            if got.startswith(want) and (got == want or not re.search("emblem|quest", got)):
                return True
        return False

    def named(self, units, name):
        want = {"baron": "baronnashor"}.get(norm(name), norm(name))
        return [u for u in units if norm(self.names(u["id"])) == want]

    def traits(self, units):
        on = self.model.active([{"id": u["id"], "items": u["items"]} for u in units]) if self.model else []
        return {norm(n) for t in on for n in (self.names(t["id"]), self.official.get(t["id"]))}

    def tally(self, test, boards=None):
        """(fights where it held, fights that could be judged). `test` gives None for "not clear"."""
        got = [test(b[1], b[2]) for b in (self.boards if boards is None else boards)]
        got = [x for x in got if x is not None]
        return sum(map(bool, got)), len(got)


def in_fights(n, of, says):
    return f"{says} in {n} of {of} fights" if of else None


def usual(values, says):
    """The most frequent value: "says X in 5 of 9 fights"."""
    values = [v for v in values if v is not None]
    if not values:
        return None
    v, n = Counter(values).most_common(1)[0]
    return f"{says} {v} in {n} of {len(values)} fights"


def _levels(g, _):
    got = [(r, lv, (g.at.get(r) or {}).get("fight_level")) for r, lv in PLAN]
    return ", ".join(f"level {x} at {r} (the plan: {lv})" if x else f"{r} not seen" for r, lv, x in got)


def _reached(g, q):
    out = []
    for lv in re.findall(r"\d+", re.search(r"reach ([789](?: and [789])?)", q)[1]):
        r = next((r["round"] for r in g.at.values() if (r.get("fight_level") or 0) >= int(lv)), None)
        out.append(f"level {lv} in {r}" if r else f"level {lv} not reached")
    return ", ".join(out)


def _final_level(g, _):
    levels = [r["fight_level"] for r in g.at.values() if r.get("fight_level")]
    return f"level {max(levels)} at the end" if levels else None


def _loose(g, q):
    if "stage 2" in q:
        got = [n for r in g.at.values() if r["round"].startswith("2-") and (n := two_habits.loose(r)[0]) is not None]
        return f"loose components in stage 2: {min(got)} to {max(got)}" if got else None
    got = [(r, two_habits.loose(g.at.get(r))[0]) for r in two_habits.FIGHTS]
    return "loose components: " + ", ".join(f"{r} {NOT_SEEN if n is None else n}" for r, n in got)


def _gold(least, words):
    def answer(g, _):
        gold = [r["fight_gold"] for r in g.rounds if r.get("fight_gold") is not None]
        return f"{words} in {sum(x >= least for x in gold)} of {len(gold)} rounds" if gold else None
    return answer


def _ahead(g, _):
    if len(g.rounds) < 3 or not g.since:
        return None
    a, b = g.rounds[0], g.rounds[2]
    return (f"from {a['round']} to {b['round']}: level {a.get('fight_level') or NOT_SEEN} to "
            f"{b.get('fight_level') or NOT_SEEN}, {a['units']} to {b['units']} units")


def _wins(count=None):
    def answer(g, _):
        f = [r for r in g.fights if r.get("outcome")][:count]
        return f"won {sum(r['outcome'] == 'victory' for r in f)} of {len(f)} player fights" if f else None
    return answer


def _lost(rounds):
    r = [r for r in rounds if r.get("hp_start") is not None and r.get("hp_end") is not None]
    return sum(max(0, x["hp_start"] - x["hp_end"]) for x in r)


def _health(which, count):
    def answer(g, _):
        r = getattr(g, which)[:count]
        return f"{_lost(r)} health lost from {r[0]['round']} to {r[-1]['round']}" if r else None
    return answer


def _losses(count=None):
    def answer(g, _):
        r = [r for r in g.fights if r.get("outcome") == "defeat"][:count]
        return ("health lost: " + ", ".join(f"{_lost([x])} in {x['round']}" for x in r)) if r else "no fight lost"
    return answer


def _by_stage(g, _):
    lost = [r for r in g.fights if r.get("outcome") == "defeat"]
    stages = sorted({r["round"].split("-")[0] for r in lost})
    said = [(s, [r for r in lost if r["round"].startswith(s + "-")]) for s in stages]
    return ", ".join(f"stage {s}: {len(r)} lost, {_lost(r)} health" for s, r in said) or "no fight lost"


def _bench(want, says):
    def answer(g, _):
        got = [len(r["bench"]) for r in g.fights if r.get("bench") is not None]
        return in_fights(sum(n == want for n in got), len(got), says)
    return answer


def _no_item_loose(g, _):
    got = [r["bench_items"] for r in g.fights if r.get("bench_items") is not None]
    return in_fights(sum(not x for x in got), len(got), "no item loose")


def _places(g, _):
    got = [(len(units), (g.at[r].get("fight_level"))) for r, units, _ in g.boards]
    got = [x for x in got if x[1]]
    return in_fights(sum(n >= lv for n, lv in got), len(got), "at least as many units as your level")


def _forty(g, _):
    r = next((r["round"] for r in g.at.values() if r.get("hp_end") is not None and r["hp_end"] <= 40), None)
    return f"40 health or less after {r}" if r else "never at 40 health"


def _front(g, _):
    return usual([sum(u["at"][0] == FRONT for u in b[1]) for b in g.boards], "units in row 1:")


def _two_front(g, _):
    return in_fights(*g.tally(lambda us, _: sum(u["at"][0] == FRONT for u in us) == 2), "exactly two units in row 1")


def _carry_rows(rows, says):
    def test(us, _):
        held = holders(us, False)
        return all(u["at"][0] in rows for u in held) if held else None
    return lambda g, _: in_fights(*g.tally(test), says)


def _tank_neighbours(g, _):
    return usual([len(near(b[1], m)) for b in g.boards if (m := main_one(b[1], True))], "neighbours of your main tank:")


def _in_pairs(g, _):
    return usual([len(pairs(b[1])) for b in g.boards], "units in a separate pair:")


def _centre(g, _):
    return usual([next((g.names(u["id"]) for u in b[1] if u["at"] == (FRONT, 3)), "nobody") for b in g.boards],
                 "centre of row 1:")


def _corner(g, _):
    return in_fights(*g.tally(lambda us, _: (m := main_one(us, False)) and m["at"] == (BACK, 6)),
                     "your main carry stood in that corner")


def _damage_front(g, _):
    n = Counter(g.names(u["id"]) for b in g.boards for u in holders(b[1], False) if u["at"][0] < 2)
    if not g.boards:
        return None
    return ("damage units with an item in rows 1 and 2: " + ", ".join(f"{k} ({v} of {len(g.boards)} fights)"
            for k, v in n.most_common(4))) if n else "no damage unit with an item in rows 1 and 2"


def _two_carries(g, _):
    def test(us, _):
        held = holders(us, False)
        return steps(held[0]["at"], held[1]["at"]) == 1 if len(held) > 1 else None
    return in_fights(*g.tally(test), "your two main carries stood next to each other")


# Questions about the whole game or board, by the words the file uses. Every one that fits answers its part.
WHOLE = [(re.compile(k), f) for k, f in (
    (r"on time at|ahead of 3-2|earlier than 3-2", _levels), (r"reach [789]", _reached), (r"[Ww]hich level did you reach", _final_level),
    (r"loose component", _loose), (r"above 50 gold", _gold(51, "more than 50 gold going into the fight")),
    (r"hold 50", _gold(50, "50 gold or more going into the fight")), (r"or 70", _gold(70, "70 or more")),
    (r"move ahead within two rounds", _ahead), (r"next three player fights did you win", _wins(3)),
    (r"player fights did you win after", _wins()), (r"health did you lose in those three rounds", _health("rounds", 3)),
    (r"health did those 5 fights cost", _health("fights", 5)), (r"three losses cost", _losses(3)), (r"each loss cost", _losses()),
    (r"In which stage did you lose", _by_stage), (r"bench empty", _bench(0, "bench empty")), (r"bench full", _bench(9, "bench full")),
    (r"was no item loose", _no_item_loose), (r"every place", _places), (r"fall to 40", _forty),
    (r"exactly two units in row 1", _two_front), (r"many units (started )?in row 1", _front),
    (r"carries in row 3 or 4", _carry_rows((2, 3), "every damage unit with an item in rows 3 or 4")),
    (r"carries in row 4", _carry_rows((3,), "every damage unit with an item in row 4")),
    (r"neighbours did your main tank", _tank_neighbours), (r"stood in a separate pair", _in_pairs),
    (r"stood in the centre of row 1", _centre), (r"start in that corner", _corner),
    (r"damage units stood in rows 1 and 2", _damage_front), (r"two main carries stand next to", _two_carries))]


def _far(tanks_too):
    def answer(g, boards, who):
        out = []
        for tank, says in ((False, "main carry"), (True, "main tank"))[:1 + tanks_too]:
            got = [steps(u["at"], m["at"]) for _, us, _ in boards for u in who(us)[:1] if (m := main_one(us, tank)) and m is not u]
            if got:
                out.append(f"{says} {sum(got) / len(got):.1f} hexes away on average ({len(got)} fights)")
        return ", ".join(out) or None
    return answer


def _nearest(g, boards, who):
    names = []
    for _, us, _ in boards:
        u = who(us)[0]
        others = [(steps(u["at"], v["at"]), g.names(v["id"])) for v in us if v is not u]
        low = min(others, default=(0,))[0]
        names += [sorted({n for d, n in others if d == low})] if others else []
    n = Counter(x for row in names for x in row)
    return "nearest: " + ", ".join(f"{k} ({v} of {len(names)} fights)" for k, v in n.most_common(3)) if n else None


def _of_holder(test, says):
    """Any holder on the board that passes counts the fight."""
    def answer(g, boards, who):
        def one(us, props):
            got = [x for u in who(us) if (x := test(us, u)) is not None]
            return any(got) if got else None
        return in_fights(*g.tally(one, boards), says)
    return answer


def _with_carry(us, u):
    m = main_one(us, False)
    return None if m is None or m is u else m["at"][0] == u["at"][0] and steps(m["at"], u["at"]) <= 2


def _allies(g, boards, who):
    return usual([len(near(us, u)) for _, us, _ in boards for u in who(us)[:1]], "allies next to the holder:")


def _row_of(g, boards, who):
    return usual([u["at"][0] + 1 for _, us, _ in boards for u in who(us)[:1]], "row")


def _instrument(g, boards, _):
    def test(us, props):
        m = main_one(us, False)
        return any(steps(m["at"], p) == 1 for p in props) if m and props else None
    return in_fights(*g.tally(test, boards), "your main carry stood next to an instrument")


def _carries_front(g, boards, _):
    return _damage_front(type("B", (), {"boards": boards, "names": g.names}), None)


def _away_from_corners(us, u):
    return u["at"][0] == FRONT and u["at"][1] not in (0, 6)


# Questions about one unit, or the holder of one item.
ONE = [(re.compile(k), f) for k, f in (
    (r"have a neighbour at the start", _of_holder(lambda us, u: bool(near(us, u)), "it had a neighbour")),
    (r"stood nearest to", _nearest), (r"allies stood next to the holder", _allies),
    (r"in the holder's row, within 2 hexes", _of_holder(_with_carry, "your main carry was in that row, within 2 hexes,")),
    (r"next to an instrument", _instrument), (r"far was your main tank or carry", _far(True)), (r"far was your main carry", _far(False)),
    (r"carries stood in rows 1 or 2", _carries_front), (r"[Ww]hich row did the (holder|unit) stand", _row_of),
    (r"row 1, away from the corners", _of_holder(_away_from_corners, "the holder started in row 1, away from the corners,")),
    (r"start in row 1 or 2", _of_holder(lambda us, u: u["at"][0] < 2, "the holder started in row 1 or 2")),
    (r"alone in its row", _of_holder(lambda us, u: all(v is u or v["at"][0] != u["at"][0] for v in us), "the holder was alone in its row")),
    (r"every place", lambda g, boards, who: _places(type("B", (), {"boards": boards, "at": g.at}), None)))]

# What a pick gives: seen on your board, never "it came from the augment": the recording does not say where an item is from.
LATER = ("Latent Forge", "World Tour", "Forged In Strength")       # their items come long after the pick, not before the next fight
GIVES = {"One Buff Two Buff": ("DA_RedBuff", "DA_BlueBuff"), "Zz'Rot Portal": ("DA_ZZRotPortal",)}
NOT_FINISHED = re.compile(r"Component|Emblem|Artifact|Unique|Quest|Consumable|Dangerous|HeavenlyPrayer|Encore")


def _next_fight(g, name, q):
    units = next((b[1] for b in g.boards if b[0] == g.since), None)      # the round of a pick is a player fight
    if units is None:
        return None
    when = f"in the next fight ({g.since})"
    if name in GIVES:
        on = [(i, any(g.has(u, i) for u in units)) for i in map(g.names, GIVES[name])]
        return ", ".join(f"{i} {'was' if x else 'was not'} on a unit" for i, x in on) + f" {when}"
    items = [i for u in units for i in u["items"]]
    if "artifact" in q:
        what, n = "artifact", sum("Artifact" in i for i in items)
    elif "radiant item" in q:
        what, n = "radiant item", sum("Radiant" in i for i in items)
    else:
        what, n = "finished item", sum(not NOT_FINISHED.search(i) for i in items)
    if n > 1:
        return f"{n} {what}s were on units {when}"
    return f"{('an' if what[0] == 'a' else 'a') if n else 'no'} {what} was on a unit {when}"


def _emblem(g, name, q):
    """`name` "Jazz Circlet" or "Jazz Crown": only that emblem. Any other name: any emblem."""
    m = re.match(r"(.+) (Circlet|Crown)$", name)
    official = {k.lower(): v for k, v in g.official.items()}
    known = {t.lower() for t in g.model.members} if g.model else set()
    on = judged = active = 0
    for _, units, _ in g.boards:
        got = {i.lower().split("_emblem")[0] for u in units for i in u["items"] if "_emblem" in i.lower()
               and (not m or norm(m[1]) in (norm(official.get(i.lower().split("_emblem")[0])), norm(g.names(i)).removesuffix("emblem")))}
        on += bool(got)
        if got & known:
            judged += 1
            active += bool(got & {t["id"].lower() for t in g.model.active([{"id": u["id"], "items": u["items"]} for u in units])})
    what = f"{m[1]} Emblem" if m else "emblem"
    says = in_fights(on, len(g.boards), f"{'an' if what[0] in 'AEIOUe' else 'a'} {what} was on a unit")
    if not says or not on or "trait active" not in q:
        return says
    if not judged:
        return f"{says}, trait {NOT_SEEN}"
    of = f"those {on}" if judged == on else f"the {judged} that can be read"
    return f"{says}, with {'the' if m else 'its'} trait active in {active} of {of}"


GIVEN = [(re.compile(k), f) for k, f in (
    (r"emblem on a unit", _emblem), (r"(artifact|items?) on (a unit|units) in the next fight", _next_fight))]


def _given(row, text):
    return [f for k, f in GIVEN if k.search(text) and not (f is _next_fight and row["name"] in LATER)]

# Riot's list, which the taps use, against the rules table: DA_GainGold, DA_FeelingLucky, DA_CritQuintessence
ROW_OF = {"Knowledge Download II": "Gain 21 Gold", "Feeling Lucky+": "Feeling Lucky", "Crit Rune+": "Crit Rune"}
ITEM_OF = {"soloplate": "Gargoyle Stoneplate", "spiritofredemption": "Spirit Visage"}      # the item the rule is about
FRONT_ITEMS = ("Evenshroud", "Ionic Spark", "Sunfire", "Bramble Vest", "Aegis of Dawn", "Aegis of Dusk")


# ---------- one line ----------

TAKEN = "In which round did you take it"


def _unread(row):
    """A question of several parts, with a part no answer here is about."""
    parts = re.findall(r"[^?]+\?", row["question"])
    return len(parts) > 1 and any(
        TAKEN not in p and not _given(row, p) and not any(k.search(p) for k, _ in WHOLE + ONE) for p in parts)


def line(kind, name, at, row, did, seen=True):
    keep = {k: row[k] for k in ("rule", "asks", "question", "label", "checked")} if row else dict.fromkeys(
        ("rule", "asks", "question", "label", "checked"))
    return {"kind": kind, "name": name, "at": at, **keep, "did": did, "seen": seen}


def judge(kind, name, at, row, answers):
    """The line for a row, from the answers found. A part without an answer is said next to them."""
    q = row["question"]
    if q.startswith(("Nothing", "Can't say")):
        return line(kind, name, at, row, None)
    said = [a for a in answers if a]
    memory = "memory" in row["needs"]
    if said:
        did = "; ".join(said)
        rest = ONLY_YOU if memory else NOT_READ if _unread(row) else NOT_SEEN if len(said) < len(answers) else None
        return line(kind, name, at, row, did[0].upper() + did[1:] + (f". The rest {rest}" if rest else "") + ".")
    why = ONLY_YOU if memory else NOT_READ if answers == [] else NOT_SEEN
    return line(kind, name, at, row, why[0].upper() + why[1:] + ".", False)


def _whole(g, row):
    return [f(g, row["question"]) for k, f in WHOLE if k.search(row["question"])]


def _about(g, row, who):
    """Answers about one unit or holder; [None] when the fights with it are not in the recording."""
    boards = [b for b in g.boards if who(b[1])]
    none = "nobody on your board had it in a fight" if g.boards else None
    return [f(g, boards, who) if boards else none for k, f in ONE if k.search(row["question"])]


def augment_line(game, name, at, table, taps):
    name_of_row = re.sub(r", Level \d+$", "", name)
    row = table.get(name_of_row) or table.get(ROW_OF.get(name_of_row))
    if row is None:
        return line("augment", name, at, None, NO_RULE[0].upper() + NO_RULE[1:] + ".", False)
    g, q = game(at), row["question"]
    item = ITEM_OF.get(norm(name), name)
    taken = [f"taken at {at}"] if TAKEN in q else []
    given = [f(g, name_of_row, q) for f in _given(row, q)]
    return judge("augment", name, at, row, taken + given + _about(g, row, lambda us: [u for u in us if g.has(u, item)]) + _whole(g, row))


def encounter_line(game, name, table, taps):
    row = table.get(name)
    if row is None:
        return line("encounter", name, None, None, NO_RULE[0].upper() + NO_RULE[1:] + ".", False)
    asked = re.search(r"Which augment did you take (first|last)", row["question"])
    if asked:
        got = taps.get("2-1" if asked[1] == "first" else "4-2")
        return judge("encounter", name, None, row, [got])
    return judge("encounter", name, None, row, _whole(game(None), row))


def placement_lines(g, rows, taps):
    taken, out = {norm(a) for a in taps.values() if a}, []
    for row in rows:
        plain = re.sub(r"\s*\(items?\)", "", row["name"])
        for name in (n.strip() for n in plain.split(",")):
            items = "items" in row["needs"] or plain != row["name"]
            if items and norm(name) in taken:
                continue                               # its augment row is used instead
            trait = not items and any(norm(name) in g.traits(us) for _, us, _ in g.boards)
            if items:
                def who(us, n=name):
                    return [u for u in us if g.has(u, n)]
            elif trait:
                def who(us, n=name):
                    return us if norm(n) in g.traits(us) else []
            else:
                def who(us, n=name):
                    return g.named(us, n)
            if any(who(us) for _, us, _ in g.boards):
                out.append(judge("placement", name, None, row, _about(g, row, who)))
    return out


def together_lines(g, rows, taps):
    """The rows where two rules meet: only when both are there."""
    taken = {norm(a) for a in taps.values() if a}

    def lone(us):
        return g.named(us, "Amumu") + [u for u in us if g.has(u, "Hullcrusher")]

    def tapped(name):
        return any(t.startswith(norm(name)) for t in taken)

    def only_apart(us, _):
        out = lone(us)
        return all(not near(us, u) for u in out) and all(near(us, u) for u in us if u not in out) if out else None

    def outside(us, _):
        out = lone(us)
        return all(u not in pairs(us) for u in out) if out else None

    def holds(us, _):
        out = lone(us)
        return any(g.has(u, i) for u in out for i in FRONT_ITEMS) if out else None

    def back(us, _):
        held = [u for u in us if g.has(u, "Zeke's Herald") or g.has(u, "Chalice of Power")]
        m = main_one(us, False)
        if not held or not m or "choreographer" not in g.traits(us):
            return None
        return any(u["at"][0] == m["at"][0] >= 2 for u in held)

    def centre(us, _):
        a = g.named(us, "Amumu")
        return a[0]["at"] == (FRONT, 3) and not near(us, a[0]) if a else None

    front = [a for a in ("Boxing Lessons", "Twin Guardians", "Solo Plate") if tapped(a)]
    out = []
    for words, use, answer in (
            ("only that unit apart", tapped("Group Hug"), lambda: in_fights(*g.tally(only_apart), "only that unit stood apart")),
            ("outside every pair", tapped("Strange Duet"), lambda: in_fights(*g.tally(outside), "it stood outside every pair")),
            ("hold one of them", any(g.has(u, i) for _, us, _ in g.boards for u in us for i in FRONT_ITEMS),
             lambda: in_fights(*g.tally(holds), "it held one of them")),
            ("same back row", True, lambda: in_fights(*g.tally(back), "holder and main carry were in the same back row")),
            ("stand there without a neighbour", tapped("Find Your Center"),
             lambda: in_fights(*g.tally(centre), "Amumu stood there alone")),
            ("units started in row 1", len(front) > 1, lambda: _front(g, None)),
            ("two main carries", True, lambda: _two_carries(g, None))):
        row = next((r for r in rows if words in r["question"]), None)
        said = answer() if row and use else None
        if said:
            out.append(judge("placement", row["name"], None, row, [said]))
    return out


def view(s, folder, match_id):
    """None: no such finished recorded game of the set the rules are for, or no rules file."""
    t, table = s.by_id.get(match_id), rules(s.data_dir)
    row = s.games_by_id.get(match_id)
    if not t or not row or not table or row["set"] != periods.SET or not t.get("rounds"):
        return None
    if after_game._in_game(s):
        return {"in_game": True, "tapped": False, "patch": None, "rules_patch": table["patch"], "cells": False, "lines": []}
    saved = after_game._read(folder)
    noted = saved.get(after_game._key(saved, row)) or {"encounter": None, "augments": {}}
    taps = {r: noted["augments"].get(r) for r in after_game.ROUNDS}
    games = {}

    def game(since):
        return games.setdefault(since, Game(s, t, row["set"], since))

    lines = [augment_line(game, a, r, table["augments"], taps) for r, a in taps.items() if a]
    if noted["encounter"]:
        lines.append(encounter_line(game, noted["encounter"], table["encounters"], taps))
    whole = game(None)
    lines += placement_lines(whole, table["placement"], taps) + together_lines(whole, table["together"], taps)
    patch = periods.at(row["set"], row["ended_ts"])
    return {"in_game": False, "tapped": bool(noted["encounter"] or any(taps.values())), "cells": bool(whole.boards),
            "patch": patch["period"], "rules_patch": table["patch"], "lines": lines}
