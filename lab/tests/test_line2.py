"""The second line of a stored game: cells, shops, encounter. Made-up games only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tftcoach import metatft
from tftlab import costs, fights, line2, names
from tests.test_fights import recording

SCRIPTS = Path("/repo/scripts")


def shop(*units, bought=()):
    return {"shop_pieces": {f"slot_{i}": {"name": u, "traits": ["T"], **({"bought": True} if i in bought else {})}
                            for i, u in enumerate(units, 1)}}


def full(name="Some Player", id_="KR_1", at=1798000000.0, crab=True):
    """A recording with two units in cells, two shops a round and the crabs of one encounter."""
    g = recording(name)
    stages = json.loads(g["stage_data"])
    for s in stages:
        s["matchup_boards"]["player_board"] = [{"unit": "TFT19_A", "tier": 2, "items": [], "loc": "A4"}, "not a unit",
                                               {"unit": "TFT19_B", "tier": 1, "items": ["IE"], "loc": "D1"}]
        s["shops"] = [shop("TFT19_A", "TFT19_C", bought=(2,)), shop(None, "TFT19_B")]
    if crab:
        stages[0]["match_info"]["round_type"].update(type="PVE", name="Scuttle Crabs")
    return dict(g, match_id=id_, datetime=at * 1000, stage_data=stages)


class Line2(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d, self.log = Path(tmp.name), []
        self.who = names.Hasher(self.d)

    def stored(self, **raws):
        rows = []
        for i, raw in raws.items():
            fights._keep_raw(self.d, i, raw)
            rows.append(fights.compact(raw, "challengers", self.who, i))
        fights.write(self.d, "challengers", rows)
        return rows

    def add(self):
        return line2.add(self.d, "challengers", log=self.log.append)

    def lines(self, store="challengers"):
        return {g["id"]: g for g in fights.read_all(self.d, line2.store2(store))}

    def test_one_line_holds_all_three(self):
        row, = self.stored(a=full())
        self.assertEqual(self.add(), 1)
        got = self.lines()["a"]
        self.assertEqual((got["v"], got["player"], got["encounter"]), (2, row["player"], "Scuttle Party"))
        self.assertEqual([r["r"] for r in got["rounds"]], [r["r"] for r in row["rounds"]])
        self.assertEqual([u[0] for u in row["rounds"][3]["me"]], ["TFT19_A", "TFT19_B"])
        self.assertEqual(got["rounds"][3]["at"], ["A4", "D1"])
        self.assertEqual(got["rounds"][3]["shops"], [[["TFT19_A", False], ["TFT19_C", True]], [[None, False], ["TFT19_B", False]]])
        self.assertNotIn("Some Player", json.dumps(got))

    def test_the_old_file_is_not_touched_and_a_second_run_adds_nothing(self):
        self.stored(a=full(), b=full(crab=False))
        before = fights.path(self.d, "challengers").read_bytes()
        self.add()
        made = fights.path(self.d, "challengers-2").read_bytes()
        self.assertEqual(self.add(), 0)
        self.assertEqual((fights.path(self.d, "challengers").read_bytes(), fights.path(self.d, "challengers-2").read_bytes()), (before, made))
        self.assertEqual(self.lines()["b"]["encounter"], "not known")

    def test_what_is_missing_stays_missing(self):
        raw = full()
        raw["stage_data"][3]["matchup_boards"] = {}                 # `me` then comes from a list without cells
        del raw["stage_data"][4]["matchup_boards"]["player_board"][0]["loc"]
        del raw["stage_data"][5]["shops"]
        raw["stage_data"].append(raw["stage_data"][6])              # a round recorded twice
        self.stored(a=raw)
        self.add()
        r = self.lines()["a"]["rounds"]
        self.assertEqual((r[3]["at"], r[4]["at"], r[5]["shops"], r[6]["shops"]), (None, [None, "D1"], [], None))

    def test_no_recording_or_another_board_gives_no_line(self):
        rows = self.stored(a=full(), b=full(), c=full())
        fights.raw_path(self.d, "a").unlink()
        rows[1]["rounds"][2]["me"].pop()
        fights.write(self.d, "challengers", rows)
        self.assertEqual(self.add(), 1)
        self.assertEqual(set(self.lines()), {"c"})
        self.assertIn("1 of 3 games have it; 1 without a recording, 1 read differently", self.log[-1])

    def test_only_open_games_come_out(self):
        rows = self.stored(a=full(), b=full())
        self.add()
        with mock.patch.object(line2.lock, "games", lambda d, s: rows[:1]):
            self.assertEqual(set(line2.games(self.d, "challengers")), {"a"})

    def own(self, *raws):
        store = self.d / "store"
        store.mkdir(exist_ok=True)
        for i, raw in enumerate(raws):
            (store / str(i)).write_text(json.dumps(raw), encoding="utf-8")
        (store / "other").write_text("no game", encoding="utf-8")
        with mock.patch.object(metatft, "decode", lambda b: json.loads(b)):
            line2.run(self.d, store, self.log.append)

    def test_the_daily_step_adds_your_new_games_and_changes_no_old_one(self):
        old = fights.compact(full(), "mine", self.who)
        old["rounds"][0]["hp0"] = 1                                 # today's reader would write another number
        fights.write(self.d, "mine", [old])
        costs.path(self.d).write_text('{"TFT19_A": 1}', encoding="utf-8")
        new = full(id_="KR_2", at=1798009000.0)
        new["end_game"] = {"localPlayer": {"boardPieces": [{"championId": "TFT19_A", "price": 9}]}}
        self.own(full(), new)
        got = fights.read_all(self.d, "mine")
        self.assertEqual([g["id"] for g in got], ["KR_1", "KR_2"])
        self.assertEqual(got[0], old)
        self.assertEqual(costs.load(self.d), {"TFT19_A": 1})
        self.assertEqual(set(self.lines("mine")), {"KR_1", "KR_2"})

    def test_a_fuller_copy_of_your_game_replaces_the_short_one(self):
        short = full()
        short["stage_data"] = short["stage_data"][:10]
        self.own(short)
        self.assertEqual(len(self.lines("mine")["KR_1"]["rounds"]), 10)
        self.own(full())
        self.assertEqual(len(self.lines("mine")["KR_1"]["rounds"]), 11)
        self.assertEqual(len(fights.read_all(self.d, "mine")[0]["rounds"]), 11)


@unittest.skipUnless(SCRIPTS.exists(), "the repository is not mounted")
class Daily(unittest.TestCase):
    def test_the_refresh_runs_it_without_network(self):
        text = (SCRIPTS / "refresh.vbs").read_text()
        part = text[text.index("If LinesDue("):text.index("tftlab.line2 run")]
        for word in "--rm", "--network none", "--memory 2g", "--cpus 1", ":/metatft:ro":
            self.assertIn(word, part)
        self.assertLess(text.index("procs.Count > 0 Then WScript.Quit 0"), text.index("tftlab.line2 run"), "never in a game")


if __name__ == "__main__":
    unittest.main()
