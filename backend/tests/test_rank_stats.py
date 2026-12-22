"""/api/global/ranks: units, items and traits at each rank, from the collector's database."""
import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from app import rank_stats as rs
from app import state
from app.main import create_app
from tftcoach import collect

from . import fixtures_api as fx


def row(kind, key, rank, n, avg, boards=10000, top4=0.5, win=0.1, set_n=19):
    return {"kind": kind, "key": key, "rank": rank, "n": n, "avg": avg, "top4": top4, "win": win, "boards": boards,
            "days": 3.0, "set_number": set_n, "patch": "19.2b", "fetched_at": 1e6}


ROWS = [row("unit", "DA_A19", "IRON", 1000, 4.0, 2000), row("unit", "DA_A19", "BRONZE", 3000, 5.0, 8000),
        row("unit", "DA_A19", "GOLD", 900, 2.0), row("unit", "DA_A19", "ALL", 9000, 4.5, 50000),
        row("unit", "DA_B19", "ALL", 20000, 4.4, 50000),
        row("item", "DA_Blade", "GOLD", 4000, 4.1), row("item", "DA_Component_Sword", "GOLD", 4000, 4.1),
        row("item", "TFT_Emblem_CHANGEME", "GOLD", 4000, 4.1), row("item", "DA_A19_UniqueItem", "GOLD", 4000, 4.1),
        row("trait", "DA_T19_1", "GOLD", 4000, 4.6), row("trait", "DA_T19_2", "GOLD", 2000, 3.5),
        row("trait", "DA_S19_1", "GOLD", 4000, 4.6), row("trait", "DA_S19_2", "GOLD", 2000, 3.5),
        row("trait", "DA_A19_UniqueTrait_1", "GOLD", 2000, 3.5)]


def see(rows=ROWS, tier=None, bp=None):
    return rs.view(rows, lambda kind, i: {"id": i, "name": i}, tier, bp)


class View(unittest.TestCase):
    def test_ranks_together_weighted_by_boards(self):
        v = see()
        a = next(u for u in v["units"] if u["id"] == "DA_A19")
        self.assertEqual(a["at"]["BRONZE"], {"games": 4000, "per_board": 0.4, "avg": 4.75, "top4": 0.5, "win": 0.1})
        self.assertEqual(a["at"]["all"]["per_board"], 0.18)
        self.assertNotIn("SILVER", a["at"])
        self.assertEqual([(r["id"], r["boards"]) for r in v["ranks"]], [
            ("BRONZE", {"units": 10000, "items": 0, "traits": 0}), ("GOLD", {"units": 10000, "items": 10000, "traits": 10000})])
        self.assertEqual((v["boards"]["units"], [u["id"] for u in v["units"]]), (50000, ["DA_B19", "DA_A19"]))

    def test_too_few_boards_have_no_results(self):
        gold = next(u for u in see()["units"] if u["id"] == "DA_A19")["at"]["GOLD"]
        self.assertEqual(gold, {"games": 900, "per_board": 0.09, "avg": None, "top4": None, "win": None})

    def test_leftovers_are_hidden(self):
        v = see()
        self.assertEqual([i["id"] for i in v["items"]], ["DA_Blade"])
        self.assertEqual({t["id"] for t in v["traits"]}, {"DA_T19", "DA_S19"})

    def test_trait_units_only_when_the_steps_match(self):
        v = see(bp={"DA_T19": [(2, 1), (4, 3)], "DA_S19": [(2, 1), (4, 2), (6, 3)]})
        got = {t["key"]: (t["step"], t["steps"], t["units"], t["style"]) for t in v["traits"]}
        self.assertEqual(got["DA_T19_2"], (2, 2, 4, 3))
        self.assertEqual(got["DA_S19_2"], (2, 2, None, None))

    def test_your_rank(self):
        self.assertEqual([see(tier=t)["your_rank"] for t in ("GOLD", "IRON", "SILVER", None)],
                         ["GOLD", "BRONZE", None, None])

    def test_item_groups(self):
        self.assertEqual([rs.item_group(i) for i in ("DA_T19_Emblem", "DA_Item_Artifact_Fishbones", "DA_ZZRotPortal",
                                                     "DA_BladeRadiant", "DA_TacticiansCrown", "DA_Blade")],
                         ["emblem", "artifact", "artifact", "radiant", "tactician", "normal"])


class Api(unittest.TestCase):
    def test_empty_filled_changed_and_locked(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = fx.data_dir(tmp, fx.games())
            h = state.Holder(state.Paths(None, None, str(d)), interval=0)
            h.state = state.build(h.paths, fx.games())
            p = rs.path(d)

            def save(rows, at):
                con = collect.connect(p)
                for r in rows:
                    con.execute("INSERT INTO snapshots(source, dataset, rank, days, set_number, patch, boards, fetched_at,"
                                " checked_at) VALUES('metatft', ?, ?, 3, ?, ?, ?, ?, ?)",
                                (r["kind"] + r["key"], r["rank"], r["set_number"], r["patch"], r["boards"], at, at))
                    con.execute("INSERT INTO facts VALUES(last_insert_rowid(), ?, ?, '', ?, ?, ?, ?, NULL, ?)",
                                (r["kind"], r["key"], r["n"], r["avg"], r["top4"], r["win"], r["rank"]))
                con.commit()
                con.close()
                os.utime(p, (at, at))

            with TestClient(create_app(h, watch=False)) as c:
                get = lambda: c.get("/api/global/ranks").json()  # noqa: E731
                self.assertEqual((get()["set"], get()["units"]), (None, []))
                save([row("unit", "DA_Old18", "GOLD", 5000, 4.0, set_n=18), *ROWS], 1e6)
                got = get()
                self.assertEqual((got["set"], len(got["units"]), len(got["traits"])), (19, 2, 4))
                self.assertTrue(got["fetched_at"].startswith("1970-01-12"))
                self.assertIn("cost", got["units"][0])
                save([row("unit", "DA_C19", "GOLD", 5000, 4.0)], 2e6)
                self.assertEqual(len(get()["units"]), 3)
                os.utime(p, (3e6, 3e6))
                with mock.patch.object(rs, "read", side_effect=sqlite3.OperationalError("database is locked")):
                    self.assertEqual(len(get()["units"]), 3)        # the last answer stays
                before = p.read_bytes()
                get()
                self.assertEqual(p.read_bytes(), before)
                json.dumps(got)


if __name__ == "__main__":
    unittest.main()
