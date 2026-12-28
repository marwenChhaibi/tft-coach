import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tftcoach import collect, tactics_comps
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


def tt_group(i, n=1000):
    """One tactics.tools comp, with the fields we must not keep."""
    units = [f"DA_U{i}{c}19" for c in "ABCDEFGH"]
    board = {"units": units, "spatItems": [], "extraTraits": [], "count": 100, "place": 4.0, "top4": 60, "win": 15}
    full = {"code": f"c{i}TFTSet19", "count": n, "place": 4.1, "top4": 580, "win": 150,
            "placementDistribution": [150, 150, 140, 140, 120, 100, 100, 100],
            "countNoSpat": 700, "placeNoSpat": 4.3, "countSingleSpat": 250, "placeSingleSpat": 3.8,
            "carryUnits": [[units[0], 2.9], [units[1], 2.1]], "starUnits": {units[0]: [0.5, 3.0]},
            "itemDeltas": [[units[0], "DA_Hat", -0.2]], "unitItemCounts": {f"{units[0]}-3": [900, 4.0], f"{units[0]}-0": [5, 6]},
            "dateStats": [["2026-12-24", 0.05, 4.0], ["2026-12-25", 0.06, 4.2]], "regionDateStats": [["kr", "2026-12-25", 0.1, 4]],
            "comps": [board, board, {**board, "extraTraits": ["DA_T19"], "count": 40}], "lvl9Comps": [],
            "unitItems": [{"unitId": units[0], "itemId": "DA_Hat", "count": 200, "place": 3.9, "top4": 120, "won": 30}],
            "unitItemPairs": [{"unitId": units[0], "items": ["DA_Hat", "DA_Bow"], "count": 80, "place": 3.7, "top4": 50,
                               "won": 20}],
            "augmentSingles": ["DA_SecretAugment"], "topPlayers": [{"name": "Somebody"}]}
    return {"full": full, "children": [full], "topPlayers": [{"name": "Somebody"}]}


def tt_comps(n=1000):
    return {"count": 50_000, "place": 4.5, "topPlayers": ["Somebody"], "groups": [tt_group(i, n) for i in range(12)]}


def fetch(url):
    return GUIDES if "tftacademy" in url else tt_comps() if "tft.tools" in url else stat_api(url)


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
        self.assertEqual(len(asked), 38)          # 11 ranks x 3 files, 4 tactics.tools comp files, the comp list
        self.assertEqual(len(set(asked)), 38)
        snaps = self.q("SELECT COUNT(*) FROM snapshots")
        self.run_all(now=NOW + 600, fetch=spy)
        self.assertEqual(len(asked), 38)
        self.run_all(now=NOW + 25 * 3600, fetch=spy)
        self.assertEqual(len(asked), 76)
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
        self.run_all(now=NOW + 25 * 3600, fetch=lambda u: stat_api(u, [1] * 8) if "metatft" in u else fetch(u))
        self.assertEqual(self.q("SELECT n, avg FROM latest WHERE source='metatft' AND rank='GOLD' AND kind='unit' "
                                "AND key='DA_XAA19'"), [(16, 4.5)])

    def test_going_back_to_an_older_answer_is_the_newest_again(self):
        for i, p in enumerate(([2] * 8, [1] * 8, [2] * 8)):
            self.run_all(now=NOW + i * 25 * 3600, fetch=lambda u, p=p: stat_api(u, p) if "metatft" in u else fetch(u))
        self.assertEqual(self.q("SELECT n FROM latest WHERE source='metatft' AND rank='GOLD' AND kind='item' LIMIT 1"),
                         [(16,)])

    def test_a_failing_source_keeps_its_data_and_the_others_run(self):
        self.run_all()
        def broken(u):
            if "metatft" in u:
                raise collect.Stop("HTTP 429")
            return fetch(u)
        ok, log = self.run_all(now=NOW + 25 * 3600, fetch=broken)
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
                            "ranks": {"GOLD": [7, 4.0], "DIAMOND": [50, 4.3], "MASTER": [30, 4.2]}}},
            "held": {"5": [[["DA_A19"], 9, 4.0, 0.5, "1"], [["DA_A19"], 8, 4.0, 0.5, "2"]]}, "final": {}}))
        (base / "details.json").write_text(json.dumps({"fetched_at": NOW, "comps": {"1": {
            "trends": [{"day": "2026-12-20T00:00:00.000Z", "count": 5, "avg": 4.4}],
            "final_levels": [{"level": 8, "count": 80, "avg": 4.4}]}}}))
        ok, log = self.run_all()
        self.assertTrue(ok, log)
        self.assertEqual(self.q("SELECT rank, n FROM latest WHERE kind='comp' ORDER BY rank"), [("DIAMOND", 50), ("DIAMOND+", 80), ("GOLD", 7), ("MASTER", 30)])
        self.assertEqual(self.q("SELECT dataset, rank FROM latest_snapshots WHERE source='metatft' AND dataset LIKE 'comp%' "
                                "ORDER BY dataset"), [("comp_details", "DIAMOND+"), ("comps", "DIAMOND+"), ("comps_by_rank", "ALL")])
        self.assertEqual(self.q("SELECT detail, n FROM latest WHERE kind='comp_day'"), [("2026-12-20", 5)])
        self.assertEqual(self.q("SELECT detail FROM latest WHERE kind='build'"), [("DA_X+DA_Y",)])

    def test_which_ranks_a_total_covers(self):
        per = dict(zip(collect.TIERS, (10, 300, 2000, 5000, 6000, 4000, 1500, 200, 20, 10)))
        for total, want in ((19040, "ALL"), (19030, "BRONZE+"), (5730, "EMERALD+"), (5731, "EMERALD+"), (1730, "DIAMOND+"),
                            (230, "MASTER+"), (10, "CHALLENGER"), (3000, None), (0, None), (None, None)):
            self.assertEqual(collect.rank_span(total, per), want, total)
        self.assertIsNone(collect.rank_span(100, {}))

    def test_old_comp_snapshots_get_their_real_ranks(self):
        con = collect.connect(collect.path(self.dir))
        fact = lambda kind, n, *rank: (kind, "1", "", n, 4.0, None, None, None, *rank)  # noqa: E731
        for at, total in ((NOW, 90), (NOW + 50_000, 30)):       # first Emerald and up, then Diamond and up
            collect.store(con, "metatft", "comps", "ALL", [fact("comp", total)], at)
            collect.store(con, "metatft", "comp_details", "ALL", [fact("comp_level", total)], at)
            collect.store(con, "metatft", "comps_by_rank", "ALL",
                          [fact("comp", 500 + at - NOW, "GOLD"), fact("comp", 60, "EMERALD"), fact("comp", 30, "DIAMOND")], at)
        collect.store(con, "metatft", "comps", "ALL", [fact("comp", 77)], NOW - 50_000)
        collect.store(con, "metatft", "items", "ALL", [fact("item", 5)], NOW)
        con.execute("PRAGMA user_version=2")
        con.commit()
        con.close()
        collect.connect(collect.path(self.dir)).close()
        self.assertEqual(self.q("SELECT s.rank, f.rank, f.n FROM snapshots s JOIN facts f ON f.snapshot_id=s.id "
                                "WHERE dataset IN ('comps', 'comp_details') ORDER BY s.id"),
                         [("EMERALD+", "EMERALD+", 90)] * 2 + [("DIAMOND+", "DIAMOND+", 30)] * 2 + [("UNKNOWN", "UNKNOWN", 77)])
        self.assertEqual(self.q("SELECT dataset, rank FROM latest_snapshots ORDER BY dataset"),        # one of each: the newest
                         [("comp_details", "DIAMOND+"), ("comps", "DIAMOND+"), ("comps_by_rank", "ALL"), ("items", "ALL")])

    def test_tactics_tools_comps_stay_apart_and_carry_no_names(self):
        self.run_all()
        self.assertEqual(self.q("SELECT rank, boards, days, set_number FROM latest_snapshots WHERE dataset='comps' ORDER BY rank"),
                         [(r, 50_000, 2.0, 19) for r in ("DIAMOND+", "EMERALD+", "MASTER+", "PLATINUM+")])
        get = lambda kind: self.q("SELECT detail, n, avg, top4, win FROM latest WHERE key='c0TFTSet19' AND kind=? "  # noqa: E731
                                  "AND rank='EMERALD+' ORDER BY detail", kind)
        self.assertEqual(get("tt_comp"), [("", 1000, 4.1, 0.58, 0.15)])
        self.assertEqual(get("tt_comp_emblems"), [("no emblem", 700, 4.3, None, None), ("one emblem", 250, 3.8, None, None)])
        self.assertEqual([r[1] for r in get("tt_comp_board")], [100, 40])       # the exact repeat is one row
        self.assertEqual(get("tt_comp_item"), [("DA_U0A19 DA_Hat", 200, 3.9, 0.6, 0.15)])
        self.assertEqual(get("tt_comp_item_pair"), [("DA_U0A19 DA_Bow+DA_Hat", 80, 3.7, 0.625, 0.25)])
        self.assertEqual(get("tt_comp_item_count"), [("DA_U0A19 3", 900, 4.0, None, None)])
        self.assertEqual(self.q("SELECT DISTINCT source FROM latest WHERE kind LIKE 'tt~_%' ESCAPE '~'"), [("tactics.tools",)])
        kinds = lambda s: {r[0] for r in self.q("SELECT DISTINCT kind FROM latest WHERE source=?", s)}  # noqa: E731
        self.assertFalse({k for k in kinds("metatft") if k.startswith("tt_")})
        files = sorted((self.dir / "tactics").iterdir())
        self.assertEqual([f.name for f in files], [f"comps-{r}.json" for r in ("diamond", "emerald", "master", "platinum")])
        text = "".join(f.read_text(encoding="utf-8") for f in files)
        text += "\n".join(sqlite3.connect(collect.path(self.dir)).iterdump())
        for word in ("Somebody", "topPlayers", "SecretAugment", "augment"):
            self.assertNotIn(word, text)

    def test_tactics_tools_comps_stop_at_a_refusal_and_keep_the_old_file(self):
        self.run_all()
        asked = []

        def refuse(u):
            if "tft.tools" in u:
                asked.append(u)
                raise collect.Stop("HTTP 429")
            return fetch(u)
        ok, log = self.run_all(now=NOW + 25 * 3600, fetch=refuse)
        self.assertFalse(ok)
        self.assertEqual(len(asked), 1)                                         # the other ranks are not asked
        self.assertEqual(tactics_comps.load(self.dir, "master")["fetched_at"], NOW)
        self.assertEqual(self.q("SELECT COUNT(*) FROM latest_snapshots WHERE source='tactics.tools' AND dataset='comps'"),
                         [(4,)])

    def test_one_broken_tactics_tools_file_does_not_stop_the_others(self):
        broken = lambda u: {"groups": []} if u.endswith("/1/latest") else fetch(u)  # noqa: E731
        ok, log = self.run_all(fetch=broken)
        self.assertFalse(ok)
        self.assertIn("diamond (ValueError)", log)
        self.assertEqual(self.q("SELECT COUNT(*) FROM latest_snapshots WHERE source='tactics.tools' AND dataset='comps'"),
                         [(3,)])
        asked = []
        self.run_all(now=NOW + 2 * 3600, fetch=lambda u: asked.append(u) or fetch(u))
        self.assertEqual([u for u in asked if "tft.tools" in u], [tactics_comps.URL.format(rank=1)])  # only the missing one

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
