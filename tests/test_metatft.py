import json
import struct
import tempfile
import unittest
from pathlib import Path

from tftcoach import metatft
from tftcoach.patchdata import Names as NameTable, prettify


# ---- a tiny V8 ValueSerializer writer, enough to build test blobs ----

def _varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def v8(x):
    if x is None:
        return b"0"
    if x is True:
        return b"T"
    if x is False:
        return b"F"
    if isinstance(x, int):
        return b"I" + _varint((x << 1) ^ (x >> 63))
    if isinstance(x, float):
        return b"N" + struct.pack("<d", x)
    if isinstance(x, str):
        try:
            raw = x.encode("latin-1")
            return b'"' + _varint(len(raw)) + raw
        except UnicodeEncodeError:
            raw = x.encode("utf-16-le")
            return b"c" + _varint(len(raw)) + raw
    if isinstance(x, list):
        return b"A" + _varint(len(x)) + b"".join(v8(v) for v in x) + b"$" + _varint(0) + _varint(len(x))
    if isinstance(x, dict):
        return b"o" + b"".join(v8(k) + v8(v) for k, v in x.items()) + b"{" + _varint(len(x))
    raise TypeError(x)


def snappy_literal(data):
    """Valid snappy stream made of literals only."""
    out = bytearray(_varint(len(data)))
    for i in range(0, len(data), 60):
        chunk = data[i:i + 60]
        out.append((len(chunk) - 1) << 2)
        out += chunk
    return bytes(out)


def blob(value):
    inner = b"\xff\x15\xfe" + bytes(12) + b"\xff\x0f" + v8(value)
    return b"\xff\x11\x02" + snappy_literal(inner)


def stage(label, kind, gold, level, cur, xmax, hp_start, hp_end, rerolls, board, outcome=None, opp=None):
    me = "Me"
    roster = {me: {"health": hp_end, "xp": level, "rank": 0},
              "Foe": {"health": 100, "xp": level + 1, "rank": 0}}
    return {
        "match_info": {"round_type": {"stage": label, "name": "x", "type": kind},
                       "round_outcome": {me: {"outcome": outcome}} if outcome else {},
                       "opponent": {"name": opp} if opp else {}},
        "me": {"gold": str(gold), "health": str(hp_end), "xp": {"level": level, "current_xp": cur, "xp_max": xmax}},
        "board": {"board_pieces": {f"cell_{i}": {"name": n, "level": "2", "item_1": "DA_InfinityEdge"}
                                   for i, n in enumerate(board)}},
        "roster": {"player_status": roster},
        "round_start_health": {"player_status": {me: {"health": hp_start, "xp": level}}},
        "rerolls": rerolls,
    }


def game(gid=8083286752, place=3, ts=1766313660000.0, stages=None, queue="1100"):
    stages = stages or [
        stage("2-1", "PVP", 4, 4, 2, 10, 100, 100, 1, ["DA_Sett19", "DA_Ahri19"], "victory", "Foe"),
        stage("2-2", "PVP", 9, 4, 4, 10, 100, 94, 1, ["DA_Sett19", "DA_Ahri19"], "defeat", "Foe"),   # 2 passive XP
        # 4/10 at level 4 -> 4/20 at level 5: 10 XP gained = 2 passive + 2 buys of 4
        stage("2-3", "PVP", 5, 5, 4, 20, 94, 94, 4, ["DA_Sett19", "DA_Ahri19", "DA_Jinx19"], None, "Foe"),
    ]
    return {"summoner_name": "Me", "queue_id": queue, "set": "TFTSet19", "datetime": ts,
            "summoner_info": {"tier": "PLATINUM"}, "match_id": "uuid-1",
            "end_game": {"gameId": gid, "gameLength": 1800,
                         "localPlayer": {"ffaStanding": place, "augments": ["A1", ""]},
                         "players": [{"riotIdGameName": "Me", "ffaStanding": place},
                                     {"riotIdGameName": "Foe", "ffaStanding": 1}]},
            "stage_data": stages,
            "board_players": [{"stage": {"stage_main": 2, "stage_sub": 1},
                               "board": [{"summoner": "Me", "board": [{"name": "a"}, {"name": "b"}]}]}]}


class Snappy(unittest.TestCase):
    def test_win_chance_of_the_fight(self):
        g = game()
        g["stage_data"][0]["winrate_info"] = {"model_data": {"prediction": 0.61}}
        g["stage_data"][1]["winrate_info"] = None
        g["stage_data"][2]["winrate_info"] = {"model_data": {"prediction": 0.61}}       # left over from 2-1
        t = metatft.to_timeline(g)
        self.assertEqual([r["win_chance"] for r in t["rounds"][:3]], [0.61, None, None])
        g["stage_data"][0]["match_info"]["round_type"]["type"] = "PVE"
        g["stage_data"][2]["winrate_info"] = {"model_data": {"prediction": 0.3}}
        t = metatft.to_timeline(g)
        self.assertEqual([r["win_chance"] for r in t["rounds"][:3]], [None, None, 0.3])

    def test_literal_and_overlapping_copy(self):
        # "abc" then copy len 6 from 3 back -> abcabcabc
        self.assertEqual(metatft.unsnappy(bytes([9, 0x08]) + b"abc" + bytes([0x09, 3])), b"abcabcabc")

    def test_copy_two_byte_offset(self):
        data = b"0123456789" + b"01234"
        stream = bytes([15, 9 << 2]) + b"0123456789" + bytes([(5 - 1) << 2 | 2]) + (10).to_bytes(2, "little")
        self.assertEqual(metatft.unsnappy(stream), data)

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            metatft.unsnappy(bytes([5, 0x08]) + b"abc")


class Decode(unittest.TestCase):
    def test_roundtrip_nested(self):
        v = {"a": 1, "neg": -7, "f": 2.5, "s": "Sett", "u": "é✓", "l": [1, "x", None, True], "d": {"k": False}}
        self.assertEqual(metatft.decode(blob(v)), v)

    def test_back_reference(self):
        inner = {"k": 1}
        raw = b"o" + v8("a") + v8(inner) + v8("b") + b"^" + _varint(1) + b"{" + _varint(2)
        out = metatft.decode(b"\xff\x0f" + raw)
        self.assertIs(out["a"], out["b"])

    def test_rejects_non_clone(self):
        with self.assertRaises((ValueError, IndexError)):
            metatft.decode(b"hello world")


class Timeline(unittest.TestCase):
    def setUp(self):
        self.t = metatft.to_timeline(game())

    def test_header(self):
        t = self.t
        self.assertEqual(t["match_id"], "EUW1_8083286752")
        self.assertEqual((t["placement"], t["tier"], t["me"], t["source"]), (3, "Platinum", "Me", "metatft"))
        self.assertEqual(t["augments"], ["A1"])
        self.assertEqual(t["final"], {"Me": 3, "Foe": 1})
        self.assertEqual(t["ended_at"] - t["started_at"], 1800)

    def test_rounds(self):
        r1, r2, r3 = self.t["rounds"]
        self.assertEqual((r1["round"], r1["kind"], r1["fight_gold"], r1["fight_level"], r1["units"]), ("2-1", "PVP", 4, 4, 2))
        self.assertIsNone(r1["gold_start"])
        self.assertEqual(r2["gold_start"], 4)
        self.assertEqual((r2["hp_start"], r2["hp_end"], r2["outcome"]), (100, 94, "defeat"))
        self.assertEqual(r3["outcome"], "victory")          # inferred: no HP lost
        self.assertEqual([r["rolls"] for r in self.t["rounds"]], [0, 0, 3])   # free refresh left out
        self.assertEqual([r["xp_buys"] for r in self.t["rounds"]], [0, 0, 2])
        self.assertEqual(r3["board"][0], {"name": "DA_Sett19", "stars": 2, "items": ["DA_InfinityEdge"]})
        self.assertIsNone(r3["bench_items"])
        self.assertEqual(r2["lobby"]["Foe"], {"hp": 100, "level": 5, "rank": 0})
        self.assertEqual(self.t["boards"]["2-1"]["Me"], [{"name": "a"}, {"name": "b"}])

    def test_unusable(self):
        self.assertIsNone(metatft.to_timeline({"summoner_name": "Me", "stage_data": []}))
        g = game()
        g["end_game"] = {}
        self.assertIsNone(metatft.to_timeline(g))           # no placement anywhere


class Load(unittest.TestCase):
    def test_filters_dedupes_and_sorts(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "1"
            (root / "00").mkdir(parents=True)
            (root / "01").mkdir()
            (root / "00" / "a").write_bytes(blob(game(gid=1, ts=2_000_000.0)))
            short = game(gid=1, ts=2_000_000.0)
            short["stage_data"] = short["stage_data"][:1]
            (root / "00" / "b").write_bytes(blob(short))                    # same game, fewer rounds
            (root / "01" / "c").write_bytes(blob(game(gid=2, ts=1_000_000.0)))
            (root / "01" / "d").write_bytes(blob(game(gid=3, queue="1090")))  # normal game
            (root / "01" / "e").write_bytes(b"not a blob")
            games = metatft.load(d)
            self.assertEqual([t["match_id"] for t in games], ["EUW1_2", "EUW1_1"])
            self.assertEqual(len(games[1]["rounds"]), 3)
            self.assertEqual(len(metatft.load(d, queues=())), 3)

    def test_missing_folder(self):
        with self.assertRaises(FileNotFoundError):
            metatft.load("/no/such/dir")


class Across(unittest.TestCase):
    def test_idle_items_only_over_games_with_bench_data(self):
        from tftcoach import rounds
        t = metatft.to_timeline(game())
        self.assertIsNone(rounds.across([t], {})["held_per_game"])


def offers(*names):
    return {f"augment_{i}": {"name": n} for i, n in enumerate(names, 1)}


def picks(*names):
    names = list(names) + [""] * (4 - len(names))
    return json.dumps({f"slot_{i}": {"name": n} for i, n in enumerate(names, 1)})


class Augments(unittest.TestCase):
    def setUp(self):
        s = [stage(lab, "PVP", 4, 4, 2, 10, 100, 100, 1, ["DA_Sett19"]) for lab in ("1-4", "2-1", "2-2", "3-2", "3-3")]
        # 2-1: first offer rerolled once (Epoch -> Flora), then Forge picked
        s[1]["overwolf_augment_history"] = [offers("DA_Invest", "DA_PortableForge", "DA_Epoch"),
                                            offers("DA_Invest", "DA_PortableForge", "DA_Flora"),
                                            offers("", "", ""), {"augment_0": {"name": ""}}]
        s[1]["overwolf_augments"] = {"picked_augment": picks("DA_PortableForge")}
        s[2]["overwolf_augments"] = {"picked_augment": picks("DA_PortableForge")}
        # 3-2: no reroll; the pick is stored as a dict, not a JSON string
        s[3]["overwolf_augment_history"] = [offers("DA_A", "DA_InvestedPlus", "DA_C")]
        s[3]["overwolf_augments"] = {"picked_augment": json.loads(picks("DA_PortableForge", "DA_InvestedPlus"))}
        s[4]["overwolf_augments"] = {"picked_augment": picks("DA_PortableForge", "DA_InvestedPlus")}
        g = game(stages=s)
        g["end_game"]["localPlayer"]["augments"] = []
        self.t = metatft.to_timeline(g)

    def test_picks_land_on_the_round_they_were_taken(self):
        got = [(r["round"], r["augment_pick"]) for r in self.t["rounds"] if r["augment_pick"]]
        self.assertEqual(got, [("2-1", "DA_PortableForge"), ("3-2", "DA_InvestedPlus")])

    def test_offers_are_the_final_set_and_rerolls_are_kept(self):
        r = {r["round"]: r for r in self.t["rounds"]}
        self.assertEqual(r["2-1"]["augment_offers"], ["DA_Invest", "DA_PortableForge", "DA_Flora"])
        self.assertEqual(r["2-1"]["augment_rerolled"], ["DA_Epoch"])
        self.assertEqual(r["3-2"]["augment_rerolled"], [])
        self.assertEqual(r["2-2"]["augment_offers"], [])

    def test_game_augments_fall_back_to_the_picks(self):
        self.assertEqual(self.t["augments"], ["DA_PortableForge", "DA_InvestedPlus"])

    def test_game_without_augment_data_has_no_picks(self):
        t = metatft.to_timeline(game())
        self.assertFalse(any(r["augment_pick"] for r in t["rounds"]))


class Names(unittest.TestCase):
    def test_overlay_ids_drop_set_number(self):
        self.assertEqual(prettify("DA_Sett19"), "Sett")
        self.assertEqual(prettify("DA_InfinityEdge"), "Infinity Edge")
        self.assertEqual(prettify("TFT13_Sett"), "Sett")
        # real Set 19 ids from Riot (21 Dec 2026): the set number also sits before "_" and after capitals
        self.assertEqual(prettify("DA_KDA19"), "KDA")
        self.assertEqual(prettify("DA_Seraphine19_Indie"), "Seraphine Indie")
        self.assertEqual(prettify("DA_Seraphine19_SuperstarTrait"), "Seraphine Superstar")
        self.assertEqual(prettify("DA_19_Ahri"), "Ahri")

    def test_augment_ids(self):
        self.assertEqual(prettify("DA_BandOfThievesIIPlus"), "Band Of Thieves II+")
        self.assertEqual(prettify("DA_JeweledLotus_II"), "Jeweled Lotus II")
        self.assertEqual(prettify("DA_18_FloraFatalisAugment"), "Flora Fatalis")
        names = NameTable({"TFT_Augment_InvestedPlus": "Invested+", "TFT6_Augment_Epoch": "Epoch"})
        self.assertEqual(names("DA_InvestedPlus"), "Invested+")
        self.assertEqual(names("DA_PortableForge"), "Portable Forge")


if __name__ == "__main__":
    unittest.main()


def shop(*slots):
    """slots: name or (name, bought)"""
    out = {}
    for i, s in enumerate(slots):
        n, b = (s, False) if isinstance(s, str) else s
        out[f"slot_{i + 1}"] = {"name": n, "traits": []} | ({"bought": True} if b else {})
    return {"shop_pieces": out}


class ShopsAndBench(unittest.TestCase):
    def setUp(self):
        g = game()
        st = g["stage_data"][2]
        st["shops"] = [shop("DA_A", ("DA_B", True), "DA_C", "DA_D", "DA_E"),
                       shop(("DA_B", True), "DA_F", ("DA_G", True), "DA_H", "DA_I")]
        st["item_bench"] = [{"summoner": "Foe", "tag_line": "x", "bench_items": [{"name": "DA_Component_BFSword", "count": 3}]},
                            {"summoner": "Me", "tag_line": "x", "bench_items": [{"name": "DA_Component_RecurveBow", "count": 2},
                                                                              {"name": "DA_Reforger"}]}]
        self.r = metatft.to_timeline(g)["rounds"]

    def test_shops_in_slot_order_and_buys(self):
        r3 = self.r[2]
        self.assertEqual(r3["shops"][0], ["DA_A", "DA_B", "DA_C", "DA_D", "DA_E"])
        self.assertEqual(len(r3["shops"]), 2)
        self.assertEqual(r3["bought"], ["DA_B", "DA_B", "DA_G"])
        self.assertEqual((self.r[0]["shops"], self.r[0]["bought"]), ([], []))

    def test_my_item_bench_only(self):
        self.assertEqual(self.r[2]["bench_items"], [("DA_Component_RecurveBow", 2), ("DA_Reforger", 1)])
        self.assertIsNone(self.r[0]["bench_items"])          # no item_bench recorded that round

    def test_page_lists_buys(self):
        from tftcoach import report, rounds
        g = game()
        g["stage_data"][2]["shops"] = [shop(("DA_B", True), ("DA_B", True))]
        t = metatft.to_timeline(g)
        a = rounds.analyze(t, {}, prettify)
        html = report.render_rounds(t, a, {}, prettify)
        self.assertIn("<th>Bought</th>", html)
        self.assertIn("B ×2", html)
        self.assertIn("units bought", html)


def acts(mouse, keys, active):
    return {"mouse_actions": mouse, "keyboard_actions": keys, "apm": 0, "iTime": 0, "aTime": active}


class ApmTest(unittest.TestCase):
    def game_(self, place=3):
        b = ["DA_Sett19"]
        g = game(place=place, stages=[
            stage("2-1", "PVP", 4, 4, 2, 10, 100, 100, 1, b, "victory", "Foe"),
            stage("2-2", "PVP", 9, 4, 4, 10, 100, 100, 1, b, "victory", "Foe"),
            stage("2-3", "PVP", 9, 4, 4, 10, 100, 100, 1, b, "victory", "Foe"),
            stage("3-1", "PVP", 9, 4, 4, 10, 100, 100, 1, b, "victory", "Foe"),
            stage("3-2", "PVP", 9, 4, 4, 10, 100, 100, 1, b, "victory", "Foe")])
        for s, a in zip(g["stage_data"], [acts(100, 0, 10.0), acts(130, 10, 11.0), acts(150, 10, 11.5),
                                          acts(5, 0, 0.2),       # MetaTFT restarted: counters back to 0
                                          acts(65, 0, 1.2)]):
            s["actions"] = a
        return metatft.to_timeline(g)

    def test_counts_only_changes_between_rounds(self):
        from tftcoach import rounds
        ap = rounds.apm(self.game_())
        self.assertAlmostEqual(ap["game"], 120 / 2.5)
        self.assertEqual([(s, round(v, 6)) for s, v in ap["stages"]], [("2", 40.0), ("3", 60.0)])

    def test_none_without_counters(self):
        from tftcoach import rounds
        self.assertIsNone(rounds.apm(metatft.to_timeline(game())))

    def test_page_and_index(self):
        from tftcoach import report, rounds
        t = self.game_()
        html = report.render_rounds(t, rounds.analyze(t, {}, prettify), {}, prettify)
        self.assertIn("<b>48</b><span>actions a minute</span>", html)
        self.assertIn("stage 2: 40 · stage 3: 60", html)
        a = rounds.across([t, self.game_(place=6), metatft.to_timeline(game(place=7))], {})
        self.assertEqual(a["apm"]["top4"], (48.0, 1))
        self.assertEqual(a["apm"]["bottom4"], (48.0, 1))       # the game with no counters is left out
        self.assertIn("Speed: <b>48</b> actions a minute", report._apm_index(a))


def mb_unit(name, tier, *items):
    return {"unit": name, "tier": tier, "items": list(items), "item_ids": list(items), "loc": "D_1"}


class Set19LobbyBoards(unittest.TestCase):
    """Set 19 recordings carry no board_players: each PVP stage has `matchup_boards` (your board and the
    opponent's, named in match_info.opponent) and end_game.players has everyone's final board."""

    def game_(self):
        g = game()
        del g["board_players"]
        g["stage_data"][0]["matchup_boards"] = {
            "player_board": [mb_unit("DA_Sett19", 1, "DA_Component_TearOfTheGoddess")],
            "opponent_board": [mb_unit("DA_Kaisa19", 2, "DA_GuinsoosRageblade", "DA_RunaansHurricane")],
            "player_encoded_augments": [], "opponent_encoded_augments": []}
        g["stage_data"][1]["matchup_boards"] = {"player_board": [], "opponent_board": [],
                                                "player_encoded_augments": [], "opponent_encoded_augments": []}
        g["end_game"]["players"][1]["boardPieces"] = [
            {"championId": "DA_Kaisa19", "starLevel": 3, "itemNames": ["DA_GuinsoosRageblade"], "price": 4}]
        return g

    def test_matchup_boards_become_stage_boards(self):
        t = metatft.to_timeline(self.game_())
        self.assertEqual(t["boards"]["2-1"]["Foe"], [{"name": "DA_Kaisa19", "level": 2,
                                                      "item_1": "DA_GuinsoosRageblade", "item_2": "DA_RunaansHurricane"}])
        self.assertEqual(t["boards"]["2-1"]["Me"], [{"name": "DA_Sett19", "level": 1,
                                                     "item_1": "DA_Component_TearOfTheGoddess"}])
        self.assertNotIn("2-2", t["boards"])                  # empty matchup boards are not a recording
        self.assertEqual(t["end_boards"]["Foe"], [{"name": "DA_Kaisa19", "level": 3,
                                                   "item_1": "DA_GuinsoosRageblade"}])

    def test_board_players_win_when_present(self):
        g = self.game_()
        g["board_players"] = game()["board_players"]
        self.assertEqual(metatft.to_timeline(g)["boards"], {"2-1": {"Me": [{"name": "a"}, {"name": "b"}]}})

    def test_set18_end_pieces_without_stars_are_no_end_board(self):
        g = self.game_()
        g["end_game"]["players"][1]["boardPieces"] = [{"championId": "DA_18_Aphelios", "level": 1, "price": 4,
                                                       "items": [], "name": "", "icon": "", "traits": []}]
        self.assertEqual(metatft.to_timeline(g)["end_boards"], {})
