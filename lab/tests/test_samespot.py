import copy
import hashlib
import io
import itertools
import json
import re
import tempfile
import traceback
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import numpy as np

from tftcoach import challengers
from tftlab import fights, lock, madeup_spots, samespot
from tftlab.madeup_spots import round_

COSTS = {"DA_Three": 3, "DA_Four": 4}


def game(rounds, i="g", ended=samespot.CLEAN_FROM, player="p_" + "a" * 12, period="19.2b", place=4):
    return {"id": i, "src": "challengers", "player": player, "ended": ended, "place": place, "set": "TFTSet19",
            "stamp": {"period": period, "uncertain": period is None}, "rounds": rounds}


def side(n, rounds):
    """What rule n makes of one game: (side, group without store and period), or None"""
    g = game(rounds)
    r = samespot.rows([g], samespot.RULES[n], COSTS, {"g": 0})
    return (r[0]["side"], r[0]["group"][2:]) if r else None


class Words(unittest.TestCase):
    def test_level_cost(self):
        for xp, xpm, cost in ((0, 6, 4), (4, 6, 0), (2, 6, 4), (0, 10, 8), (0, 20, 20), (10, 36, 24), (35, 36, 0)):
            self.assertEqual(samespot.level_cost(xp, xpm), cost, (xp, xpm))

    def test_available(self):
        self.assertEqual([samespot.available(g) for g in (0, 9, 10, 49, 50, 73)], [5, 14, 16, 58, 60, 83])

    def test_health_band(self):
        self.assertEqual([samespot.health_band(h) for h in (39, 40, 59, 60, 79, 80)],
                         ["under 40", "40-59", "40-59", "60-79", "60-79", "80 and up"])

    def test_fields(self):
        g = game([round_("2-6", 5, 88, 80), round_("3-1", 5, 80, 71, 32, 6, 20, 0,
                                                 [("DA_Three", 2, []), ("DA_Three", 1, []), ("DA_Four", 3, [])], [("DA_Three", 1)]),
                  round_("3-2", 6, 71, 71, rolls=3)])
        f = samespot.fields(g, "3-1", "3-2", COSTS, "2-6")
        self.assertEqual(f["copies"], {"DA_Three": 5, "DA_Four": 9})
        self.assertEqual({k: f[k] for k in ("level_cost", "available", "left", "health_band", "reroll", "two_stars",
                                            "early_hp", "lvl_r", "rolls_r")},
                         {"level_cost": 12, "available": 40, "left": 28, "health_band": "60-79", "reroll": False,
                          "two_stars": 2, "early_hp": 88, "lvl_r": 6, "rolls_r": 3})
        g["rounds"][1]["bench"].append(["DA_Three", 1])
        self.assertTrue(samespot.fields(g, "3-1", "3-2", COSTS)["reroll"], "six copies of a 3-cost, board and bench")
        self.assertFalse(samespot.fields(g, "3-1", "3-2", {})["reroll"], "a unit without a price is ignored")

    def test_lobbies(self):
        gs = [game([], i, t) for i, t in (("d", 200), ("a", 0), ("b", 59), ("c", 118), ("e", 260))]
        self.assertEqual(samespot.lobbies(gs), {"a": 0, "b": 0, "c": 0, "d": 1, "e": 2})


class Rules(unittest.TestCase):
    ME = [("DA_Four", 1, [])]

    def p(self, label, lvl, gold, xp, xpm, hp=70, me=None, **k):
        return round_(label, lvl, hp, hp, gold, xp, xpm, 0, self.ME if me is None else me, **k)

    def test_one(self):
        before = self.p("1-4", 3, 5, 0, 6)
        self.assertEqual(side(1, [before, round_("2-1", 3, 100, 100)]), ("A", (False, True)))
        self.assertEqual(side(1, [before, round_("2-1", 4, 100, 100)]), ("B", (False, True)))
        two = self.p("1-4", 3, 4, 0, 6, me=[("DA_Four", 2, [])])
        self.assertEqual(side(1, [two, round_("2-1", 5, 100, 100)]), ("B", (True, False)))
        self.assertIsNone(side(1, [self.p("1-4", 3, 5, 4, 6), round_("2-1", 4, 100, 100)]), "level 4 was free")

    def test_two(self):
        before = self.p("3-1", 5, 20, 6, 20)                                # 27 available, 12 to level, 15 left
        self.assertEqual(side(2, [before, round_("3-2", 6, 70, 70)]), ("A", ("60-79",)))
        self.assertEqual(side(2, [before, round_("3-2", 5, 70, 70)]), ("B", ("60-79",)))
        self.assertIsNone(side(2, [self.p("3-1", 5, 15, 6, 20), round_("3-2", 6, 70, 70)]), "21 - 12 leaves 9")
        self.assertIsNone(side(2, [self.p("3-1", 5, 40, 18, 20), round_("3-2", 6, 70, 70)]), "the level was free")

    def test_three(self):
        for gold, want in ((49, None), (50, ("A", ("60-79", False))), (60, ("A", ("60-79", True)))):
            self.assertEqual(side(3, [self.p("3-3", 6, gold, 0, 36), round_("3-5", 7, 70, 70)]), want)

    def test_four_and_five(self):
        before = self.p("4-1", 7, 50, 20, 48, hp=39)                       # 60 available, 28 to level, 32 left
        for lvl, rolls, four, five in ((8, 0, "A", "B"), (8, 2, "A", "B"), (8, 3, "A", None), (8, 4, "A", "A"),
                                       (9, 5, "A", "A"), (7, 9, "B", None)):
            after = round_("4-2", lvl, 39, 39, rolls=rolls)
            got = [side(n, [before, after]) for n in (4, 5)]
            self.assertEqual(got, [x and (x, ("under 40", "30+")) for x in (four, five)], (lvl, rolls))
        free = [self.p("4-1", 7, 50, 46, 48), round_("4-2", 8, 70, 70, rolls=6)]
        self.assertEqual((side(4, free), side(5, free)), (None, ("A", ("60-79", "30+"))), "rule 5 keeps free levels")

    def test_missing(self):
        good = [self.p("3-3", 6, 50, 0, 36), round_("3-5", 7, 70, 70)]
        self.assertTrue(side(3, good))
        for r, key, value in ((0, "gold", None), (0, "hp1", None), (0, "xp", None), (0, "me", []), (0, "bench", None), (1, "lvl", None)):
            bad = copy.deepcopy(good)
            bad[r][key] = value
            self.assertIsNone(side(3, bad), key)
            del bad[r][key]
            self.assertIsNone(side(3, bad), key)
        self.assertIsNone(side(3, good[:1]))
        for key in ("hp1", "rolls"):                                      # rule 1 uses neither
            one = [self.p("1-4", 3, 5, 0, 6), round_("2-1", 3, 100, 100)]
            del one[0][key]
            self.assertTrue(side(1, one), key)
        g = game(good, period=None)
        self.assertEqual(samespot.rows([g], samespot.RULES[3], COSTS, {"g": 0}), [], "a game without a sure patch")


def row(i, side_, group, place, player=None, lobby=None, **k):
    return {"id": f"{i:03d}", "ended": i, "side": side_, "group": group, "place": place, "player": player or i,
            "lobby": i if lobby is None else lobby, "two_stars": 1, "gold": 50, "early_hp": 80, **k}


class Comparison(unittest.TestCase):
    def test_by_hand(self):
        rs = [row(0, "A", "x", 1), row(1, "A", "x", 3), row(2, "B", "x", 5),       # -3, weight 2/3
              row(3, "A", "y", 4), row(4, "B", "y", 2), row(5, "B", "y", 4),       # +1, weight 2/3
              row(6, "A", "y", 4), row(7, "A", "z", 1)]                            # y weight is 1; z has no B
        c = samespot.compare(rs, "place")
        self.assertAlmostEqual(c["gap"], (-3 * 2 / 3 + 1 * 1) / (2 / 3 + 1))
        self.assertEqual((c["A"], c["B"]), (4, 3))
        self.assertIsNone(samespot.compare(rs[:2], "place"))

    def test_the_draws_are_those_of_the_file(self):
        """The range, worked out again the long way: whole players, renumbered groups, one call per draw."""
        rng = np.random.default_rng(3)
        rs = [row(i, "AB"[int(rng.integers(2))], int(rng.integers(3)), int(rng.integers(1, 9)), int(rng.integers(6)) + 1)
              for i in range(30)]
        names = list(dict.fromkeys(r["player"] for r in samespot.counted(rs)))
        draw, gaps = np.random.default_rng(19), []
        while len(gaps) < 2000:
            picked = [r for i in draw.integers(0, len(names), len(names)) for r in samespot.counted(rs) if r["player"] == names[i]]
            top = bottom = 0
            for g in {r["group"] for r in picked}:
                a, b = ([r["place"] for r in picked if r["group"] == g and r["side"] == s] for s in "AB")
                if a and b:
                    w = len(a) * len(b) / (len(a) + len(b))
                    top, bottom = top + w * (sum(a) / len(a) - sum(b) / len(b)), bottom + w
            if bottom:
                gaps.append(top / bottom)
        np.testing.assert_allclose(samespot.compare(rs, "place")["player"], np.quantile(gaps, [0.025, 0.975]), atol=1e-8)

    def test_halves(self):
        rs = [row(i, "AB"[i % 2], "x", (1 if i < 5 else 7) if i % 2 == 0 else 4) for i in range(9)]
        early, late = samespot.halves(rs)
        self.assertEqual((early["gap"], early["A"], early["B"]), (-3, 2, 2), "9 games: the first 4")
        self.assertEqual((late["gap"], late["A"], late["B"]), (1, 3, 2), "the last 5, so A is 1, 7, 7")
        self.assertIsNone(samespot.halves([row(0, "A", "x", 1), row(1, "B", "x", 1), row(2, "B", "x", 1)])[1])

    def test_a_weak_later_half_gets_a_note_not_another_verdict(self):
        c = {"gap": -1.0, "lobby": [-2.0, -0.1], "player": [-2.0, -0.1], "A": 50, "B": 50}
        zero = {"gap": 0.0, "lobby": [-1.0, 1.0], "player": [-1.0, 1.0], "A": 50, "B": 50}
        for unit, high, note in (("lobby", -0.1, ""), ("lobby", 0.0, samespot.NOTE), ("player", 0.4, samespot.NOTE)):
            late = dict(c, **{unit: [-2.0, high]})
            with mock.patch.object(samespot, "compare", lambda rs, v: c if v == "place" else zero), \
                    mock.patch.object(samespot, "halves", lambda rs: (c, late)):
                v = samespot.verdict([], samespot.RULES[3], 2)
                self.assertEqual((v["verdict"], v["note"]), ("confirmed", note))
                self.assertEqual(samespot.verdict([], samespot.RULES[3], 1)["note"], "", "only a confirmed rule gets it")
        lines = samespot.report(dict(v, rule=3, step=2, mine=None, recordings=None))
        self.assertEqual(lines[1], "later half alone does not prove it; recheck next patch")
        self.assertEqual(lines[2], samespot.CHOICE)
        self.assertIn("better players may pick one side more often", samespot.CHOICE)
        self.assertIn("earlier half: gap -1.00, range by lobby -2.00 to -0.10, by player -2.00 to -0.10, games A 50 / B 50", lines)
        self.assertIn("later half: gap -1.00, range by lobby -2.00 to -0.10, by player -2.00 to +0.40, games A 50 / B 50", lines)


FEW, ZERO, LATE = "too few games on one side", "a range includes zero", "it does not hold in the later half"


def verdict_before(main, passed, late, step):
    """(verdict, why, note) as the code gave them until 26 December 2026, when it stopped at the first reason."""
    no = "can't say yet"
    if main is None or min(main["A"], main["B"]) < samespot.MIN_SIDE:
        return no, FEW, ""
    if not all(passed.values()):
        return no, "the two sides already differed: " + ", ".join(k for k, v in passed.items() if not v), ""
    if min(main["lobby"][0], main["player"][0]) > 0:
        return "rejected", "B finished better", ""
    if max(main["lobby"][1], main["player"][1]) >= 0:
        return no, ZERO, ""
    if late is None or late["gap"] >= 0:
        return no, LATE, ""
    if step == 1:
        return no, "A finished better, but old games can only reject", ""
    return "confirmed", "A finished better", samespot.NOTE if max(late["lobby"][1], late["player"][1]) >= 0 else ""


class Reasons(unittest.TestCase):
    """Every mix of too few games, ranges, checks and later half. Settled after step 1, point 3: step 2 prints every
    reason that applies, in the page's order, and no verdict moves."""

    RANGES = {"below": [-2.0, -0.5], "touches from below": [-2.0, 0.0], "across": [-1.0, 1.0],
              "touches from above": [0.0, 2.0], "above": [0.5, 2.0]}

    def mixes(self):
        """(rule, main, {value: check result}, late, the same in words)"""
        def c(gap, lobby, player, a=50, b=50):
            return {"gap": gap, "lobby": lobby, "player": player, "A": a, "B": b}
        r = self.RANGES
        mains = [(("no group", None, None), None)]
        for (x, lobby), (y, player), (a, b) in itertools.product(r.items(), r.items(), ((50, 50), (30, 30), (29, 50), (50, 29))):
            mains.append(((min(a, b) < 30, x, y), c(0.1, lobby, player, a, b)))
        checks = [("pass", c(0.0, r["across"], r["across"])), ("pass", c(0.5, r["touches from above"], r["across"])),
                  ("fail", c(1.0, r["above"], r["across"])), ("fail", c(-1.0, r["across"], r["below"])), ("fail", None)]
        lates = [(True, c(-1.0, r["below"], r["below"])), (True, c(-0.1, r["across"], r["below"])), (False, c(0.0, r["across"], r["across"])),
                 (False, c(1.0, r["above"], r["above"])), (False, None)]
        for n, values in ((1, ("two_stars", "gold")), (3, ("early_hp", "two_stars"))):
            for (mw, main), (w1, c1), (w2, c2), (lw, late) in itertools.product(mains, checks, checks, lates):
                yield n, main, dict(zip(values, (c1, c2))), late, (mw, w1, w2, lw)

    def test_every_reason_in_page_order_and_no_verdict_moves(self):
        seen = {}
        for n, main, checks, late, ((few, x, y), one, two, holds) in self.mixes():
            with mock.patch.object(samespot, "compare", lambda rs, v: main if v == "place" else checks[v]), \
                    mock.patch.object(samespot, "halves", lambda rs: (None, late)):
                got = {step: samespot.verdict([], samespot.RULES[n], step) for step in (1, 2)}
            for step, v in got.items():
                was = verdict_before(main, v["passed"], late, step)
                self.assertEqual((v["verdict"], v["note"]), (was[0], was[2]))
                if step == 1 or v["verdict"] != "can't say yet":
                    self.assertEqual(v["why"], was[1], "only the words of step 2's can't say yet change")
            v = got[2]
            seen[v["verdict"]] = seen.get(v["verdict"], 0) + 1
            if v["verdict"] != "can't say yet":
                continue
            want = [FEW] if few else []
            if main and not (x == y == "above" or x == y == "below"):
                want.append(ZERO)
            if n == 3 and one == "fail":
                want.append("check 4 failed: earlier health")
            same = [k for k, w in (("two_stars", one), ("gold", two)) if w == "fail"] if n == 1 else ["two_stars"] * (two == "fail")
            if same:
                want.append("check 5 failed: same boards, " + " and ".join(same))
            if not holds and not x == y == "above":
                want.append(LATE)
            self.assertTrue(want, "a can't say yet always has a reason")
            self.assertEqual(v["why"], "; ".join(want))
        self.assertEqual(set(seen), {"can't say yet", "confirmed", "rejected"})

    def test_all_of_them_printed(self):
        across, bad = ({"gap": 0.5, "lobby": self.RANGES[k], "player": self.RANGES[k], "A": 9, "B": 50} for k in ("across", "above"))
        with mock.patch.object(samespot, "compare", lambda rs, v: across if v == "place" else bad), \
                mock.patch.object(samespot, "halves", lambda rs: (across, across)):
            v = samespot.verdict([], samespot.RULES[3], 2)
        self.assertEqual(samespot.report(dict(v, rule=3, step=2, mine=None, recordings=None))[0],
                         "rule 3, pay for level 7 at 3-5, step 2: can't say yet (too few games on one side; a range includes zero; "
                         "check 4 failed: earlier health; check 5 failed: same boards, two_stars; it does not hold in the later half)")


class Known(unittest.TestCase):
    """Made-up games with a known answer, 12 seeds each: checks 4 and 5 each stop about 1 fair rule in 15 by chance, so
    no single seed is trusted. The rates over 200 runs: python -m tftlab.madeup_spots"""

    def results(self, case, n=1000, step=2):
        return [madeup_spots.test_one(madeup_spots.games(np.random.default_rng([9, s]), n, **madeup_spots.CASES[case]), step=step)
                for s in range(12)]

    def test_a_better(self):
        vs = self.results("effect")
        self.assertGreaterEqual(sum(v["verdict"] == "confirmed" for v in vs), 8)
        self.assertNotIn("rejected", [v["verdict"] for v in vs])
        for u in ("lobby", "player"):
            self.assertGreaterEqual(sum(v["result"][u][0] <= -1 <= v["result"][u][1] for v in vs), 9)
        self.assertEqual({v["verdict"] for v in self.results("effect", step=1)}, {"can't say yet"}, "old games only reject")

    def test_b_better(self):
        for step in (1, 2):
            vs = [v["verdict"] for v in self.results("worse", step=step)]
            self.assertGreaterEqual(vs.count("rejected"), 8)
            self.assertNotIn("confirmed", vs)

    def test_too_few(self):
        for v in self.results("one side rare", 400):
            self.assertEqual((v["verdict"], v["why"].split("; ")[0]), ("can't say yet", "too few games on one side"))

    def test_differences_before_the_choice(self):
        for case, check in (("health decided before", "earlier health"), ("boards decide", "same boards, two_stars")):
            for v in self.results(case):
                self.assertEqual((v["verdict"], v["passed"][check]), ("can't say yet", False), case)
                self.assertLess(v["result"]["lobby"][1], 0, "without the check it would pass for an effect")

    def test_it_must_hold_later(self):
        vs = self.results("effect that fades")
        self.assertIn("it does not hold in the later half", [v["why"] for v in vs], "for some it is the only reason")


class Folder(unittest.TestCase):
    """A made-up data folder and what fills it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "lab").mkdir()
        raw = json.dumps(madeup_spots.PRICES)
        self.save(samespot.PRICES[0], raw)
        self.put("PRICES", (samespot.PRICES[0], hashlib.sha256(raw.encode()).hexdigest()[:16]))

    def put(self, target, value):
        p = mock.patch.object(samespot, target, value)
        p.start()
        self.addCleanup(p.stop)

    def save(self, name, text):
        (self.d / "lab" / name).write_text(text)

    def listed(self, ids):
        raw = json.dumps(ids)
        self.save("list.json", raw)
        self.put("LIST", ("list.json", hashlib.sha256(raw.encode()).hexdigest()[:16]))

    def stored_then(self, games):
        """The open old games that were stored when the 25 December list was finished."""
        raw = json.dumps(sorted(g["id"] for g in games))
        self.save("step1.json", raw)
        self.put("STEP1", ("step1.json", hashlib.sha256(raw.encode()).hexdigest()[:16]))

    def lock(self, start, stores=("challengers", "mine"), ids=()):
        locked = {"from": start, "of": 200, "ids": list(ids)}
        lock.path(self.d).write_text(json.dumps({"stores": {s: locked for s in stores}}))

    def events(self, job, run, *lines, why="complete", answered=True, **counts):
        """One download run in the lasting record; why=None: it crashed."""
        lines = [dict({"code": None} if x["what"] == "failed" else {}, **x) for x in lines]
        if why:
            lines.append({"what": "finish", "why": why, "answered": answered, **counts})
        p = challengers.record_path(self.d)
        p.parent.mkdir(exist_ok=True)
        with open(p, "a") as f:
            for x in [{"what": "start"}, *lines]:
                f.write(json.dumps({"t": run, "run": run, "job": job, **x}) + "\n")

    def fetched(self, run=1, *failed, **k):
        self.events("fights", run, *({"what": "failed", "id": i} for i in failed), **k)

    def refreshed(self, *lines, after=1, failed_pages=0):
        """The two refreshes that fix the last count's list."""
        t = samespot.LAST_COUNT + after
        self.events("games", t, *lines, pages=100, failed_pages=failed_pages)
        self.events("boards", t + 1)

    def known(self, games):
        """Games that a refresh took and `fights fetch` downloaded."""
        return [x for g in games for x in ({"what": "game", "id": g["id"], "url": "u", "created": g["ended"] - 2000},
                                           {"what": "got", "id": g["id"], "ended": g["ended"]})]

    def opened(self):
        """How often the locked games were opened."""
        return sum(o.get("locked", True) and not o.get("crashed") for o in lock.openings(self.d))


class Files(Folder):
    def setUp(self):
        super().setUp()
        self.put("OPEN_SIDE", 20)
        self.put("MIN_SIDE", 10)
        rng = np.random.default_rng(5)
        self.old = [dict(g, id="old" + g["id"], ended=g["ended"] - 400 * 600) for g in madeup_spots.games(rng, 200, players=20)]
        self.new = madeup_spots.games(rng, 100, players=20)
        fights.write(self.d, "challengers", self.old + self.new)
        fights.write(self.d, "mine", [dict(g, id="my" + g["id"], src="mine") for g in self.old])
        self.lock(self.old[150]["ended"], ids=[g["id"] for g in self.old[150:]])
        self.listed([g["id"] for g in self.old])
        self.stored_then(self.old[:150])
        self.fetched()

    def go(self, step, now=samespot.CLEAN_FROM, **k):
        return samespot.run(self.d, 3, step, "checker", now=lambda: now, **k)

    def refused(self, words, step, **k):
        with self.assertRaisesRegex(lock.Locked, words):
            self.go(step, **k)
        self.assertEqual(list(self.d.glob(f"lab/rules/rule3-step{step}.*")), [], "a refusal must not use the one try up")

    def test_count_shows_sides_and_no_place(self):
        n, by_rule = samespot.count(self.d)
        self.assertEqual(n, 100)
        self.assertEqual(sum(by_rule[3].values()), 100)
        for g in samespot.blind(self.d):
            self.assertEqual(set(g), {"id", "src", "player", "ended", "stamp", "rounds"})
            for r in g["rounds"]:
                self.assertLessEqual(set(r), set(samespot.ROUND))
        # the same text whatever the places: nothing in it can depend on them
        out = []
        for place in (1, 8):
            fights.write(self.d, "challengers", [dict(g, place=place) for g in self.old + self.new])
            with redirect_stdout(io.StringIO()) as text, mock.patch("sys.argv", ["x", "count", "--data", str(self.d)]):
                samespot.main()
            out.append(text.getvalue())
        self.assertEqual(out[0], out[1])
        self.assertIn("clean challenger games: 100", out[0])
        self.assertEqual(self.opened(), 0)

    def test_blind_drops_late_rounds_and_what_is_not_used(self):
        late = copy.deepcopy(self.new[0])
        late["rounds"][0]["won"] = True
        late["rounds"] += [round_("4-3", 8, 1, 0), {"r": None}]
        fights.write(self.d, "challengers", [late])
        got = samespot.blind(self.d)[0]["rounds"]
        self.assertEqual([r["r"] for r in got], ["3-1", "3-3", "3-5"])
        self.assertNotIn("won", got[0])

    def test_blind_needs_every_clean_game_locked(self):
        self.lock(samespot.CLEAN_FROM + 1)
        with self.assertRaisesRegex(lock.Locked, "already open"):
            samespot.count(self.d)

    def test_each_step_once_and_in_order(self):
        self.refused("step 1 first", 2)
        one = self.go(1)
        self.assertEqual(one["games"], sorted(g["id"] for g in self.old[:150]), "open old games only")
        self.assertEqual(one["mine"]["A"] + one["mine"]["B"], 150, "your own open games, beside it")
        self.assertEqual(self.opened(), 0)
        two = self.go(2)
        self.assertEqual(two["games"], sorted(g["id"] for g in self.new), "clean games only")
        self.assertEqual(self.opened(), 1)
        for step in (1, 2):
            with self.assertRaisesRegex(lock.Locked, "already"):
                self.go(step)
        self.assertEqual(json.loads(samespot.result_path(self.d, 3, 2).read_text())["verdict"], two["verdict"])

    def test_step_1_uses_only_the_games_stored_when_the_list_was_finished(self):
        """An old game that a later download brings in stays out: of the result, of the lobbies, and of the log's count."""
        later = [dict(g, id="later" + g["id"], ended=g["ended"] + 30, place=8) for g in self.old[:40]]
        fights.write(self.d, "challengers", self.old + self.new + later)
        seen, real = [], samespot.verdict

        def verdict(*a):
            seen.append((samespot.result_path(self.d, 3, 1).with_suffix(".begun").exists(), lock.openings(self.d)[-1]))
            return real(*a)
        with mock.patch.object(samespot, "verdict", verdict):
            one = self.go(1)
        self.assertEqual(one["games"], sorted(g["id"] for g in self.old[:150]))
        self.assertEqual(sum(one["result"][s] for s in "AB"), 150)
        [(begun, line)] = seen
        self.assertTrue(begun, "the ids are saved before any comparison")
        self.assertEqual((line["why"], line["games"], line["locked"]), ("rule 3, step 1", 150, False), "and so is the log line")

    def test_step_1_refuses_other_games_than_those_stored_then(self):
        self.stored_then(self.old[:151])                     # one of them is locked, so it is not an open old game
        self.refused("1 of the 151 games of step 1", 1)
        self.stored_then(self.old[:150])
        self.save("step1.json", "[]")
        with self.assertRaisesRegex(ValueError, "not the file"):
            self.go(1)

    def test_a_crash_after_the_opening_does_not_open_twice(self):
        self.go(1)
        with mock.patch.object(samespot, "verdict", side_effect=MemoryError), self.assertRaises(samespot.Crashed):
            self.go(2)
        with self.assertRaisesRegex(lock.Locked, "already"):
            self.go(2)
        self.assertEqual(self.opened(), 1)

    def test_another_period_is_never_used(self):
        later = [dict(g, id="z" + g["id"], ended=g["ended"] + 5, stamp=None) for g in self.new]
        fights.write(self.d, "challengers", self.old + self.new + later)
        real = samespot.lock.patches.stamp
        def stamp(set_, ended):
            s = real(set_, ended)
            return dict(s, period="19.3", patch="19.3", uncertain=False) if (ended - samespot.CLEAN_FROM) % 600 == 5 else s
        with mock.patch.object(samespot.lock.patches, "stamp", stamp):
            n, by_rule = samespot.count(self.d)
            self.assertEqual((n, sum(by_rule[3].values())), (100, 100))
            self.go(1)
            with mock.patch.object(samespot, "lobbies", wraps=samespot.lobbies) as numbered:
                samespot.count(self.d)
                self.assertEqual(set(self.go(2)["used"]), {g["id"] for g in self.new})
            clean = {g["id"] for g in self.new + later}
            with_clean = [ids for c in numbered.call_args_list if (ids := {g["id"] for g in c.args[0]}) & clean]
            self.assertEqual(with_clean, [clean] * len(with_clean), "lobbies are numbered over every clean game, before the period")
            self.assertGreaterEqual(len(with_clean), 2, "in the count and in the opening")

    def test_step_one_waits_for_the_list(self):
        self.listed(["never tried", *(g["id"] for g in self.old)])
        self.refused("download list", 1)
        self.listed(["skipped", "failed", *(g["id"] for g in self.old)])
        self.save("skip.json", '["skipped"]')
        self.refused("download list", 1)
        self.fetched(2, "failed", why="offline", answered=False)
        self.refused("download list", 1)
        self.fetched(3, "failed")
        self.assertEqual(samespot.left_to_try(self.d), 0)
        self.go(1)

    def test_step_one_may_run_at_the_end_of_december(self):
        self.listed(["never tried"])
        self.refused("download list", 1, now=samespot.LIST_BY - 1)
        self.go(1, now=samespot.LIST_BY)

    def test_step_two_waits(self):
        self.go(1)
        n = self.opened()
        with mock.patch.object(samespot, "OPEN_SIDE", 90):
            self.refused("needs 90", 2)
            self.refused("whole game refresh", 2, last=True)
            for why in ("rate limit", "offline", None):
                self.fetched(5, why=why)
                self.refused("finished", 2, last=True)
            self.fetched(6)
            self.refreshed(*self.known(self.new))
            self.refused("needs 90", 2)
            self.assertEqual(self.opened(), n, "a refused run opens nothing")
            res = self.go(2, last=True)
        self.assertEqual(res["recordings"], {"listed": 100, "missing": [], "waiting": [], "pages": 100, "failed_pages": 0, "beyond": 0})
        self.assertIn("last count's list: 100 games, 0 permanently missing", "\n".join(samespot.report(res)))

    def test_a_rule_rejected_in_step_one_stays_closed(self):
        samespot.result_path(self.d, 3, 1).parent.mkdir()
        samespot.result_path(self.d, 3, 1).write_text('{"verdict": "rejected"}')
        self.refused("rejected", 2)

    def test_a_missing_or_broken_file_does_not_use_up_the_one_try(self):
        self.go(1)
        samespot.result_path(self.d, 3, 1).rename(self.d / "kept")
        samespot.result_path(self.d, 3, 1).with_suffix(".begun").unlink()
        mine = next(p for p in self.d.rglob("*mine*"))
        raw = mine.read_bytes()
        def broken(step):
            for spoil in (lambda: mine.write_bytes(b"broken"), lambda: self.lock(self.old[150]["ended"], ["challengers"]),
                          lambda: lock.path(self.d).unlink()):
                spoil()
                with self.assertRaises(Exception):
                    self.go(step)
                self.assertEqual(list(self.d.glob(f"lab/rules/rule3-step{step}.*")), [])
                self.assertEqual(self.opened(), 0)
                mine.write_bytes(raw)
                self.lock(self.old[150]["ended"], ids=[g["id"] for g in self.old[150:]])
        broken(1)
        (self.d / "kept").rename(samespot.result_path(self.d, 3, 1))
        broken(2)
        self.go(2)

    def test_only_the_games_present_at_the_start_are_used(self):
        self.go(1)
        opened, extra = lock.opened, dict(self.new[-1], id="late", ended=self.new[-1]["ended"] + 600)
        def late(*a):
            fights.write(self.d, "challengers", self.old + self.new + [extra])
            return opened(*a)
        with mock.patch.object(samespot.lock, "opened", late):
            res = self.go(2)
        self.assertNotIn("late", res["games"] + res["used"])
        begun = json.loads(samespot.result_path(self.d, 3, 2).with_suffix(".begun").read_text())
        self.assertEqual(begun["games"], sorted(g["id"] for g in self.new))

    def test_the_opening_log_alone_stops_a_second_opening(self):
        self.go(1)
        self.go(2)
        for p in self.d.glob("lab/rules/rule3-step2.*"):
            p.unlink()
        with self.assertRaisesRegex(lock.Locked, "already"):
            self.go(2)

    def test_two_runs_at_once(self):
        def other(*a):
            samespot.result_path(self.d, 3, 1).parent.mkdir()
            samespot.result_path(self.d, 3, 1).with_suffix(".begun").write_text("{}")
            return "", None, False
        with mock.patch.object(samespot, "_may_start", other), self.assertRaisesRegex(lock.Locked, "another run"):
            self.go(1)

    def test_too_few_games_after_the_last_count_is_final(self):
        self.go(1)
        self.refreshed(*self.known(self.new))
        n = self.opened()
        with mock.patch.object(samespot, "OPEN_SIDE", 90), mock.patch.object(samespot, "MIN_SIDE", 90):
            res = self.go(2, last=True)
        self.assertEqual((res["verdict"], res["why"]), ("can't say yet", "too few games on one side"))
        self.assertIn("not opened: no place was read", samespot.report(res))
        self.assertNotIn(samespot.CHOICE, samespot.report(res), "there is no comparison to warn about")
        self.assertEqual(self.opened(), n)
        with self.assertRaisesRegex(lock.Locked, "already"):     # even if more games come later
            self.go(2)

    def missing(self, lost, of=100):
        """The last count with `of` listed games, of which `lost` answered 404. Nothing reaches the early opening."""
        gone = [{"what": "game", "id": f"gone{i}", "url": "u", "created": samespot.CLEAN_FROM + 9} for i in range(lost)]
        self.refreshed(*self.known(self.new[:of - lost]), *gone,
                       *({"what": "failed", "id": g["id"], "code": 404} for g in gone), failed_pages=3)

    def test_two_percent_missing(self):
        self.go(1)
        with mock.patch.object(samespot, "OPEN_SIDE", 90):
            for lost, opens in ((1, True), (2, True), (3, False)):
                with self.subTest(lost=lost):
                    self.missing(lost)
                    n = self.opened()
                    res = self.go(2, last=True)
                    text = "\n".join(samespot.report(res))
                    self.assertIn(f"100 games, {lost} permanently missing", text)
                    self.assertIn("missing: gone0", text)
                    self.assertIn("failed when the list was made: 3 of 100", text)
                    self.assertEqual(res["why"] == "too many recordings missing", not opens)
                    self.assertEqual(self.opened(), n + opens)
                    self.assertEqual(samespot.result_path(self.d, 3, 2).exists(), opens)
                    for p in self.d.glob("lab/rules/rule3-step2.*"):
                        p.unlink()
                    lock.log_path(self.d).unlink(missing_ok=True)
                    (self.d / "lab" / "last-list.json").unlink()
                    challengers.record_path(self.d).unlink()
                    self.fetched()

    def test_too_many_missing_does_not_use_up_the_try(self):
        self.go(1)
        self.missing(3)
        with mock.patch.object(samespot, "OPEN_SIDE", 90):
            for _ in range(2):
                self.assertEqual(self.go(2, last=True)["why"], "too many recordings missing")
            self.save("skip.json", '["gone0"]')                  # its file came after all, and was of no use
            self.assertEqual(self.go(2, last=True)["recordings"]["missing"], ["gone1", "gone2"])
            self.assertTrue(samespot.result_path(self.d, 3, 2).exists())

    def test_too_few_games_replaces_too_many_missing(self):
        self.go(1)
        self.missing(3)
        gone = samespot.result_path(self.d, 3, 2).with_suffix(".missing")
        with mock.patch.object(samespot, "OPEN_SIDE", 90), mock.patch.object(samespot, "MIN_SIDE", 90):
            self.go(2, last=True)
            self.assertTrue(gone.exists())
            self.save("skip.json", '["gone0"]')
            self.assertEqual(self.go(2, last=True)["why"], "too few games on one side")
        self.assertFalse(gone.exists())
        self.assertTrue(samespot.result_path(self.d, 3, 2).exists())

    def test_too_many_missing_does_not_stop_a_full_count(self):
        self.go(1)
        self.missing(50)
        res = self.go(2, last=True)                              # the usual number on both sides, whatever the share
        self.assertEqual(len(res["games"]), 100)
        self.assertEqual(len(res["recordings"]["missing"]), 50)

    def test_the_last_count_uses_only_its_list(self):
        self.go(1)
        self.refreshed(*self.known(self.new[:60]))
        with mock.patch.object(samespot, "OPEN_SIDE", 90):
            res = self.go(2, last=True)
        self.assertLessEqual(set(res["used"]), {g["id"] for g in self.new[:60]})

    def test_when_a_game_is_lost_for_good(self):
        day, t = 86400, samespot.CLEAN_FROM
        def lost(*tries):
            challengers.record_path(self.d).unlink(missing_ok=True)
            for k, (at, code, more) in enumerate(tries):
                self.events("fights", at + k, {"what": "failed", "id": "x", "code": code}, **more)
            return "x" in fights.lost(challengers.read_record(self.d))
        off = {"answered": False, "why": "offline"}
        self.assertFalse(lost(*[(t, 500, {})] * 5), "five times on one day")
        self.assertFalse(lost((t, 500, {}), (t + day, None, {})))
        self.assertTrue(lost((t, 500, {}), (t + day, None, {}), (t + 5 * day, 403, {})), "not in a row, any reason")
        self.assertFalse(lost((t, 500, {}), (t + day, None, {}), (t + 2 * day, None, off)), "offline says nothing")
        self.assertFalse(lost((t, 500, {}), (t + day, None, {}), (t + 2 * day, None, {"why": None})), "nor a crash")
        self.assertTrue(lost((t, 404, {})))
        self.assertTrue(lost((t, 410, {})))

    def test_what_is_on_the_list(self):
        a, z = samespot.CLEAN_FROM, samespot.LAST_COUNT
        def seen(i, created=a + 9, ended=0):
            return [{"what": "game", "id": i, "url": None, "created": created}] + [{"what": "got", "id": i, "ended": ended}] * (ended != 0)
        self.refreshed(*seen("first", a - 2000, a), *seen("early", a + 1, a - 1), *seen("last", z - 9, z - 1), *seen("late", z - 9, z),
                       *seen("never came"), *seen("no end", ended=None), *seen("no end, old", a - 1, None), *seen("knows nothing", None),
                       *seen("useless"), {"what": "unusable", "id": "useless"}, *seen("useless later"),
                       {"what": "beyond", "id": "b1", "created": a}, {"what": "beyond", "id": "b2", "created": a - 1},
                       {"what": "beyond", "id": "first", "created": a})
        want = sorted(["first", "last", "never came", "no end", "knows nothing", "useless later"])
        self.events("games", z + 50, *seen("after"), {"what": "unusable", "id": "useless later"}, pages=1, failed_pages=0)
        got = samespot.last_list(self.d)                         # asked for only now: the later run changes nothing
        self.assertEqual((got["games"], got["beyond"]), (want, 1))
        self.events("boards", z + 60)
        self.assertEqual(samespot.last_list(self.d), got)
        self.assertNotIn("useless later", samespot.recordings(self.d)["waiting"])

    def test_which_refreshes_fix_the_list(self):
        z = samespot.LAST_COUNT
        def fixed(*runs):
            challengers.record_path(self.d).unlink(missing_ok=True)
            for job, at, why in runs:
                self.events(job, at, why=why, pages=1, failed_pages=0)
            return samespot.last_list(self.d) is not None
        ok = "complete"
        for runs in ([("games", z, ok), ("boards", z + 1, ok)], [("games", z - 1, ok), ("boards", z + 1, ok)],
                     [("boards", z + 1, ok), ("games", z + 2, ok)], [("games", z + 1, "200-game cap"), ("boards", z + 2, ok)],
                     [("games", z + 1, None), ("boards", z + 2, ok)], [("games", z + 1, "player pages failed"), ("boards", z + 2, ok)],
                     [("games", z + 1, ok), ("boards", z + 2, "rate limit")], [("games", z + 1, ok), ("fights", z + 2, ok)]):
            self.assertFalse(fixed(*runs), runs)
        self.assertTrue(fixed(("games", z + 1, ok), ("boards", z + 2, "offline"), ("boards", z + 3, ok)))

    def test_a_refresh_with_more_games_than_it_downloads_fixes_the_list(self):
        z = samespot.LAST_COUNT
        now, urls = z + 60, {i: f"https://m/{i}.json" for i in "abc"}

        def get(url):
            if "leaderboard" in url:
                return {"data": [{"riot_id": f"{n}#A", "summoner_region": "kr"} for n in ("P1", "P2")]}
            mine = "ab" if "/P1/" in url else "c" if "/P2/" in url else None
            if mine is None:
                raise OSError("no such file")                # a failed game does not cut a refresh short
            return {"app_matches": [{"uuid": i, "match_data_url": urls[i], "created_timestamp": (z - 3600) * 1000} for i in mine]}

        def one(url):                                        # the file of a is there: downloaded, but not usable
            return {} if url == urls["a"] else get(url)
        with mock.patch.object(challengers, "_game", return_value=None):
            challengers.refresh(self.d, now=now, get=one, log=lambda m: None, pause=0, top=100, max_new=1)
        self.assertIsNone(samespot.last_list(self.d), "the address refresh is still to come")
        self.events("boards", now + 60)
        self.assertEqual(samespot.last_list(self.d)["games"], ["b", "c"])
        self.assertEqual(samespot.recordings(self.d)["waiting"], ["b", "c"], "known, and still to download")

    def test_an_earlier_patch_ends_the_period(self):
        self.assertEqual(samespot.deadline(), samespot.LAST_COUNT)
        row = ("19.3", "19.3", 2026, 12, 30, "made up")
        with mock.patch.object(samespot.patches, "TABLE", samespot.patches.TABLE + (row,)):
            self.assertEqual(samespot.deadline(), samespot.patches.utc(2026, 12, 29, 13))

    def crash(self, step, where="verdict", **k):
        target = samespot.lock if where == "opened" else samespot
        with mock.patch.object(target, where, side_effect=KeyError("place 7")), self.assertRaises(samespot.Crashed) as c:
            self.go(step, **k)
        self.assertNotIn("7", str(c.exception).split("KeyError")[0])
        self.assertNotIn("place 7", str(c.exception) + "".join(p.read_text() for p in self.d.glob("lab/rules/*crash*")))

    def words(self, step, **k):
        """The OK that the refusal asks for."""
        with self.assertRaisesRegex(lock.Locked, "in these words") as c:
            self.go(step, ok="OK", **k)
        return re.search(r"in these words: '(.*?)'", str(c.exception))[1]

    def test_a_rerun_after_a_crash(self):
        for step in (1, 2):
            with self.subTest(step=step):
                why = f"rule 3, step {step}"
                with self.assertRaisesRegex(lock.Locked, "left no result"):
                    self.go(step, ok=f"OK rerun {why}, after crash 1")
                self.crash(step, "opened" if step == 2 else "verdict")
                begun = samespot.result_path(self.d, 3, step).with_suffix(".begun")
                kept = begun.read_text()
                fights.write(self.d, "challengers", fights.read_all(self.d, "challengers") + [
                    dict(self.new[-1], id=f"late{step}", ended=self.new[-1]["ended"] + 600), dict(self.old[0], id=f"old late{step}")])
                with self.assertRaisesRegex(lock.Locked, "already"):
                    self.go(step)
                ok = self.words(step)
                self.assertTrue(ok.startswith(f"OK rerun {why}, after crash 1, code "))
                self.assertNotIn("dead", ok)
                for no in (why, "No " + ok, ok + " and rule 1, step 1", ok.replace("rule 3", "rule 1"), ok[:-1]):
                    with self.assertRaisesRegex(lock.Locked, "in these words"):
                        self.go(step, ok=no)
                self.crash(step, ok=ok)
                with self.assertRaisesRegex(lock.Locked, "after crash 2"):
                    self.go(step, ok=ok)
                res = self.go(step, ok=self.words(step))
                self.assertEqual(res["games"], json.loads(kept)["games"], "the same games")
                self.assertEqual((begun.read_text(), res["tries"]), (kept, 3))
                lines = [o for o in lock.openings(self.d) if o["why"] == why]
                self.assertEqual([o.get("crashed") for o in lines], ["crashed before opening" if step == 2 else None, None, None])
                self.assertEqual({o["games"] for o in lines[1:]}, {len(res["games"])}, "the log counts the games of the run")
                crash = json.loads(begun.with_suffix(".crash-01").read_text())
                self.assertEqual((crash["error"], crash["result_written"], crash["printed"]), ("KeyError", False, False))
                self.assertEqual(crash["code"], res["code"])
                with self.assertRaisesRegex(lock.Locked, "left no result"):
                    self.go(step, ok=ok)

    def test_a_rerun_shows_what_changed_in_the_code(self):
        self.crash(1)
        before = self.words(1)
        now = dict(samespot.code(), **{"fights.py": "another"})
        with mock.patch.object(samespot, "code", return_value=now):
            with self.assertRaisesRegex(lock.Locked, "changed since the first try: fights.py$"):
                self.go(1, ok=before)
            self.go(1, ok=self.words(1))
        kept = json.loads(samespot.result_path(self.d, 3, 1).with_suffix(".rerun-01").read_text())
        self.assertEqual(kept["changed"], ["fights.py"])

    def test_a_run_that_left_no_crash_file_may_be_alive(self):
        self.crash(1)
        ok = self.words(1)
        samespot.result_path(self.d, 3, 1).with_suffix(".crash-01").unlink()          # as in a killed or running one
        with self.assertRaisesRegex(lock.Locked, "that run is dead"):
            self.go(1, ok=ok)
        self.assertEqual(self.go(1, ok=ok + ", that run is dead")["tries"], 2)

    def test_a_full_disk_shows_no_place_and_leaves_no_half_file(self):
        real = samespot._save

        def full(path, what, mode="x"):
            if ".crash" in path.name:
                raise OSError("place 7")
            real(path, what, mode)
        with mock.patch.object(samespot, "_save", full):
            with mock.patch.object(samespot, "verdict", side_effect=KeyError("place 7")), self.assertRaises(samespot.Crashed) as c:
                self.go(1)
        text = "".join(traceback.format_exception(c.exception))
        self.assertNotIn("place 7", text)
        self.assertIn("could not be saved (OSError)", text)
        self.assertIn("that run is dead", self.words(1))
        with mock.patch.object(samespot.os, "fsync", side_effect=OSError("full")):
            for mode in ("x", "w"):
                with self.assertRaises(OSError):
                    real(self.d / "half", {}, mode)
            with self.assertRaises(OSError):
                lock.note(self.d, "challengers", "w", "y", 1)
        self.assertEqual([p.name for p in self.d.iterdir() if "half" in p.name], [])
        self.assertEqual(lock.openings(self.d)[-1]["why"], "rule 3, step 1", "no half line in the log either")

    def test_a_first_try_cut_short_is_refused_in_words(self):
        self.crash(1)
        begun = samespot.result_path(self.d, 3, 1).with_suffix(".begun")
        begun.write_text(begun.read_text()[:40])
        with self.assertRaisesRegex(lock.Locked, "cut short"):
            self.go(1, ok="OK")

    def test_the_fingerprint_covers_every_file_a_run_imports(self):
        import sys
        used = {Path(m.__file__).name for n, m in sys.modules.items() if n in ("tftcoach.challengers", "tftcoach.metatft") or (
            n.startswith("tftlab.") and n.split(".")[1] in ("samespot", "lock", "fights", "stamps", "patches", "names", "costs"))}
        self.assertEqual(set(samespot.code()), used)
        self.assertEqual(len(used), 9)

    def test_a_failed_move_leaves_no_empty_file(self):
        path = self.d / "moved"
        for mode, step in (("x", "link"), ("w", "replace")):
            with mock.patch.object(samespot.os, step, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                samespot._save(path, {}, mode)
            self.assertEqual([p.name for p in self.d.iterdir() if "moved" in p.name], [])
        samespot._save(path, {"a": 1})
        with self.assertRaises(FileExistsError):
            samespot._save(path, {})
        self.assertEqual(json.loads(path.read_text()), {"a": 1})

    def test_an_interrupt_right_after_the_move_leaves_the_whole_file(self):
        real, path = samespot.os.link, self.d / "moved"

        def link(a, b):
            real(a, b)
            raise KeyboardInterrupt
        with mock.patch.object(samespot.os, "link", link), self.assertRaises(KeyboardInterrupt):
            samespot._save(path, {"a": 1})
        self.assertEqual([p.name for p in self.d.iterdir() if "moved" in p.name], ["moved"])
        self.assertEqual(json.loads(path.read_text()), {"a": 1})

    def test_a_full_disk_never_removes_the_line_of_another_run(self):
        lock.note(self.d, "challengers", "w", "first", 1)

        def full(_):
            with open(lock.log_path(self.d), "a") as f:
                f.write('{"why": "another run"}\n')
            raise OSError("full")
        with mock.patch.object(lock.os, "fsync", full), self.assertRaises(OSError):
            lock.note(self.d, "challengers", "w", "second", 1)
        self.assertIn("another run", [o["why"] for o in lock.openings(self.d)])

    def test_a_damaged_list_is_never_made_again(self):
        self.refreshed(*self.known(self.new))
        samespot.last_list(self.d)
        path = self.d / "lab" / "last-list.json"
        for bad in (path.read_text()[:50], "", "{}", "null"):
            path.write_text(bad)
            with self.subTest(bad=bad), self.assertRaisesRegex(lock.Locked, "damaged"):
                samespot.last_list(self.d)

    def test_a_cut_line_makes_the_log_admit_it_does_not_know(self):
        self.go(1)
        self.crash(2)
        log = lock.log_path(self.d)
        log.write_text(log.read_text()[:-9])                 # the line of the run that crashed
        self.go(2, ok=self.words(2))
        self.assertIn("may have opened", lock.openings(self.d)[-2]["crashed"])

    def test_a_cut_line_in_the_opening_log_does_not_block_the_rules(self):
        lock.log_path(self.d).write_text('{"at": 1, "store": "chall')
        self.assertEqual(self.opened(), 1, "it still shows as an opening")
        self.assertIn("verdict", self.go(1))
        self.assertEqual([o["why"] for o in lock.openings(self.d)], [None, "rule 3, step 1"])

    def test_two_reruns_with_one_ok(self):
        self.crash(1)
        ok, tries = self.words(1), samespot._tries(self.d, 3, 1)
        real, before = samespot._save, len(lock.openings(self.d))

        def slow(path, what, mode="x"):
            if ".rerun" in path.name:
                real(path, what, mode)                       # the other one was a moment faster
            real(path, what, mode)
        with mock.patch.object(samespot, "_save", slow), self.assertRaisesRegex(lock.Locked, "another rerun"):
            self.go(1, ok=ok)
        self.assertEqual((len(tries), len(lock.openings(self.d))), (1, before), "the slower one logs nothing")

    def test_another_download_list_is_refused(self):
        self.save("list.json", "[]")
        with self.assertRaises(ValueError):
            self.go(1)

    def test_another_price_list_is_refused(self):
        self.save(samespot.PRICES[0], "{}")
        with self.assertRaises(ValueError):
            samespot.count(self.d)


class EveryRule(Folder):
    """Each rule from the count to the printed verdict, by the command itself and with the real limits (100 and 30 a
    side). The planted answers are exact, and step 1 always holds a gap of zero, so old games in step 2 would show."""

    def command(self, *words):
        with redirect_stdout(io.StringIO()) as text, mock.patch("sys.argv", ["x", *words, "--data", str(self.d)]):
            samespot.main()
        return text.getvalue().splitlines()

    def fill(self, n, gap, **k):
        old, _ = madeup_spots.planted(n, 0, start=samespot.CLEAN_FROM - 500 * 600, tag="old", seed=1)
        self.new, self.count = madeup_spots.planted(n, gap, **k)
        fights.write(self.d, "challengers", old + self.new)
        mine, _ = madeup_spots.planted(n, 1, start=samespot.CLEAN_FROM - 500 * 600, tag="my", seed=2)
        fights.write(self.d, "mine", [dict(g, src="mine") for g in mine])
        self.lock(samespot.CLEAN_FROM)
        self.listed([g["id"] for g in old])
        self.stored_then(old)
        self.fetched()

    def shown(self, n, a, b):
        lines = self.command("count")
        self.assertEqual(lines[0], f"clean challenger games: {len(self.new)}")
        self.assertEqual(lines[n], f"rule {n}, {samespot.RULES[n]['name']}: A {a}, B {b}")

    def through(self, n, gap, verdict, last=()):
        """Both steps of rule n. Returns the saved result of step 2."""
        name, (a, b) = samespot.RULES[n]["name"], (list(self.count.values()).count(s) for s in "AB")
        if not last:
            self.shown(n, a, b)
        run = "run", "--rule", str(n), "--who", "checker", "--step"
        one = self.command(*run, "1")
        self.assertEqual(one[0], f"rule {n}, {name}, step 1: can't say yet (a range includes zero)")
        self.assertEqual(one[1], samespot.CHOICE)
        self.assertIn("all games: gap +0.00, ", one[2])
        self.assertIn("games A 180 / B 180", one[2])
        self.assertEqual(self.opened(), 0, "step 1 opens nothing")
        if last:
            with self.assertRaisesRegex(lock.Locked, "and needs 100"):
                self.command(*run, "2")

        two = self.command(*run, "2", *last)
        res = json.loads(samespot.result_path(self.d, n, 2).read_text())
        self.assertEqual(two, samespot.report(res), "what is printed is what is saved")
        self.assertEqual(two[0], f"rule {n}, {name}, step 2: {verdict}")
        self.assertEqual(two[1], samespot.CHOICE)
        line = next(x for x in two if x.startswith("all games: "))
        self.assertTrue(line.startswith(f"all games: gap {gap:+.2f}, range by lobby ") and line.endswith(f"games A {a} / B {b}"), line)
        self.assertEqual((res["rule"], res["step"], res["who"]), (n, 2, "checker"))
        self.assertEqual((res["result"]["gap"], res["result"]["A"], res["result"]["B"]), (gap, a, b))
        self.assertEqual(sorted(res["used"]), sorted(self.count), "the games that count, and no other")
        self.assertEqual(res["games"], sorted(g["id"] for g in self.new))
        early = ["earlier health"] * (n != 1)
        self.assertEqual(list(res["checks"]), ["same boards, " + k for k in (("two_stars", "gold") if n == 1 else ("two_stars",))] + early)
        self.assertTrue(next(x for x in two if x.startswith("beside it, not part of the verdict")).split("gap ")[1].startswith("+1.00"))
        self.assertEqual({c["gap"] for c in res["checks"].values()}, {0})
        self.assertEqual(set(res["passed"].values()), {True})

        opened = [o for o in lock.openings(self.d) if o.get("locked", True)]
        self.assertEqual([(o["why"], o["who"], o["games"]) for o in opened], [(f"rule {n}, step 2", "checker", len(self.new))])
        with self.assertRaisesRegex(lock.Locked, "already"):
            self.command(*run, "2", *last)
        self.assertEqual(self.opened(), 1, "one try, one opening")
        return res

    def test_a_planted_gap(self):
        for n in samespot.RULES:
            with self.subTest(rule=n):
                self.setUp()
                self.fill(n, -1)
                res = self.through(n, -1, "confirmed (A finished better)")
                self.assertLess(max(res["result"][u][1] for u in ("lobby", "player")), 0)

    def test_the_other_way_round(self):
        for n in samespot.RULES:
            with self.subTest(rule=n):
                self.setUp()
                self.fill(n, 1)
                self.through(n, 1, "rejected (B finished better)")

    def test_no_gap(self):
        for n in samespot.RULES:
            with self.subTest(rule=n):
                self.setUp()
                self.fill(n, 0)
                self.through(n, 0, f"can't say yet ({ZERO}; {LATE})")

    def test_the_last_count(self):
        """72 a side is too few before 5 January. Then the rule opens, and only the games of the last list count."""
        for n in samespot.RULES:
            none = ZERO if n == 2 else f"{ZERO}; {LATE}"     # worked out by hand: rule 2's later half is at -0.047, the others above 0
            for gap, verdict in ((-1, "confirmed (A finished better)"), (0, f"can't say yet ({none})")):
                with self.subTest(rule=n, gap=gap):
                    self.setUp()
                    self.fill(n, gap, blocks=(3, 1))
                    self.refreshed(*self.known(self.new))
                    late = [dict(g, id="late" + g["id"], place=8.0) for g in self.new if self.count.get(g["id"]) == "A"][:9]
                    self.new += late                         # clean games that came after the list was fixed
                    fights.write(self.d, "challengers", [*fights.read_all(self.d, "challengers"), *late])
                    self.shown(n, 72 + 9, 72)
                    res = self.through(n, gap, verdict, last=["--last"])
                    self.assertEqual((res["recordings"]["listed"], res["recordings"]["missing"]), (len(self.new) - 9, []))


if __name__ == "__main__":
    unittest.main()
