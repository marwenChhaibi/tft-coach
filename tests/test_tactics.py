import json
import tempfile
import unittest

from tftcoach import report, tactics

RAW = {"totalEntries": 824708, "lastUpdated": 1797855615,
       "units": {"DA_Jinx19": {"count": 83266, "place": 4.54, "top4": 49.0,
                               "topItems": ["DA_GuinsoosRageblade", "DA_LastWhisper", "DA_InfinityEdge",
                                            "DA_KrakensFury", "DA_GiantSlayer"],
                               "starCount": 468, "starPlace": 1.43},
                 "DA_Annie19": {"count": 50000, "place": 4.10, "topItems": ["DA_Morellonomicon"],
                                "starCount": 5, "starPlace": 1.0},
                 "DA_KSante19": {"count": 40000, "place": 4.80, "topItems": []}},
       "items": [{"itemId": "DA_GuinsoosRageblade", "place": 4.2, "topUsers": [["DA_Jinx19", -0.3]]},
                 {"itemId": "DA_InfinityEdge", "place": 4.4, "topUsers": []},
                 {"itemId": "DA_Deathblade", "place": 4.6, "topUsers": []}],
       "exalteds": []}


def stats():
    return tactics.normalize(RAW, "diamond", 1000)


def game(board, place=3):
    return {"match_id": f"m{place}", "placement": place, "rounds": [{"board": board}, {"board": []}]}


JINX = {"name": "DA_Jinx19", "stars": 2,
        "items": ["DA_GuinsoosRageblade", "DA_Deathblade", "DA_Component_SparringGloves"]}


def name(x):
    return x.replace("DA_", "")


class TacticsTest(unittest.TestCase):
    def test_normalize(self):
        s = stats()
        self.assertEqual(s["label"], "Diamond+")
        self.assertEqual(s["units"]["DA_Jinx19"]["top_items"][0], "DA_GuinsoosRageblade")
        self.assertEqual(s["items"]["DA_GuinsoosRageblade"]["users"], {"DA_Jinx19": -0.3})
        with self.assertRaises(ValueError):
            tactics.normalize({"units": {}, "items": []}, "diamond", 0)

    def test_refresh_caches_and_survives_failures(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            fetch = lambda url: calls.append(url) or json.dumps(RAW)
            got = tactics.refresh(d, fetch=fetch, log=lambda m: None, now=1000)
            self.assertEqual(calls, ["https://d3.tft.tools/stats2/general/1100/latest/1"])
            self.assertEqual(got["games"], 824708)
            tactics.refresh(d, fetch=fetch, log=lambda m: None, now=1000 + 3600)          # fresh: no download
            self.assertEqual(len(calls), 1)
            boom = lambda url: (_ for _ in ()).throw(OSError("offline"))
            kept = tactics.refresh(d, fetch=boom, log=lambda m: None, now=1000 + 13 * 3600)
            self.assertEqual(kept["fetched_at"], 1000)                                   # old cache kept
            tactics.refresh(d, "master", fetch=fetch, log=lambda m: None, now=1000)
            self.assertTrue(calls[-1].endswith("/latest/0"))
            self.assertIsNone(tactics.refresh(tempfile.mkdtemp(), fetch=boom, log=lambda m: None))

    def test_grade(self):
        annie3 = {"name": "DA_Annie19", "stars": 3, "items": []}
        g = tactics.grade(game([{"name": "DA_KSante19", "stars": 2, "items": []}, JINX, annie3]), stats())
        jinx = g["units"][0]                                       # item holders first
        self.assertEqual(jinx["id"], "DA_Jinx19")
        self.assertEqual([i["id"] for i in jinx["items"]], ["DA_GuinsoosRageblade", "DA_Deathblade"])
        self.assertEqual([i["top"] for i in jinx["items"]], [True, False])
        self.assertEqual(jinx["items"][0]["delta"], -0.3)
        self.assertEqual((g["carry_items"], g["carry_on_list"]), (2, 1))
        annie = next(u for u in g["units"] if u["id"] == "DA_Annie19")
        self.assertEqual(annie["place"], 4.10)                    # 3-star but only 5 boards: plain average
        self.assertAlmostEqual(g["board_place"], (4.54 + 4.10 + 4.80) / 3)

    def test_other_set_or_no_stats_not_graded(self):
        old = [{"name": "DA_Jinx18", "stars": 2, "items": []}, {"name": "DA_Vi18", "stars": 2, "items": []}]
        self.assertIsNone(tactics.grade(game(old), stats()))
        self.assertIsNone(tactics.grade(game([JINX]), None))

    def test_across_and_render(self):
        s = stats()
        pairs = [(t, tactics.grade(t, s)) for t in (game([JINX], 2), game([JINX], 6), game([JINX], 7))]
        a = tactics.across(pairs)
        self.assertEqual(a["top4"], {"share": 0.5, "games": 1})
        self.assertEqual(a["bottom4"], {"share": 0.5, "games": 2})
        self.assertIsNone(tactics.across([(game([JINX]), None)]))
        line = report._tactics_index({"tactics": a})
        self.assertIn("<b>50%</b> of the items on your item holders", line)
        page = report._tactics_block(pairs[0][1], name)
        self.assertIn("Your final board against Diamond+", page)
        self.assertIn("<b>GuinsoosRageblade</b>", page)
        self.assertIn("<b>1 of 2</b> items", page)
        self.assertEqual(report._tactics_block(None, name), "")
