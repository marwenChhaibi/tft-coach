"""Round 4: /api/lobby, /api/games/{id}/lobby and the lobby advice on /api/profile."""
import json
import sqlite3
import tempfile
import unittest

from fastapi.testclient import TestClient

from app import state
from app.main import create_app

from . import fixtures_api as fx
from .test_round3 import challenger_files, write_store

D_CARRY = [("DA_D19", 2, [fx.IE, fx.GS]), ("DA_E19", 2, [])]
A_TANK = [("DA_A19", 1, []), ("DA_F19", 2, [fx.IE])]
FILLER = [("DA_G19", 1, [fx.IE])]
OTHERS = {"P2": D_CARRY, "P3": D_CARRY, "P4": A_TANK, "P5": FILLER, "P6": FILLER, "P7": FILLER, "P8": FILLER}


def pieces(board):
    """(id, stars, items) -> MetaTFT board pieces, as board_players keeps them."""
    return [{"name": u, "level": s, **{f"item_{j + 1}": it for j, it in enumerate(items)}} for u, s, items in board]


def with_lobby(t):
    """Adds what to_timeline keeps from MetaTFT's board_players: every player's board at every stage."""
    t["boards"] = {}
    for r in t["rounds"]:
        mine = [{"name": u["name"], "level": u["stars"], **{f"item_{j + 1}": it for j, it in enumerate(u["items"])}}
                for u in r["board"]]
        t["boards"][r["round"]] = {"Me": mine, **{p: pieces(b) for p, b in OTHERS.items()}}
    places = [p for p in range(1, 9) if p != t["placement"]]
    t["final"] = {"Me": t["placement"], **dict(zip(OTHERS, places))}
    return t


RIOT_200 = {"metadata": {"match_id": "EUW1_200"}, "info": {"tft_set_number": 19, "participants": [
    {"puuid": "me", "riotIdGameName": "Me", "placement": 2, "level": 9,
     "units": [{"character_id": "DA_D19", "rarity": 3, "tier": 2, "itemNames": [fx.IE, fx.GS]},
               {"character_id": "DA_E19", "rarity": 0, "tier": 2, "itemNames": []},
               {"character_id": "DA_C19", "tier": 1, "itemNames": []}],
     "traits": [{"name": "TFT19_Beta", "num_units": 3, "style": 3, "tier_current": 2}]},
    {"puuid": "x2", "riotIdGameName": "P2", "placement": 1, "level": 9,
     "units": [{"character_id": "DA_D19", "rarity": 3, "tier": 3, "itemNames": [fx.IE]},
               {"character_id": "DA_G19", "rarity": 0, "tier": 1, "itemNames": []}], "traits": []}]}}


class LobbyApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.timelines = [with_lobby(t) if t.get("set") == "TFTSet19" else t for t in fx.games()]
        cls.d = fx.data_dir(cls.tmp.name, cls.timelines)
        write_store(cls.d, challenger_files())
        con = sqlite3.connect(cls.d / "tft.db")
        with con:
            con.execute("INSERT INTO matches(match_id, set_number, queue_id, raw) VALUES(?,?,?,?)",
                        ("EUW1_200", 19, 1100, json.dumps(RIOT_200)))
            normal = {**RIOT_200, "metadata": {"match_id": "EUW1_299"}}       # a normal game: not ranked
            con.execute("INSERT INTO matches(match_id, set_number, queue_id, raw) VALUES(?,?,?,?)",
                        ("EUW1_299", 19, 1090, json.dumps(normal)))
            con.execute("INSERT INTO boards(match_id, puuid, placement, set_number, queue_id) VALUES(?,?,?,?,?)",
                        ("EUW1_299", "me", 2, 19, 1090))
        con.close()
        h = state.Holder(state.Paths(None, None, str(cls.d)), interval=0)
        h.state = state.build(h.paths, cls.timelines)
        cls.client = TestClient(create_app(h, watch=False))
        cls.client.__enter__()
        cls.lb = cls.client.get("/api/lobby?set=19").json()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def test_sources(self):
        self.assertEqual(self.lb["sources"], {"games": 6, "metatft_games": 6, "riot_games": 1})
        self.assertEqual((self.lb["games"], self.lb["stage_games"], self.lb["players"]), (6, 6, 48))

    def test_lobby_meta(self):
        d = next(r for r in self.lb["lobby_meta"] if r["carry"] == "DA_D19")
        self.assertEqual(d["games"], 12)                  # P2 and P3 in six games
        self.assertEqual(d["play_rate"], round(12 / 42, 4))
        self.assertTrue(d["icon"].startswith("/api/assets/unit/") or d["icon"] is None)
        self.assertIn("challenger", d)
        self.assertEqual(d["yours"]["games"], 3)

    def test_open_and_crowded(self):
        self.assertTrue(self.lb["open_comps"])
        for r in self.lb["open_comps"] + [c for c in self.lb["crowded_comps"] if c["score"] is not None]:
            self.assertAlmostEqual(r["score"], round(r["strength"] * (1 - r["lobby_play_rate"]) * r["your_factor"], 4))
        g, d = self.lb["crowded_comps"][:2]
        self.assertEqual((g["carry"], g["lobby_play_rate"]), ("DA_G19", round(24 / 42, 4)))
        self.assertEqual((d["carry"], d["score"], d["strength"]), ("DA_D19", None, None))   # 2 challenger games, no tactics file
        a = next(r for r in self.lb["open_comps"] if r["carry"] == "DA_A19")
        self.assertEqual((a["strength_from"], a["your_factor_from"]), ("challenger", "your games"))
        # one list per comp: nothing crowded is also open
        self.assertFalse({r["carry"] for r in self.lb["open_comps"]} & {r["carry"] for r in self.lb["crowded_comps"]})

    def test_contest(self):
        you = self.lb["contest"]["buckets"]["3-2"]["you"]
        self.assertEqual((you["1"]["games"], you["2+"]["games"]), (3, 3))    # A held by P4; D held by P2 and P3
        self.assertEqual(you["2+"]["avg_place"], round((2 + 6 + 8) / 3, 2))
        rule = self.lb["contest"]["rule"]
        self.assertIsNone(rule["text"])                                       # 3 games a bucket: counts only
        self.assertEqual(rule["counts"]["3-2"], {"0": 0, "1": 3, "2+": 3})

    def test_beat_you(self):
        b = self.lb["beat_you"]
        self.assertEqual(b["games"], 6)
        self.assertIn("4-1", b["stages"])
        self.assertEqual(b["comps"][0]["carry"], "DA_D19")

    def test_game_lobby_merges_riot(self):
        g = self.client.get("/api/games/EUW1_200/lobby").json()
        self.assertEqual((g["source"], len(g["players"]), g["your_carry"]), ("metatft+riot", 8, "DA_D19"))
        me = next(p for p in g["players"] if p["you"])
        self.assertEqual((me["level"], me["placement"]), (9, 2))
        self.assertEqual([t["id"] for t in me["traits"]], ["TFT19_Beta"])
        self.assertTrue(me["traits"][0]["name"])
        p2 = next(p for p in g["players"] if p["name"] == "P2")
        self.assertEqual((p2["contested_with_you"], p2["units"][0]["stars"]), (True, 3))   # Riot's end board
        p5 = next(p for p in g["players"] if p["name"] == "P5")
        self.assertFalse(p5["contested_with_you"])
        self.assertEqual(g["compared_with"], "P2")
        self.assertTrue(g["timeline"] and g["timeline"][0]["you"] and g["timeline"][0]["them"])
        self.assertIn("name", p5["units"][0]["items"][0])

    def test_cost_from_riot_rarity(self):
        p5 = next(p for p in self.client.get("/api/games/EUW1_200/lobby").json()["players"] if p["name"] == "P5")
        self.assertEqual(p5["units"][0]["cost"], 1)        # G never priced on your boards: rarity 0 = 1 like E

    def test_only_ranked_riot_games(self):
        self.assertEqual(self.client.get("/api/games/EUW1_299/lobby").status_code, 404)

    def test_game_lobby_404(self):
        self.assertEqual(self.client.get("/api/games/nope/lobby").status_code, 404)
        self.assertEqual(self.client.get("/api/games/academy-0/lobby").status_code, 404)

    def test_profile_advice(self):
        adv = self.client.get("/api/profile?set=19").json()["advice"]
        lob = [a for a in adv if a["source"] == "lobby"]
        self.assertEqual([a["key"].split(":")[1] for a in lob], ["open"])     # no contest rule: buckets too small
        self.assertIn("is open in your lobbies", lob[0]["text"])


if __name__ == "__main__":
    unittest.main()
