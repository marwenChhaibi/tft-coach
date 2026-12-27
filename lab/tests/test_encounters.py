"""The encounter marks, on made-up recordings."""
import gzip, json, tempfile, unittest
from pathlib import Path
from unittest import mock
from tftlab import encounters as en, fights


def rec(label, name="Someone", xp=6, bench=(), items=None):
    """One made-up round. items: how many of the eight hold which loose item."""
    who = [{"summoner": f"P{n}#x", "bench_items": [{"name": i, "count": 1} for i, k in (items or {}).items() if n < k]} for n in range(8)]
    return {"match_info": {"round_type": {"stage": label, "name": name}}, "me": {"xp": json.dumps({"xp": 0, "xp_max": xp})},
            "bench": {"bench_pieces": {str(n): {"name": u} for n, u in enumerate(bench)}}, "item_bench": json.dumps(who)}


def game(*rounds):
    return {"stage_data": json.dumps(list(rounds))}


class Marks(unittest.TestCase):
    def test_plain_game_is_not_known(self):
        self.assertEqual(en.which(game(rec("1-2"), rec("2-5", xp=10), rec("3-3", xp=20))), en.NOT_KNOWN)

    def test_each_mark(self):
        for want, g in {
            "Scuttle Party": game(rec("1-2", name="Scuttle Crabs")),
            "Cheaper Levels": game(rec("1-2"), rec("2-3", xp="8")),
            "Completed Item Anvil": game(rec("1-3", bench=["DA_AnvilCompletedItems"])),
            "Component Anvils": game(rec("1-2", bench=["DA_AnvilComponent"])),
            "Emblem Ensemble": game(rec("1-2", items={"DA_A_Emblem": 5})),
            "Gwen's Gifts": game(rec("2-5", items={"DA_ScissorSalvager": 6})),
            "Item Forge": game(rec("3-2", items={"DA_Reforger": 2}), rec("3-3", items={"DA_Reforger": 7})),
        }.items():
            self.assertEqual(en.which(g), want)
        self.assertEqual(len(en.KNOWN), 7)

    def test_the_edges(self):
        for g in (game(rec("1-2", items={"DA_A_Emblem": 4})), game(rec("1-3", items={"DA_A_Emblem": 8})),
                  game(rec("2-5", items={"DA_ScissorSalvager": 4})), game(rec("2-1", bench=["DA_AnvilComponent"])),
                  game(rec("3-2", items={"DA_Reforger": 3}), rec("3-3", items={"DA_Reforger": 8})),
                  game(rec("3-2"), rec("3-3", items={"DA_Reforger": 4}))):
            self.assertEqual(en.which(g), en.NOT_KNOWN)

    def test_one_player_twice_is_one_player(self):
        r = rec("1-2", items={"DA_A_Emblem": 3})
        r["item_bench"] = json.dumps(json.loads(r["item_bench"]) * 2)
        self.assertEqual(en.holders(r, "_Emblem"), 3)

    def test_two_marks_are_never_one_answer(self):
        self.assertEqual(en.which(game(rec("1-2", name="Scuttle Crabs", xp=4))), en.TWO)

    def test_holes_in_the_recording(self):
        self.assertEqual(en.which({"stage_data": None}), en.NOT_KNOWN)
        self.assertEqual(en.which(game({"match_info": None}, {"match_info": {"round_type": None}, "me": None, "bench": None, "item_bench": None})), en.NOT_KNOWN)

    def test_missing_file_is_said_and_only_the_open_list_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = fights.raw_path(d, "a"); p.parent.mkdir(parents=True)
            with gzip.open(p, "wt", encoding="utf-8") as f:
                json.dump(game(rec("1-2", name="Scuttle Crabs")), f)
            with mock.patch.object(en.choice, "games", return_value=[{"id": "a"}, {"id": "b"}]) as m:
                self.assertEqual(en.table(d), {"a": "Scuttle Party", "b": en.NO_FILE})
                en.main(["table", "--data", d, "--out", str(Path(d) / "x" / "t.json")])
            m.assert_called_with(d)


if __name__ == "__main__":
    unittest.main()
