import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tftcoach import collect, tactics
from tftcoach.db import DB
from tftcoach.riot import RiotClient

NOW = 1_800_000_000
QUIET = {"log": lambda m: None}


def stat_api(url, places=(10, 9, 8, 7, 6, 5, 4, 3)):
    """A tiny MetaTFT: 40 ids per file, each with the same places; one id of another set."""
    file = url.split("tft-stat-api/")[1].split("?")[0]
    key = collect.STAT_FILES[file]
    names = [f"DA_X{chr(65 + i // 26)}{chr(65 + i % 26)}19" for i in range(40)]
    rows = [{key: n, "places": list(places)} for n in [*names, "DA_18_Old"]]
    if file == "units_distribution":
        rows = [{**r, "numItems": str(k)} for r in rows for k in (0, 3)]
    a = {"results": rows, "games": [{"count": 500}], "updated": NOW * 1000,
         "resolved_patch": {"patch": "19.2", "b_patch_version": "b"}}
    return a if file == "units_distribution" else {**a, "tft_set": "TFTSet19"}


GUIDES = {"guides": [{"id": str(i), "compSlug": f"c{i}", "title": f"Comp {i}", "tier": "S", "style": "Fast 8",
                      "isPublic": True, "augments": [{"apiName": "DA_SecretAugment"}], "tips": [{"tip": "long text"}],
                      "finalComp": [{"apiName": "DA_XAA19", "stars": 2, "items": []}]} for i in range(6)]}


def fetch(url):
    return GUIDES if "tftacademy" in url else stat_api(url)


def tactics_file(d, rank, log=None, at=NOW):
    return {"source": "tactics.tools", "games": 900, "updated": NOW, "fetched_at": at,
            "units": {"DA_XaA19": {"count": 5000, "place": 4.0, "top4": 55.0, "win": 14.0}},
            "items": {"DA_Hat": {"count": 10, "place": 4.4, "top4": 50.0}},
            "traits": {"DA_Tr19__2": {"count": 10, "place": 4.4, "top4": 50.0, "win": 1.0}}}


def match(mid="EUW1_1", at=NOW, units=("DA_A19", "DA_B19", "DA_C19", "DA_D19")):
    return {"metadata": {"match_id": mid}, "info": {
        "game_version": "?", "tft_set_number": 19, "queue_id": 1100, "game_datetime": at * 1000,
        "participants": [{"puuid": f"p{i}", "placement": i, "level": 8, "riotIdGameName": "Somebody", "traits": [],
                          "units": [{"character_id": u, "tier": 2, "itemNames": ["DA_Hat"]} for u in units]}
                         for i in range(1, 9)]}}


class CollectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_all(self, now=NOW, fetch=fetch, get=tactics_file, **kw):
        lines = []
        ok = collect.run(self.dir, fetch=fetch, sleep=lambda s: None, now=now, log=lines.append,
                         get_tactics=lambda d, r, log: get(d, r, at=now), **kw)
        return ok, "\n".join(lines)

    def q(self, sql, *a):
        con = collect.connect(collect.path(self.dir))
        try:
            return [tuple(r) for r in con.execute(sql, a)]
        finally:
            con.close()

    def test_places_and_other_sets(self):
        self.assertEqual(collect.from_places([1, 0, 0, 0, 0, 0, 0, 1]), (2, 4.5, 0.5, 0.5))
        self.assertIsNone(collect.from_places([0] * 8))
        self.assertTrue(collect.of_set("DA_Akali_TrueDamage19_UniqueTrait_1", 19))
        self.assertTrue(collect.of_set("DA_Deathblade", 19))
        self.assertFalse(collect.of_set("DA_18_Ahri", 19))
        facts, s = collect.stat_facts("units_distribution", stat_api("tft-stat-api/units_distribution?"))
        self.assertEqual((s, len(facts)), (19, 120))        # 40 units, each also split in 2 item counts
        self.assertEqual(next(f[3] for f in facts if f[0] == "unit"), 104)

    def test_same_answer_is_stored_once_and_fresh_sources_are_not_asked(self):
        asked = []
        spy = lambda u: asked.append(u) or fetch(u)  # noqa: E731
        self.assertTrue(self.run_all(fetch=spy)[0])
        self.assertEqual(len(asked), 34)                    # 11 ranks x 3 files + the comp list
        self.assertEqual(len(set(asked)), 34)
        snaps = self.q("SELECT COUNT(*) FROM snapshots")
        self.run_all(now=NOW + 600, fetch=spy)
        self.assertEqual(len(asked), 34)
        self.run_all(now=NOW + 13 * 3600, fetch=spy)
        self.assertEqual(len(asked), 68)
        self.assertEqual(self.q("SELECT COUNT(*) FROM snapshots"), snaps)

    def test_sources_are_never_added_together(self):
        self.run_all()
        # one rank file has 104 boards with this unit; DIAMOND+ is its four single ranks and nothing else
        self.assertEqual(self.q("SELECT n FROM plus WHERE kind='unit' AND key='DA_XAA19' AND rank='DIAMOND+'"), [(416,)])
        got = self.q("SELECT source, n FROM best WHERE kind='unit' AND key='DA_XAA19' AND rank='DIAMOND+'")
        self.assertEqual(got, [("tactics.tools", 5000)])    # the larger sample, not 5416; ids match in any case
        self.assertEqual(self.q("SELECT key FROM latest WHERE source='tactics.tools' AND kind='trait' LIMIT 1"),
                         [("DA_Tr19_2",)])

    def test_newest_snapshot_replaces_the_old_one_in_the_views(self):
        self.run_all()
        self.run_all(now=NOW + 13 * 3600, fetch=lambda u: GUIDES if "academy" in u else stat_api(u, [1] * 8))
        self.assertEqual(self.q("SELECT n, avg FROM latest WHERE source='metatft' AND rank='GOLD' AND kind='unit' "
                                "AND key='DA_XAA19'"), [(16, 4.5)])

    def test_going_back_to_an_older_answer_is_the_newest_again(self):
        for i, p in enumerate(([2] * 8, [1] * 8, [2] * 8)):
            self.run_all(now=NOW + i * 13 * 3600, fetch=lambda u, p=p: GUIDES if "academy" in u else stat_api(u, p))
        self.assertEqual(self.q("SELECT n FROM latest WHERE source='metatft' AND rank='GOLD' AND kind='item' LIMIT 1"),
                         [(16,)])

    def test_a_failing_source_keeps_its_data_and_the_others_run(self):
        self.run_all()
        def broken(u):
            if "metatft" in u:
                raise collect.Stop("HTTP 429")
            return fetch(u)
        ok, log = self.run_all(now=NOW + 13 * 3600, fetch=broken)
        self.assertFalse(ok)
        self.assertIn("HTTP 429", log)
        self.assertEqual(self.q("SELECT COUNT(*) FROM latest_snapshots WHERE source='metatft'"), [(33,)])
        self.assertEqual(self.q("SELECT name FROM jobs WHERE error IS NOT NULL"), [("metatft",)])

    def test_an_empty_answer_is_refused(self):
        ok, _ = self.run_all(fetch=lambda u: {"results": []})
        self.assertFalse(ok)
        self.assertEqual(self.q("SELECT COUNT(*) FROM snapshots WHERE source='metatft'"), [(0,)])

    def test_one_row_per_game_whoever_brought_it(self):
        db = DB(self.dir / "tft.db")
        db.store_match(match())
        db.set_elite("challenger", [("p1", 900), ("p2", 800)])
        db.conn.close()
        self.run_all()
        self.run_all(force=True)
        con = collect.connect(collect.path(self.dir))
        with con:
            self.assertFalse(collect.add_riot_match(con, match()))
            self.assertTrue(collect.add_riot_match(con, match("NA1_2")))
        con.close()
        self.assertEqual(self.q("SELECT COUNT(*) FROM matches"), [(2,)])
        self.assertEqual(self.q("SELECT COUNT(*) FROM boards"), [(16,)])
        self.assertEqual(self.q("SELECT n, avg, detail FROM latest WHERE source='riot' AND kind='unit' AND key='DA_A19'"),
                         [(2, 1.5, "")])

    def test_recordings_stay_apart_from_riot_games(self):
        base = self.dir / "challengers"
        base.mkdir()
        (base / "games.json").write_text(json.dumps({"games": {"uuid": {
            "player": "Somebody", "placement": 1, "ended_at": NOW, "set": "TFTSet19", "rating": "MASTER I 9 LP",
            "rounds": []}}}))
        (base / "boards.json").write_text(json.dumps({"games": {"uuid": {"rounds": {"2-1": [{"name": "DA_Z19"}]}}}}))
        self.run_all()
        self.run_all(force=True)
        self.assertEqual(self.q("SELECT recording_id, tier, set_number, placement FROM recordings"),
                         [("uuid", "MASTER", 19, 1)])
        self.assertEqual(self.q("SELECT COUNT(*) FROM matches"), [(0,)])
        dump = "\n".join(sqlite3.connect(collect.path(self.dir)).iterdump())
        self.assertNotIn("Somebody", dump)

    def test_no_names_augments_or_texts(self):
        db = DB(self.dir / "tft.db")
        db.store_match(match())
        db.conn.close()
        self.run_all()
        dump = "\n".join(sqlite3.connect(collect.path(self.dir)).iterdump())
        for word in ("Somebody", "SecretAugment", "long text"):
            self.assertNotIn(word, dump)

    def test_comps_by_rank_and_day(self):
        base = self.dir / "global"
        base.mkdir()
        (base / "stats.json").write_text(json.dumps({
            "set": 19, "patch_updated": NOW, "fetched_at": NOW, "builds": [["DA_A19", ["DA_Y", "DA_X"], 60, 4.1]],
            "comps": {"1": {"name": [["DA_A19", "unit"]], "units": ["DA_A19"], "traits": [], "games": 80, "avg": 4.2,
                            "ranks": {"GOLD": [7, 4.0]}}},
            "held": {"5": [[["DA_A19"], 9, 4.0, 0.5, "1"], [["DA_A19"], 8, 4.0, 0.5, "2"]]}, "final": {}}))
        (base / "details.json").write_text(json.dumps({"fetched_at": NOW, "comps": {"1": {
            "trends": [{"day": "2026-12-20T00:00:00.000Z", "count": 5, "avg": 4.4}]}}}))
        ok, log = self.run_all()
        self.assertTrue(ok, log)
        self.assertEqual(self.q("SELECT rank, n FROM latest WHERE kind='comp' ORDER BY rank"), [("ALL", 80), ("GOLD", 7)])
        self.assertEqual(self.q("SELECT detail, n FROM latest WHERE kind='comp_day'"), [("2026-12-20", 5)])
        self.assertEqual(self.q("SELECT detail FROM latest WHERE kind='build'"), [("DA_X+DA_Y",)])

    def test_riot_sample(self):
        made = []

        class Fake:
            calls = 0

            def __init__(self, plat):
                self.platform = plat
                self.asked = []
                made.append(self)

            def league(self, tier):
                return [(f"{self.platform}-{tier}", 100)]

            def entries(self, tier, division, page):
                return [(f"{self.platform}-{tier}", 50)]

            def match_ids(self, puuid, count, start_time):
                return [f"{self.platform.upper()}_1"]            # every player was in the same game

            def match(self, mid):
                self.asked.append(mid)
                return match(mid)

        go = lambda **kw: collect.run_riot(self.dir, Fake, now=kw.pop("now", NOW), rng=random.Random(1), **QUIET, **kw)  # noqa: E731,E501
        self.assertTrue(go(busy=("euw1",)))
        self.assertEqual([f.platform for f in made], ["na1", "kr"])
        self.assertEqual([f.asked for f in made], [["NA1_1"], ["KR_1"]])          # fetched once, not four times
        go(now=NOW + 600)                                                          # the skipped region comes next
        self.assertEqual([f.platform for f in made], ["na1", "kr", "euw1"])
        self.assertEqual(self.q("SELECT COUNT(*), COUNT(DISTINCT match_id) FROM matches"), [(3, 3)])

    def test_riot_without_a_key_is_an_error_not_a_crash(self):
        self.assertFalse(collect.run_riot(self.dir, lambda p: RiotClient("", platform=p), now=NOW, **QUIET))
        self.assertEqual(self.q("SELECT COUNT(*) FROM jobs WHERE error LIKE 'RiotAuthError%'"), [(3,)])
        self.assertEqual(self.q("SELECT COUNT(*) FROM jobs WHERE name='riot lock'"), [(0,)])

    def test_report_and_agreement(self):
        self.run_all()
        lines = []
        collect.report(self.dir, log=lines.append)
        self.assertIn("never add them", "\n".join(lines))
        con = collect.connect(collect.path(self.dir))
        rows = [tuple(r) for r in collect.agreement(con, min_n=1) if r["kind"] == "unit" and r["rank"] == "DIAMOND+"]
        con.close()
        self.assertEqual(rows[0][2], 1)

    def test_an_empty_ladder_page_falls_back_to_one_with_players(self):
        for full in (("I", 1), ("IV", 1)):
            asked = []

            class Client:
                def entries(self, tier, division, page):
                    asked.append((division, page))
                    return [("p", 1)] if (division, page) == full else []

            class First:
                choice = staticmethod(lambda options: "I")
                randint = staticmethod(lambda a, b: 3)

            self.assertEqual(collect.ladder_page(Client(), "DIAMOND", First), [("p", 1)])
            self.assertEqual(asked, [("I", 3), ("I", 1), ("IV", 1)][:len(asked)])

    def test_entries_url(self):
        c = RiotClient("k")
        c._get = lambda host, path, params: [{"puuid": "a", "leaguePoints": 5}, {"leaguePoints": 1}] \
            if (host, path) == ("euw1", "/tft/league/v1/entries/DIAMOND/II") else None
        self.assertEqual(c.entries("diamond", "II"), [("a", 5)])


if __name__ == "__main__":
    unittest.main()
