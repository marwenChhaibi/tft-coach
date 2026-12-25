"""Stage 1 on made-up games: a known truth must be found, and nothing where there is nothing."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tftlab import costs, patches, stage1

COST = {f"u{i}": 1 + i % 5 for i in range(30)}
START = patches.cut(*patches.TABLE[-1][2:5]) + 5 * 86400


def made(games=240, truth=1.0, noise=0.0, seed=1, hints=True, kept=False):
    """Units have a hidden strength that their cost does not show. The place follows the hidden strength of all boards of the
    game. `kept`: the player keeps one board all game, so a single board says much about the place."""
    rng = np.random.default_rng(seed)
    power = {u: rng.normal() * truth for u in COST}
    out = []
    for g in range(games):
        hp, rounds, total = 100, [], 0.0
        skill = rng.normal()
        own = [[u, 2, []] for u in rng.choice(list(COST), 5, replace=False)]
        for k in range(16):
            me, op = ([[u, 2, []] for u in rng.choice(list(COST), 5, replace=False)] for _ in range(2))
            me = own if kept else me
            d = sum(power[u[0]] for u in me) - sum(power[u[0]] for u in op)
            p = 1 / (1 + np.exp(-d))
            won = int(rng.random() < p)
            total += sum(power[u[0]] for u in me) * (.25 if kept else 1)   # the same spread of places either way
            rounds.append({"r": f"{2 + k // 4}-{1 + k % 4}", "kind": "PVP", "won": won, "hp0": hp, "lvl": 5 + k // 4,
                           "gold": int(rng.integers(0, 50)), "me": me, "op": op, "tr": {}, "op_tr": {}, "mt": float(p) if hints else None})
            hp = max(1, hp - (0 if won else 6))
        place = 4.5 - 0.35 * total * truth + rng.normal(0, 1) + skill * noise
        t = START + g * 7200
        out.append({"id": f"g{g:04}", "store": "mine", "player": f"p{g % 40}", "place": int(np.clip(round(place), 1, 8)), "ended": t,
                    "set": 19, "stamp": patches.stamp(19, t), "rounds": rounds})
    return out


class Models(unittest.TestCase):
    def setUp(self):
        self.keep = stage1.SHUFFLES, stage1.DRAWS
        stage1.SHUFFLES, stage1.DRAWS = 4, 200

    def tearDown(self):
        stage1.SHUFFLES, stage1.DRAWS = self.keep

    def test_a_real_strength_is_found(self):
        said = []
        out, models = stage1.run(made(400), COST, said.append)
        for name in ("results", "taught"):
            self.assertGreater(out["fights"][name]["gain"], 0.2)
            self.assertTrue(out["fights"][name]["marks"]["beats board cost"])
            curve = [a for _, a in out["fights"][name]["curve"]]
            self.assertGreater(curve[-1], curve[0])
        self.assertTrue(any("Learning curve" in x for x in said))
        a, b = (models[k] for k in ("results", "taught"))
        self.assertGreater(max(abs(a.w[a.index[k]] - b.w[b.index[k]]) for k in a.index if k in b.index), 0.01)
        self.assertNotEqual(out["fights"]["results"]["shuffled"], out["fights"]["taught"]["shuffled"])
        with tempfile.TemporaryDirectory() as d:
            stage1.begin(d, [])
            stage1.save(d, out, models)
            folder = Path(d) / "lab" / "stage1"
            self.assertEqual(len((folder / "runs.jsonl").read_text().splitlines()), 2)
            self.assertIn("board cost", (folder / "learning.svg").read_text())

    def test_a_board_that_says_the_place_is_found(self):
        older, later = stage1.split(made(400, kept=True))
        got = stage1.places(older, later, COST, {"results": stage1.learn(stage1.fights(older), COST, False)}, False)
        self.assertEqual(got["state"], "ok")
        self.assertGreater(got["gain"], 0.2)

    def test_nothing_is_found_where_there_is_nothing(self):
        out, _ = stage1.run(made(truth=0.0), COST, lambda _: None)
        for name in ("results", "taught"):
            self.assertEqual((out["fights"][name]["state"], out["place"][name]["state"]), ("off", "off"))
            self.assertAlmostEqual(out["fights"][name]["shuffled"]["mean"], 0.5, delta=0.04)

    def test_the_round_alone_is_no_advantage(self):
        """Health means something else each round, and gold and boards grow with it. They must not win by telling the round."""
        for seed in (1, 2, 3):
            rng, games = np.random.default_rng(seed), made(300, truth=0.0, seed=seed)
            for g in games:
                skill, hp = rng.normal(), 100.0
                for k, r in enumerate(g["rounds"]):
                    r.update(hp0=int(max(1, hp)), gold=int(8 * (k % 4) + rng.integers(0, 15)), lvl=5 + k // 4)
                    hp -= max(0, 6 - 2 * skill + rng.normal(0, 1.5))
                g["place"] = int(np.clip(round(4.5 - 1.9 * skill + rng.normal(0, .9)), 1, 8))
            older, later = stage1.split(games)
            model = stage1.learn(stage1.fights(older), COST, False)
            got = stage1.places(older, later, COST, {"results": model}, False)
            self.assertLess(got["gain"], 0.05)

    def test_models_never_see_what_they_are_judged_on(self):
        games = made(60)
        for g in games:                                            # every board carries its game's name
            for r in g["rounds"]:
                r["me"] = r["me"] + [[g["id"], 1, []]]
        twin = json.loads(json.dumps(games[10]))                   # the same lobby, seen by its neighbour
        twin.update(id="twin", player="p99", ended=twin["ended"] + 30)
        for r in twin["rounds"]:
            r.update(me=r["op"], op=r["me"], won=1 - r["won"], mt=1 - r["mt"])
        games.append(twin)
        cost = {**COST, **{g["id"]: 1 for g in games}}
        fits, real = [], stage1.learn

        def spy(rows, *a):
            model = real(rows, *a)
            fits.append(model)
            model.saw = {u[0] for r in rows for side in (1, 3) for u in r["f"][side]} - set(COST)
            return model

        with mock.patch.object(stage1, "learn", spy):
            older, later = stage1.split(games)
            stage1.explainer(older, later, cost)
            new = {g["id"] for g in later}
            self.assertFalse([m for m in fits if m.saw & new])
            fits.clear()
            seen_by = {}
            with mock.patch.object(stage1.Strength, "scores", lambda self, b: seen_by.setdefault("saw", self.saw) and [0] * len(b)):
                score = stage1.blind(older, cost, False)
                for g in older:
                    seen_by.clear()
                    score(g, [None])
                    self.assertNotIn("g0010" if g["id"] == "twin" else g["id"], seen_by["saw"])
                    self.assertGreater(len(seen_by["saw"]), 20)

    def test_the_place_model_is_judged_on_later_games_with_weights(self):
        rng = np.random.default_rng(5)
        games = [g for g in made(300) if g["place"] <= 3 or rng.random() < .4]
        older, later = stage1.split(games)
        got = stage1.places(older, later, COST, {"results": stage1.learn(stage1.fights(older), COST, False)}, False)
        self.assertEqual((got["older"], got["later"]), (15 * len(older), 15 * len(later)))
        self.assertGreater(abs(got["gain"] - got["unweighted_gain"]), 0.01)

    def test_a_trace_is_left_before_the_run(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(stage1, "load", lambda _: made(3)), \
                mock.patch.object(stage1, "run", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                stage1.main(d)
            line = json.loads((Path(d) / "lab" / "stage1" / "runs.jsonl").read_text())
        self.assertEqual((line["started"], line["games"], len(line["ids"])), (True, 3, 64))


class Marks(unittest.TestCase):
    GOOD = {"gain": .05, "gain_games": [.001, .1], "gain_players": [.001, .1], "said_70": {"n": 200, "held": .7}, "shuffled": {"mean": .5}}

    def passed(self, **kw):
        return [k for k, v in stage1.marks({**self.GOOD, **kw}).items() if not v]

    def test_each_mark_at_its_limit(self):
        self.assertEqual(self.passed(), [])
        for kw in ({"gain": .0499}, {"gain_games": [0, .1]}, {"gain_players": [-.01, .1]}):
            self.assertEqual(self.passed(**kw), ["beats board cost"])
        for n, held in ((199, .7), (0, None), (200, .649), (200, .751)):
            self.assertEqual(self.passed(said_70={"n": n, "held": held}), ["a stated 70% holds"])
        for held in (.65, .75):
            self.assertEqual(self.passed(said_70={"n": 200, "held": held}), [])
        for mean in (.479, .521):
            self.assertEqual(self.passed(shuffled={"mean": mean}), ["shuffled knows nothing"])

    def test_the_range_has_the_right_width(self):
        x = np.random.default_rng(1).normal(size=400)
        low, high = stage1.spread(np.arange(400), lambda w: (w * x).sum() / w.sum())
        self.assertAlmostEqual(high - low, 2 * 1.96 * x.std() / 20, delta=.03)

    def test_few_players_widen_the_range_over_players(self):
        rng = np.random.default_rng(2)
        player = np.arange(600) % 6
        y = rng.integers(0, 2, 600)
        p = np.where(player < 3, .5 + .3 * (y - .5), rng.random(600))      # it knows only three of the six players
        r = stage1.judge_fights(p, rng.random(600), y, np.arange(600), player)
        width = lambda k: r[k][1] - r[k][0]
        self.assertGreater(width("gain_players"), 1.5 * width("gain_games"))


class Parts(unittest.TestCase):
    def test_no_lobby_on_both_sides_of_the_split(self):
        games = made(40)
        games[29]["ended"] = games[30]["ended"] - 60                       # the lobby of the first later game, seen by another
        older, later = stage1.split(games[::-1])
        self.assertEqual((len(older), len(later)), (29, 10))
        self.assertLess(max(g["ended"] for g in older) + stage1.GAP, min(g["ended"] for g in later))

    def test_a_fight_in_two_recordings_counts_once(self):
        a, b = made(2)
        b.update(ended=a["ended"] + 30, rounds=[dict(r, me=r["op"], op=r["me"], won=1 - r["won"]) for r in a["rounds"]])
        self.assertEqual(len(stage1.fights([a, b])), 16)
        b["ended"] = a["ended"] + 2 * stage1.GAP
        self.assertEqual(len(stage1.fights([a, b])), 32)

    def test_unknown_traits_go_on_both_sides(self):
        g = made(1)[0]
        g["rounds"][0].update(mt=None, tr={"x": 2}, op_tr={})
        g["rounds"][1].update(tr={"x": 2})
        first, second = (r["f"] for r in stage1.fights([g])[:2])
        self.assertEqual((first[2], first[4], second[2]), ({}, {}, {"x": 2}))

    def test_an_older_patch_teaches_no_unit_by_name(self):
        rows = stage1.fights(made(40))
        self.assertTrue(all(r["named"] for r in rows))
        old = stage1.learn([dict(r, named=False) for r in rows], COST, False)
        self.assertFalse([k for k in old.index if k[0] == "units"])
        self.assertTrue([k for k in old.index if k[0] == "stars"])
        self.assertTrue([k for k in stage1.learn(rows, COST, False).index if k[0] == "units"])
        g = made(1)[0]
        g["stamp"] = dict(g["stamp"], uncertain=True)
        self.assertFalse(stage1.fights([g])[0]["named"])

    def test_auc(self):
        rng = np.random.default_rng(3)
        p, y = rng.integers(0, 5, 60) / 5, rng.integers(0, 2, 60)
        w = rng.integers(0, 3, 60).astype(float)
        pairs = [(w[i] * w[j], 1 if p[i] > p[j] else .5 if p[i] == p[j] else 0) for i in range(60) for j in range(60) if y[i] and not y[j]]
        self.assertAlmostEqual(stage1.auc(p, y, w), sum(a * b for a, b in pairs) / sum(a for a, _ in pairs))

    def test_the_favourite_is_judged_from_its_own_side(self):
        said, held = stage1.favourite(np.array([.7, .3]), np.array([1, 0]))
        self.assertEqual((said.tolist(), held.tolist()), ([.7, .7], [1, 1]))

    def test_shuffled_results_mean_nothing_but_keep_the_boards(self):
        rows = stage1.fights(made(40))
        got = stage1.shuffled(rows, np.random.default_rng(1))
        self.assertTrue(all({str(a["f"][1]), str(a["f"][3])} == {str(b["f"][1]), str(b["f"][3])} for a, b in zip(rows, got)))
        same = np.mean([a["f"][5] == (b["f"][5] if a["f"][1] == b["f"][1] else 1 - b["f"][5]) for a, b in zip(rows, got)])
        self.assertAlmostEqual(same, .5, delta=.08)
        self.assertGreater(np.mean([abs(a["hint"] - b["hint"]) > .01 for a, b in zip(rows, got)]), .9)
        self.assertGreater(np.corrcoef([b["f"][5] for b in got], [b["hint"] for b in got])[0, 1], .3)   # still a pair

    def test_the_side_that_recorded_teaches_nothing_when_shuffled(self):
        rows = [dict(r, f=(*r["f"][:5], 1)) for r in stage1.fights(made(40))]      # the recording player won every fight
        got = stage1.shuffled(rows, np.random.default_rng(1))
        self.assertAlmostEqual(np.mean([r["f"][5] for r in got]), .5, delta=.08)

    def test_each_round_has_its_own_curve(self):
        rng, rows = np.random.default_rng(1), []
        for i in range(4000):
            k, skill = i % 4, rng.normal()
            rows.append({"round": f"4-{k + 1}", "n": 28 + k, "lvl": 7, "place": 4.5 - skill,
                         "hp": (50 + 10 * skill) if k % 2 else (50 - 10 * skill)})   # more health is good, then bad, by round
        model = stage1.Place(stage1.BASE).fit(rows, np.ones(len(rows)))
        self.assertLess(np.abs(model.place(rows) - [r["place"] for r in rows]).mean(), .1)

    def test_a_unit_without_a_price_stops_the_run(self):
        games = made(2)
        self.assertEqual(stage1.priced(games, COST)["u3"], COST["u3"])
        with self.assertRaisesRegex(ValueError, "no price for 1 units: u3"):
            stage1.priced(games, {k: v for k, v in COST.items() if k != "u3"})
        full = costs.prices({"DA_Sona19": 5})
        self.assertEqual((full["DA_Sona19_KDA"], full["DA_TrainingDummy"]), (5, 0))
        self.assertNotIn("DA_SeraphineIndie19", full)

    def test_a_game_with_units_of_another_set_is_known(self):
        for name, other in (("DA_18_Ahri", True), ("DA_Taric18", True), ("DA_Nidalee18_AP", True), ("DA_19_Ahri", False),
                            ("DA_AkaliKDA19", False), ("DA_3StarPyke_InfernalIdol", False)):
            self.assertEqual(stage1.mixed({"rounds": [{"me": [[name, 1, []]], "op": []}]}), other, name)

    def test_gold_is_the_gold_known_before_the_fight(self):
        g = made(1)[0]
        for r, gold in zip(g["rounds"], (10, 20, None, 40, 50)):
            r["gold"] = gold
        g["rounds"][3]["kind"] = "PVE"                              # not a fight to judge, but its gold is known
        got = [(r["round"], r["gold"]) for r in stage1.spots([g], lambda g, b: [0] * len(b))]
        self.assertEqual(got[:3], [("2-2", 10), ("2-3", 20), ("3-1", 40)])

    def test_every_place_counts_alike(self):
        games = [{"store": "x", "place": p} for p in [1] * 6 + [8] * 2]
        w = stage1.rarity(games)["x"]
        self.assertAlmostEqual(6 * w[1], 2 * w[8])

    def test_the_streak_is_the_one_before_the_fight(self):
        g = made(1)[0]
        for r, won in zip(g["rounds"], (1, 1, 0, 0, 1)):
            r["won"] = won
        rows = stage1.spots([g], lambda g, b: [0] * len(b))
        self.assertEqual([r["streak"] for r in rows[:5]], [1, 2, -1, -2, 1])         # the first round has no gold before it

    def test_no_place_or_locked_game_reaches_the_model_input(self):
        self.assertNotIn("place", stage1.SPOT)
        self.assertNotIn("read_all", Path(stage1.__file__).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
