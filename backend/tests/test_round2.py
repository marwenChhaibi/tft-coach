"""Round 2: icon download job, rank job, icon fields, /api/items, /api/profile, /api/assets."""
import json
import sqlite3
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import state
from app.main import create_app
from jobs import assets, rank
from tftcoach.riot import RiotAuthError

from . import fixtures_api as fx

CD_RAW = {
    "setData": [
        {"number": 17, "mutator": "TFTSet17", "champions": [
            {"apiName": "TFT17_Ahri", "name": "Ahri", "squareIcon": "ASSETS/x/tft17_ahri_square.TEX"},
            {"apiName": "TFT17_Kennen", "name": "Kennen", "squareIcon": "ASSETS/X/TFT17_Kennen.TEX"}],
         "traits": [{"apiName": "TFT17_Jazz", "name": "Jazz", "icon": "assets/t/jazz.tex"}]},
        {"number": 18, "mutator": "TFTSet18", "champions": [
            {"apiName": "DA_18_Ezreal", "name": "Ezreal", "squareIcon": "assets/x/da_18_ezreal.tex"}],
         "traits": [{"apiName": "DA_18_Coven", "name": "Coven", "icon": "assets/t/coven.tex"}]}],
    "items": [
        {"apiName": "DA_SteraksGage", "name": "Sterak's Gage", "icon": "assets/i/sterak.tex", "isAugment": False},
        {"apiName": "TFT_Item_ChaliceOfPower", "name": "Chalice", "icon": "assets/i/chalice.tex", "isAugment": False},
        {"apiName": "DA_FocusedFire", "name": "Focused Fire", "icon": "assets/a/ff.tex", "isAugment": True}],
}
DD_DATA = {"tft-champion": {"x": {"id": "DA_19_Ahri", "name": "Ahri", "image": {"icon": "DA_19_Ahri.png"}}},
           "tft-trait": {"x": {"id": "DA_KDA19", "name": "K/DA", "image": {"full": "DA_KDA19.png"}}},
           "tft-item": {}, "tft-augments": {}}


class FakeWeb:
    def __init__(self, broken=()):
        self.calls, self.broken = [], set(broken)

    def __call__(self, url):
        self.calls.append(url)
        if url.endswith("content-metadata.json"):
            return json.dumps({"version": "16.24"}).encode()
        if url.endswith("cdragon/tft/en_us.json"):
            return json.dumps(CD_RAW).encode()
        if url.endswith("api/versions.json"):
            return json.dumps(["16.24.1", "16.23.1"]).encode()
        if "/data/en_US/" in url:
            return json.dumps({"data": DD_DATA[url.rsplit("/", 1)[1][:-5]]}).encode()
        if any(b in url for b in self.broken):
            raise urllib.error.HTTPError(url, 404, "nope", None, None)
        return fx.PNG


def data_with_ids(d):
    """data/tft.db with a Set 19 board: units, an item, traits (one unique), no augment."""
    d = Path(d)
    con = sqlite3.connect(d / "tft.db")
    con.execute("CREATE TABLE boards(match_id TEXT, puuid TEXT, units TEXT, traits TEXT, augments TEXT)")
    units = [{"id": "DA_19_Ahri", "items": ["DA_SteraksGage", "DA_ChaliceOfPower19", "DA_KDA19_Emblem"]},
             {"id": "DA_Kennen19", "items": []}, {"id": "DA_Mystery19", "items": []}]
    traits = [{"name": "DA_KDA19"}, {"name": "DA_Jazz19"}, {"name": "DA_Ahri19_UniqueTrait"}, {"name": "DA_Odd19"}]
    con.execute("INSERT INTO boards VALUES('m','p',?,?,?)", (json.dumps(units), json.dumps(traits), "[]"))
    con.commit()
    con.close()
    return d


class AssetsJobTest(unittest.TestCase):
    def test_base_names(self):
        for a, b in [("DA_19_Ahri", "ahri"), ("DA_Ahri19", "ahri"), ("TFT17_Ahri", "ahri"), ("DA_KDA19", "kda"),
                     ("Set10_KDA", "kda"), ("DA_SteraksGage", "steraksgage"), ("TFT_Item_SteraksGage", "steraksgage"),
                     ("DA_Ahri19_UniqueTrait", "ahri"), ("DA_Arcanist19_Emblem", "arcanistemblem")]:
            self.assertEqual(assets.base(a), b, a)

    def test_downloads_exact_then_datadragon_then_by_name_and_lists_missing(self):
        with tempfile.TemporaryDirectory() as d:
            data_with_ids(d)
            web = FakeWeb()
            idx = assets.run(d, fetch=web, now=1000.0, log=lambda *a: None, pause=0)
            files = idx["files"]
            self.assertEqual(files["unit"]["DA_18_Ezreal"], "communitydragon")      # DA_ id in the catalog
            self.assertEqual(files["unit"]["DA_19_Ahri"], "datadragon")             # Set 19: Data Dragon has it
            self.assertEqual(files["unit"]["DA_Kennen19"], "communitydragon-name")  # by champion name
            self.assertEqual(files["trait"]["DA_KDA19"], "datadragon")
            self.assertEqual(files["trait"]["DA_Jazz19"], "communitydragon-name")
            self.assertEqual(files["trait"]["DA_Ahri19_UniqueTrait"], "communitydragon-name")  # champion picture
            self.assertEqual(files["item"]["DA_ChaliceOfPower19"], "communitydragon-name")
            self.assertEqual(files["item"]["DA_KDA19_Emblem"], "datadragon-trait")
            self.assertIn("DA_FocusedFire", files["augment"])                       # every DA_ id in a catalog
            self.assertEqual(idx["missing"]["unit"], ["DA_Mystery19"])
            self.assertEqual(idx["missing"]["trait"], ["DA_Odd19"])
            self.assertTrue((Path(d) / "assets" / "unit" / "DA_19_Ahri.png").read_bytes().startswith(b"\x89PNG"))
            self.assertIn("https://raw.communitydragon.org/latest/game/assets/x/tft17_kennen.png", web.calls)
            self.assertEqual(idx["seen"]["unit"], 3)
            self.assertEqual(idx["seen_with_icon"]["unit"], 2)

            # second run: catalogs cached (checked < 12 h ago), every file present -> no web call at all
            web2 = FakeWeb()
            assets.run(d, fetch=web2, now=2000.0, log=lambda *a: None, pause=0)
            self.assertEqual(web2.calls, [])

    def test_failed_download_waits_before_retrying(self):
        with tempfile.TemporaryDirectory() as d:
            data_with_ids(d)
            idx = assets.run(d, fetch=FakeWeb(broken=["DA_19_Ahri.png"]), now=1000.0, log=lambda *a: None, pause=0)
            self.assertIn("DA_19_Ahri", idx["missing"]["unit"])
            web = FakeWeb()
            assets.run(d, fetch=web, now=2000.0, log=lambda *a: None, pause=0)
            self.assertFalse(any("DA_19_Ahri.png" in u for u in web.calls))
            idx = assets.run(d, fetch=web, now=1000.0 + assets.RETRY + 1, log=lambda *a: None, pause=0)
            self.assertIn("DA_19_Ahri", idx["files"]["unit"])


class FakeClient:
    platform = "euw1"
    calls = []

    def __init__(self, key, platform="euw1"):
        if key != "k":
            raise RiotAuthError("no key")
        self.platform = platform

    def account_by_riot_id(self, name, tag):
        FakeClient.calls.append("account")
        return {"puuid": "PU"}

    def _get(self, host, path, params=None):
        FakeClient.calls.append(path)
        if path == "/tft/league/v1/by-puuid/PU":
            return [{"queueType": "RANKED_TFT_TURBO", "tier": "X"},
                    {"queueType": "RANKED_TFT", "tier": "GOLD", "rank": "II", "leaguePoints": 40, "wins": 9,
                     "losses": 30}]
        return None


class RankJobTest(unittest.TestCase):
    def test_a_refused_key_is_asked_about_once_a_day(self):
        env = {"RIOT_API_KEY": "k", "TFT_RIOT_ID": "Me#EUW"}
        no = urllib.error.HTTPError("u", 401, "no", {}, None)
        with tempfile.TemporaryDirectory() as d, mock.patch("tftcoach.riot.RiotClient._get", autospec=True) as get:
            def refused(client, *a, **k):
                client._mark.refused(client.key)
                raise RiotAuthError("no") from no
            get.side_effect = refused
            for _ in range(3):
                out = rank.run(d, env=env, log=lambda *a: None, force=True)
            self.assertEqual(get.call_count, 1)
            self.assertIn("rejected", out["error"])
            rank.run(d, env={**env, "RIOT_API_KEY": "new"}, log=lambda *a: None, force=True)
            self.assertEqual(get.call_count, 2)

    def test_reads_rank_then_keeps_it_when_the_key_expires(self):
        env = {"RIOT_API_KEY": "k", "TFT_RIOT_ID": "Me#EUW", "TFT_PLATFORM": "euw1"}
        with tempfile.TemporaryDirectory() as d:
            out = rank.run(d, env=env, client_factory=FakeClient, now=1000.0, log=lambda *a: None)
            self.assertEqual(out["rank"], {"tier": "GOLD", "division": "II", "lp": 40, "wins": 9, "losses": 30})
            self.assertEqual((out["rank_at"], out["region"], out["error"]), (1000.0, "EUW1", None))
            # within 10 minutes: no call
            FakeClient.calls = []
            rank.run(d, env=env, client_factory=FakeClient, now=1100.0, log=lambda *a: None)
            self.assertEqual(FakeClient.calls, [])
            # key expired: the old rank stays, with its age and the reason
            out = rank.run(d, env={**env, "RIOT_API_KEY": "old"}, client_factory=FakeClient, now=5000.0,
                           log=lambda *a: None)
            self.assertEqual(out["rank"]["tier"], "GOLD")
            self.assertEqual((out["rank_at"], out["checked_at"]), (1000.0, 5000.0))
            self.assertIn("expired", out["error"])
            text = (Path(d) / "profile" / "rank.json").read_text()
            self.assertNotIn('"old"', text)                                  # the key is never written
            self.assertNotIn("RIOT_API_KEY", text)


class ApiRound2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.data = fx.data_dir(cls.tmp.name, fx.games())
        h = state.Holder(state.Paths(None, None, str(cls.data)), interval=0)
        h.state = state.build(h.paths, fx.games())
        cls.client = TestClient(create_app(h, watch=False))
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def get(self, url, code=200):
        r = self.client.get(url)
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def test_assets_route(self):
        r = self.client.get("/api/assets/unit/DA_A19.png")
        self.assertEqual((r.status_code, r.headers["content-type"]), (200, "image/png"))
        self.assertEqual(r.content, fx.PNG)
        for bad in ("/api/assets/unit/DA_B19.png", "/api/assets/hat/DA_A19.png", "/api/assets/unit/DA_A19.gif",
                    "/api/assets/unit/..%2Fprofile%2Frank.json.png", "/api/assets/unit/.png"):
            self.assertEqual(self.client.get(bad).status_code, 404, bad)

    def test_icons_on_games_and_boards(self):
        g = next(x for x in self.get("/api/games") if x["match_id"] == "EUW1_100")
        self.assertEqual(g["carry_icon"], "/api/assets/unit/DA_A19.png")
        alpha = next(t for t in g["traits"] if t["id"] == "TFT19_Alpha")
        self.assertEqual(alpha["icon"], "/api/assets/trait/TFT19_Alpha.png")
        self.assertIsNone(next(t for t in g["traits"] if t["id"] == "TFT19_Solo")["icon"])
        self.assertEqual(g["augment_list"], [{"id": "TFT19_Augment_Speed", "name": g["augments"][0],
                                              "icon": "/api/assets/augment/TFT19_Augment_Speed.png"}])
        d = self.get("/api/games/EUW1_100")
        a = next(u for u in d["board"] if u["unit"] == "DA_A19")
        self.assertEqual(a["icon"], "/api/assets/unit/DA_A19.png")
        self.assertEqual([i["id"] for i in a["item_list"]], [fx.IE, fx.GS])
        self.assertEqual(a["item_list"][0]["icon"], f"/api/assets/item/{fx.IE}.png")
        self.assertIsNone(a["item_list"][1]["icon"])
        self.assertTrue(a["item_list"][0]["name"])
        r = d["rounds"][-1]["board"][0]
        self.assertEqual((r["icon"], r["item_list"][0]["id"]), ("/api/assets/unit/DA_A19.png", fx.IE))
        self.assertIn("cost", r)                                   # 1-5, or null for an id tft.db never saw
        self.assertIn("cost", a)

    def test_icons_on_stat_lists(self):
        u = next(x for x in self.get("/api/units") if x["unit"] == "DA_A19")
        self.assertEqual(u["icon"], "/api/assets/unit/DA_A19.png")
        c = next(x for x in self.get("/api/comps") if x["carry"] == "DA_A19")
        self.assertEqual(c["carry_icon"], "/api/assets/unit/DA_A19.png")
        self.assertEqual(c["trait_list"][0]["icon"], "/api/assets/trait/TFT19_Alpha.png")
        t = {x["id"]: x for x in self.get("/api/traits")}
        self.assertEqual(t["TFT19_Alpha"]["icon"], "/api/assets/trait/TFT19_Alpha.png")
        self.assertIsNone(t["TFT19_Beta"]["icon"])
        a = {x["id"]: x for x in self.get("/api/augments")}
        self.assertEqual(a["TFT19_Augment_Speed"]["icon"], "/api/assets/augment/TFT19_Augment_Speed.png")
        ch = self.get("/api/challengers")
        self.assertIn(["DA_A19", 3, 4, "A", "/api/assets/unit/DA_A19.png"], ch["comps_thin"])

    def test_items(self):
        its = {i["id"]: i for i in self.get("/api/items")}
        ie, gs = its[fx.IE], its[fx.GS]
        # IE: on A (3 games, the carry) and D (3 games, the carry): 6 games, all on the carry
        self.assertEqual((ie["games"], ie["on_carry"], ie["wins"]), (6, 6, 1))
        self.assertEqual(ie["icon"], f"/api/assets/item/{fx.IE}.png")
        self.assertAlmostEqual(ie["avg_place"], (1 + 3 + 5 + 2 + 6 + 8) / 6, places=2)
        self.assertEqual(gs["games"], 6)
        for k in ("id", "name", "icon", "games", "avg_place", "top4_rate", "wins", "on_carry"):
            self.assertIn(k, ie)
        self.assertEqual(self.get("/api/items?set=unknown"), [])

    def test_profile(self):
        p = self.get("/api/profile")
        self.assertEqual((p["riot_id"], p["region"], p["set"]), ("Me#EUW", "EUW1", 19))
        self.assertEqual(p["rank"]["tier"], "GOLD")
        self.assertTrue(p["rank_at"].startswith("2026-12"))
        self.assertTrue(p["rank_stale"])
        self.assertIn("expired", p["rank_error"])
        self.assertEqual(p["summary"]["games"], 6)
        self.assertEqual([c["carry"] for c in p["best"]["comps"]], ["DA_A19", "DA_D19"])   # 3.0 then 5.33
        self.assertEqual([c["carry"] for c in p["worst"]["comps"]], [])                    # both already best
        self.assertEqual(p["best"]["comps"][0]["carry_icon"], "/api/assets/unit/DA_A19.png")
        self.assertEqual(p["best"]["units"][0]["unit"], "DA_A19")
        self.assertLessEqual(len(p["best"]["units"]), 3)
        self.assertTrue(all(u["games"] >= 3 for u in p["best"]["units"] + p["worst"]["units"]))
        self.assertIsInstance(p["advice"], list)
        for a in p["advice"]:
            self.assertEqual(set(a) >= {"title", "text", "cost_places", "source"}, True)
        self.assertEqual(self.get("/api/profile?set=18")["summary"]["games"], 3)

    def test_profile_without_rank_file(self):
        with tempfile.TemporaryDirectory() as d:
            data = fx.data_dir(d, [])
            (data / "profile" / "rank.json").unlink()
            s = state.build(state.Paths(None, None, str(data)), fx.games())
            from tftcoach.plan import _rule
            p = s.profile(19, _rule)
            self.assertEqual((p["rank"], p["rank_at"], p["riot_id"], p["rank_stale"]), (None, None, None, False))


if __name__ == "__main__":
    unittest.main()
