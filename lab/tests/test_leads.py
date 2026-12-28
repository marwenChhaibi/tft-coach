"""The fixed list of comps and its one try, on made-up games."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_comp import MIXED, games
from tftlab import comp, leads


class Holding(unittest.TestCase):
    def test_a_star_takes_any_form_and_a_plain_name_only_itself(self):
        self.assertTrue(leads.has({"jax": 1, "seraphineindie": 2}, ("jax", "seraphine*")))
        self.assertFalse(leads.has({"seraphineindie": 2}, ("jax", "seraphine*")))
        self.assertFalse(leads.has({"viktor": 1}, ("vi",)))


class Many(unittest.TestCase):
    def test_holm_by_hand(self):
        self.assertEqual(leads.holm([.04, .001, .06, None], .1), [False, True, False, False])
        self.assertEqual(leads.holm([.03, .001, .05, .9], .1), [True, True, True, False])
        self.assertEqual(leads.holm([.5, .2]), [False, False])

    def test_chance_follows_the_written_way(self):
        self.assertAlmostEqual(leads.chance(-1.96, 1, "better"), .025, 3)
        self.assertAlmostEqual(leads.chance(-1.96, 1, "worse"), .975, 3)

    def test_a_list_without_any_effect_rarely_holds(self):
        wrong = 0
        for seed in range(60):
            made = leads.measure(games(300, {}, seed=seed), [("3-2", (u,), "better") for u in ("ua", "ub", "uc", "ud")])
            wrong += any(o["holds"] for o in made)
        self.assertLessEqual(wrong, 10)             # 10% of 60 is 6


class Measuring(unittest.TestCase):
    def test_a_true_lead_holds_and_a_turned_one_does_not(self):
        good, turned, rare = leads.measure(games(900, {"ua": -1.5}), [
            ("3-2", ("ua",), "better"), ("3-2", ("ua",), "worse"), ("3-2", ("nobody",), "better")])
        self.assertTrue(good["holds"])
        self.assertLess(good["gap"], -.5)                # a third of the holders have one copy, which does nothing here
        self.assertFalse(turned["holds"] or rare["holds"])
        self.assertIn("can't say", leads.say(rare))
        self.assertIn("HOLDS", leads.say(good))

    def test_board_strength_can_explain_a_gap(self):
        """The model here gives a point for two copies, which is exactly what makes the unit good: nothing is left."""
        made = games(900, {"ua": -1.5})
        for g in made:
            for r in g["rounds"]:
                r["tr"] = {}
        model = mock.Mock(scores=lambda asked: [float(sum(comp.short(u[0]) == "ua" for u in me) > 1) for _, me, _ in asked])
        one = leads.measure(made, [("3-2", ("ua",), "better")], model=model)[0]
        self.assertLess(one["gap"], -.5)
        self.assertLess(abs(one["same_board"][0]), .35)

    def test_a_lobby_recorded_several_times_counts_once(self):
        # every game stored under four players: the by-player error does not see that these are one lobby
        made = [dict(g, id=f"{g['id']} {k}", player=f"{g['player']} {k}") for g in games(300, {"ua": -1.5}) for k in range(4)]
        lead = [("3-2", ("ua",), "better")]
        apart, alone, joined = (leads.measure(made, lead, lobby=how)[0] for how in (
            None, {g["id"]: g["id"] for g in made}, {g["id"]: g["id"].split()[0] for g in made}))
        self.assertEqual(alone["gap"], apart["gap"])
        self.assertAlmostEqual(alone["error"] / apart["error"], 1, 2)       # no lobby shared: as before
        self.assertEqual(joined["gap"], apart["gap"])
        self.assertGreater(joined["error"], 1.5 * apart["error"])
        self.assertGreater(joined["chance"], apart["chance"])

    def test_scan_finds_the_best_unit_and_checks_it_on_other_players(self):
        found, (before, after) = leads.scan(games(900, MIXED), "3-2", splits=4)
        self.assertEqual(len(found), 16)
        self.assertIn(min(found, key=lambda c: found[c][0]), {("ua",), ("ul",), ("uc",)})
        self.assertLess(before, after)
        self.assertLess(after, -.2)


class OneTry(unittest.TestCase):
    def test_when_it_may_open(self):
        self.assertIn("too early", leads.may_open(leads.ENOUGH - 1, leads.UNTIL - 1, False))
        self.assertIsNone(leads.may_open(leads.ENOUGH, leads.UNTIL - 1, False))
        self.assertIsNone(leads.may_open(3, leads.UNTIL, False))
        self.assertIn("used", leads.may_open(9999, leads.UNTIL, True))

    def test_only_unseen_games_of_the_patch_count(self):
        def row(i, t, period="19.2b", unsure=False):
            return i, t, {"stamp": {"period": period, "uncertain": unsure}}
        rows = [row("old", leads.FROM - 1), row("in", leads.FROM), row("late", leads.UNTIL), row("none", None),
                row("patch", leads.FROM, "19.3"), row("unsure", leads.FROM, unsure=True)]
        with mock.patch.object(leads.lock, "_rows", return_value=rows):
            self.assertEqual(leads.fresh("x"), ["in"])

    def test_it_opens_once_and_a_crash_uses_the_try(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lab").mkdir()
            with mock.patch.object(leads, "fresh", return_value=["a"]), \
                    mock.patch.object(leads.lock, "opened", side_effect=RuntimeError) as opened:
                with self.assertRaises(SystemExit):
                    leads.judge(d, now=lambda: leads.FROM)
                opened.assert_not_called()
                with self.assertRaises(RuntimeError):
                    leads.judge(d, now=lambda: leads.UNTIL)
                self.assertEqual(json.loads(leads.judged(d).read_text())["ids"], ["a"])
                with self.assertRaises(SystemExit):
                    leads.judge(d, now=lambda: leads.UNTIL)
                self.assertEqual(opened.call_count, 1)

    def test_the_one_try_reads_names_after_the_opening_and_counts_lobbies(self):
        order, made = [], games(4, {})
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lab").mkdir()
            with mock.patch.object(leads, "fresh", return_value=["a"]), \
                    mock.patch.object(leads.lock, "opened", side_effect=lambda *a: order.append("opened") or made), \
                    mock.patch.object(leads.lobbies, "names", side_effect=lambda *a: order.append("names") or {}), \
                    mock.patch.object(leads.lobbies, "same", return_value={g["id"]: "one" for g in made}), \
                    mock.patch.object(leads, "measure", return_value=[]) as measure, contextlib.redirect_stdout(io.StringIO()):
                leads.judge(d, now=lambda: leads.UNTIL)
        self.assertEqual(order, ["opened", "names"])
        self.assertEqual(set(measure.call_args.kwargs["lobby"].values()), {"one"})

    def test_the_list_is_the_one_written_on_25_december(self):
        self.assertEqual(len(leads.LEADS), 7)
        self.assertEqual({w for *_, w in leads.LEADS}, {"better", "worse"})


if __name__ == "__main__":
    unittest.main()
